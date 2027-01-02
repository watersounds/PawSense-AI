"""Media capture backend interface (real backend selected in Phase 3 after probing)."""

from app.capture.base import (
    CaptureCapabilities,
    MediaCaptureBackend,
    RecordingHandle,
    UnconfiguredCaptureBackend,
)

__all__ = [
    "CaptureCapabilities",
    "MediaCaptureBackend",
    "RecordingHandle",
    "UnconfiguredCaptureBackend",
]
