import base64
import hashlib
import importlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import uuid
class EvidenceServerTest(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        os.environ["TRACKER_V2_EVIDENCE_ROOT"] = self.temporary.name
        os.environ["TRACKER_V2_EVIDENCE_TOKEN"] = "unit-test-token"
        os.environ["TRACKER_V2_VIEWER_TOKEN"] = "viewer-test-token"
        import app
        self.module = importlib.reload(app)
        self.client = self.module.app.test_client()
    def tearDown(self):
        self.temporary.cleanup()
    def headers(self, data: bytes) -> dict:
        upload_id = str(uuid.uuid4())
        metadata = {"upload_id": upload_id, "device_id": "test-device",
                    "event_type": "target_selected"}
        encoded = base64.urlsafe_b64encode(
            json.dumps(metadata).encode("utf-8")
        ).decode("ascii")
        return {
            "Authorization": "Bearer unit-test-token",
            "Content-Type": "image/jpeg",
            "X-Upload-Id": upload_id,
            "X-Device-Id": "test-device",
            "X-Content-SHA256": hashlib.sha256(data).hexdigest(),
            "X-Tracker-Metadata": encoded,
        }
    def test_health(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
    def test_upload_requires_authentication(self):
        self.assertEqual(self.client.post("/api/v1/evidence").status_code, 401)
    def test_unsigned_jpeg_is_rejected(self):
        data = b"not-a-c2pa-jpeg"
        response = self.client.post(
            "/api/v1/evidence", data=data, headers=self.headers(data)
        )
        self.assertEqual(response.status_code, 422)
    def seed_viewable_record(self) -> str:
        """Seed an already accepted record; viewer endpoint tests do not bypass upload tests."""
        upload_id = str(uuid.uuid4())
        content = b"test-jpeg-original-bytes"
        filename = f"{upload_id}.c2pa.jpg"
        (self.module.EVIDENCE_DIR / filename).write_bytes(content)
        metadata = json.dumps({"upload_id": upload_id, "device_id": "test-device",
                               "event_type": "target_selected"}, sort_keys=True)
        with self.module.connect_db() as connection:
            connection.execute(
                """
                INSERT INTO evidence(upload_id,received_at,device_id,event_type,filename,sha256,
                  size_bytes,c2pa_state,manifest_json,metadata_json,source_ip,previous_hash,record_hash)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (upload_id, 1_700_000_000.0, "test-device", "target_selected", filename,
                 hashlib.sha256(content).hexdigest(), len(content), "Trusted",
                 json.dumps({"title": "test manifest"}), metadata, "192.0.2.10",
                 "0" * 64, "f" * 64),
            )
        return upload_id
    def viewer_headers(self) -> dict:
        return {"Authorization": "Bearer viewer-test-token"}
    def test_viewer_endpoints_require_separate_token(self):
        upload_id = self.seed_viewable_record()
        self.assertEqual(self.client.get("/api/v1/viewer/evidence").status_code, 401)
        self.assertEqual(self.client.get(
            "/api/v1/viewer/evidence", headers={"Authorization": "Bearer unit-test-token"}
        ).status_code, 401)
        self.assertEqual(self.client.get(
            f"/api/v1/viewer/evidence/{upload_id}", headers=self.viewer_headers()
        ).status_code, 200)
    def test_viewer_list_is_private_and_does_not_expose_source_ip_or_filename(self):
        self.seed_viewable_record()
        response = self.client.get("/api/v1/viewer/evidence", headers=self.viewer_headers())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store, private, max-age=0")
        item = response.get_json()["items"][0]
        self.assertNotIn("source_ip", item)
        self.assertNotIn("filename", item)
        self.assertEqual(item["c2pa_state"], "Trusted")
    def test_viewer_detail_and_image_keep_original_bytes(self):
        upload_id = self.seed_viewable_record()
        detail = self.client.get(
            f"/api/v1/viewer/evidence/{upload_id}", headers=self.viewer_headers()
        )
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.get_json()["metadata"]["device_id"], "test-device")
        image = self.client.get(
            f"/api/v1/viewer/evidence/{upload_id}/image", headers=self.viewer_headers()
        )
        self.assertEqual(image.status_code, 200)
        self.assertEqual(image.mimetype, "image/jpeg")
        self.assertEqual(image.data, b"test-jpeg-original-bytes")
        image.close()
    def test_viewer_rejects_invalid_cursor_and_unknown_record(self):
        self.assertEqual(self.client.get(
            "/api/v1/viewer/evidence?before=nope", headers=self.viewer_headers()
        ).status_code, 400)
        self.assertEqual(self.client.get(
            f"/api/v1/viewer/evidence/{uuid.uuid4()}", headers=self.viewer_headers()
        ).status_code, 404)
if __name__ == "__main__":
    unittest.main()
