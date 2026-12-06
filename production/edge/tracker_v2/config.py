from __future__ import annotations
from dataclasses import dataclass
import json
from pathlib import Path
@dataclass
class ServerConfig:
    host: str
    port: int
@dataclass
class CameraConfig:
    width: int
    height: int
    fps: int
    vflip: bool
    center_crop_ratio: float
    calibration_file: str
@dataclass
class ServoConfig:
    pan_channel: int
    tilt_channel: int
    pan_min_deg: float
    pan_max_deg: float
    tilt_min_deg: float
    tilt_max_deg: float
    pan_center_deg: float
    tilt_center_deg: float
    min_pulse_us: int
    max_pulse_us: int
    pan_angle_increases_right: bool
    tilt_angle_increases_downward: bool
@dataclass
class TrackingConfig:
    tracker_kind: str
    min_roi_px: int
    max_roi_aspect: float
    verify_interval_frames: int
    verify_score_min: float
    verify_structure_min: float
    verify_color_min: float
    verify_failure_limit: int
    verify_core_ratio: float
    deadzone_normalized: float
    error_lowpass_alpha: float
    coarse_threshold_normalized: float
    coarse_gain_deg: float
    coarse_max_step_deg: float
    coarse_settle_sec: float
    fine_enter_threshold_normalized: float
    fine_gain_deg: float
    fine_min_step_deg: float
    fine_max_step_deg: float
    fine_settle_sec: float
@dataclass
class EvidenceConfig:
    directory: str
    database: str
@dataclass
class RemoteEvidenceConfig:
    enabled: bool
    url: str
    device_id: str
    spool_directory: str
    c2pa_cert_path: str
    c2pa_key_path: str
    api_token_env: str
    cf_access_client_id_env: str
    cf_access_client_secret_env: str
    timeout_sec: float
    retry_interval_sec: float
@dataclass
class EvidenceViewerProxyConfig:
    enabled: bool
    base_url: str
    viewer_token_env: str
    cf_access_client_id_env: str
    cf_access_client_secret_env: str
    timeout_sec: float
@dataclass
class SecurityConfig:
    api_token_env: str
@dataclass
class AppConfig:
    root: Path
    server: ServerConfig
    camera: CameraConfig
    servo: ServoConfig
    tracking: TrackingConfig
    evidence: EvidenceConfig
    remote_evidence: RemoteEvidenceConfig
    evidence_viewer_proxy: EvidenceViewerProxyConfig
    security: SecurityConfig
    def resolve(self, relative: str) -> Path:
        path = Path(relative)
        return path if path.is_absolute() else self.root / path
def load_config(path: str | Path) -> AppConfig:
    config_path = Path(path).resolve()
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    cfg = AppConfig(
        root=config_path.parent,
        server=ServerConfig(**raw["server"]),
        camera=CameraConfig(**raw["camera"]),
        servo=ServoConfig(**raw["servo"]),
        tracking=TrackingConfig(**raw["tracking"]),
        evidence=EvidenceConfig(**raw["evidence"]),
        remote_evidence=RemoteEvidenceConfig(**raw["remote_evidence"]),
        evidence_viewer_proxy=EvidenceViewerProxyConfig(**raw["evidence_viewer_proxy"]),
        security=SecurityConfig(**raw["security"]),
    )
    validate_config(cfg)
    return cfg
def validate_config(cfg: AppConfig) -> None:
    s = cfg.servo
    if not (0 <= s.pan_min_deg < s.pan_center_deg < s.pan_max_deg <= 180):
        raise ValueError("panは min < center < max かつ0～180度にしてください")
    if not (0 <= s.tilt_min_deg < s.tilt_center_deg < s.tilt_max_deg <= 180):
        raise ValueError("tiltは min < center < max かつ0～180度にしてください")
    if s.min_pulse_us >= s.max_pulse_us:
        raise ValueError("min_pulse_usはmax_pulse_usより小さくしてください")
    if cfg.camera.width < 160 or cfg.camera.height < 120 or cfg.camera.fps <= 0:
        raise ValueError("カメラ設定が不正です")
    if not (0.5 <= cfg.camera.center_crop_ratio <= 1.0):
        raise ValueError("center_crop_ratioは0.5～1.0にしてください")
    tracking = cfg.tracking
    if tracking.verify_interval_frames <= 0 or tracking.verify_failure_limit <= 0:
        raise ValueError("外観検証の間隔と連続失敗回数は1以上にしてください")
    for name, value in (
        ("verify_score_min", tracking.verify_score_min),
        ("verify_structure_min", tracking.verify_structure_min),
        ("verify_color_min", tracking.verify_color_min),
    ):
        if not (0.0 <= value <= 1.0):
            raise ValueError(f"{name}は0～1にしてください")
    if not (0.5 <= tracking.verify_core_ratio <= 1.0):
        raise ValueError("verify_core_ratioは0.5～1.0にしてください")
    if not (0.0 < tracking.error_lowpass_alpha <= 1.0):
        raise ValueError("error_lowpass_alphaは0より大きく1以下にしてください")
    if not (tracking.deadzone_normalized < tracking.fine_enter_threshold_normalized
            < tracking.coarse_threshold_normalized < 1.0):
        raise ValueError("deadzone < fine_enter < coarse_thresholdの順にしてください")
    if (tracking.coarse_gain_deg <= 0 or tracking.coarse_max_step_deg <= 0
            or tracking.coarse_settle_sec <= 0 or tracking.fine_gain_deg <= 0
            or tracking.fine_min_step_deg <= 0 or tracking.fine_max_step_deg <= 0
            or tracking.fine_settle_sec <= 0):
        raise ValueError("粗動作・微調整の設定は正の値にしてください")
    if tracking.fine_min_step_deg > tracking.fine_max_step_deg:
        raise ValueError("fine_min_step_degはfine_max_step_deg以下にしてください")
    if not (1 <= cfg.server.port <= 65535):
        raise ValueError("ポート番号が不正です")
    remote = cfg.remote_evidence
    if remote.enabled and not remote.url.startswith("https://"):
        raise ValueError("remote_evidence.urlはHTTPSにしてください")
    if not remote.device_id or len(remote.device_id) > 80:
        raise ValueError("remote_evidence.device_idは1～80文字にしてください")
    if remote.timeout_sec <= 0 or remote.retry_interval_sec <= 0:
        raise ValueError("remote evidenceのtimeout/retryは正の値にしてください")
    viewer = cfg.evidence_viewer_proxy
    if viewer.enabled and not viewer.base_url.startswith("https://"):
        raise ValueError("evidence_viewer_proxy.base_urlはHTTPSにしてください")
    if viewer.timeout_sec <= 0:
        raise ValueError("evidence viewer proxyのtimeoutは正の値にしてください")
