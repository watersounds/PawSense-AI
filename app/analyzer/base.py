"""Replaceable multimodal analyzer adapter interface matching Spec Section 4."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.exceptions import FeatureNotImplementedError
from app.schemas.event import AIResult, EventInfo


@dataclass
class EventBundle:
    """Bundled event inputs passed to a multimodal analyzer adapter."""

    event_id: str
    event_dir: Path
    event_info: EventInfo | None = None
    video_path: Path | None = None
    audio_path: Path | None = None
    sensors_jsonl_path: Path | None = None
    extra_metadata: dict[str, Any] = field(default_factory=dict)


class MultimodalAnalyzer(ABC):
    """Unified analyzer interface so MiniCPM or future models can be swapped cleanly."""

    @abstractmethod
    async def analyze(self, event_bundle: EventBundle) -> AIResult:
        """Analyze an archived event bundle and return a validated AIResult."""


class UnconfiguredAnalyzer(MultimodalAnalyzer):
    """Safe Phase 2 placeholder until Phase 4 MiniCPM API integration."""

    async def analyze(self, event_bundle: EventBundle) -> AIResult:
        raise FeatureNotImplementedError(
            "MiniCPM analyzer is scheduled for Phase 4 and is not enabled in the Phase 2 skeleton."
        )
