#!/usr/bin/env python3
"""Package compiled ESP32-C3 PlatformIO outputs into single-file 0x0 images.

Uses only the Python 3 standard library plus PlatformIO's bundled (or PATH) esptool.
Produces merged 0x0 .bin images, SHA256SUMS.txt, FLASH_GUIDE.md, and RELEASE_NOTES.md.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

DEFAULT_ENVS: tuple[str, ...] = (
    "esp32c3_supermini",
    "test_ir",
    "test_mmwave",
    "test_odor",
)

ENV_DESCRIPTIONS: dict[str, str] = {
    "esp32c3_supermini": "**完整采集上报固件**（NVS + USB 串口配网，无需重新编译）",
    "test_ir": "`JH-2009` 红外传感器独立测试",
    "test_mmwave": "`HLK-LD2410S` 24GHz 毫米波独立测试（串口支持 `v/p/r/h/s/m/?`）",
    "test_odor": "`TW210-D150` 宠物异味模组独立测试",
}


def find_esptool(explicit: Path | None = None) -> list[str]:
    """Locate esptool executable or Python script and return its argv prefix."""
    candidates: list[Path] = []
    if explicit is not None:
        candidates.append(explicit)

    home = Path.home()
    candidates.extend(
        [
            home / ".platformio" / "packages" / "tool-esptool" / "esptool",
            home / ".platformio" / "packages" / "tool-esptoolpy" / "esptool.py",
        ]
    )

    for cand in candidates:
        if cand.is_file():
            if cand.suffix == ".py":
                return [sys.executable, str(cand)]
            return [str(cand)]

    for name in ("esptool", "esptool.py"):
        found = shutil.which(name)
        if found:
            path = Path(found)
            if path.suffix == ".py":
                return [sys.executable, str(path)]
            return [str(path)]

    raise FileNotFoundError(
        "Could not locate esptool. Install PlatformIO/esptool or pass --esptool <path>."
    )


def detect_merge_subcommand(esptool_cmd: list[str]) -> str:
    """Detect whether esptool supports v5 `merge-bin` or v4 `merge_bin`."""
    res = subprocess.run(
        [*esptool_cmd, "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    help_text = f"{res.stdout}\n{res.stderr}"
    if "merge-bin" in help_text:
        return "merge-bin"
    if "merge_bin" in help_text:
        return "merge_bin"
    return "merge-bin"


def find_boot_app0(explicit: Path | None = None) -> Path:
    """Locate boot_app0.bin from explicit path or PlatformIO framework packages."""
    if explicit is not None:
        if not explicit.is_file():
            raise FileNotFoundError(f"boot_app0.bin not found at: {explicit}")
        return explicit

    pattern = str(
        Path.home()
        / ".platformio"
        / "packages"
        / "framework-arduinoespressif32*"
        / "tools"
        / "partitions"
        / "boot_app0.bin"
    )
    matches = sorted(glob.glob(pattern))
    for match in matches:
        path = Path(match)
        if path.is_file():
            return path

    raise FileNotFoundError(
        "Could not locate boot_app0.bin under ~/.platformio/packages/framework-arduinoespressif32*. "
        "Pass --boot-app0 <path> explicitly."
    )


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def merge_env_binary(
    esptool_cmd: list[str],
    merge_subcmd: str,
    boot_app0: Path,
    build_dir: Path,
    out_bin: Path,
) -> None:
    """Merge bootloader, partitions, boot_app0, and firmware into a single 0x0 image."""
    bootloader = build_dir / "bootloader.bin"
    partitions = build_dir / "partitions.bin"
    firmware = build_dir / "firmware.bin"
    for required in (bootloader, partitions, firmware, boot_app0):
        if not required.is_file():
            raise FileNotFoundError(f"Required binary missing: {required}")

    out_bin.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        *esptool_cmd,
        "--chip",
        "esp32c3",
        merge_subcmd,
        "--flash-mode",
        "dio",
        "--flash-size",
        "4MB",
        "-o",
        str(out_bin),
        "0x0",
        str(bootloader),
        "0x8000",
        str(partitions),
        "0xe000",
        str(boot_app0),
        "0x10000",
        str(firmware),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(
            f"esptool failed ({res.returncode}) for {build_dir.name}:\n"
            f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )


def _format_asset_table(artifacts: list[dict[str, Any]], include_sha: bool = True) -> list[str]:
    if include_sha:
        lines = [
            "| 文件名 | 用途 | 大小 | 刷写地址 | SHA-256 |",
            "|---|---|---:|---:|---|",
        ]
        for art in artifacts:
            lines.append(
                f"| `{art['filename']}` | {art['description']} | `{art['size']} B` | `0x0` | `{art['sha256']}` |"
            )
    else:
        lines = [
            "| 文件名 | 用途 | 大小 | 烧录起始地址 |",
            "|---|---|---:|---:|",
        ]
        for art in artifacts:
            lines.append(
                f"| `{art['filename']}` | {art['description']} | `{art['size']} B` | `0x0` |"
            )
    lines.append("| `SHA256SUMS.txt` | 上述镜像的 SHA-256 校验清单 | — | — |" + (" — |" if include_sha else ""))
    if include_sha:
        lines.append("| `FLASH_GUIDE.md` | 完整烧录、下载模式与接线安全说明 | — | — | — |")
    return lines


def _pick_primary_filename(artifacts: list[dict[str, Any]]) -> str:
    for art in artifacts:
        if art["env"] == "esp32c3_supermini":
            return art["filename"]
    return artifacts[0]["filename"] if artifacts else "pawsense-esp32c3-merged-0x0.bin"


def render_flash_guide(label: str, commit_sha: str, artifacts: list[dict[str, Any]]) -> str:
    """Render public-safe Chinese FLASH_GUIDE.md (no private links)."""
    primary = _pick_primary_filename(artifacts)
    lines = [
        f"# PawSense AI — Phase 1 ESP32-C3 固件烧录与配网说明（`{label}`）",
        "",
        f"- **发布标识**：`{label}`（提交 `{commit_sha}`）",
        "- **目标开发板**：ESP32-C3 黑 SuperMini（`ESP32-C3FN4`，`4MB` Flash，`DIO` 模式）",
        "- **镜像类型**：已合并 `bootloader`（`0x0`）+ `partitions`（`0x8000`）+ `boot_app0`（`0xe000`）+ `firmware`（`0x10000`）的**单文件 `0x0` 直刷镜像**",
        "",
        "---",
        "",
        "## 1. 文件列表",
        "",
        *_format_asset_table(artifacts, include_sha=False),
        "",
        "---",
        "",
        "## 2. 烧录方法",
        "",
        "### 方式 A：命令行 `esptool`",
        "",
        "```bash",
        "# esptool.py (v4.x)",
        f"esptool.py --chip esp32c3 --baud 460800 write_flash -z 0x0 {primary}",
        "",
        "# esptool (v5+)",
        f"esptool --chip esp32c3 --baud 460800 write-flash -z 0x0 {primary}",
        "```",
        "",
        "### 方式 B：浏览器免安装直刷（无需 PlatformIO / Python）",
        "",
        "1. 使用 Chrome 或 Edge 打开 [ESP Tool Web Flasher](https://espressif.github.io/esptool-js/)。",
        "2. 用数据线将 ESP32-C3 黑 SuperMini 接入电脑，点击 **Connect** 选择对应串口。",
        "3. 在 **Flash Address** 填写 **`0x0`**，选择对应的 `*-merged-0x0.bin` 文件。",
        "4. 点击 **Program**，等待进度完成。",
        "5. 按一下开发板上的 **RESET** 按键启动程序。",
        "6. 打开串口监视器（波特率 **`115200`**，关闭 RTS/DTR 可避免自动复位）查看输出。",
        "",
        "---",
        "",
        "## 3. 完整固件首次串口配网（NVS 掉电保存）",
        "",
        f"烧录 `{primary}` 后，打开 `115200` 串口（发送行尾选 `LF` 或 `CRLF`），依次输入：",
        "",
        "```text",
        "set ssid 你的WiFi名称",
        "set pass 你的WiFi密码",
        "set url http://你的电脑或CAM局域网IP:8088/api/v1/telemetry",
        "set token 可选令牌（如未启用可省略）",
        "save",
        "```",
        "",
        "其他常用命令：`help`（或 `?`）、`show`（密码与 token 自动脱敏为 `*** (len=N)`）、`status`、`set device_id <id>`、`set ntp1 <host>`、`set ntp2 <host>`、`unset <ssid|pass|token>`、`clear`（清空 NVS 恢复默认）、`reboot`。",
        "",
        "---",
        "",
        "## 4. 下载模式与上电安全提醒",
        "",
        "- **进入下载模式**：按住 **BOOT** → 按下并松开 **RESET** → 松开 **BOOT**，烧录完成后按一次 **RESET** 运行。",
        "- **`JH-2009`（已确认 `3–5V` IO 型、Active-LOW）**：**必须接 ESP32-C3 的 `3.3V`（勿接 `5V`）**，确保空闲高电平 `≤3.3V`；接 `GPIO3` 前建议万用表复测空闲 `≈3.3V` / 触发 `≈0V`。",
        "- **`HLK-LD2410S`（24GHz 毫米波）**：`3.3V` 供电（勿接 `5V`），`GPIO6(TX) → RX`、`GPIO7(RX) ← OT1(TX)`、可选 `GPIO10 ← OT2`。",
        "- **`TW210-D150`（宠物异味）**：**`5V (VBUS)` 供电且无反接保护！`A(TX)` 为 5V 电平，严禁直连 `GPIO5`**，必须经 `5V→3.3V` 电平转换或分压电阻（如 `1kΩ` 串联 + `2kΩ` 对地）。禁用硅胶/玻璃胶；正式采集前预热 `≥24h`（存放 1–6 个月 `≥48h`，>6 个月 `≥72h`）。",
        "",
    ]
    return "\n".join(lines)


def render_release_notes(label: str, commit_sha: str, artifacts: list[dict[str, Any]]) -> str:
    """Render concise public-safe Chinese GitHub Release notes (no private links)."""
    primary = _pick_primary_filename(artifacts)
    lines = [
        f"基于提交 `{commit_sha}` 自动构建的 **PawSense AI ESP32-C3 黑 SuperMini（`ESP32-C3FN4`、`4MB`、`DIO`）** 固件包（`{label}`）。",
        "",
        "### 附件列表（均为 `0x0` 单文件直刷镜像）",
        *_format_asset_table(artifacts, include_sha=True),
        "",
        "### 快速烧录（命令行 / 浏览器）",
        "```bash",
        "# esptool.py (v4.x)",
        f"esptool.py --chip esp32c3 --baud 460800 write_flash -z 0x0 {primary}",
        "",
        "# esptool (v5+)",
        f"esptool --chip esp32c3 --baud 460800 write-flash -z 0x0 {primary}",
        "```",
        "或使用 Chrome/Edge 打开 https://espressif.github.io/esptool-js/ ，**Flash Address 填 `0x0`** 刷入对应 `.bin`，完成后按板载 `RESET`。",
        "",
        "### 完整固件首次串口配网（NVS 掉电保存，`115200`，行尾 `LF`/`CRLF`）",
        "```text",
        "set ssid 你的WiFi名称",
        "set pass 你的WiFi密码",
        "set url http://你的电脑或CAM局域网IP:8088/api/v1/telemetry",
        "set token 可选令牌（如未启用可省略）",
        "save",
        "```",
        "更多命令与说明见附件 `FLASH_GUIDE.md`。",
        "",
        "### 上电前安全提醒",
        "- `JH-2009`（`3–5V` IO 型、Active-LOW）：**接 `3.3V`（勿接 `5V`）**。",
        "- `TW210-D150`：**`5V` 供电无反接保护！`A(TX)` 为 5V 电平，严禁直连 `GPIO5`**，必须经 `5V→3.3V` 分压/电平转换；禁用硅胶；预热 `≥24h`（存放 1–6 个月 `≥48h`，>6 个月 `≥72h`）。",
        "- `HLK-LD2410S`：`3.3V` 供电（勿接 `5V`）。",
        "",
    ]
    return "\n".join(lines)


def package_all(
    firmware_dir: Path,
    out_dir: Path,
    label: str,
    commit_sha: str = "unknown",
    envs: tuple[str, ...] | list[str] = DEFAULT_ENVS,
    esptool_path: Path | None = None,
    boot_app0_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Merge all requested PlatformIO envs and generate checksums and docs."""
    esptool_cmd = find_esptool(esptool_path)
    merge_subcmd = detect_merge_subcommand(esptool_cmd)
    boot_app0 = find_boot_app0(boot_app0_path)

    out_dir.mkdir(parents=True, exist_ok=True)
    artifacts: list[dict[str, Any]] = []
    for env in envs:
        build_dir = firmware_dir / ".pio" / "build" / env
        filename = f"pawsense-{env}-{label}-merged-0x0.bin"
        out_bin = out_dir / filename
        merge_env_binary(esptool_cmd, merge_subcmd, boot_app0, build_dir, out_bin)
        artifacts.append(
            {
                "env": env,
                "filename": filename,
                "description": ENV_DESCRIPTIONS.get(env, f"`{env}` 固件镜像"),
                "size": out_bin.stat().st_size,
                "sha256": sha256_file(out_bin),
            }
        )

    sha_lines = [f"{art['sha256']}  {art['filename']}" for art in artifacts]
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(sha_lines) + "\n", encoding="utf-8")
    (out_dir / "FLASH_GUIDE.md").write_text(
        render_flash_guide(label, commit_sha, artifacts),
        encoding="utf-8",
    )
    (out_dir / "RELEASE_NOTES.md").write_text(
        render_release_notes(label, commit_sha, artifacts),
        encoding="utf-8",
    )
    return artifacts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Merge ESP32-C3 PlatformIO builds into single-file 0x0 release images."
    )
    parser.add_argument(
        "--firmware-dir",
        type=Path,
        default=Path("firmware/esp32c3"),
        help="Path to PlatformIO project directory (default: firmware/esp32c3)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("dist/firmware"),
        help="Output directory for merged binaries and metadata (default: dist/firmware)",
    )
    parser.add_argument(
        "--label",
        required=True,
        help="Release/build label embedded in filenames (e.g. v0.1.2-phase1 or c561638)",
    )
    parser.add_argument(
        "--commit",
        default="unknown",
        help="Short git commit SHA shown in generated docs (default: unknown)",
    )
    parser.add_argument(
        "--envs",
        nargs="+",
        default=list(DEFAULT_ENVS),
        help="PlatformIO environment names to package",
    )
    parser.add_argument(
        "--esptool",
        type=Path,
        default=None,
        help="Optional explicit path to esptool binary or esptool.py",
    )
    parser.add_argument(
        "--boot-app0",
        type=Path,
        default=None,
        help="Optional explicit path to boot_app0.bin",
    )
    args = parser.parse_args(argv)

    artifacts = package_all(
        firmware_dir=args.firmware_dir,
        out_dir=args.out_dir,
        label=args.label,
        commit_sha=args.commit,
        envs=args.envs,
        esptool_path=args.esptool,
        boot_app0_path=args.boot_app0,
    )
    for art in artifacts:
        print(f"Packaged {art['filename']} ({art['size']} bytes, sha256={art['sha256']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
