from __future__ import annotations
import base64
import binascii
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import uuid
import c2pa
from flask import Flask, jsonify, request, send_file
BASE_DIR = Path(__file__).resolve().parent
DATA_ROOT = Path(os.environ.get(
    "TRACKER_V2_EVIDENCE_ROOT", BASE_DIR / "data"
)).resolve()
EVIDENCE_DIR = DATA_ROOT / "evidence"
DB_PATH = DATA_ROOT / "evidence.db"
TRUST_ANCHOR = Path(os.environ.get(
    "TRACKER_V2_EVIDENCE_CA", BASE_DIR / "certs" / "ca.crt"
)).resolve()
API_TOKEN = os.environ.get("TRACKER_V2_EVIDENCE_TOKEN", "")
# 読み取り専用のトークン。Piのアップロード権限とは必ず別の値にする。
VIEWER_TOKEN = os.environ.get("TRACKER_V2_VIEWER_TOKEN", "")
MAX_BYTES = int(os.environ.get("TRACKER_V2_EVIDENCE_MAX_BYTES", 12 * 1024 * 1024))
DEVICE_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,80}$")
SHA_PATTERN = re.compile(r"^[0-9a-f]{64}$")
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_BYTES
def connect_db() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA busy_timeout=5000")
    return connection
def initialize_db() -> None:
    with connect_db() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS evidence (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                upload_id TEXT NOT NULL UNIQUE,
                received_at REAL NOT NULL,
                device_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                filename TEXT NOT NULL UNIQUE,
                sha256 TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                c2pa_state TEXT NOT NULL,
                manifest_json TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                source_ip TEXT,
                previous_hash TEXT NOT NULL,
                record_hash TEXT NOT NULL UNIQUE
            )
            """
        )
initialize_db()
def token_matches(token: str) -> bool:
    """Compare a bearer token without revealing which portion differed."""
    if not token:
        return False
    supplied = request.headers.get("Authorization", "")
    expected = f"Bearer {token}"
    return hmac.compare_digest(supplied, expected)
def authorized() -> bool:
    """Authorize Pi upload and administrative integrity operations."""
    return token_matches(API_TOKEN)
def viewer_authorized() -> bool:
    """Authorize only the Android evidence viewer's read-only endpoints."""
    return token_matches(VIEWER_TOKEN)
def no_store(response):
    """Evidence and provenance must never be retained by shared HTTP caches."""
    response.headers["Cache-Control"] = "no-store, private, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    return response
def viewer_error(message: str, status: int):
    return no_store(jsonify({"error": message})), status
def require_viewer_auth():
    if viewer_authorized():
        return None
    return viewer_error("unauthorized", 401)
def parse_json_object(value: str) -> dict:
    """Return JSON objects only; stored malformed content never becomes executable text."""
    try:
        parsed = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return {"available": False, "reason": "stored JSON could not be parsed"}
    if not isinstance(parsed, dict):
        return {"available": False, "reason": "stored JSON is not an object"}
    return parsed
def valid_upload_id(value: str) -> bool:
    try:
        uuid.UUID(value)
        return True
    except (TypeError, ValueError):
        return False
def viewer_summary(row: sqlite3.Row) -> dict:
    """Deliberately omit server path, source IP and hash-chain internals from viewer lists."""
    return {
        "upload_id": row["upload_id"],
        "received_at": row["received_at"],
        "device_id": row["device_id"],
        "event_type": row["event_type"],
        "sha256": row["sha256"],
        "size_bytes": row["size_bytes"],
        "c2pa_state": row["c2pa_state"],
    }
def decode_metadata(value: str) -> dict:
    if not value or len(value) > 8192:
        raise ValueError("metadata header is missing or too large")
    padding = "=" * (-len(value) % 4)
    decoded = base64.urlsafe_b64decode(value + padding)
    metadata = json.loads(decoded.decode("utf-8"))
    if not isinstance(metadata, dict):
        raise ValueError("metadata must be an object")
    return metadata
