"""Abstract audio/video capture backend interface for 松果 CAM / MaixCAM2 (Phase 3)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
import importlib.util
from pathlib import Path
import shutil

from app.exceptions import FeatureNotImplementedError


@dataclass(frozen=True)
class CaptureCapabilities:
    backend: str
    ready: bool
    video_device_configured: bool
    audio_device_configured: bool
    maix_available: bool = False
    ffmpeg_path: str | None = None
    pyav_available: bool = False
    ring_buffer_supported: bool = False
    notes: str = ""


@dataclass(frozen=True)
class RecordingHandle:
    event_id: str
    output_dir: Path
    started_at_utc: str
    video_path: Path | None = None
    audio_path: Path | None = None


class MediaCaptureBackend(ABC):
    """Unified interface for the persistent MaixPy / AX630C capture pipeline (Phase 3)."""

    @abstractmethod
    def probe(self) -> CaptureCapabilities:
        """Report backend readiness without opening hardware handles or fabricating specs."""

    @abstractmethod
    async def start_pipeline(self) -> None:
        """Start the single persistent Camera + Encoder + Audio capture pipeline."""

    @abstractmethod
    async def stop_pipeline(self) -> None:
        """Release persistent capture pipeline resources on shutdown."""

    @abstractmethod
    async def start_recording(
        self,
        event_id: str,
        output_dir: Path,
        *,
        pre_record_seconds: int = 8,
    ) -> RecordingHandle:
        """Begin capturing/slicing video and audio (including RAM ring buffer pre-record)."""

    @abstractmethod
    async def stop_recording(self, handle: RecordingHandle) -> RecordingHandle:
        """Finalize recording output (e.g. mux Annex-B H.264 + PCM WAV via ffmpeg)."""


def _module_available(module_name: str) -> bool:
    try:
        return importlib.util.find_spec(module_name) is not None
    except (ImportError, ValueError):
        return False


class UnconfiguredCaptureBackend(MediaCaptureBackend):
    """Safe Phase 2 placeholder that performs read-only runtime availability checks only."""

    def __init__(
        self,
        *,
        backend: str = "unconfigured",
        video_device: str | None = None,
        audio_device: str | None = None,
        ffmpeg_bin: str = "ffmpeg",
    ) -> None:
        self._backend = backend
        self._video_device = video_device
        self._audio_device = audio_device
        self._ffmpeg_bin = ffmpeg_bin

    def probe(self) -> CaptureCapabilities:
        maix_ok = _module_available("maix")
        pyav_ok = _module_available("av")
        ffmpeg_path = shutil.which(self._ffmpeg_bin)
        return CaptureCapabilities(
            backend=self._backend,
            ready=False,
            video_device_configured=bool(self._video_device),
            audio_device_configured=bool(self._audio_device),
            maix_available=maix_ok,
            ffmpeg_path=ffmpeg_path,
            pyav_available=pyav_ok,
            ring_buffer_supported=False,
            notes=(
                "Phase 2 skeleton does not open camera/audio handles; "
                "Phase 3 will implement the persistent MaixPy GOP ring-buffer pipeline."
            ),
        )

    async def start_pipeline(self) -> None:
        return None

    async def stop_pipeline(self) -> None:
        return None

    async def start_recording(
        self,
        event_id: str,
        output_dir: Path,
        *,
        pre_record_seconds: int = 8,
    ) -> RecordingHandle:
        raise FeatureNotImplementedError(
            "Media capture pipeline is scheduled for Phase 3 (MaixPy AX630C ring buffer)."
        )

    async def stop_recording(self, handle: RecordingHandle) -> RecordingHandle:
        raise FeatureNotImplementedError(
            "Media capture pipeline is scheduled for Phase 3 (MaixPy AX630C ring buffer)."
        )
