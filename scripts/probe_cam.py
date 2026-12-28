#!/usr/bin/env python3
"""Read-only hardware and environment probe for PawSense AI (Phase 0).

Uses only the Python 3 standard library so it can run directly on 松果 CAM
or a development machine without installing extra packages. By default it does
not collect Wi-Fi SSIDs, IP addresses, or MAC addresses.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import glob
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import sys
from typing import Any

TOOLS_TO_CHECK: tuple[str, ...] = (
    "ffmpeg",
    "ffprobe",
    "gst-launch-1.0",
    "v4l2-ctl",
    "arecord",
    "pactl",
    "lsusb",
    "esptool.py",
    "pio",
    "idf.py",
    "pytest",
    "git",
)


def run_cmd(cmd: list[str], timeout: float = 5.0) -> dict[str, Any]:
    """Run a command safely without raising on missing binaries or timeouts."""
    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return {
            "available": True,
            "returncode": completed.returncode,
            "stdout": completed.stdout.strip(),
            "stderr": completed.stderr.strip(),
            "error": None,
        }
    except FileNotFoundError:
        return {
            "available": False,
            "returncode": None,
            "stdout": "",
            "stderr": "",
            "error": f"command not found: {cmd[0]}",
        }
    except subprocess.TimeoutExpired:
        return {
            "available": True,
            "returncode": None,
            "stdout": "",
            "stderr": "",
            "error": f"command timed out after {timeout}s",
        }
    except OSError as exc:
        return {
            "available": False,
            "returncode": None,
            "stdout": "",
            "stderr": "",
            "error": str(exc),
        }


def _read_text_if_exists(path: str) -> str | None:
    file_path = Path(path)
    if not file_path.is_file():
        return None
    try:
        return file_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _parse_os_release() -> str | None:
    content = _read_text_if_exists("/etc/os-release")
    if not content:
        return None
    for line in content.splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.split("=", 1)[1].strip().strip('"')
    return None


def _parse_cpu_model() -> str | None:
    content = _read_text_if_exists("/proc/cpuinfo")
    if not content:
        return None
    for key in ("model name", "Hardware", "Model"):
        prefix = key + ":"
        for line in content.splitlines():
            if line.lower().startswith(key.lower()) and ":" in line:
                field_name, value = line.split(":", 1)
                if field_name.strip().lower() == prefix[:-1].lower():
                    cleaned = value.strip()
                    if cleaned:
                        return cleaned
    return None


def _parse_meminfo_kb() -> dict[str, int | None]:
    result: dict[str, int | None] = {
        "mem_total_kb": None,
        "mem_available_kb": None,
        "swap_total_kb": None,
    }
    content = _read_text_if_exists("/proc/meminfo")
    if not content:
        return result
    mapping = {
        "MemTotal": "mem_total_kb",
        "MemAvailable": "mem_available_kb",
        "SwapTotal": "swap_total_kb",
    }
    for line in content.splitlines():
        if ":" not in line:
            continue
        key, rest = line.split(":", 1)
        target = mapping.get(key.strip())
        if target is None:
            continue
        parts = rest.strip().split()
        if parts and parts[0].isdigit():
            result[target] = int(parts[0])
    return result


def _format_bytes(num_bytes: int | None) -> str:
    if num_bytes is None:
        return "未知"
    value = float(num_bytes)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024.0 or unit == "TiB":
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{num_bytes} B"


def _disk_usage_dict(path: str) -> dict[str, Any]:
    try:
        usage = shutil.disk_usage(path)
        return {
            "path": path,
            "total_bytes": usage.total,
            "used_bytes": usage.used,
            "free_bytes": usage.free,
            "error": None,
        }
    except OSError as exc:
        return {
            "path": path,
            "total_bytes": None,
            "used_bytes": None,
            "free_bytes": None,
            "error": str(exc),
        }


def probe_system() -> dict[str, Any]:
    """Collect host OS, kernel, CPU, memory, and disk usage details."""
    uname = platform.uname()
    cwd = os.getcwd()
    return {
        "hostname": socket.gethostname(),
        "os_pretty_name": _parse_os_release() or f"{uname.system} {uname.release}",
        "kernel_system": uname.system,
        "kernel_release": uname.release,
        "kernel_version": uname.version,
        "architecture": uname.machine,
        "cpu_count": os.cpu_count(),
        "cpu_model": _parse_cpu_model(),
        "memory_kb": _parse_meminfo_kb(),
        "disk": {
            "root": _disk_usage_dict("/"),
            "cwd": _disk_usage_dict(cwd),
        },
    }


def probe_python() -> dict[str, Any]:
    """Collect Python runtime and pip availability."""
    pip_path = shutil.which("pip3") or shutil.which("pip")
    pip_version: str | None = None
    if pip_path:
        res = run_cmd([pip_path, "--version"])
        if res["available"] and res["returncode"] == 0:
            pip_version = res["stdout"]
    return {
        "version": platform.python_version(),
        "executable": sys.executable,
        "pip_available": pip_path is not None,
        "pip_path": pip_path,
        "pip_version": pip_version,
    }


def probe_tools() -> dict[str, dict[str, Any]]:
    """Check presence of media, V4L2, audio, USB, firmware, and test tools."""
    tools: dict[str, dict[str, Any]] = {}
    for name in TOOLS_TO_CHECK:
        path = shutil.which(name)
        tools[name] = {
            "installed": path is not None,
            "path": path,
        }
    return tools


def probe_video() -> dict[str, Any]:
    """Enumerate V4L2 video device nodes and formats when v4l2-ctl is installed."""
    video_nodes = sorted(glob.glob("/dev/video*"))
    has_v4l2 = shutil.which("v4l2-ctl") is not None
    list_devices = run_cmd(["v4l2-ctl", "--list-devices"]) if has_v4l2 else None
    node_details: dict[str, dict[str, Any]] = {}
    if has_v4l2:
        for node in video_nodes:
            node_details[node] = {
                "info": run_cmd(["v4l2-ctl", "-d", node, "--info"]),
                "formats": run_cmd(["v4l2-ctl", "-d", node, "--list-formats-ext"]),
            }
    return {
        "video_nodes": video_nodes,
        "v4l2_ctl_available": has_v4l2,
        "list_devices": list_devices,
        "node_details": node_details,
    }


def probe_audio() -> dict[str, Any]:
    """Enumerate ALSA sound devices and recording capabilities."""
    snd_dir = Path("/dev/snd")
    snd_entries = sorted(str(entry) for entry in snd_dir.iterdir()) if snd_dir.is_dir() else []
    asound_cards = _read_text_if_exists("/proc/asound/cards")
    has_arecord = shutil.which("arecord") is not None
    arecord_list = run_cmd(["arecord", "-l"]) if has_arecord else None
    return {
        "snd_dir_exists": snd_dir.is_dir(),
        "snd_entries": snd_entries,
        "asound_cards": asound_cards.strip() if asound_cards else None,
        "arecord_available": has_arecord,
        "arecord_list": arecord_list,
    }


def probe_serial_and_usb() -> dict[str, Any]:
    """Enumerate USB-serial device nodes and run lsusb if available."""
    tty_usb = sorted(glob.glob("/dev/ttyUSB*"))
    tty_acm = sorted(glob.glob("/dev/ttyACM*"))
    serial_by_id = sorted(glob.glob("/dev/serial/by-id/*"))
    has_lsusb = shutil.which("lsusb") is not None
    lsusb_result = run_cmd(["lsusb"]) if has_lsusb else None
    return {
        "serial_nodes": sorted(tty_usb + tty_acm),
        "tty_usb": tty_usb,
        "tty_acm": tty_acm,
        "serial_by_id": serial_by_id,
        "lsusb_available": has_lsusb,
        "lsusb": lsusb_result,
    }


def probe_time_sync() -> dict[str, Any]:
    """Collect UTC timestamp, local timezone info, and timedatectl status."""
    now_utc = datetime.now(timezone.utc)
    now_local = datetime.now().astimezone()
    has_timedatectl = shutil.which("timedatectl") is not None
    timedatectl_status = run_cmd(["timedatectl", "status"]) if has_timedatectl else None
    return {
        "utc_iso": now_utc.isoformat().replace("+00:00", "Z"),
        "local_iso": now_local.isoformat(),
        "local_tzname": now_local.tzname(),
        "timedatectl_available": has_timedatectl,
        "timedatectl_status": timedatectl_status,
    }


def collect_probe_data() -> dict[str, Any]:
    """Collect the complete structured Phase 0 probe payload."""
    utc_now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    return {
        "schema_version": "1.0",
        "probe_timestamp_utc": utc_now,
        "system": probe_system(),
        "python": probe_python(),
        "tools": probe_tools(),
        "video": probe_video(),
        "audio": probe_audio(),
        "serial_usb": probe_serial_and_usb(),
        "time_sync": probe_time_sync(),
    }


def render_markdown(data: dict[str, Any]) -> str:
    """Render probe results as a concise Markdown report."""
    sys_info = data["system"]
    mem_kb = sys_info["memory_kb"]
    disk_root = sys_info["disk"]["root"]
    disk_cwd = sys_info["disk"]["cwd"]
    py_info = data["python"]
    tools = data["tools"]
    video = data["video"]
    audio = data["audio"]
    serial_usb = data["serial_usb"]
    time_sync = data["time_sync"]

    def kb_to_bytes(val: int | None) -> int | None:
        return None if val is None else val * 1024

    lines: list[str] = [
        "# PawSense AI 硬件与环境实机探测报告（probe_cam.py 输出）",
        "",
        f"- Schema 版本：`{data['schema_version']}`",
        f"- 探测时间（UTC）：`{data['probe_timestamp_utc']}`",
        "",
        "## 1. 系统与资源",
        "",
        f"- 主机名：`{sys_info['hostname']}`",
        f"- 操作系统：`{sys_info['os_pretty_name']}`",
        f"- 内核：`{sys_info['kernel_system']} {sys_info['kernel_release']}`",
        f"- 架构：`{sys_info['architecture']}`",
        f"- CPU 核心数：`{sys_info['cpu_count']}`",
        f"- CPU 型号：`{sys_info['cpu_model'] or '未检测到'}`",
        f"- 内存总量 / 可用 / Swap：`{_format_bytes(kb_to_bytes(mem_kb['mem_total_kb']))}` / `{_format_bytes(kb_to_bytes(mem_kb['mem_available_kb']))}` / `{_format_bytes(kb_to_bytes(mem_kb['swap_total_kb']))}`",
        f"- 磁盘 `/`（总 / 已用 / 可用）：`{_format_bytes(disk_root['total_bytes'])}` / `{_format_bytes(disk_root['used_bytes'])}` / `{_format_bytes(disk_root['free_bytes'])}`",
        f"- 磁盘 `{disk_cwd['path']}`（总 / 已用 / 可用）：`{_format_bytes(disk_cwd['total_bytes'])}` / `{_format_bytes(disk_cwd['used_bytes'])}` / `{_format_bytes(disk_cwd['free_bytes'])}`",
        "",
        "## 2. Python 与命令行工具",
        "",
        f"- Python 版本：`{py_info['version']}`（`{py_info['executable']}`）",
        f"- pip：`{py_info['pip_version'] if py_info['pip_available'] and py_info['pip_version'] else ('已安装：' + str(py_info['pip_path']) if py_info['pip_available'] else '未安装')}`",
        "",
        "| 工具 | 状态 | 路径 |",
        "|---|---|---|",
    ]
    for name, info in tools.items():
        status = "已安装" if info["installed"] else "未安装"
        path_str = f"`{info['path']}`" if info["path"] else "—"
        lines.append(f"| `{name}` | {status} | {path_str} |")

    lines.extend(["", "## 3. 视频设备（V4L2）", ""])
    video_nodes = video.get("video_nodes") or []
    if video_nodes:
        lines.append("- 检测到的设备节点：" + "、".join(f"`{n}`" for n in video_nodes))
    else:
        lines.append("- 检测到的设备节点：未检测到 `/dev/video*`")

    if not video.get("v4l2_ctl_available"):
        lines.append("- `v4l2-ctl`：未安装")
    else:
        list_dev = video.get("list_devices") or {}
        if list_dev.get("stdout"):
            lines.extend(["", "```text", list_dev["stdout"], "```"])
        elif list_dev.get("stderr") or list_dev.get("error"):
            err = list_dev.get("error") or list_dev.get("stderr")
            lines.append(f"- `v4l2-ctl --list-devices`：{err}")
        for node, detail in (video.get("node_details") or {}).items():
            lines.extend(["", f"### `{node}`"])
            info_out = (detail.get("info") or {}).get("stdout")
            fmt_out = (detail.get("formats") or {}).get("stdout")
            if info_out:
                lines.extend(["```text", info_out, "```"])
            if fmt_out:
                lines.extend(["```text", fmt_out, "```"])

    lines.extend(["", "## 4. 音频设备（ALSA）", ""])
    snd_entries = audio.get("snd_entries") or []
    if audio.get("snd_dir_exists") and snd_entries:
        lines.append("- `/dev/snd`：" + "、".join(f"`{e}`" for e in snd_entries))
    else:
        lines.append("- `/dev/snd`：未检测到")
    if audio.get("asound_cards"):
        lines.extend(["- `/proc/asound/cards`：", "", "```text", audio["asound_cards"], "```"])
    else:
        lines.append("- `/proc/asound/cards`：未检测到")
    if not audio.get("arecord_available"):
        lines.append("- `arecord`：未安装")
    else:
        arecord_out = (audio.get("arecord_list") or {}).get("stdout")
        arecord_err = (audio.get("arecord_list") or {}).get("error") or (audio.get("arecord_list") or {}).get("stderr")
        if arecord_out:
            lines.extend(["", "```text", arecord_out, "```"])
        elif arecord_err:
            lines.append(f"- `arecord -l`：{arecord_err}")

    lines.extend(["", "## 5. 串口与 USB 设备", ""])
    serial_nodes = serial_usb.get("serial_nodes") or []
    serial_by_id = serial_usb.get("serial_by_id") or []
    if serial_nodes:
        lines.append("- 串口节点：" + "、".join(f"`{n}`" for n in serial_nodes))
    else:
        lines.append("- 串口节点：未检测到 `/dev/ttyUSB*` 或 `/dev/ttyACM*`")
    if serial_by_id:
        lines.append("- `/dev/serial/by-id`：" + "、".join(f"`{n}`" for n in serial_by_id))
    else:
        lines.append("- `/dev/serial/by-id`：未检测到")
    if not serial_usb.get("lsusb_available"):
        lines.append("- `lsusb`：未安装")
    else:
        lsusb_out = (serial_usb.get("lsusb") or {}).get("stdout")
        lsusb_err = (serial_usb.get("lsusb") or {}).get("error") or (serial_usb.get("lsusb") or {}).get("stderr")
        if lsusb_out:
            lines.extend(["", "```text", lsusb_out, "```"])
        elif lsusb_err:
            lines.append(f"- `lsusb`：{lsusb_err}")

    lines.extend(["", "## 6. 时间与同步状态", ""])
    lines.append(f"- 当前 UTC 时间：`{time_sync['utc_iso']}`")
    lines.append(f"- 当前本地时间：`{time_sync['local_iso']}`（时区：`{time_sync['local_tzname'] or '未知'}`）")
    if not time_sync.get("timedatectl_available"):
        lines.append("- `timedatectl`：未安装 / 不可用")
    else:
        td_out = (time_sync.get("timedatectl_status") or {}).get("stdout")
        td_err = (time_sync.get("timedatectl_status") or {}).get("error") or (time_sync.get("timedatectl_status") or {}).get("stderr")
        if td_out:
            lines.extend(["", "```text", td_out, "```"])
        elif td_err:
            lines.append(f"- `timedatectl status`：{td_err}")

    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for Phase 0 hardware and environment probing."""
    parser = argparse.ArgumentParser(
        description="Read-only hardware and environment probe for PawSense AI (Phase 0)."
    )
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional output file path. Prints to stdout if omitted.",
    )
    args = parser.parse_args(argv)

    data = collect_probe_data()
    if args.format == "json":
        rendered = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    else:
        rendered = render_markdown(data)

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
