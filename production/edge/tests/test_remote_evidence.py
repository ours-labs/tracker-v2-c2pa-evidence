import io
import sys
import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import uuid
import c2pa
import cv2
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
from c2pa_test_fixture import create_test_signing_material

from tracker_v2.config import load_config
from tracker_v2.remote_evidence import C2PASnapshotSigner, RemoteEvidenceUploader
class RemoteEvidenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parents[1]
        cls.cfg = load_config(cls.root / "config.json")
    def test_disabled_uploader_does_not_start(self):
        with TemporaryDirectory() as temporary:
            disabled = replace(self.cfg.remote_evidence, enabled=False)
            uploader = RemoteEvidenceUploader(disabled, Path(temporary))
            self.assertEqual(uploader.status()["state"], "DISABLED")
            self.assertIsNone(uploader.thread)
    def test_signed_snapshot_is_trusted_by_project_ca(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        material = create_test_signing_material(Path(temporary.name))
        cert, key, ca = material.certificate, material.private_key, material.trust_anchor
        image = np.full((100, 140, 3), (30, 90, 180), np.uint8)
        cv2.circle(image, (70, 50), 28, (240, 240, 240), 4)
        ok, encoded = cv2.imencode(".jpg", image)
        self.assertTrue(ok)
        upload_id = str(uuid.uuid4())
        signed = C2PASnapshotSigner(cert, key).sign(encoded.tobytes(), {
            "upload_id": upload_id,
            "device_id": "unit-test-pi",
            "captured_at": "2026-07-17T00:00:00+00:00",
            "event_type": "target_selected",
        })
        settings = c2pa.Settings.from_dict({
            "verify": {"verify_trust": True},
            "trust": {"trust_anchors": ca.read_text(encoding="utf-8")},
        })
        with c2pa.Context(settings=settings) as context:
            with c2pa.Reader("image/jpeg", io.BytesIO(signed), None, context) as reader:
                self.assertIsNotNone(reader.get_active_manifest())
                state = str(reader.get_validation_state()).split(".")[-1]
                self.assertEqual(state, "Trusted", json.loads(reader.json()))
if __name__ == "__main__":
    unittest.main()
