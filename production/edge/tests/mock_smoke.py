"""実カメラ／実サーボを使わないAPI統合スモークテスト。"""
from pathlib import Path
import shutil
import sys
import tempfile
import time
SOURCE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE_ROOT))
from tracker_v2.api import create_app
def main() -> None:
    temporary_root = Path(tempfile.mkdtemp(prefix="tracker_v2_mock_"))
    engine = None
    try:
        shutil.copy(SOURCE_ROOT / "config.json", temporary_root / "config.json")
        shutil.copytree(SOURCE_ROOT / "web", temporary_root / "web")
        app = create_app(temporary_root, mode="mock", start_engine=True)
        engine = app.config["TRACKER_ENGINE"]
        time.sleep(0.3)
        client = app.test_client()
        assert client.post("/api/arm", json={"confirm": "ARM"}).status_code == 200
        response = client.post(
            "/api/target",
            json={"x": 0.42, "y": 0.42, "w": 0.16, "h": 0.16},
        )
        assert response.status_code == 200, response.get_json()
        time.sleep(1.0)
        status = client.get("/api/status").get_json()
        required = {"control_mode", "last_correction_deg", "settle_remaining_sec"}
        assert required <= status.keys(), status
        assert status["control_mode"] in {"COARSE", "FINE", "HOLD"}, status
        assert client.get("/api/evidence/verify").get_json()["valid"]
        assert client.post("/api/emergency-stop", json={}).status_code == 200
        print({key: status[key] for key in (
            "state", "control_mode", "last_correction_deg", "settle_remaining_sec"
        )})
        print("mock API smoke test: OK")
    finally:
        if engine is not None:
            engine.close()
        shutil.rmtree(temporary_root, ignore_errors=True)
if __name__ == "__main__":
    main()
