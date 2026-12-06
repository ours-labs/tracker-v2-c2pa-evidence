"""証拠サーバ統合試験用のC2PA署名済みJPEGを生成する。"""
from pathlib import Path
import sys
import uuid
import cv2
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tracker_v2.config import load_config
from tracker_v2.remote_evidence import C2PASnapshotSigner
def main() -> None:
    destination = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "test_c2pa.jpg"
    cfg = load_config(ROOT / "config.json").remote_evidence
    image = np.full((180, 240, 3), (25, 45, 70), np.uint8)
    cv2.rectangle(image, (45, 35), (195, 145), (20, 155, 235), -1)
    cv2.circle(image, (120, 90), 35, (245, 245, 245), 5)
    cv2.putText(image, "TRACKER V2", (62, 98), cv2.FONT_HERSHEY_SIMPLEX,
                0.6, (20, 25, 35), 2, cv2.LINE_AA)
    ok, encoded = cv2.imencode(".jpg", image)
    if not ok:
        raise RuntimeError("fixture JPEG encode failed")
    upload_id = str(uuid.uuid4())
    signed = C2PASnapshotSigner(Path(cfg.c2pa_cert_path), Path(cfg.c2pa_key_path)).sign(
        encoded.tobytes(),
        {"upload_id": upload_id, "device_id": cfg.device_id,
         "captured_at": "2026-07-17T00:00:00+00:00", "event_type": "integration_test"},
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(signed)
    print(destination)
if __name__ == "__main__":
    main()
