import tempfile
import unittest
from pathlib import Path
from tracker_v2.evidence import EvidenceStore
class EvidenceTest(unittest.TestCase):
    def test_hash_chain(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            store = EvidenceStore(root / "images", root / "events.db")
            store.record("first", {"value": 1})
            store.record("second", {"value": 2})
            result = store.verify_chain()
            self.assertTrue(result["valid"])
            self.assertEqual(result["events"], 2)
if __name__ == "__main__":
    unittest.main()
