import unittest
from pathlib import Path
from tracker_v2.config import load_config
class ConfigTest(unittest.TestCase):
    def test_default_config_is_safe(self):
        root = Path(__file__).resolve().parents[1]
        cfg = load_config(root / "config.json")
        self.assertLess(cfg.servo.pan_min_deg, cfg.servo.pan_center_deg)
        self.assertLess(cfg.servo.pan_center_deg, cfg.servo.pan_max_deg)
        self.assertLess(cfg.servo.tilt_min_deg, cfg.servo.tilt_center_deg)
        self.assertLess(cfg.servo.tilt_center_deg, cfg.servo.tilt_max_deg)
        self.assertTrue(cfg.servo.tilt_angle_increases_downward)
        self.assertEqual(cfg.camera.center_crop_ratio, 0.78)
        self.assertGreater(cfg.tracking.coarse_max_step_deg, cfg.tracking.fine_max_step_deg)
        self.assertGreater(cfg.tracking.coarse_threshold_normalized,
                           cfg.tracking.fine_enter_threshold_normalized)
        self.assertEqual(cfg.tracking.verify_interval_frames, 3)
        self.assertEqual(cfg.tracking.verify_failure_limit, 2)
        self.assertIsInstance(cfg.remote_evidence.enabled, bool)
        self.assertTrue(cfg.remote_evidence.url.startswith("https://"))
        self.assertTrue(cfg.remote_evidence.api_token_env)
        self.assertTrue(cfg.remote_evidence.cf_access_client_id_env)
        self.assertTrue(cfg.remote_evidence.cf_access_client_secret_env)
if __name__ == "__main__":
    unittest.main()
