from __future__ import annotations
from abc import ABC, abstractmethod
import math
from pathlib import Path
import time
import cv2
import numpy as np
from .config import AppConfig
class CameraSource(ABC):
    @abstractmethod
    def read(self) -> np.ndarray | None:
        raise NotImplementedError
    @abstractmethod
    def close(self) -> None:
        raise NotImplementedError
class SyntheticCamera(CameraSource):
    """実機を一切動かさずUI・API・追跡を確認するための映像源。"""
    def __init__(self, width: int, height: int):
        self.width = width
        self.height = height
        self.frame_no = 0
    def read(self) -> np.ndarray:
        frame = np.full((self.height, self.width, 3), (28, 32, 42), np.uint8)
        for x in range(0, self.width, 80):
            cv2.line(frame, (x, 0), (x, self.height), (45, 52, 66), 1)
        for y in range(0, self.height, 80):
            cv2.line(frame, (0, y), (self.width, y), (45, 52, 66), 1)
        cx = int(self.width * (0.5 + 0.28 * math.sin(self.frame_no * 0.025)))
        cy = int(self.height * (0.5 + 0.20 * math.sin(self.frame_no * 0.018)))
        cv2.rectangle(frame, (cx - 48, cy - 34), (cx + 48, cy + 34), (20, 155, 235), -1)
        cv2.circle(frame, (cx, cy), 18, (245, 245, 245), 3)
        cv2.putText(frame, "TARGET", (cx - 42, cy + 5), cv2.FONT_HERSHEY_SIMPLEX,
                    0.55, (15, 20, 28), 2, cv2.LINE_AA)
        cv2.putText(frame, "MOCK CAMERA - hardware is not active", (12, 26),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (140, 220, 160), 1, cv2.LINE_AA)
        self.frame_no += 1
        return frame
    def close(self) -> None:
        pass
class PiCameraSource(CameraSource):
    def __init__(self, cfg: AppConfig):
        try:
            from picamera2 import Picamera2
        except ImportError as exc:
            raise RuntimeError("picamera2が見つかりません") from exc
        self.cfg = cfg.camera
        cameras = Picamera2.global_camera_info()
        if not cameras:
            raise RuntimeError(
                "OSが利用可能なCSIカメラを検出していません。"
                "`rpicam-hello --list-cameras`を確認し、電源OFF後にCSIケーブルの向き・"
                "奥まで挿入されているか・コネクタのロックを確認してください。"
            )
        self.picam = Picamera2(0)
        camera_cfg = self.picam.create_video_configuration(
            main={"size": (self.cfg.width, self.cfg.height), "format": "RGB888"}
        )
        self.picam.configure(camera_cfg)
        self.picam.start()
        time.sleep(1.0)
        self._map1 = None
        self._map2 = None
        calibration_path = cfg.resolve(self.cfg.calibration_file)
        if calibration_path.exists():
            self._load_calibration(calibration_path)
    def _load_calibration(self, path: Path) -> None:
        data = np.load(path)
        k, d = data["K"], data["D"]
        size = (self.cfg.width, self.cfg.height)
        if "image_size" in data and tuple(int(v) for v in data["image_size"]) != size:
            raise ValueError(f"キャリブレーション画像サイズが現在設定と異なります: {path}")
        new_k = cv2.fisheye.estimateNewCameraMatrixForUndistortRectify(
            k, d, size, np.eye(3), balance=0.0
        )
        self._map1, self._map2 = cv2.fisheye.initUndistortRectifyMap(
            k, d, np.eye(3), new_k, size, cv2.CV_16SC2
        )
    def read(self) -> np.ndarray | None:
        rgb = self.picam.capture_array()
        frame = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        if self._map1 is not None:
            frame = cv2.remap(frame, self._map1, self._map2, cv2.INTER_LINEAR)
        if self.cfg.vflip:
            frame = cv2.flip(frame, 0)
        ratio = self.cfg.center_crop_ratio
        if ratio < 0.999:
            height, width = frame.shape[:2]
            crop_width = max(2, int(width * ratio))
            crop_height = max(2, int(height * ratio))
            x0 = (width - crop_width) // 2
            y0 = (height - crop_height) // 2
            frame = frame[y0:y0 + crop_height, x0:x0 + crop_width]
            frame = cv2.resize(frame, (width, height), interpolation=cv2.INTER_LINEAR)
        return frame
    def close(self) -> None:
        self.picam.stop()