def verify_c2pa(data: bytes) -> tuple[bool, str, str]:
    if not TRUST_ANCHOR.is_file():
        return False, "TrustAnchorMissing", "{}"
    context = None
    reader = None
    try:
        settings = c2pa.Settings.from_dict({
            "verify": {"verify_trust": True},
            "trust": {"trust_anchors": TRUST_ANCHOR.read_text(encoding="utf-8")},
        })
        context = c2pa.Context(settings=settings)
        reader = c2pa.Reader("image/jpeg", io.BytesIO(data), None, context)
        if reader.get_active_manifest() is None:
            return False, "NoActiveManifest", reader.json()
        state = str(reader.get_validation_state()).split(".")[-1]
        return state == "Trusted", state, reader.json()
    except Exception as exc:
        return False, f"Invalid:{type(exc).__name__}", json.dumps({"error": str(exc)})
    finally:
        if reader is not None:
            reader.close()
        if context is not None:
            context.close()
def existing_upload(upload_id: str):
    with connect_db() as connection:
        return connection.execute(
            "SELECT upload_id,filename,sha256,c2pa_state FROM evidence WHERE upload_id=?",
            (upload_id,),
        ).fetchone()
@app.get("/health")
def health():
    return jsonify({
        "ok": True,
        "service": "tracker-v2-evidence",
        "c2pa_sdk": c2pa.sdk_version(),
        "trust_anchor_configured": TRUST_ANCHOR.is_file(),
        "api_token_configured": bool(API_TOKEN),
        "viewer_token_configured": bool(VIEWER_TOKEN),
    })
