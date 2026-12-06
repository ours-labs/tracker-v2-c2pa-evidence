from __future__ import annotations
from enum import Enum
from threading import Event, RLock, Thread
import time
import cv2
import numpy as np
from .camera import CameraSource
from .config import AppConfig
from .evidence import EvidenceStore
from .remote_evidence import RemoteEvidenceUploader
from .servo import ServoController, clamp
class TrackingState(str, Enum):
    IDLE = "IDLE"
    TRACKING = "TRACKING"
    VERIFYING = "VERIFYING"
    LOST = "LOST"
    SAFE_STOP = "SAFE_STOP"
def make_tracker(kind: str):
    name = kind.upper()
    direct = getattr(cv2, f"Tracker{name}_create", None)
    if direct:
        return direct()
    legacy = getattr(cv2, "legacy", None)
    factory = getattr(legacy, f"Tracker{name}_create", None) if legacy else None
    if factory:
        return factory()
    raise RuntimeError(f"OpenCV tracker {name} が利用できません")
def correction_for_error(error: float, gain: float, max_step: float,
                         min_step: float, deadzone: float) -> float:
    """正規化画像誤差を、デッドバンド付きの1回分角度補正へ変換する。"""
    if abs(error) <= deadzone:
        return 0.0
    correction = clamp(error * gain, -max_step, max_step)
    if 0 < abs(correction) < min_step:
        correction = min_step if correction > 0 else -min_step
    return correction
def mode_for_error(magnitude: float, previous_mode: str, deadzone: float,
                   fine_enter_threshold: float, coarse_threshold: float) -> str:
    """誤差量と直前モードから、粗動作・微調整・保持を選択する。"""
    if magnitude >= coarse_threshold:
        return "COARSE"
    if magnitude <= deadzone:
        return "HOLD"
    if previous_mode == "HOLD" and magnitude < fine_enter_threshold:
        return "HOLD"
    return "FINE"
