import unittest
from tracker_v2.engine import correction_for_error, mode_for_error
class ControlTest(unittest.TestCase):
    def test_deadzone_holds_position(self):
        self.assertEqual(correction_for_error(0.05, 10.0, 4.0, 0.0, 0.08), 0.0)
    def test_coarse_correction_is_limited(self):
        self.assertEqual(correction_for_error(0.8, 10.0, 4.0, 0.0, 0.08), 4.0)
    def test_fine_correction_honors_minimum_step(self):
        self.assertEqual(correction_for_error(-0.09, 1.0, 0.8, 0.25, 0.08), -0.25)
    def test_large_error_selects_coarse(self):
        self.assertEqual(mode_for_error(0.4, "HOLD", 0.08, 0.12, 0.28), "COARSE")
    def test_middle_error_selects_fine_after_coarse(self):
        self.assertEqual(mode_for_error(0.2, "COARSE", 0.08, 0.12, 0.28), "FINE")
    def test_deadzone_selects_hold(self):
        self.assertEqual(mode_for_error(0.05, "FINE", 0.08, 0.12, 0.28), "HOLD")
    def test_hold_hysteresis_rejects_small_jitter(self):
        self.assertEqual(mode_for_error(0.1, "HOLD", 0.08, 0.12, 0.28), "HOLD")
if __name__ == "__main__":
    unittest.main()
