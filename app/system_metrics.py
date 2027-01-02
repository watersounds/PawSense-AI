"""Read-only Linux and AX630C memory/mount metrics (Python stdlib only)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

_MEMINFO_RE = re.compile(r"^([A-Za-z0-9_()]+):\s+(\d+)\s*kB", re.MULTILINE)
_PROC_RSS_RE = re.compile(r"^VmRSS:\s+(\d+)\s*kB", re.MULTILINE)
_CMM_TOTAL_RE = re.compile(
    r"(?:total(?:\s+size)?|cmm_total)\s*[:=]\s*(\d+(?:\.\d+)?)\s*(KB|KiB|MB|MiB|GB|GiB)?",
    re.IGNORECASE,
)
_CMM_USED_RE = re.compile(
    r"(?:used(?:\s+size)?|cmm_used)\s*[:=]\s*(\d+(?:\.\d+)?)\s*(KB|KiB|MB|MiB|GB|GiB)?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class MemoryMetrics:
    mem_total_mb: float | None = None
    mem_available_mb: float | None = None
    swap_total_mb: float | None = None
    process_rss_mb: float | None = None
    cmm_total_mb: float | None = None
    cmm_used_mb: float | None = None


def _kb_to_mb(value_kb: float) -> float:
    return round(value_kb / 1024.0, 1)


def _to_mb(value: float, unit: str | None) -> float:
    normalized = (unit or "KB").upper()
    if normalized in ("GB", "GIB"):
        return round(value * 1024.0, 1)
    if normalized in ("MB", "MIB"):
        return round(value, 1)
    return round(value / 1024.0, 1)


def parse_meminfo_text(text: str) -> tuple[float | None, float | None, float | None]:
    """Parse ``MemTotal``, ``MemAvailable``, and ``SwapTotal`` (in MiB) from ``/proc/meminfo``."""
    values: dict[str, int] = {}
    for match in _MEMINFO_RE.finditer(text):
        key = match.group(1)
        if key in ("MemTotal", "MemAvailable", "SwapTotal"):
            values[key] = int(match.group(2))
    total = _kb_to_mb(values["MemTotal"]) if "MemTotal" in values else None
    avail = _kb_to_mb(values["MemAvailable"]) if "MemAvailable" in values else None
    swap = _kb_to_mb(values["SwapTotal"]) if "SwapTotal" in values else None
    return total, avail, swap


def parse_proc_status_rss_mb(text: str) -> float | None:
    """Parse current process ``VmRSS`` (in MiB) from ``/proc/self/status``."""
    match = _PROC_RSS_RE.search(text)
    if match is None:
        return None
    return _kb_to_mb(int(match.group(1)))


def parse_ax_cmm_info_text(text: str) -> tuple[float | None, float | None]:
    """Best-effort parser for AX630C ``/proc/ax_proc/mem_cmm_info`` total/used in MiB."""
    total_match = _CMM_TOTAL_RE.search(text)
    used_match = _CMM_USED_RE.search(text)
    if total_match is None and used_match is None:
        return None, None
    cmm_total = (
        _to_mb(float(total_match.group(1)), total_match.group(2))
        if total_match is not None
        else None
    )
    cmm_used = (
        _to_mb(float(used_match.group(1)), used_match.group(2))
        if used_match is not None
        else None
    )
    return cmm_total, cmm_used


def _read_text_safe(path: Path) -> str | None:
    try:
        if not path.is_file():
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def read_memory_metrics() -> MemoryMetrics:
    """Read Linux memory, process RSS, and optional AX630C CMM metrics safely."""
    meminfo_text = _read_text_safe(Path("/proc/meminfo"))
    if meminfo_text is not None:
        mem_total, mem_avail, swap_total = parse_meminfo_text(meminfo_text)
    else:
        mem_total = mem_avail = swap_total = None

    status_text = _read_text_safe(Path("/proc/self/status"))
    rss_mb = parse_proc_status_rss_mb(status_text) if status_text is not None else None

    cmm_text = _read_text_safe(Path("/proc/ax_proc/mem_cmm_info"))
    if cmm_text is not None:
        cmm_total, cmm_used = parse_ax_cmm_info_text(cmm_text)
    else:
        cmm_total = cmm_used = None

    return MemoryMetrics(
        mem_total_mb=mem_total,
        mem_available_mb=mem_avail,
        swap_total_mb=swap_total,
        process_rss_mb=rss_mb,
        cmm_total_mb=cmm_total,
        cmm_used_mb=cmm_used,
    )


def _unescape_mount_path(value: str) -> str:
    return (
        value.replace(r"\040", " ")
        .replace(r"\011", "\t")
        .replace(r"\012", "\n")
        .replace(r"\134", "\\")
    )


def is_path_on_tmpfs(path: Path, *, mounts_text: str | None = None) -> bool | None:
    """Return True if ``path`` resolves onto a ``tmpfs`` mount, False otherwise, or None if unknown."""
    text = mounts_text if mounts_text is not None else _read_text_safe(Path("/proc/mounts"))
    if text is None:
        return None

    target_str = str(path.resolve())
    best_len = -1
    best_fstype: str | None = None

    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        mount_point = _unescape_mount_path(parts[1])
        fstype = parts[2]
        if mount_point == "/":
            matches = target_str.startswith("/")
        else:
            norm_mount = mount_point.rstrip("/")
            matches = target_str == norm_mount or target_str.startswith(norm_mount + "/")
        if matches and len(mount_point) > best_len:
            best_len = len(mount_point)
            best_fstype = fstype

    if best_fstype is None:
        return None
    return best_fstype.lower() == "tmpfs"
