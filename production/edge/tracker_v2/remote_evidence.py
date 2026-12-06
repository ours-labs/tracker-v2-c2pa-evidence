from __future__ import annotations
import base64
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
from threading import Event, RLock, Thread
import uuid
import requests
from .config import RemoteEvidenceConfig
class C2PASnapshotSigner:
    """Piで生成した対象JPEGへ、既存のES256テスト証明書でC2PA署名する。"""
    def __init__(self, certificate: Path, private_key: Path):
        self.certificate = certificate
        self.private_key = private_key
    def sign(self, jpeg: bytes, metadata: dict) -> bytes:
        import c2pa
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
        key = serialization.load_pem_private_key(
            self.private_key.read_bytes(), password=None
        )
        certificates = self.certificate.read_text(encoding="utf-8")
        def sign_callback(data: bytes) -> bytes:
            der = key.sign(data, ec.ECDSA(hashes.SHA256()))
            r, s = decode_dss_signature(der)
            return r.to_bytes(32, "big") + s.to_bytes(32, "big")
        manifest = {
            "claim_generator_info": [{"name": "Tracker V2 Raspberry Pi", "version": "2.0"}],
            "format": "image/jpeg",
            "title": f"target_{metadata['upload_id']}.jpg",
            "assertions": [
                {
                    "label": "c2pa.actions",
                    "data": {
                        "actions": [{
                            "action": "c2pa.created",
                            "digitalSourceType": (
                                "http://cv.iptc.org/newscodes/digitalsourcetype/digitalCapture"
                            ),
                        }]
                    },
                },
                {"label": "org.example.tracker.capture", "data": metadata},
            ],
        }
        with c2pa.Signer.from_callback(
            sign_callback, c2pa.C2paSigningAlg.ES256, certificates, None
        ) as signer:
            with c2pa.Builder(manifest) as builder:
                destination = io.BytesIO()
                builder.sign(signer, "image/jpeg", io.BytesIO(jpeg), destination)
                return destination.getvalue()
class RemoteEvidenceUploader:
    """C2PA署名とCloudflare経由送信を追跡ループ外で行う永続キュー。"""
    def __init__(self, cfg: RemoteEvidenceConfig, root: Path):
        self.cfg = cfg
        self.root = root
        self.spool = self._resolve(cfg.spool_directory)
        self.certificate = self._resolve(cfg.c2pa_cert_path)
        self.private_key = self._resolve(cfg.c2pa_key_path)
        self.spool.mkdir(parents=True, exist_ok=True)
        self.api_token = os.environ.get(cfg.api_token_env, "")
        self.cf_client_id = os.environ.get(cfg.cf_access_client_id_env, "")
        self.cf_client_secret = os.environ.get(cfg.cf_access_client_secret_env, "")
        self.lock = RLock()
        self.stop_event = Event()
        self.wake_event = Event()
        self.thread: Thread | None = None
        self.last_error: str | None = None
        self.last_upload_id: str | None = None
        self.processing_upload_id: str | None = None
        self.configuration_error = self._configuration_error()
        if cfg.enabled and self.configuration_error is None:
            self.thread = Thread(target=self._run, name="remote-evidence", daemon=True)
            self.thread.start()
    def _resolve(self, value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else self.root / path
    def _configuration_error(self) -> str | None:
        if not self.cfg.enabled:
            return None
        missing = []
        if not self.api_token:
            missing.append(self.cfg.api_token_env)
        if not self.cf_client_id:
            missing.append(self.cfg.cf_access_client_id_env)
        if not self.cf_client_secret:
            missing.append(self.cfg.cf_access_client_secret_env)
        if not self.certificate.is_file():
            missing.append(str(self.certificate))
        if not self.private_key.is_file():
            missing.append(str(self.private_key))
        return "不足: " + ", ".join(missing) if missing else None
    def enqueue(self, snapshot_path: Path, metadata: dict) -> str | None:
        if not self.cfg.enabled or self.configuration_error is not None:
            return None
        upload_id = str(uuid.uuid4())
        job = {
            "upload_id": upload_id,
            "device_id": self.cfg.device_id,
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "snapshot_path": str(snapshot_path.resolve()),
            **metadata,
        }
        path = self.spool / f"{upload_id}.job.json"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(job, ensure_ascii=False, sort_keys=True), encoding="utf-8"
        )
        temporary.replace(path)
        self.wake_event.set()
        return upload_id
    def status(self) -> dict:
        with self.lock:
            if not self.cfg.enabled:
                state = "DISABLED"
            elif self.configuration_error:
                state = "CONFIG_ERROR"
            elif self.processing_upload_id:
                state = "UPLOADING"
            elif any(self.spool.glob("*.job.json")):
                state = "PENDING"
            else:
                state = "READY"
            return {
                "state": state,
                "pending": len(list(self.spool.glob("*.job.json"))),
                "last_upload_id": self.last_upload_id,
                "last_error": self.configuration_error or self.last_error,
                "endpoint": self.cfg.url if self.cfg.enabled else None,
                "c2pa_signer": "MyTracker C2PA Test Signer" if self.cfg.enabled else None,
            }
    def close(self) -> None:
        self.stop_event.set()
        self.wake_event.set()
        if self.thread:
            self.thread.join(timeout=5)
    def _run(self) -> None:
        signer = C2PASnapshotSigner(self.certificate, self.private_key)
        while not self.stop_event.is_set():
            for job_path in sorted(self.spool.glob("*.job.json")):
                if self.stop_event.is_set():
                    return
                self._process(job_path, signer)
            self.wake_event.wait(self.cfg.retry_interval_sec)
            self.wake_event.clear()
    def _process(self, job_path: Path, signer: C2PASnapshotSigner) -> None:
        try:
            job = json.loads(job_path.read_text(encoding="utf-8"))
            upload_id = job["upload_id"]
            signed_path = self.spool / f"{upload_id}.c2pa.jpg"
            with self.lock:
                self.processing_upload_id = upload_id
            if not signed_path.exists():
                source = Path(job["snapshot_path"]).read_bytes()
                signed = signer.sign(source, {
                    key: value for key, value in job.items() if key != "snapshot_path"
                })
                temporary = signed_path.with_suffix(".tmp")
                temporary.write_bytes(signed)
                temporary.replace(signed_path)
            data = signed_path.read_bytes()
            metadata = {key: value for key, value in job.items() if key != "snapshot_path"}
            metadata_header = base64.urlsafe_b64encode(
                json.dumps(metadata, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":")).encode("utf-8")
            ).decode("ascii")
            response = requests.post(
                self.cfg.url,
                data=data,
                headers={
                    "Authorization": f"Bearer {self.api_token}",
                    "CF-Access-Client-Id": self.cf_client_id,
                    "CF-Access-Client-Secret": self.cf_client_secret,
                    "Content-Type": "image/jpeg",
                    "X-Upload-Id": upload_id,
                    "X-Device-Id": self.cfg.device_id,
                    "X-Content-SHA256": hashlib.sha256(data).hexdigest(),
                    "X-Tracker-Metadata": metadata_header,
                },
                timeout=self.cfg.timeout_sec,
            )
            if response.status_code not in (200, 201):
                raise RuntimeError(f"HTTP {response.status_code}: {response.text[:200]}")
            signed_path.unlink(missing_ok=True)
            job_path.unlink(missing_ok=True)
            with self.lock:
                self.last_upload_id = upload_id
                self.last_error = None
        except Exception as exc:
            with self.lock:
                self.last_error = str(exc)
        finally:
            with self.lock:
                self.processing_upload_id = None
