"""
Data models for blueprint extraction and compliance analysis.
All coordinates are in normalized units (0-1000 scale) for consistency.
"""

from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum


class HazardLevel(str, Enum):
    LIGHT = "light"
    ORDINARY = "ordinary"
    EXTRA = "extra"
    UNKNOWN = "unknown"


class Point(BaseModel):
    x: float
    y: float


class Room(BaseModel):
    id: str
    label: str                          # e.g. "Office 1", "Kitchen", "Corridor A"
    room_type: str                      # office, corridor, kitchen, bathroom, etc.
    polygon: list[Point]                # vertices in order
    area_sqft: Optional[float] = None   # extracted or computed
    hazard_level: HazardLevel = HazardLevel.LIGHT
    is_hazardous: bool = False


class Door(BaseModel):
    id: str
    position: Point
    connects_rooms: list[str]           # room IDs on each side
    is_exit: bool = False               # exterior exit door
    width_in: Optional[float] = None


class ExistingExtinguisher(BaseModel):
    id: str
    position: Point
    label: Optional[str] = None


class FloorPlan(BaseModel):
    """
    Structured representation of a floor plan extracted by GPT-4o.
    Coordinates are on a 0-1000 normalized grid.
    """
    scale_ft_per_unit: float            # how many real feet per coordinate unit
    image_width_px: int
    image_height_px: int
    rooms: list[Room]
    doors: list[Door]
    existing_extinguishers: list[ExistingExtinguisher] = []
    total_area_sqft: Optional[float] = None
    extraction_confidence: float = 0.0  # 0-1, LLM self-reported confidence
    extraction_notes: str = ""          # LLM notes about ambiguities


class Violation(BaseModel):
    rule_id: str                        # e.g. "NFPA10-6.1.3"
    severity: str                       # critical, warning, info
    description: str
    affected_area: Optional[str] = None # room/area label
    location: Optional[Point] = None    # approximate location on plan


class ExtinguisherRecommendation(BaseModel):
    id: str
    position: Point                     # normalized coordinates
    position_description: str          # human-readable: "Near exit door, Room 3 corridor"
    reason: str                         # why this location
    covers_rooms: list[str]             # room IDs this unit covers
    rating: str = "2A:10B:C"
    priority: str                       # high, medium, low


class ComplianceReport(BaseModel):
    """Full output of the compliance analysis pipeline."""
    floor_plan: FloorPlan
    violations: list[Violation]
    recommendations: list[ExtinguisherRecommendation]
    compliant_areas: list[str]          # room IDs that are already covered
    uncovered_areas: list[str]          # room IDs with coverage gaps
    overall_risk_level: str             # low, medium, high, critical
    summary: str                        # 2-3 sentence plain language summary
    advisory_disclaimer: str = (
        "This analysis is AI-generated and advisory only. "
        "It does not constitute a certified fire safety inspection. "
        "Consult a licensed fire protection engineer for compliance certification."
    )
