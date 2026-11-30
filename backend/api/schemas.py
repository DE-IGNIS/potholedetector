"""Pydantic request schemas for the Pothole Detector API."""
from pydantic import BaseModel, Field


class TicketIn(BaseModel):
    """Payload for filing a ticket from a cached detection and coordinates."""

    detection_id: str
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
