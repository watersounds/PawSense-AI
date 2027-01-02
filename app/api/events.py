"""Event listing, detail inspection, human labeling, and Phase 4 analyze placeholder routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import AppContainer, get_container, verify_api_token
from app.exceptions import FeatureNotImplementedError, NotFoundError
from app.logging_setup import bind_event_id
from app.schemas.common import EventStatus, EventType, validate_event_id
from app.schemas.event import (
    EventDetailResponse,
    EventListResponse,
    HumanLabel,
    HumanLabelIn,
)

router = APIRouter(
    prefix="/api/v1/events",
    tags=["events"],
    dependencies=[Depends(verify_api_token)],
)


@router.get("", response_model=EventListResponse)
async def list_events(
    status: EventStatus | None = Query(default=None),
    event_type: EventType | None = Query(default=None),
    human_label: EventType | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    container: AppContainer = Depends(get_container),
) -> EventListResponse:
    return container.event_store.list_events(
        status=status,
        event_type=event_type,
        human_label=human_label,
        limit=limit,
        offset=offset,
    )


@router.get("/{event_id}", response_model=EventDetailResponse)
async def get_event(
    event_id: str,
    request: Request,
    container: AppContainer = Depends(get_container),
) -> EventDetailResponse:
    validated_id = validate_event_id(event_id)
    request.state.event_id = validated_id
    with bind_event_id(validated_id):
        return container.event_store.get_event_detail(validated_id)


@router.post("/{event_id}/label", response_model=HumanLabel)
async def label_event(
    event_id: str,
    label_in: HumanLabelIn,
    request: Request,
    container: AppContainer = Depends(get_container),
) -> HumanLabel:
    validated_id = validate_event_id(event_id)
    request.state.event_id = validated_id
    with bind_event_id(validated_id):
        saved = container.event_store.save_human_label(validated_id, label_in)
        container.logger.info(
            "Human label saved label=%s reviewer=%s",
            saved.label.value,
            saved.reviewer,
        )
        return saved


@router.post("/{event_id}/analyze")
async def analyze_event(
    event_id: str,
    request: Request,
    container: AppContainer = Depends(get_container),
) -> None:
    validated_id = validate_event_id(event_id)
    request.state.event_id = validated_id
    with bind_event_id(validated_id):
        if container.db.get_event(validated_id) is None:
            raise NotFoundError(f"Event not found: {validated_id}")
        raise FeatureNotImplementedError(
            "MiniCPM analyzer is scheduled for Phase 4 and is not enabled in the Phase 2 skeleton."
        )
