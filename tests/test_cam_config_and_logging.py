"""Unit tests for Phase 2 config loading, secret redaction, and structured logging."""

from __future__ import annotations

from pathlib import Path
import sys

from pydantic import ValidationError
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import Settings, load_dotenv_file, load_settings  # noqa: E402
from app.logging_setup import bind_event_id, close_logger_handlers, configure_logging  # noqa: E402


def test_default_settings_and_public_redaction() -> None:
    settings = load_settings(env={})
    assert settings.app.port == 8088
    assert settings.capture.enabled is False
    assert settings.capture.backend == "unconfigured"
    assert settings.sensors.ir.active_level == 1
    assert settings.sensors.odor.unit == "relative_level_1_500"
    assert settings.auth_enabled is False

    public = settings.to_public_dict()
    assert "secrets" not in public
    assert public["home_assistant"]["webhook_configured"] is False
    assert "webhook_url" not in public["home_assistant"]
    assert public["auth"]["token_configured"] is False


def test_yaml_env_precedence_and_secret_redaction(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(
        "\n".join(
            [
                "app:",
                "  port: 9090",
                "  log_level: WARNING",
                "auth:",
                "  require_token: true",
                "home_assistant:",
                '  webhook_url: "http://ha.local/api/webhook/secret-hook"',
                "secrets:",
                '  api_token: "should-be-ignored"',
            ]
        ),
        encoding="utf-8",
    )
    settings = load_settings(
        config_path=cfg_path,
        env={
            "PAWSENSE_LOG_LEVEL": "DEBUG",
            "PAWSENSE_PORT": "9100",
            "PAWSENSE_API_TOKEN": "env-super-secret",
            "MINICPM_API_KEY": "minicpm-key-xyz",
            "HA_API_TOKEN": "ha-token-xyz",
        },
    )
    assert settings.app.port == 9100
    assert settings.app.log_level == "DEBUG"
    assert settings.secrets.api_token == "env-super-secret"
    assert settings.auth_enabled is True

    public = settings.to_public_dict()
    public_text = str(public)
    assert "env-super-secret" not in public_text
    assert "minicpm-key-xyz" not in public_text
    assert "ha-token-xyz" not in public_text
    assert "secret-hook" not in public_text
    assert public["home_assistant"]["webhook_configured"] is True
    assert public["auth"]["token_configured"] is True


def test_load_dotenv_file_does_not_override_existing_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "# comment",
                "PAWSENSE_TEST_A=from_file",
                'PAWSENSE_TEST_B="quoted value"',
                "PAWSENSE_TEST_EXISTING=file_value",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.delenv("PAWSENSE_TEST_A", raising=False)
    monkeypatch.delenv("PAWSENSE_TEST_B", raising=False)
    monkeypatch.setenv("PAWSENSE_TEST_EXISTING", "already_set")

    loaded = load_dotenv_file(env_file)
    assert loaded["PAWSENSE_TEST_A"] == "from_file"
    assert loaded["PAWSENSE_TEST_B"] == "quoted value"
    assert (
        Path(env_file).is_file()
        and __import__("os").environ["PAWSENSE_TEST_EXISTING"] == "already_set"
    )
    assert __import__("os").environ["PAWSENSE_TEST_A"] == "from_file"
    assert __import__("os").environ["PAWSENSE_TEST_B"] == "quoted value"


def test_config_rejects_ppm_odor_unit() -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate({"sensors": {"odor": {"unit": "ppm"}}})
    with pytest.raises(ValidationError):
        Settings.model_validate({"sensors": {"odor": {"unit": "approx_PPM"}}})


def test_logging_includes_event_id_and_writes_rotating_file(tmp_path: Path) -> None:
    logs_dir = tmp_path / "logs"
    logger = configure_logging(
        level="INFO",
        logs_dir=logs_dir,
        enable_file=True,
        logger_name="pawsense.test_logger",
    )
    try:
        logger.info("outside event")
        with bind_event_id("event_000042"):
            logger.info("inside event")
        logger.info("after event")
    finally:
        close_logger_handlers(logger)

    log_file = logs_dir / "pawsense_cam.log"
    assert log_file.is_file()
    lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 3
    assert "[event_id=-]" in lines[0] and "outside event" in lines[0]
    assert "[event_id=event_000042]" in lines[1] and "inside event" in lines[1]
    assert "[event_id=-]" in lines[2] and "after event" in lines[2]
    assert "Z INFO" in lines[0]


def test_example_yaml_loads_with_maixcam2_baseline() -> None:
    example_path = REPO_ROOT / "config" / "config.example.yaml"
    settings = load_settings(config_path=example_path, env={})
    assert settings.capture.enabled is False
    assert settings.capture.backend == "maixpy_ax630c"
    assert settings.capture.width == 1280
    assert settings.capture.height == 720
    assert settings.capture.fps == 30
    assert settings.capture.video_gop == 30
    assert settings.capture.audio_sample_rate == 16000
    assert settings.capture.audio_channels == 1
    assert settings.capture.ffmpeg_bin == "/usr/local/bin/ffmpeg"
    assert settings.resources.min_free_mem_mb == 80


def test_storage_forbids_ota_managed_directory() -> None:
    for bad_path in ("/maixapp/modelbest", "/maixapp/modelbest/pawsense", "/maixapp/modelbest/data"):
        with pytest.raises(ValidationError):
            Settings.model_validate({"storage": {"data_dir": bad_path}})


def test_json_config_without_pyyaml_and_missing_yaml_dependency(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import builtins
    import json

    from app.exceptions import BadRequestError

    json_cfg = tmp_path / "config.json"
    json_cfg.write_text(
        json.dumps({"app": {"port": 8099}, "capture": {"backend": "maixpy_ax630c"}}),
        encoding="utf-8",
    )
    loaded = load_settings(config_path=json_cfg, env={})
    assert loaded.app.port == 8099
    assert loaded.capture.backend == "maixpy_ax630c"

    yaml_cfg = tmp_path / "config.yaml"
    yaml_cfg.write_text("app:\n  port: 8100\n", encoding="utf-8")

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "yaml":
            raise ImportError("simulated missing PyYAML")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(BadRequestError) as exc_info:
        load_settings(config_path=yaml_cfg, env={})
    assert exc_info.value.code == "missing_dependency"


def test_system_metrics_parsers_and_tmpfs_detection() -> None:
    from app.system_metrics import (
        is_path_on_tmpfs,
        parse_ax_cmm_info_text,
        parse_meminfo_text,
        parse_proc_status_rss_mb,
    )

    meminfo = (
        "MemTotal:         457732 kB\n"
        "MemFree:          290000 kB\n"
        "MemAvailable:     334745 kB\n"
        "SwapTotal:             0 kB\n"
    )
    total, avail, swap = parse_meminfo_text(meminfo)
    assert total == 447.0
    assert avail == 326.9
    assert swap == 0.0

    rss = parse_proc_status_rss_mb("Name:\tpython3\nVmRSS:\t   51200 kB\n")
    assert rss == 50.0

    cmm_total, cmm_used = parse_ax_cmm_info_text(
        "CMM Pool: total size = 512.0 MiB, used size = 116.7 MiB\n"
    )
    assert cmm_total == 512.0
    assert cmm_used == 116.7
    assert parse_ax_cmm_info_text("unrelated kernel text") == (None, None)

    mounts = (
        "/dev/mmcblk1p2 / ext4 rw,relatime 0 0\n"
        "tmpfs /tmp tmpfs rw,nosuid,nodev 0 0\n"
    )
    assert is_path_on_tmpfs(Path("/tmp/pawsense_test"), mounts_text=mounts) is True
    assert is_path_on_tmpfs(Path("/var/lib/pawsense"), mounts_text=mounts) is False

