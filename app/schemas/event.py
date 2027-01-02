"""Event, AI result, and human label Pydantic schemas matching Spec Section 8."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.common import SCHEMA_VERSION, EventStatus, EventType


class EventDeviceInfo(BaseModel):
    camera_id: str = "pinecone_cam"
    sensor_device_id: str | None = None


class EventMediaInfo(BaseModel):
    video: str | None = None
    audio: str | None = None


class EventTimeSyncInfo(BaseModel):
    cam_ntp_synced: bool | None = None
    esp32_ntp_synced: bool | None = None
    estimated_offset_ms: int | None = None


class EventInfo(BaseModel):
    event_id: str
    schema_version: str = SCHEMA_VERSION
    created_at: str
    started_at: str | None = None
    ended_at: str | None = None
    status: EventStatus
    error_reason: str | None = None
    device: EventDeviceInfo = Field(default_factory=EventDeviceInfo)
    media: EventMediaInfo = Field(default_factory=EventMediaInfo)
    sensor_data: str = "sensors.jsonl"
    time_sync: EventTimeSyncInfo = Field(default_factory=EventTimeSyncInfo)


class ModelMetadata(BaseModel):
    provider: str = "MiniCPM"
    model_name: str = "unconfigured"
    request_id: str | None = None


class PurifierRecommendation(BaseModel):
    should_run: bool = False
    duration_seconds: int = Field(default=0, ge=0)
    reason: str = "insufficient_evidence"


class AIResult(BaseModel):
    event_id: str
    schema_version: str = SCHEMA_VERSION
    model: ModelMetadata = Field(default_factory=ModelMetadata)
    event_type: EventType = EventType.UNCERTAIN
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    visual_evidence: list[str] = Field(default_factory=list)
    audio_evidence: list[str] = Field(default_factory=list)
    sensor_evidence: list[str] = Field(default_factory=list)
    sensor_consistency: str = "unknown"
    purifier_recommendation: PurifierRecommendation = Field(
        default_factory=PurifierRecommendation
    )
    needs_human_review: bool = True
    raw_model_response_path: str | None = None
    analyzed_at: str


class HumanLabelIn(BaseModel):
    label: EventType
    reviewer: str = Field(default="owner", min_length=1, max_length=64)
    notes: str = Field(default="", max_length=2000)


class HumanLabel(BaseModel):
    event_id: str
    label: EventType
    reviewed_at: str
    reviewer: str
    notes: str = ""


class EventIndexRecord(BaseModel):
    event_id: str
    schema_version: str = SCHEMA_VERSION
    status: EventStatus
    created_at: str
    started_at: str | None = None
    ended_at: str | None = None
    camera_id: str
    sensor_device_id: str | None = None
    ai_event_type: EventType | None = None
    ai_confidence: float | None = None
    needs_human_review: bool | None = None
    human_label: EventType | None = None
    human_reviewed_at: str | None = None
    sensor_record_count: int = 0
    error_reason: str | None = None
    event_dir: str


class EventFilesStatus(BaseModel):
    event_info: bool = False
    sensors_jsonl: bool = False
    video: bool = False
    audio: bool = False
    ai_result: bool = False
    human_label: bool = False
    sensor_record_count: int = 0


class EventListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[EventIndexRecord]


class EventDetailResponse(BaseModel):
    event: EventIndexRecord
    event_info: EventInfo | None = None
    ai_result: AIResult | None = None
    human_label: HumanLabel | None = None
    files: EventFilesStatus
