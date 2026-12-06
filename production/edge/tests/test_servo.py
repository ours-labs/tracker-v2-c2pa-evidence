import unittest
from pathlib import Path
from tracker_v2.config import load_config
from tracker_v2.servo import MockServoController
class ServoTest(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        self.servo = MockServoController(load_config(root / "config.json").servo)
    def test_disarmed_servo_does_not_move(self):
        before = self.servo.status()
        self.servo.move_by(5, 5)
        self.assertEqual(before, self.servo.status())
    def test_limits_are_enforced(self):
        self.servo.arm()
        self.servo.move_by(999, -999)
        status = self.servo.status()
        self.assertEqual(status["pan_deg"], self.servo.cfg.pan_max_deg)
        self.assertEqual(status["tilt_deg"], self.servo.cfg.tilt_min_deg)
if __name__ == "__main__":
    unittest.main()
