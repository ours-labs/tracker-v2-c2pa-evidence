import os
import unittest
from tracker_v2.config import EvidenceViewerProxyConfig
from tracker_v2.evidence_viewer_proxy import EvidenceViewerProxy
class FakeResponse:
    status_code = 200
    content = b'{"items":[]}'
    headers = {"Content-Type": "application/json"}
    def json(self): return {"items": []}
class FakeSession:
    def __init__(self): self.last_headers = None
    def get(self, _url, **kwargs):
        self.last_headers = kwargs["headers"]
        return FakeResponse()
class EvidenceViewerProxyTest(unittest.TestCase):
    def config(self, enabled=True):
        return EvidenceViewerProxyConfig(enabled, "https://evidence.example.test",
            "VIEWER_TEST_TOKEN", "VIEWER_TEST_CF_ID", "VIEWER_TEST_CF_SECRET", 5.0)
    def tearDown(self):
        for name in ("VIEWER_TEST_TOKEN", "VIEWER_TEST_CF_ID", "VIEWER_TEST_CF_SECRET"):
            os.environ.pop(name, None)
    def test_missing_secrets_fail_closed(self):
        proxy = EvidenceViewerProxy(self.config())
        self.assertFalse(proxy.status()["ready"])
        with self.assertRaises(RuntimeError): proxy.get_json("/api/v1/viewer/evidence")
    def test_secrets_are_headers_not_payload(self):
        os.environ.update(VIEWER_TEST_TOKEN="viewer", VIEWER_TEST_CF_ID="client",
                          VIEWER_TEST_CF_SECRET="secret")
        session = FakeSession()
        payload, status = EvidenceViewerProxy(self.config(), session).get_json("/api/v1/viewer/evidence")
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"items": []})
        self.assertEqual(session.last_headers["Authorization"], "Bearer viewer")
    def test_disabled_proxy_is_not_ready(self):
        proxy = EvidenceViewerProxy(self.config(enabled=False))
        self.assertFalse(proxy.status()["ready"])
if __name__ == "__main__":
    unittest.main()
