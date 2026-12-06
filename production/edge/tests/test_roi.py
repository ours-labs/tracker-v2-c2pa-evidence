import unittest
from tracker_v2.engine import TrackingEngine
class RoiTest(unittest.TestCase):
    def test_normalized_roi(self):
        box = TrackingEngine.normalized_to_bbox(
            {"x": 0.25, "y": 0.25, "w": 0.5, "h": 0.5}, 640, 480, 40, 5.0
        )
        self.assertEqual(box, (160, 120, 320, 240))
    def test_too_small_roi_is_rejected(self):
        with self.assertRaises(ValueError):
            TrackingEngine.normalized_to_bbox(
                {"x": 0.1, "y": 0.1, "w": 0.01, "h": 0.01}, 640, 480, 40, 5.0
            )
    def test_outside_roi_is_rejected(self):
        with self.assertRaises(ValueError):
            TrackingEngine.normalized_to_bbox(
                {"x": 0.9, "y": 0.9, "w": 0.2, "h": 0.2}, 640, 480, 40, 5.0
            )
if __name__ == "__main__":
    unittest.main()
