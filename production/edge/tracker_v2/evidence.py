from __future__ import annotations
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from threading import RLock
import uuid
import cv2
import numpy as np
class EvidenceStore:
    """画像とイベントを保存し、イベントをSHA-256ハッシュチェーンで連結する。"""
    def __init__(self, directory: Path, database: Path):
        self.directory = directory
        self.database = database
        self.directory.mkdir(parents=True, exist_ok=True)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self.lock = RLock()
        self._initialize()
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database, timeout=10)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        return conn
    def _initialize(self) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL UNIQUE
                )
                """
            )
            conn.commit()
        finally:
            conn.close()
    def save_snapshot(self, frame: np.ndarray, prefix: str) -> dict:
        ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
        if not ok:
            raise RuntimeError("JPEGエンコードに失敗しました")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        filename = f"{prefix}_{stamp}_{uuid.uuid4().hex[:8]}.jpg"
        path = self.directory / filename
        temporary = path.with_suffix(".tmp")
        data = encoded.tobytes()
        temporary.write_bytes(data)
        temporary.replace(path)
        return {
            "filename": filename,
            "sha256": hashlib.sha256(data).hexdigest(),
            "size": len(data),
        }
    def record(self, event_type: str, payload: dict) -> str:
        timestamp = datetime.now(timezone.utc).isoformat()
        payload_json = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                  separators=(",", ":"))
        with self.lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT event_hash FROM events ORDER BY id DESC LIMIT 1"
                ).fetchone()
                previous_hash = row[0] if row else "0" * 64
                material = "|".join((previous_hash, timestamp, event_type, payload_json))
                event_hash = hashlib.sha256(material.encode("utf-8")).hexdigest()
                conn.execute(
                    "INSERT INTO events(timestamp,event_type,payload_json,previous_hash,event_hash) "
                    "VALUES(?,?,?,?,?)",
                    (timestamp, event_type, payload_json, previous_hash, event_hash),
                )
                conn.commit()
            finally:
                conn.close()
        return event_hash
    def verify_chain(self) -> dict:
        previous = "0" * 64
        count = 0
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT id,timestamp,event_type,payload_json,previous_hash,event_hash "
                "FROM events ORDER BY id"
            )
            for event_id, timestamp, event_type, payload_json, previous_hash, event_hash in rows:
                material = "|".join((previous, timestamp, event_type, payload_json))
                expected = hashlib.sha256(material.encode("utf-8")).hexdigest()
                if previous_hash != previous or event_hash != expected:
                    return {"valid": False, "events": count, "failed_event_id": event_id}
                previous = event_hash
                count += 1
        finally:
            conn.close()
        return {"valid": True, "events": count, "head_hash": previous}
