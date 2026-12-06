from __future__ import annotations
from abc import ABC, abstractmethod
from threading import RLock
import time
from .config import ServoConfig
def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))
class ServoController(ABC):
    """明示的にarmされるまで角度信号を出さないサーボ制御基底。"""
    def __init__(self, cfg: ServoConfig):
        self.cfg = cfg
        self.pan = cfg.pan_center_deg
        self.tilt = cfg.tilt_center_deg
        self.armed = False
        self.lock = RLock()
    def arm(self) -> None:
        with self.lock:
            if self.armed:
                return
            self.armed = True
            self._write(self.pan, self.tilt)
    def disarm(self) -> None:
        with self.lock:
            self._disable()
            self.armed = False
    def move_by(self, pan_delta: float, tilt_delta: float) -> tuple[float, float]:
        with self.lock:
            if not self.armed:
                return self.pan, self.tilt
            self.pan = clamp(self.pan + pan_delta, self.cfg.pan_min_deg, self.cfg.pan_max_deg)
            self.tilt = clamp(self.tilt + tilt_delta, self.cfg.tilt_min_deg, self.cfg.tilt_max_deg)
            self._write(self.pan, self.tilt)
            return self.pan, self.tilt
    def center(self, max_step: float = 2.0, delay: float = 0.03) -> None:
        with self.lock:
            if not self.armed:
                raise RuntimeError("サーボがARMされていません")
        while True:
            with self.lock:
                dp = self.cfg.pan_center_deg - self.pan
                dt = self.cfg.tilt_center_deg - self.tilt
                if abs(dp) < 0.01 and abs(dt) < 0.01:
                    return
                self.pan += clamp(dp, -max_step, max_step)
                self.tilt += clamp(dt, -max_step, max_step)
                self._write(self.pan, self.tilt)
            time.sleep(delay)
    def status(self) -> dict:
        with self.lock:
            return {"armed": self.armed, "pan_deg": round(self.pan, 2),
                    "tilt_deg": round(self.tilt, 2)}
    @abstractmethod
    def _write(self, pan: float, tilt: float) -> None:
        raise NotImplementedError
    @abstractmethod
    def _disable(self) -> None:
        raise NotImplementedError
class MockServoController(ServoController):
    def _write(self, pan: float, tilt: float) -> None:
        pass
    def _disable(self) -> None:
        pass
class PCA9685ServoController(ServoController):
    def __init__(self, cfg: ServoConfig):
        super().__init__(cfg)
        try:
            from adafruit_servokit import ServoKit
        except ImportError as exc:
            raise RuntimeError("adafruit-circuitpython-servokitが見つかりません") from exc
        self.kit = ServoKit(channels=16)
        for channel in (cfg.pan_channel, cfg.tilt_channel):
            self.kit.servo[channel].set_pulse_width_range(
                cfg.min_pulse_us, cfg.max_pulse_us
            )
    def _write(self, pan: float, tilt: float) -> None:
        self.kit.servo[self.cfg.pan_channel].angle = pan
        self.kit.servo[self.cfg.tilt_channel].angle = tilt
    def _disable(self) -> None:
        self.kit.servo[self.cfg.pan_channel].angle = None
        self.kit.servo[self.cfg.tilt_channel].angle = None
