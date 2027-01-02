"""Aggregate API router for the PawSense AI CAM service."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.events import router as events_router
from app.api.health import router as health_router
from app.api.telemetry import router as telemetry_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(telemetry_router)
api_router.include_router(events_router)
