from __future__ import annotations
import os
from pathlib import Path
import unittest
from tracker_v2.api import create_app
ROOT = Path(__file__).resolve().parents[1]
class ApiAuthTests(unittest.TestCase):
    def setUp(self):
        self.old = os.environ.get("TRACKER_V2_API_TOKEN")
        os.environ["TRACKER_V2_API_TOKEN"] = "unit-test-api-token"
        self.app = create_app(ROOT, mode="mock", start_engine=False)
        self.app.config["TRACKER_ENGINE"].jpeg = lambda: b"test-jpeg"
        self.client = self.app.test_client()
    def tearDown(self):
        self.app.config["TRACKER_ENGINE"].close()
        if self.old is None:
            os.environ.pop("TRACKER_V2_API_TOKEN", None)
        else:
            os.environ["TRACKER_V2_API_TOKEN"] = self.old
    def test_bearer_starts_stream_session_without_exposing_token_in_url(self):
        self.assertEqual(self.client.get("/api/status").status_code, 401)
        self.assertEqual(
            self.client.get("/stream.mjpg?token=unit-test-api-token", buffered=False).status_code,
            401,
        )
        session_response = self.client.post(
            "/api/session", headers={"Authorization": "Bearer unit-test-api-token"}
        )
        self.assertEqual(session_response.status_code, 200)
        self.assertIn("HttpOnly", session_response.headers["Set-Cookie"])
        stream_response = self.client.get("/stream.mjpg", buffered=False)
        self.assertEqual(stream_response.status_code, 200)
        self.assertIn(b"test-jpeg", next(stream_response.response))
        stream_response.close()
if __name__ == "__main__":
    unittest.main()