@app.post("/api/v1/evidence")
def receive_evidence():
    if not authorized():
        return jsonify({"error": "unauthorized"}), 401
    if request.mimetype != "image/jpeg":
        return jsonify({"error": "Content-Type must be image/jpeg"}), 415
    upload_id = request.headers.get("X-Upload-Id", "")
    device_id = request.headers.get("X-Device-Id", "")
    declared_sha = request.headers.get("X-Content-SHA256", "").lower()
    try:
        uuid.UUID(upload_id)
    except ValueError:
        return jsonify({"error": "invalid upload id"}), 400
    if not DEVICE_PATTERN.fullmatch(device_id):
        return jsonify({"error": "invalid device id"}), 400
    if not SHA_PATTERN.fullmatch(declared_sha):
        return jsonify({"error": "invalid sha256"}), 400
    try:
        metadata = decode_metadata(request.headers.get("X-Tracker-Metadata", ""))
    except (ValueError, TypeError, json.JSONDecodeError, binascii.Error) as exc:
        return jsonify({"error": str(exc)}), 400
    if metadata.get("upload_id") != upload_id or metadata.get("device_id") != device_id:
        return jsonify({"error": "metadata identity mismatch"}), 400
    data = request.get_data(cache=False)
    if not data:
        return jsonify({"error": "empty body"}), 400
    actual_sha = hashlib.sha256(data).hexdigest()
    if not hmac.compare_digest(actual_sha, declared_sha):
        return jsonify({"error": "sha256 mismatch"}), 400
    previous = existing_upload(upload_id)
    if previous:
        if previous["sha256"] != actual_sha:
            return jsonify({"error": "upload id already used with different content"}), 409
        return jsonify({
            "ok": True,
            "duplicate": True,
            "upload_id": upload_id,
            "filename": previous["filename"],
            "sha256": previous["sha256"],
            "c2pa_state": previous["c2pa_state"],
        }), 200
    trusted, c2pa_state, manifest_json = verify_c2pa(data)
    if not trusted:
        return jsonify({"error": "C2PA signature is not trusted", "state": c2pa_state}), 422
    received_at = time.time()
    stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime(received_at))
    filename = f"{stamp}_{upload_id}_{actual_sha[:12]}.c2pa.jpg"
    destination = EVIDENCE_DIR / filename
    temporary = destination.with_suffix(".part")
    temporary.write_bytes(data)
    temporary.replace(destination)
    metadata_json = json.dumps(metadata, ensure_ascii=False, sort_keys=True,
                               separators=(",", ":"))
    event_type = str(metadata.get("event_type", "unknown"))[:80]
    source_ip = request.headers.get("CF-Connecting-IP", request.remote_addr)
    try:
        with connect_db() as connection:
            row = connection.execute(
                "SELECT record_hash FROM evidence ORDER BY id DESC LIMIT 1"
            ).fetchone()
            previous_hash = row["record_hash"] if row else "0" * 64
            record_material = "|".join((
                previous_hash, upload_id, f"{received_at:.6f}", device_id,
                event_type, filename, actual_sha, c2pa_state, metadata_json,
            ))
            record_hash = hashlib.sha256(record_material.encode("utf-8")).hexdigest()
            connection.execute(
                """
                INSERT INTO evidence(
                    upload_id,received_at,device_id,event_type,filename,sha256,size_bytes,
                    c2pa_state,manifest_json,metadata_json,source_ip,previous_hash,record_hash
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (upload_id, received_at, device_id, event_type, filename, actual_sha,
                 len(data), c2pa_state, manifest_json, metadata_json, source_ip,
                 previous_hash, record_hash),
            )
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return jsonify({
        "ok": True,
        "duplicate": False,
        "upload_id": upload_id,
        "filename": filename,
        "sha256": actual_sha,
        "c2pa_state": c2pa_state,
    }), 201
@app.get("/api/v1/evidence")
def list_evidence():
    if not authorized():
        return jsonify({"error": "unauthorized"}), 401
    limit = min(max(request.args.get("limit", default=20, type=int), 1), 100)
    with connect_db() as connection:
        rows = connection.execute(
            """
            SELECT upload_id,received_at,device_id,event_type,filename,sha256,size_bytes,
                   c2pa_state,source_ip,record_hash
            FROM evidence ORDER BY id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return jsonify({"items": [dict(row) for row in rows]})
@app.get("/api/v1/viewer/evidence")
def viewer_list_evidence():
    """Paged, privacy-minimised evidence list for the Android app."""
    auth_error = require_viewer_auth()
    if auth_error:
        return auth_error
    limit = min(max(request.args.get("limit", default=30, type=int), 1), 100)
    before = request.args.get("before", "").strip()
    before_id: int | None = None
    if before:
        try:
            before_id = int(before)
            if before_id < 1:
                raise ValueError
        except ValueError:
            return viewer_error("invalid cursor", 400)
    query = """
        SELECT id,upload_id,received_at,device_id,event_type,sha256,size_bytes,c2pa_state
        FROM evidence
    """
    parameters: tuple[int, ...]
    if before_id is None:
        query += " ORDER BY id DESC LIMIT ?"
        parameters = (limit + 1,)
    else:
        query += " WHERE id < ? ORDER BY id DESC LIMIT ?"
        parameters = (before_id, limit + 1)
    with connect_db() as connection:
        rows = connection.execute(query, parameters).fetchall()
    has_more = len(rows) > limit
    visible = rows[:limit]
    payload = {
        "items": [viewer_summary(row) for row in visible],
        "next_cursor": str(visible[-1]["id"]) if has_more and visible else None,
    }
    return no_store(jsonify(payload))
@app.get("/api/v1/viewer/evidence/<upload_id>")
def viewer_evidence_detail(upload_id: str):
    """Return metadata and the recorded C2PA manifest, without exposing filesystem details."""
    auth_error = require_viewer_auth()
    if auth_error:
        return auth_error
    if not valid_upload_id(upload_id):
        return viewer_error("not found", 404)
    with connect_db() as connection:
        row = connection.execute(
            """
            SELECT upload_id,received_at,device_id,event_type,sha256,size_bytes,c2pa_state,
                   manifest_json,metadata_json,record_hash
            FROM evidence WHERE upload_id=?
            """,
            (upload_id,),
        ).fetchone()
    if row is None:
        return viewer_error("not found", 404)
    payload = viewer_summary(row)
    payload["metadata"] = parse_json_object(row["metadata_json"])
    payload["manifest"] = parse_json_object(row["manifest_json"])
    # This is an evidence identifier, not the preceding chain or server file name.
    payload["record_hash"] = row["record_hash"]
    payload["image_url"] = f"/api/v1/viewer/evidence/{upload_id}/image"
    payload["provenance_url"] = f"/api/v1/viewer/evidence/{upload_id}/provenance"
    return no_store(jsonify(payload))
@app.get("/api/v1/viewer/evidence/<upload_id>/image")
def viewer_evidence_image(upload_id: str):
    """Serve original C2PA bytes only after read-only authorization."""
    auth_error = require_viewer_auth()
    if auth_error:
        return auth_error
    if not valid_upload_id(upload_id):
        return viewer_error("not found", 404)
    row = existing_upload(upload_id)
    if row is None:
        return viewer_error("not found", 404)
    path = EVIDENCE_DIR / row["filename"]
    if not path.is_file():
        return viewer_error("evidence file unavailable", 409)
    response = send_file(path, mimetype="image/jpeg", as_attachment=False,
                         download_name=f"{upload_id}.jpg", conditional=False)
    return no_store(response)
@app.get("/api/v1/viewer/evidence/<upload_id>/provenance")
def viewer_evidence_provenance(upload_id: str):
    """Re-check original bytes at viewing time and expose verification facts."""
    auth_error = require_viewer_auth()
    if auth_error:
        return auth_error
    if not valid_upload_id(upload_id):
        return viewer_error("not found", 404)
    with connect_db() as connection:
        row = connection.execute(
            "SELECT upload_id,filename,sha256,c2pa_state,manifest_json,record_hash FROM evidence WHERE upload_id=?",
            (upload_id,),
        ).fetchone()
    if row is None:
        return viewer_error("not found", 404)
    path = EVIDENCE_DIR / row["filename"]
    if not path.is_file():
        return viewer_error("evidence file unavailable", 409)
    data = path.read_bytes()
    sha_ok = hmac.compare_digest(hashlib.sha256(data).hexdigest(), row["sha256"])
    trusted, state, manifest_json = verify_c2pa(data)
    return no_store(jsonify({
        "upload_id": row["upload_id"],
        "verified_at": time.time(),
        "sha256": row["sha256"],
        "sha256_ok": sha_ok,
        "c2pa_trusted": trusted,
        "c2pa_state": state,
        "stored_c2pa_state": row["c2pa_state"],
        "manifest": parse_json_object(manifest_json),
        "record_hash": row["record_hash"],
        "ok": sha_ok and trusted,
    }))
@app.get("/api/v1/evidence/<upload_id>/verify")
def verify_saved(upload_id: str):
    if not authorized():
        return jsonify({"error": "unauthorized"}), 401
    row = existing_upload(upload_id)
    if row is None:
        return jsonify({"error": "not found"}), 404
    path = EVIDENCE_DIR / row["filename"]
    if not path.is_file():
        return jsonify({"ok": False, "error": "file missing"}), 409
    data = path.read_bytes()
    sha_ok = hmac.compare_digest(hashlib.sha256(data).hexdigest(), row["sha256"])
    trusted, state, _ = verify_c2pa(data)
    return jsonify({"ok": sha_ok and trusted, "sha256_ok": sha_ok,
                    "c2pa_trusted": trusted, "c2pa_state": state})
@app.get("/api/v1/integrity")
def verify_integrity():
    if not authorized():
        return jsonify({"error": "unauthorized"}), 401
    previous_hash = "0" * 64
    count = 0
    with connect_db() as connection:
        rows = connection.execute(
            """
            SELECT id,upload_id,received_at,device_id,event_type,filename,sha256,c2pa_state,
                   metadata_json,previous_hash,record_hash
            FROM evidence ORDER BY id
            """
        )
        for row in rows:
            material = "|".join((
                previous_hash, row["upload_id"], f"{row['received_at']:.6f}",
                row["device_id"], row["event_type"], row["filename"], row["sha256"],
                row["c2pa_state"], row["metadata_json"],
            ))
            expected = hashlib.sha256(material.encode("utf-8")).hexdigest()
            if row["previous_hash"] != previous_hash or row["record_hash"] != expected:
                return jsonify({"ok": False, "records": count,
                                "failed_id": row["id"], "reason": "index chain"}), 409
            path = EVIDENCE_DIR / row["filename"]
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
                return jsonify({"ok": False, "records": count,
                                "failed_id": row["id"], "reason": "file hash"}), 409
            previous_hash = row["record_hash"]
            count += 1
    return jsonify({"ok": True, "records": count, "head_hash": previous_hash})
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=50011)
