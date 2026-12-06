import base64
import hashlib
import importlib
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import uuid

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT / "tools"))
sys.path.insert(0, str(PROJECT_ROOT / "production/edge"))
from c2pa_test_fixture import create_test_signing_material
from tracker_v2.remote_evidence import C2PASnapshotSigner


class C2PAAcceptanceTest(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        self.material = create_test_signing_material(root / "credentials")
        self.environment = patch.dict(os.environ, {
            "TRACKER_V2_EVIDENCE_ROOT": str(root / "storage"),
            "TRACKER_V2_EVIDENCE_TOKEN": "acceptance-token",
            "TRACKER_V2_VIEWER_TOKEN": "acceptance-viewer-token",
            "TRACKER_V2_EVIDENCE_CA": str(self.material.trust_anchor),
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)
        # Close real test connections before deleting their temporary database.
        self.connections = []
        original_connect = sqlite3.connect

        def connect_for_test(*args, **kwargs):
            connection = original_connect(*args, **kwargs)
            self.connections.append(connection)
            return connection

        connection_patch = patch("sqlite3.connect", side_effect=connect_for_test)
        connection_patch.start()
        self.addCleanup(connection_patch.stop)
        self.addCleanup(self.close_connections)
        import app
        self.module = importlib.reload(app)
        self.client = self.module.app.test_client()
        self.upload_id = str(uuid.uuid4())
        self.metadata = {"upload_id": self.upload_id, "device_id": "integration-test-camera",
                         "event_type": "integration_test"}
        image = io.BytesIO()
        Image.new("RGB", (96, 64), (30, 90, 180)).save(image, "JPEG")
        self.signed = C2PASnapshotSigner(self.material.certificate, self.material.private_key).sign(
            image.getvalue(), self.metadata
        )

    def close_connections(self):
        for connection in self.connections:
            connection.close()

    def upload(self, data):
        return self.client.post("/api/v1/evidence", data=data, headers={
            "Authorization": "Bearer acceptance-token",
            "Content-Type": "image/jpeg",
            "X-Upload-Id": self.upload_id,
            "X-Device-Id": self.metadata["device_id"],
            "X-Content-SHA256": hashlib.sha256(data).hexdigest(),
            "X-Tracker-Metadata": base64.urlsafe_b64encode(
                json.dumps(self.metadata).encode("utf-8")
            ).decode("ascii"),
        })

    def test_trusted_fixture_is_saved_and_idempotent(self):
        first = self.upload(self.signed)
        self.assertEqual(first.status_code, 201, first.get_json())
        self.assertEqual(first.get_json()["c2pa_state"], "Trusted")
        duplicate = self.upload(self.signed)
        self.assertEqual(duplicate.status_code, 200, duplicate.get_json())
        self.assertTrue(duplicate.get_json()["duplicate"])
        verified = self.client.get(
            f"/api/v1/evidence/{self.upload_id}/verify",
            headers={"Authorization": "Bearer acceptance-token"},
        )
        self.assertEqual(verified.status_code, 200)
        self.assertTrue(verified.get_json()["ok"], verified.get_json())
        integrity = self.client.get("/api/v1/integrity", headers={"Authorization": "Bearer acceptance-token"})
        self.assertEqual(integrity.status_code, 200)
        self.assertTrue(integrity.get_json()["ok"], integrity.get_json())
        self.assertEqual(integrity.get_json()["records"], 1)

    def test_tampered_assertion_is_rejected(self):
        changed = self.signed.replace(b"integration-test-camera", b"integration-test-camerb", 1)
        self.assertNotEqual(changed, self.signed)
        response = self.upload(changed)
        self.assertEqual(response.status_code, 422, response.get_json())
        self.assertNotEqual(response.get_json()["state"], "Trusted")
        integrity = self.client.get("/api/v1/integrity", headers={"Authorization": "Bearer acceptance-token"})
        self.assertEqual(integrity.get_json()["records"], 0)

    def test_untrusted_signer_is_rejected(self):
        other = create_test_signing_material(Path(self.temporary.name) / "other-ca")
        self.module.TRUST_ANCHOR = other.trust_anchor
        response = self.upload(self.signed)
        self.assertEqual(response.status_code, 422, response.get_json())
        self.assertNotEqual(response.get_json()["state"], "Trusted")
        integrity = self.client.get("/api/v1/integrity", headers={"Authorization": "Bearer acceptance-token"})
        self.assertEqual(integrity.get_json()["records"], 0)


if __name__ == "__main__":
    unittest.main()
