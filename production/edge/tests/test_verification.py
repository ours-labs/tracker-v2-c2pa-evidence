import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import cv2
import numpy as np
from tracker_v2.config import load_config
from tracker_v2.engine import (
    TrackingEngine,
    TrackingState,
    appearance_similarity,
    verification_passes,
)
from tracker_v2.evidence import EvidenceStore
from tracker_v2.servo import MockServoController
def target_image() -> np.ndarray:
    image = np.full((100, 140, 3), (30, 40, 50), np.uint8)
    cv2.rectangle(image, (25, 20), (115, 80), (20, 155, 235), -1)
    cv2.circle(image, (70, 50), 20, (245, 245, 245), 4)
    cv2.line(image, (38, 67), (102, 33), (10, 20, 30), 5)
    return image
class FixedTracker:
    def update(self, _frame):
        return True, (0, 0, 140, 100)
class DummyCamera:
    def close(self):
        pass
class VerificationTest(unittest.TestCase):
    def test_same_target_passes(self):
        target = target_image()
        scores = appearance_similarity(target, target.copy())
        self.assertGreater(scores["score"], 0.99)
        self.assertTrue(verification_passes(scores, 0.55, 0.30, 0.20))
    def test_unrelated_object_is_rejected(self):
        target = target_image()
        unrelated = np.full_like(target, (180, 40, 30))
        cv2.line(unrelated, (0, 0), (139, 99), (20, 240, 60), 12)
        cv2.line(unrelated, (139, 0), (0, 99), (20, 240, 60), 12)
        scores = appearance_similarity(target, unrelated)
        self.assertFalse(verification_passes(scores, 0.55, 0.30, 0.20))
    def test_two_consecutive_mismatches_transition_to_lost(self):
        root = Path(__file__).resolve().parents[1]
        cfg = load_config(root / "config.json")
        unrelated = np.full((100, 140, 3), (180, 40, 30), np.uint8)
        cv2.line(unrelated, (0, 0), (139, 99), (20, 240, 60), 12)
        with TemporaryDirectory() as temporary:
            data = Path(temporary)
            evidence = EvidenceStore(data / "evidence", data / "evidence.db")
            engine = TrackingEngine(
                cfg, DummyCamera(), MockServoController(cfg.servo), evidence
            )
            engine.template = target_image()
            engine.tracker = FixedTracker()
            engine.state = TrackingState.TRACKING
            for _ in range(cfg.tracking.verify_interval_frames):
                engine._update_tracking(unrelated)
            self.assertEqual(engine.state, TrackingState.VERIFYING)
            self.assertEqual(engine.verification_failures, 1)
            self.assertEqual(engine.control_mode, "HOLD")
            for _ in range(cfg.tracking.verify_interval_frames):
                engine._update_tracking(unrelated)
            self.assertEqual(engine.state, TrackingState.LOST)
            self.assertEqual(engine.verification_failures, 2)
            self.assertIsNone(engine.tracker)
if __name__ == "__main__":
    unittest.main()
