from __future__ import annotations
import os
from typing import Any
import requests
from .config import EvidenceViewerProxyConfig
class EvidenceViewerProxy:
    """Read-only server-side proxy; browser never receives Cloudflare or viewer secrets."""
    MAX_JSON_BYTES = 2 * 1024 * 1024
    MAX_IMAGE_BYTES = 16 * 1024 * 1024
    def __init__(self, cfg: EvidenceViewerProxyConfig, session=None):
        self.cfg = cfg
        self.session = session or requests.Session()
        self.viewer_token = os.environ.get(cfg.viewer_token_env, "")
        self.cf_client_id = os.environ.get(cfg.cf_access_client_id_env, "")
        self.cf_client_secret = os.environ.get(cfg.cf_access_client_secret_env, "")
    def status(self) -> dict[str, Any]:
        missing = []
        if self.cfg.enabled:
            if not self.viewer_token:
                missing.append(self.cfg.viewer_token_env)
            if not self.cf_client_id:
                missing.append(self.cfg.cf_access_client_id_env)
            if not self.cf_client_secret:
                missing.append(self.cfg.cf_access_client_secret_env)
        return {"enabled": self.cfg.enabled, "ready": self.cfg.enabled and not missing,
                "configuration_error": "不足: " + ", ".join(missing) if missing else None}
    def _headers(self) -> dict[str, str]:
        if not self.status()["ready"]:
            raise RuntimeError(self.status()["configuration_error"] or "証拠閲覧プロキシは無効です")
        return {
            "Authorization": f"Bearer {self.viewer_token}",
            "CF-Access-Client-Id": self.cf_client_id,
            "CF-Access-Client-Secret": self.cf_client_secret,
            "Accept": "application/json",
            "User-Agent": "tracker-v2-browser-proxy/1.0",
        }
    def get_json(self, path: str, params: dict[str, str | int] | None = None) -> tuple[dict, int]:
        response = self.session.get(self.cfg.base_url.rstrip("/") + path,
                                    params=params, headers=self._headers(),
                                    timeout=self.cfg.timeout_sec, allow_redirects=False)
        if len(response.content) > self.MAX_JSON_BYTES:
            raise RuntimeError("証拠サーバの応答が大きすぎます")
        try:
            payload = response.json()
        except ValueError as exc:
            raise RuntimeError(f"証拠サーバがJSON以外を返しました (HTTP {response.status_code})") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("証拠サーバの応答形式が不正です")
        return payload, response.status_code
    def get_image(self, path: str) -> tuple[bytes, int, str]:
        response = self.session.get(self.cfg.base_url.rstrip("/") + path,
                                    headers=self._headers(), timeout=self.cfg.timeout_sec,
                                    allow_redirects=False, stream=True)
        content_length = int(response.headers.get("Content-Length", "0") or 0)
        if content_length > self.MAX_IMAGE_BYTES:
            response.close()
            raise RuntimeError("証拠画像が大きすぎます")
        data = bytearray()
        try:
            for chunk in response.iter_content(64 * 1024):
                data.extend(chunk)
                if len(data) > self.MAX_IMAGE_BYTES:
                    raise RuntimeError("証拠画像が大きすぎます")
        finally:
            response.close()
        content_type = response.headers.get("Content-Type", "")
        if response.status_code == 200 and not content_type.startswith("image/jpeg"):
            raise RuntimeError("証拠サーバの画像形式が不正です")
        return bytes(data), response.status_code, "image/jpeg"
