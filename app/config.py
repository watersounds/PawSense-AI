"""Configuration loading, validation, and secret-safe serialization."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.exceptions import BadRequestError

VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
PROTECTED_OTA_PREFIX = "/maixapp/modelbest"


def load_dotenv_file(path: Path) -> dict[str, str]:
    """Parse a simple .env file using stdlib only without overriding existing env vars.

    Returns the dictionary of values loaded from the file (keys already present in
    ``os.environ`` are left untouched and excluded from mutation).
    """
    loaded: dict[str, str] = {}
    if not path.is_file():
        return loaded

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            quote = value[0]
            value = value[1:-1]
            if quote == '"':
                value = value.replace(r"\"", '"').replace(r"\\", "\\")
        loaded[key] = value
        if key not in os.environ:
            os.environ[key] = value
    return loaded


class AppConfig(BaseModel):
    host: str = "0.0.0.0"
    port: int = Field(default=8088, ge=1, le=65535)
    timezone: str = "Asia/Shanghai"
    camera_id: str = "pinecone_cam"
    log_level: str = "INFO"

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, value: str) -> str:
        upper = value.strip().upper()
        if upper not in VALID_LOG_LEVELS:
            raise ValueError(f"log_level must be one of {sorted(VALID_LOG_LEVELS)}")
        return upper


class AuthConfig(BaseModel):
    require_token: bool = False


class ResourcesConfig(BaseModel):
    # Sized for MaixCAM2 (447 MiB Linux RAM, 0 B Swap).
    min_free_mem_mb: int = Field(default=80, ge=16)


class StorageConfig(BaseModel):
    data_dir: str = "data"
    events_dir: str = "data/events"
    telemetry_dir: str = "data/telemetry"
    sqlite_path: str = "data/pawsense.db"
    logs_dir: str = "logs"
    min_free_disk_mb: int = Field(default=512, ge=1)
    max_telemetry_body_bytes: int = Field(default=65536, ge=256, le=1048576)
    dedup_cache_size: int = Field(default=4096, ge=16, le=100000)

    @model_validator(mode="after")
    def _forbid_ota_directory(self) -> StorageConfig:
        for field_name in ("data_dir", "events_dir", "telemetry_dir", "sqlite_path", "logs_dir"):
            raw_path = getattr(self, field_name)
            normalized = Path(raw_path).as_posix().rstrip("/")
            resolved = Path(raw_path).resolve().as_posix().rstrip("/")
            for candidate in (normalized, resolved):
                if candidate == PROTECTED_OTA_PREFIX or candidate.startswith(
                    PROTECTED_OTA_PREFIX + "/"
                ):
                    raise ValueError(
                        f"storage.{field_name} must not point inside OTA-managed directory "
                        f"{PROTECTED_OTA_PREFIX}/"
                    )
        return self


class CaptureConfig(BaseModel):
    enabled: bool = False
    backend: str = "unconfigured"
    video_device: str | None = None
    audio_device: str | None = None
    width: int | None = Field(default=None, ge=1)
    height: int | None = Field(default=None, ge=1)
    fps: float | None = Field(default=None, gt=0)
    # Verified MaixPy / AX630C baseline defaults (cam_probe_pineacam.md Section 3.2).
    video_gop: int = Field(default=30, ge=1, le=300)
    video_bitrate: int = Field(default=2_000_000, ge=100_000, le=20_000_000)
    audio_backend: Literal["maix_audio", "alsa_arecord", "disabled"] = "maix_audio"
    audio_sample_rate: int = Field(default=16000, ge=8000, le=48000)
    audio_channels: int = Field(default=1, ge=1, le=2)
    audio_volume: int = Field(default=80, ge=0, le=100)
    ffmpeg_bin: str = "ffmpeg"
    ring_buffer_seconds: int = Field(default=12, ge=2, le=30)
    keep_separate_wav: bool = False


class EventConfig(BaseModel):
    pre_record_seconds: int = Field(default=8, ge=0, le=60)
    post_record_seconds: int = Field(default=8, ge=0, le=120)
    odor_post_sample_seconds: int = Field(default=45, ge=0, le=600)
    merge_gap_seconds: int = Field(default=30, ge=0, le=600)
    entry_confirm_seconds: float = Field(default=2.0, ge=0.0, le=60.0)


class IrSensorConfig(BaseModel):
    enabled: bool = True
    active_level: int = Field(default=1, ge=0, le=1)


class MmwaveSensorConfig(BaseModel):
    enabled: bool = True
    serial_port: str | None = None
    baudrate: int = Field(default=115200, ge=1200)


class OdorSensorConfig(BaseModel):
    enabled: bool = True
    serial_port: str | None = None
    baudrate: int = Field(default=9600, ge=1200)
    unit: str = "relative_level_1_500"

    @field_validator("unit")
    @classmethod
    def _reject_ppm(cls, value: str) -> str:
        if "ppm" in value.lower():
            raise ValueError(
                "TW210-D150 outputs a 1-500 relative level, never ppm; do not set odor unit to ppm."
            )
        return value


class SensorsConfig(BaseModel):
    telemetry_interval_ms: int = Field(default=500, ge=50, le=60000)
    device_offline_timeout_seconds: int = Field(default=15, ge=1, le=3600)
    ir: IrSensorConfig = Field(default_factory=IrSensorConfig)
    mmwave: MmwaveSensorConfig = Field(default_factory=MmwaveSensorConfig)
    odor: OdorSensorConfig = Field(default_factory=OdorSensorConfig)


class AnalyzerConfig(BaseModel):
    provider: str = "minicpm"
    model: str = ""
    timeout_seconds: int = Field(default=120, ge=1, le=600)
    confidence_threshold: float = Field(default=0.75, ge=0.0, le=1.0)
    max_purifier_duration_seconds: int = Field(default=1800, ge=0, le=7200)


class PurifierPolicyConfig(BaseModel):
    urination_duration_seconds: int = Field(default=300, ge=0, le=7200)
    defecation_duration_seconds: int = Field(default=600, ge=0, le=7200)


class HomeAssistantConfig(BaseModel):
    enabled: bool = False
    webhook_url: str = ""
    purifier: PurifierPolicyConfig = Field(default_factory=PurifierPolicyConfig)


class SecretsConfig(BaseModel):
    """Runtime secrets loaded strictly from environment / .env, never serialized publicly."""

    api_token: str = ""
    minicpm_api_key: str = ""
    minicpm_api_base_url: str = ""
    ha_webhook_url: str = ""
    ha_api_token: str = ""


class Settings(BaseModel):
    app: AppConfig = Field(default_factory=AppConfig)
    auth: AuthConfig = Field(default_factory=AuthConfig)
    resources: ResourcesConfig = Field(default_factory=ResourcesConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)
    capture: CaptureConfig = Field(default_factory=CaptureConfig)
    event: EventConfig = Field(default_factory=EventConfig)
    sensors: SensorsConfig = Field(default_factory=SensorsConfig)
    analyzer: AnalyzerConfig = Field(default_factory=AnalyzerConfig)
    home_assistant: HomeAssistantConfig = Field(default_factory=HomeAssistantConfig)
    secrets: SecretsConfig = Field(default_factory=SecretsConfig)

    @property
    def auth_enabled(self) -> bool:
        return bool(self.auth.require_token or self.secrets.api_token)

    def to_public_dict(self) -> dict[str, Any]:
        """Return a redacted copy of settings safe for status endpoints and diagnostics."""
        data = self.model_dump(exclude={"secrets"})
        ha_section = data.get("home_assistant")
        if isinstance(ha_section, dict):
            yaml_webhook = bool(str(ha_section.pop("webhook_url", "")).strip())
            env_webhook = bool(self.secrets.ha_webhook_url.strip())
            ha_section["webhook_configured"] = yaml_webhook or env_webhook
        data["auth"] = {
            "require_token": self.auth.require_token,
            "token_configured": bool(self.secrets.api_token),
            "auth_enabled": self.auth_enabled,
        }
        return data


def _read_config_mapping(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise BadRequestError(f"Configuration file not found: {path}", code="config_not_found")
    text = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()
    if suffix == ".json":
        try:
            raw = json.loads(text)
        except json.JSONDecodeError as exc:
            raise BadRequestError(
                f"Malformed JSON configuration file {path}: {exc}",
                code="invalid_config",
            ) from exc
    else:
        try:
            import yaml
        except ImportError as exc:
            raise BadRequestError(
                "PyYAML is required to load YAML config files; run 'pip install PyYAML' "
                "or use a .json config file.",
                code="missing_dependency",
            ) from exc
        raw = yaml.safe_load(text)

    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise BadRequestError(
            f"Configuration root must be a mapping: {path}",
            code="invalid_config",
        )
    return raw


def _apply_env_overrides(raw_config: dict[str, Any], env: dict[str, str]) -> None:
    app_section = raw_config.setdefault("app", {})
    if not isinstance(app_section, dict):
        app_section = {}
        raw_config["app"] = app_section

    if env.get("PAWSENSE_LOG_LEVEL"):
        app_section["log_level"] = env["PAWSENSE_LOG_LEVEL"]
    if env.get("PAWSENSE_HOST"):
        app_section["host"] = env["PAWSENSE_HOST"]
    if env.get("PAWSENSE_PORT"):
        try:
            app_section["port"] = int(env["PAWSENSE_PORT"])
        except ValueError as exc:
            raise ValueError(f"Invalid PAWSENSE_PORT: {env['PAWSENSE_PORT']}") from exc

    data_dir_override = env.get("PAWSENSE_DATA_DIR")
    if data_dir_override:
        storage_section = raw_config.setdefault("storage", {})
        if not isinstance(storage_section, dict):
            storage_section = {}
            raw_config["storage"] = storage_section
        base = Path(data_dir_override)
        storage_section["data_dir"] = str(base)
        storage_section.setdefault("events_dir", str(base / "events"))
        storage_section.setdefault("telemetry_dir", str(base / "telemetry"))
        storage_section.setdefault("sqlite_path", str(base / "pawsense.db"))


def load_settings(
    config_path: str | Path | None = None,
    env_path: str | Path | None = ".env",
    *,
    env: dict[str, str] | None = None,
) -> Settings:
    """Load Settings from .env, JSON/YAML config file, and environment overrides.

    Precedence (lowest -> highest): model defaults < config file < environment variables.
    If ``config_path`` is omitted and ``PAWSENSE_CONFIG_PATH`` is unset, ``config/config.yaml``
    is checked first, then ``config/config.json``; otherwise safe defaults are returned.
    """
    if env is None:
        if env_path is not None:
            load_dotenv_file(Path(env_path))
        effective_env = dict(os.environ)
    else:
        effective_env = dict(env)

    resolved_config_path: Path | None = None
    if config_path is not None:
        resolved_config_path = Path(config_path)
    elif effective_env.get("PAWSENSE_CONFIG_PATH"):
        candidate = Path(effective_env["PAWSENSE_CONFIG_PATH"])
        if candidate.is_file():
            resolved_config_path = candidate
    else:
        for rel in ("config/config.yaml", "config/config.json"):
            candidate = Path(rel)
            if candidate.is_file():
                resolved_config_path = candidate
                break

    raw_config: dict[str, Any] = (
        _read_config_mapping(resolved_config_path) if resolved_config_path is not None else {}
    )
    # Never allow config files to populate secrets directly.
    raw_config.pop("secrets", None)

    _apply_env_overrides(raw_config, effective_env)

    raw_config["secrets"] = {
        "api_token": effective_env.get("PAWSENSE_API_TOKEN", "").strip(),
        "minicpm_api_key": effective_env.get("MINICPM_API_KEY", "").strip(),
        "minicpm_api_base_url": effective_env.get("MINICPM_API_BASE_URL", "").strip(),
        "ha_webhook_url": effective_env.get("HA_WEBHOOK_URL", "").strip(),
        "ha_api_token": effective_env.get("HA_API_TOKEN", "").strip(),
    }

    return Settings.model_validate(raw_config)