def _center_core(image: np.ndarray, ratio: float) -> np.ndarray:
    height, width = image.shape[:2]
    core_width = max(8, int(round(width * ratio)))
    core_height = max(8, int(round(height * ratio)))
    x0 = max(0, (width - core_width) // 2)
    y0 = max(0, (height - core_height) // 2)
    return image[y0:y0 + core_height, x0:x0 + core_width]
def appearance_similarity(template: np.ndarray, candidate: np.ndarray,
                          core_ratio: float = 0.82) -> dict[str, float]:
    """対象中心部の形状・色を比較し、0～1の外観類似度を返す。"""
    if template.size == 0 or candidate.size == 0:
        return {"score": 0.0, "structure": 0.0, "color": 0.0}
    size = (96, 96)
    template_core = cv2.resize(_center_core(template, core_ratio), size,
                               interpolation=cv2.INTER_AREA)
    candidate_core = cv2.resize(_center_core(candidate, core_ratio), size,
                                interpolation=cv2.INTER_AREA)
    template_gray = cv2.cvtColor(template_core, cv2.COLOR_BGR2GRAY).astype(np.float32)
    candidate_gray = cv2.cvtColor(candidate_core, cv2.COLOR_BGR2GRAY).astype(np.float32)
    template_gray -= float(template_gray.mean())
    candidate_gray -= float(candidate_gray.mean())
    denominator = float(np.linalg.norm(template_gray) * np.linalg.norm(candidate_gray))
    if denominator < 1e-6:
        difference = cv2.absdiff(template_core, candidate_core)
        structure = 1.0 - float(difference.mean()) / 255.0
    else:
        correlation = float(np.sum(template_gray * candidate_gray) / denominator)
        structure = max(0.0, min(1.0, correlation))
    def hsv_histogram(image: np.ndarray) -> np.ndarray:
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        histogram = cv2.calcHist([hsv], [0, 1], None, [24, 16], [0, 180, 0, 256])
        return cv2.normalize(histogram, histogram, alpha=1.0,
                             norm_type=cv2.NORM_L1)
    distance = cv2.compareHist(hsv_histogram(template_core),
                               hsv_histogram(candidate_core),
                               cv2.HISTCMP_BHATTACHARYYA)
    color = max(0.0, min(1.0, 1.0 - float(distance)))
    score = 0.70 * structure + 0.30 * color
    return {"score": score, "structure": structure, "color": color}
def verification_passes(scores: dict[str, float], score_min: float,
                        structure_min: float, color_min: float) -> bool:
    return (scores["score"] >= score_min
            and scores["structure"] >= structure_min
            and scores["color"] >= color_min)
class TrackingEngine:
    def __init__(self, cfg: AppConfig, camera: CameraSource,
                 servo: ServoController, evidence: EvidenceStore,
                 remote_evidence: RemoteEvidenceUploader | None = None):
        self.cfg = cfg
        self.camera = camera
        self.servo = servo
        self.evidence = evidence
        self.remote_evidence = remote_evidence
        self.lock = RLock()
        self.stop_event = Event()
        self.thread: Thread | None = None
        self.state = TrackingState.IDLE
        self.reason = "起動完了。Pi映像上で対象を選択してください"
        self.latest_frame: np.ndarray | None = None
        self.latest_annotated: np.ndarray | None = None
        self.tracker = None
        self.template: np.ndarray | None = None
        self.bbox: tuple[int, int, int, int] | None = None
        self.frame_count = 0
        self.confidence: float | None = None
        self.verification_failures = 0
        self.last_verification = {"score": None, "structure": None, "color": None}
        self.last_error = {"x": 0.0, "y": 0.0}
        self.filtered_error = {"x": 0.0, "y": 0.0}
        self.control_mode = "HOLD"
        self.last_correction = {"pan": 0.0, "tilt": 0.0}
        self.next_control_time = 0.0
    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.thread = Thread(target=self._run, name="tracker-v2-engine", daemon=True)
        self.thread.start()
        self.evidence.record("engine_started", {"camera": type(self.camera).__name__,
                                                  "servo": type(self.servo).__name__})
    def close(self) -> None:
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=3)
        self.servo.disarm()
        if self.remote_evidence:
            self.remote_evidence.close()
        self.camera.close()
        self.evidence.record("engine_stopped", {})
    @staticmethod
    def normalized_to_bbox(values: dict, width: int, height: int,
                           min_roi_px: int, max_aspect: float) -> tuple[int, int, int, int]:
        try:
            x, y, w, h = (float(values[key]) for key in ("x", "y", "w", "h"))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("x,y,w,hを正規化座標で指定してください") from exc
        if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > 1.0001 or y + h > 1.0001:
            raise ValueError("ROIは0～1の映像範囲内にしてください")
        px = (int(round(x * width)), int(round(y * height)),
              int(round(w * width)), int(round(h * height)))
        if px[2] < min_roi_px or px[3] < min_roi_px:
            raise ValueError(f"ROIは縦横とも{min_roi_px}px以上にしてください")
        aspect = max(px[2] / px[3], px[3] / px[2])
        if aspect > max_aspect:
            raise ValueError(f"ROIの縦横比は{max_aspect}:1以内にしてください")
        return px
    def select_target(self, values: dict) -> dict:
        with self.lock:
            if self.latest_frame is None:
                raise RuntimeError("まだカメラ映像がありません")
            frame = self.latest_frame.copy()
            height, width = frame.shape[:2]
            bbox = self.normalized_to_bbox(
                values, width, height, self.cfg.tracking.min_roi_px,
                self.cfg.tracking.max_roi_aspect,
            )
            x, y, w, h = bbox
            template = frame[y:y + h, x:x + w].copy()
            tracker = make_tracker(self.cfg.tracking.tracker_kind)
            tracker.init(frame, bbox)
            self.tracker = tracker
            self.template = template
            self.bbox = bbox
            self.state = TrackingState.TRACKING
            self.reason = "Pi映像上で指定された対象を追跡中"
            self.frame_count = 0
            self.confidence = 1.0
            self.verification_failures = 0
            self.last_verification = {"score": 1.0, "structure": 1.0, "color": 1.0}
            self._reset_motion()
            snapshot = self.evidence.save_snapshot(template, "target")
            event_hash = self.evidence.record(
                "target_selected", {"bbox": bbox, "snapshot": snapshot}
            )
            upload_id = None
            if self.remote_evidence:
                upload_id = self.remote_evidence.enqueue(
                    self.evidence.directory / snapshot["filename"],
                    {
                        "event_type": "target_selected",
                        "event_hash": event_hash,
                        "bbox": list(bbox),
                        "local_snapshot_sha256": snapshot["sha256"],
                    },
                )
            return {"bbox": bbox, "event_hash": event_hash, "remote_upload_id": upload_id}
    def stop_tracking(self, reason: str = "ユーザー停止") -> None:
        with self.lock:
            self.tracker = None
            self.template = None
            self.bbox = None
            self.state = TrackingState.IDLE
            self.reason = reason
            self.confidence = None
            self.verification_failures = 0
            self.last_verification = {"score": None, "structure": None, "color": None}
            self._reset_motion()
        self.evidence.record("tracking_stopped", {"reason": reason})
    def arm(self, confirmation: str) -> None:
        if confirmation != "ARM":
            raise ValueError("confirmにARMを指定してください")
        self.servo.arm()
        self.evidence.record("servo_armed", self.servo.status())
    def disarm(self, emergency: bool = False) -> None:
        self.servo.disarm()
        with self.lock:
            self._reset_motion()
            if emergency:
                self.state = TrackingState.SAFE_STOP
                self.reason = "非常停止によりPWMを無効化"
        self.evidence.record("servo_disarmed", {"emergency": emergency})
    def center(self) -> None:
        self.servo.center()
        self.evidence.record("servo_centered", self.servo.status())
    def nudge(self, pan_delta: float, tilt_delta: float) -> dict:
        if not self.servo.status()["armed"]:
            raise RuntimeError("サーボがARMされていません")
        if abs(pan_delta) > 5 or abs(tilt_delta) > 5:
            raise ValueError("1回の手動操作は各軸5度以内にしてください")
        pan, tilt = self.servo.move_by(pan_delta, tilt_delta)
        result = {"pan_deg": pan, "tilt_deg": tilt}
        self.evidence.record("servo_nudged", result)
        return result
    def status(self) -> dict:
        with self.lock:
            return {
                "state": self.state.value,
                "reason": self.reason,
                "bbox": self.bbox,
                "confidence": None if self.confidence is None else round(self.confidence, 3),
                "verification": {
                    **{key: None if value is None else round(value, 3)
                       for key, value in self.last_verification.items()},
                    "failures": self.verification_failures,
                    "failure_limit": self.cfg.tracking.verify_failure_limit,
                },
                "error": self.last_error.copy(),
                "control_mode": self.control_mode,
                "last_correction_deg": {key: round(value, 3)
                                          for key, value in self.last_correction.items()},
                "settle_remaining_sec": round(max(0.0, self.next_control_time - time.monotonic()), 3),
                "velocity_deg_s": {"pan": 0.0, "tilt": 0.0},
                "servo": self.servo.status(),
                "frame_available": self.latest_frame is not None,
                "remote_evidence": (
                    self.remote_evidence.status() if self.remote_evidence else {"state": "DISABLED"}
                ),
            }
    def jpeg(self) -> bytes | None:
        with self.lock:
            if self.latest_annotated is None:
                return None
            frame = self.latest_annotated.copy()
        ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
        return encoded.tobytes() if ok else None
    def _run(self) -> None:
        interval = 1.0 / self.cfg.camera.fps
        while not self.stop_event.is_set():
            started = time.monotonic()
            frame = self.camera.read()
            if frame is None:
                self.stop_event.wait(0.05)
                continue
            with self.lock:
                self.latest_frame = frame.copy()
                if self.state in (TrackingState.TRACKING, TrackingState.VERIFYING):
                    self._update_tracking(frame)
                self.latest_annotated = self._annotate(frame)
            remaining = interval - (time.monotonic() - started)
            if remaining > 0:
                self.stop_event.wait(remaining)
    def _update_tracking(self, frame: np.ndarray) -> None:
        if self.tracker is None:
            return
        ok, raw_box = self.tracker.update(frame)
        if not ok:
            self._mark_lost("OpenCVトラッカーが対象を見失いました")
            return
        box = tuple(int(v) for v in raw_box)
        if box[2] < 8 or box[3] < 8:
            self._mark_lost("追跡枠が小さすぎます")
            return
        self.bbox = box
        self.frame_count += 1
        if (self.template is not None and self.cfg.tracking.verify_interval_frames > 0
                and self.frame_count % self.cfg.tracking.verify_interval_frames == 0):
            self.state = TrackingState.VERIFYING
            scores = self._verify(frame, box)
            self.last_verification = scores
            self.confidence = scores["score"]
            passed = verification_passes(
                scores,
                self.cfg.tracking.verify_score_min,
                self.cfg.tracking.verify_structure_min,
                self.cfg.tracking.verify_color_min,
            )
            if not passed:
                self.verification_failures += 1
                self._reset_motion()
                detail = (f"score={scores['score']:.2f}, "
                          f"shape={scores['structure']:.2f}, color={scores['color']:.2f}")
                self.reason = ("外観不一致のため追従指令を停止して再確認中 "
                               f"({self.verification_failures}/"
                               f"{self.cfg.tracking.verify_failure_limit}, {detail})")
                if self.verification_failures >= self.cfg.tracking.verify_failure_limit:
                    self._mark_lost(f"対象外観が連続不一致でした({detail})")
                return
            self.verification_failures = 0
            self.reason = "Pi映像上で指定された対象を追跡中"
        if self.verification_failures > 0:
            self.state = TrackingState.VERIFYING
            return
        self.state = TrackingState.TRACKING
        self._control(frame, box)
    def _verify(self, frame: np.ndarray,
                box: tuple[int, int, int, int]) -> dict[str, float]:
        x, y, w, h = box
        fh, fw = frame.shape[:2]
        x0, y0, x1, y1 = max(0, x), max(0, y), min(fw, x + w), min(fh, y + h)
        if x1 <= x0 or y1 <= y0 or self.template is None:
            return {"score": 0.0, "structure": 0.0, "color": 0.0}
        crop = frame[y0:y1, x0:x1]
        return appearance_similarity(
            self.template, crop, self.cfg.tracking.verify_core_ratio
        )
    def _control(self, frame: np.ndarray, box: tuple[int, int, int, int]) -> None:
        x, y, w, h = box
        fh, fw = frame.shape[:2]
        ex = ((x + w / 2) - fw / 2) / (fw / 2)
        ey = ((y + h / 2) - fh / 2) / (fh / 2)
        self.last_error = {"x": round(ex, 4), "y": round(ey, 4)}
        if not self.servo.status()["armed"]:
            self._reset_motion()
            return
        now = time.monotonic()
        alpha = self.cfg.tracking.error_lowpass_alpha
        self.filtered_error["x"] += alpha * (ex - self.filtered_error["x"])
        self.filtered_error["y"] += alpha * (ey - self.filtered_error["y"])
        if now < self.next_control_time:
            return
        tracking_cfg = self.cfg.tracking
        magnitude = max(abs(self.filtered_error["x"]), abs(self.filtered_error["y"]))
        mode = mode_for_error(
            magnitude,
            self.control_mode,
            tracking_cfg.deadzone_normalized,
            tracking_cfg.fine_enter_threshold_normalized,
            tracking_cfg.coarse_threshold_normalized,
        )
        if mode == "HOLD":
            self.control_mode = mode
            self.last_correction = {"pan": 0.0, "tilt": 0.0}
            return
        if mode == "COARSE":
            gain = tracking_cfg.coarse_gain_deg
            max_step = tracking_cfg.coarse_max_step_deg
            min_step = 0.0
            settle = tracking_cfg.coarse_settle_sec
        else:
            gain = tracking_cfg.fine_gain_deg
            max_step = tracking_cfg.fine_max_step_deg
            min_step = tracking_cfg.fine_min_step_deg
            settle = tracking_cfg.fine_settle_sec
        pan_delta = correction_for_error(
            self.filtered_error["x"], gain, max_step, min_step,
            tracking_cfg.deadzone_normalized,
        )
        tilt_delta = correction_for_error(
            self.filtered_error["y"], gain, max_step, min_step,
            tracking_cfg.deadzone_normalized,
        )
        if not self.cfg.servo.pan_angle_increases_right:
            pan_delta *= -1
        if not self.cfg.servo.tilt_angle_increases_downward:
            tilt_delta *= -1
        self.servo.move_by(pan_delta, tilt_delta)
        self.control_mode = mode
        self.last_correction = {"pan": pan_delta, "tilt": tilt_delta}
        self.next_control_time = now + settle
    def _mark_lost(self, reason: str) -> None:
        self.state = TrackingState.LOST
        self.reason = reason
        self.tracker = None
        self._reset_motion()
        self.evidence.record("target_lost", {"reason": reason, "bbox": self.bbox})
    def _reset_motion(self) -> None:
        self.filtered_error = {"x": 0.0, "y": 0.0}
        self.control_mode = "HOLD"
        self.last_correction = {"pan": 0.0, "tilt": 0.0}
        self.next_control_time = 0.0
    def _annotate(self, frame: np.ndarray) -> np.ndarray:
        output = frame.copy()
        if self.bbox:
            x, y, w, h = self.bbox
            color = (40, 210, 80) if self.state == TrackingState.TRACKING else (20, 170, 245)
            cv2.rectangle(output, (x, y), (x + w, y + h), color, 2)
        cv2.drawMarker(output, (output.shape[1] // 2, output.shape[0] // 2),
                       (255, 255, 255), cv2.MARKER_CROSS, 18, 1)
        cv2.putText(output, f"V2 {self.state.value} servo={'ARMED' if self.servo.armed else 'DISARMED'}",
                    (10, output.shape[0] - 14), cv2.FONT_HERSHEY_SIMPLEX,
                    0.55, (235, 235, 235), 1, cv2.LINE_AA)
        return output
