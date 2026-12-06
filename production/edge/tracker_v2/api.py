from __future__ import annotations
import os
from pathlib import Path
import secrets
import time
from datetime import timedelta
import uuid
from flask import Flask, Response, jsonify, request, send_from_directory, session
from .camera import PiCameraSource, SyntheticCamera
from .config import load_config
from .engine import TrackingEngine
from .evidence import EvidenceStore
from .evidence_viewer_proxy import EvidenceViewerProxy
from .remote_evidence import RemoteEvidenceUploader
from .servo import MockServoController, PCA9685ServoController
def create_app(root: str | Path, mode: str = "mock", start_engine: bool = True) -> Flask:
    root_path = Path(root).resolve()
    cfg = load_config(root_path / "config.json")
    if mode == "mock":
        camera = SyntheticCamera(cfg.camera.width, cfg.camera.height)
        servo = MockServoController(cfg.servo)
    elif mode == "hardware":
        camera = PiCameraSource(cfg)
        try:
            servo = PCA9685ServoController(cfg.servo)
        except Exception:
            camera.close()
            raise
    else:
        raise ValueError("modeはmockまたはhardwareです")
    evidence = EvidenceStore(cfg.resolve(cfg.evidence.directory),
                             cfg.resolve(cfg.evidence.database))
    remote_evidence = RemoteEvidenceUploader(cfg.remote_evidence, cfg.root)
    evidence_viewer = EvidenceViewerProxy(cfg.evidence_viewer_proxy)
    engine = TrackingEngine(cfg, camera, servo, evidence, remote_evidence)
    if start_engine:
        engine.start()
    app = Flask(__name__)
    app.config["TRACKER_ENGINE"] = engine
    app.config["TRACKER_CONFIG"] = cfg
    app.config["TRACKER_MODE"] = mode
    # The MJPEG <img> element cannot attach an Authorization header.  Use a
    # short-lived, signed, HttpOnly session *only* for the stream after a
    # bearer-authenticated session setup request.  This keeps API tokens out
    # of URLs and therefore out of access logs.
    app.config.update(
        SECRET_KEY=secrets.token_urlsafe(32),
        SESSION_COOKIE_NAME="tracker_v2_stream_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        SESSION_COOKIE_SECURE=False,  # Pi tracking UI is intentionally HTTP on private/Tailscale networks.
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=20),
    )
    api_token = os.environ.get(cfg.security.api_token_env, "")
    def authorized(*, allow_stream_session: bool = False) -> bool:
        if not api_token:
            return True
        bearer = request.headers.get("Authorization", "")
        supplied = bearer.removeprefix("Bearer ") if bearer.startswith("Bearer ") else ""
        if supplied and secrets.compare_digest(supplied, api_token):
            return True
        return allow_stream_session and session.get("stream_authenticated") is True
    def require_auth(*, allow_stream_session: bool = False):
        if authorized(allow_stream_session=allow_stream_session):
            return None
        return jsonify({"error": "認証が必要です"}), 401
    def private_json(payload: dict, status_code: int = 200):
        response = jsonify(payload)
        response.status_code = status_code
        response.headers["Cache-Control"] = "no-store, private, max-age=0"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
    @app.get("/")
    def index():
        response = send_from_directory(root_path / "web", "index.html")
        # The browser UI carries in-memory credentials and security behavior;
        # always retrieve its current version after a server restart.
        response.headers["Cache-Control"] = "no-store, private, max-age=0"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
    @app.get("/health")
    def health():
        return jsonify({"ok": True, "mode": mode, "auth_configured": bool(api_token),
                        "state": engine.status()["state"],
                        "evidence_viewer_proxy": evidence_viewer.status()})
    @app.get("/api/status")
    def status():
        auth_error = require_auth()
        return auth_error or jsonify(engine.status())
    @app.post("/api/session")
    def create_stream_session():
        """Create a short-lived cookie after bearer authentication for MJPEG only."""
        auth_error = require_auth()
        if auth_error:
            return auth_error
        session.clear()
        session["stream_authenticated"] = True
        session.permanent = True
        return private_json({"ok": True, "expires_in_sec": 20 * 60})
    @app.get("/stream.mjpg")
    def stream():
        auth_error = require_auth(allow_stream_session=True)
        if auth_error:
            return auth_error
        def frames():
            while True:
                jpeg = engine.jpeg()
                if jpeg:
                    yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n")
                time.sleep(1.0 / max(1, cfg.camera.fps))
        return Response(frames(), mimetype="multipart/x-mixed-replace; boundary=frame")
    @app.post("/api/target")
    def target():
        auth_error = require_auth()
        if auth_error:
            return auth_error
        try:
            return jsonify(engine.select_target(request.get_json(force=True) or {}))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except RuntimeError as exc:
            return jsonify({"error": str(exc)}), 409
    @app.post("/api/stop")
    def stop():
        auth_error = require_auth()
        if auth_error:
            return auth_error
        engine.stop_tracking()
        return jsonify({"ok": True})
    @app.post("/api/arm")
    def arm():
        auth_error = require_auth()
        if auth_error:
            return auth_error
        try:
            engine.arm((request.get_json(silent=True) or {}).get("confirm", ""))
            return jsonify(engine.status())
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
    @app.post("/api/center")
    def center():
        auth_error = require_auth()
        if auth_error:
            return auth_error
        try:
            engine.center()
            return jsonify(engine.status())
        except RuntimeError as exc:
            return jsonify({"error": str(exc)}), 409
    @app.post("/api/nudge")
    def nudge():
        auth_error = require_auth()
        if auth_error:
            return auth_error
        body = request.get_json(force=True) or {}
        try:
            result = engine.nudge(float(body.get("pan_delta", 0)),
                                  float(body.get("tilt_delta", 0)))
            return jsonify(result)
        except (TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400
        except RuntimeError as exc:
            return jsonify({"error": str(exc)}), 409
    @app.post("/api/emergency-stop")
    def emergency_stop():
        auth_error = require_auth()
        if auth_error:
            return auth_error
        engine.stop_tracking("非常停止")
        engine.disarm(emergency=True)
        return jsonify(engine.status())
    @app.get("/api/evidence/verify")
    def verify_evidence():
        auth_error = require_auth()
        return auth_error or jsonify(evidence.verify_chain())
    @app.get("/api/browser/evidence")
    def browser_evidence_list():
        auth_error = require_auth()
        if auth_error:
            return auth_error
        limit = min(max(request.args.get("limit", default=30, type=int), 1), 100)
        parameters: dict[str, str | int] = {"limit": limit}
        before = request.args.get("before", "").strip()
        if before:
            if not before.isdigit() or int(before) < 1:
                return private_json({"error": "カーソルが不正です"}, 400)
            parameters["before"] = before
        try:
            payload, status_code = evidence_viewer.get_json(
                "/api/v1/viewer/evidence", parameters)
            return private_json(payload, status_code)
        except Exception as exc:
            return private_json({"error": f"証拠サーバへ接続できません: {type(exc).__name__}"}, 502)
    def valid_evidence_id(upload_id: str) -> bool:
        try:
            uuid.UUID(upload_id)
            return True
        except ValueError:
            return False
    @app.get("/api/browser/evidence/<upload_id>")
    def browser_evidence_detail(upload_id: str):
        auth_error = require_auth()
        if auth_error:
            return auth_error
        if not valid_evidence_id(upload_id):
            return private_json({"error": "証拠IDが不正です"}, 404)
        try:
            payload, status_code = evidence_viewer.get_json(
                f"/api/v1/viewer/evidence/{upload_id}")
            return private_json(payload, status_code)
        except Exception as exc:
            return private_json({"error": f"証拠サーバへ接続できません: {type(exc).__name__}"}, 502)
    @app.get("/api/browser/evidence/<upload_id>/provenance")
    def browser_evidence_provenance(upload_id: str):
        auth_error = require_auth()
        if auth_error:
            return auth_error
        if not valid_evidence_id(upload_id):
            return private_json({"error": "証拠IDが不正です"}, 404)
        try:
            payload, status_code = evidence_viewer.get_json(
                f"/api/v1/viewer/evidence/{upload_id}/provenance")
            return private_json(payload, status_code)
        except Exception as exc:
            return private_json({"error": f"証拠サーバへ接続できません: {type(exc).__name__}"}, 502)
    @app.get("/api/browser/evidence/<upload_id>/image")
    def browser_evidence_image(upload_id: str):
        auth_error = require_auth()
        if auth_error:
            return auth_error
        if not valid_evidence_id(upload_id):
            return private_json({"error": "証拠IDが不正です"}, 404)
        try:
            data, status_code, content_type = evidence_viewer.get_image(
                f"/api/v1/viewer/evidence/{upload_id}/image")
            response = Response(data, status=status_code, mimetype=content_type)
            response.headers["Cache-Control"] = "no-store, private, max-age=0"
            response.headers["X-Content-Type-Options"] = "nosniff"
            return response
        except Exception as exc:
            return private_json({"error": f"証拠画像を取得できません: {type(exc).__name__}"}, 502)
    return app
