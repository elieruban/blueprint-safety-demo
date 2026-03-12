"""
mock_analysis.py — Realistic fake data + improved annotation renderer.
No OpenAI API calls needed.
"""

import base64
import io
from PIL import Image, ImageDraw

from models import (
    FloorPlan, Room, Door, Point, HazardLevel,
    ExistingExtinguisher, Violation,
    ExtinguisherRecommendation, ComplianceReport
)


def get_mock_floor_plan() -> FloorPlan:
    return FloorPlan(
        scale_ft_per_unit=0.192,
        image_width_px=2200,
        image_height_px=1700,
        rooms=[
            Room(id="room_1", label="Reception (101)", room_type="reception",
                 polygon=[Point(x=0,y=400),Point(x=150,y=400),Point(x=150,y=1000),Point(x=0,y=1000)],
                 area_sqft=1200),
            Room(id="room_2", label="Office 1 (102)", room_type="office",
                 polygon=[Point(x=150,y=400),Point(x=280,y=400),Point(x=280,y=1000),Point(x=150,y=1000)],
                 area_sqft=900),
            Room(id="room_3", label="Office 2 (103)", room_type="office",
                 polygon=[Point(x=280,y=400),Point(x=420,y=400),Point(x=420,y=1000),Point(x=280,y=1000)],
                 area_sqft=900),
            Room(id="room_4", label="Conference Rm 1 (104)", room_type="conference",
                 polygon=[Point(x=420,y=400),Point(x=620,y=400),Point(x=620,y=1000),Point(x=420,y=1000)],
                 area_sqft=1500),
            Room(id="room_5", label="Electrical / Server (105)", room_type="electrical",
                 polygon=[Point(x=620,y=400),Point(x=740,y=400),Point(x=740,y=1000),Point(x=620,y=1000)],
                 area_sqft=750, is_hazardous=True, hazard_level=HazardLevel.EXTRA),
            Room(id="room_6", label="Open Plan Office (109)", room_type="office",
                 polygon=[Point(x=0,y=0),Point(x=430,y=0),Point(x=430,y=400),Point(x=0,y=400)],
                 area_sqft=2800),
            Room(id="room_7", label="Conference Rm 2 (110)", room_type="conference",
                 polygon=[Point(x=430,y=0),Point(x=620,y=0),Point(x=620,y=400),Point(x=430,y=400)],
                 area_sqft=1200),
            Room(id="room_8", label="Kitchen (111)", room_type="kitchen",
                 polygon=[Point(x=620,y=0),Point(x=760,y=0),Point(x=760,y=400),Point(x=620,y=400)],
                 area_sqft=900, is_hazardous=True, hazard_level=HazardLevel.ORDINARY),
            Room(id="room_9", label="Main Corridor", room_type="corridor",
                 polygon=[Point(x=0,y=380),Point(x=880,y=380),Point(x=880,y=450),Point(x=0,y=450)],
                 area_sqft=600),
        ],
        doors=[
            Door(id="door_main",      position=Point(x=80,y=1000),  is_exit=True,  connects_rooms=["room_1"],          width_in=72),
            Door(id="door_emergency", position=Point(x=820,y=0),    is_exit=True,  connects_rooms=["room_8"],          width_in=36),
            Door(id="door_rec",       position=Point(x=75,y=415),   is_exit=False, connects_rooms=["room_1","room_9"]),
            Door(id="door_off1",      position=Point(x=215,y=415),  is_exit=False, connects_rooms=["room_2","room_9"]),
            Door(id="door_off2",      position=Point(x=350,y=415),  is_exit=False, connects_rooms=["room_3","room_9"]),
            Door(id="door_conf1",     position=Point(x=520,y=415),  is_exit=False, connects_rooms=["room_4","room_9"]),
            Door(id="door_elec",      position=Point(x=680,y=415),  is_exit=False, connects_rooms=["room_5","room_9"]),
            Door(id="door_open",      position=Point(x=215,y=385),  is_exit=False, connects_rooms=["room_6","room_9"]),
            Door(id="door_kitch",     position=Point(x=690,y=385),  is_exit=False, connects_rooms=["room_8","room_9"]),
        ],
        existing_extinguishers=[
            ExistingExtinguisher(id="fe_1", position=Point(x=62, y=418), label="FE-1"),
        ],
        total_area_sqft=10750,
        extraction_confidence=0.91,
        extraction_notes="Mock data. Scale: 1\" = 24'-0\". Electrical room and kitchen flagged as hazardous."
    )


def get_mock_report(floor_plan: FloorPlan) -> ComplianceReport:
    violations = [
        Violation(rule_id="NFPA10-6.1.3", severity="critical",
            description="Conference Rm 2 (110) is ~148ft from nearest extinguisher (max 75ft). No coverage in north-east zone.",
            affected_area="Conference Rm 2 (110)", location=Point(x=525,y=200)),
        Violation(rule_id="NFPA10-6.1.3", severity="critical",
            description="Kitchen (111) is ~162ft from nearest extinguisher. Gas range present — Class K unit required.",
            affected_area="Kitchen (111)", location=Point(x=690,y=200)),
        Violation(rule_id="NFPA10-5.5", severity="critical",
            description="Electrical / Server room (105) is high-hazard. Nearest extinguisher is 124ft away (max 30ft for hazardous areas).",
            affected_area="Electrical / Server (105)", location=Point(x=680,y=700)),
        Violation(rule_id="NFPA10-6.1.1", severity="critical",
            description="Floor area ~10,750 sqft requires at least 4 extinguishers (3,000 sqft/unit). Only 1 identified.",
            affected_area="Entire floor"),
        Violation(rule_id="NFPA10-BEST-PRACTICE", severity="warning",
            description="Emergency exit (north wall) has no extinguisher within 30ft. Recommend unit at exit.",
            location=Point(x=820,y=25)),
        Violation(rule_id="NFPA101-7.1", severity="warning",
            description="Open Plan Office (109) has high occupancy. Single egress path identified — verify secondary exit.",
            affected_area="Open Plan Office (109)", location=Point(x=215,y=200)),
    ]
    recommendations = [
        ExtinguisherRecommendation(id="rec_1", position=Point(x=680,y=415),
            position_description="Corridor junction outside Electrical Room (105)",
            reason="Directly addresses the high-hazard electrical/server room. Covers east corridor, Conf Rm 1, and electrical room simultaneously.",
            covers_rooms=["Electrical / Server (105)","Conference Rm 1 (104)","Main Corridor (east)"],
            rating="4A:40B:C", priority="high"),
        ExtinguisherRecommendation(id="rec_2", position=Point(x=690,y=150),
            position_description="Kitchen (111) — near gas range, north wall",
            reason="Kitchen with gas range requires dedicated Class K extinguisher within 30ft. Also covers Conference Rm 2.",
            covers_rooms=["Kitchen (111)","Conference Rm 2 (110)"],
            rating="Class K + 2A:10B:C", priority="high"),
        ExtinguisherRecommendation(id="rec_3", position=Point(x=820,y=55),
            position_description="Near emergency exit, north wall",
            reason="Best practice: extinguisher within 30ft of each exit. Covers emergency exit and north end of open plan office.",
            covers_rooms=["Open Plan Office (109) — north end","Storage (112)"],
            rating="2A:10B:C", priority="medium"),
        ExtinguisherRecommendation(id="rec_4", position=Point(x=350,y=200),
            position_description="Open Plan Office (109) — center",
            reason="Largest space (~2,800 sqft) with high occupancy. Central placement ensures no desk is >75ft from coverage.",
            covers_rooms=["Open Plan Office (109)","Office 1 (102) — north approach"],
            rating="2A:10B:C", priority="medium"),
    ]
    return ComplianceReport(
        floor_plan=floor_plan, violations=violations, recommendations=recommendations,
        compliant_areas=["room_1","room_2","room_9"],
        uncovered_areas=["room_4","room_5","room_6","room_7","room_8"],
        overall_risk_level="critical",
        summary=(
            "This floor plan has critical fire safety deficiencies. "
            "Only 1 of the 4 required extinguishers is present, leaving the east half of the building — "
            "including a high-voltage electrical room and a gas kitchen — completely uncovered. "
            "4 extinguishers are recommended, with immediate priority on the electrical room and kitchen."
        ),
    )


def render_mock_annotated_image(img_bytes: bytes, report: ComplianceReport) -> str:
    """
    Draws compliance markers on the blueprint and appends a full-width
    legend panel below the image. Each legend item shows the actual symbol
    next to its label and description.
    """
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    W, H = img.size

    canvas = img.copy()
    draw = ImageDraw.Draw(canvas, "RGBA")

    fp = report.floor_plan

    def to_px(p: Point):
        return int(p.x / 1000 * W), int(p.y / 1000 * H)

    # ── Existing extinguishers ───────────────────────────────────
    for ext in fp.existing_extinguishers:
        px, py = to_px(ext.position)
        r = 16
        draw.ellipse([px-r,py-r,px+r,py+r], fill=(20,180,80,240), outline=(0,120,40), width=3)
        draw.ellipse([px-8,py-8,px+8,py+8], fill=(255,255,255,200))
        draw.text((px-5, py-7), "FE", fill=(20,140,60))

    # ── Violation markers ────────────────────────────────────────
    for v in report.violations:
        if not v.location:
            continue
        px, py = to_px(v.location)
        c = (220,30,30) if v.severity == "critical" else (245,158,11)
        r = 14
        draw.ellipse([px-r,py-r,px+r,py+r], fill=(*c,35), outline=(*c,210), width=3)
        draw.line([px-9,py-9,px+9,py+9], fill=c, width=3)
        draw.line([px-9,py+9,px+9,py-9], fill=c, width=3)

    # ── Recommended placements ───────────────────────────────────
    for rec in report.recommendations:
        px, py = to_px(rec.position)
        c = (255,80,0) if rec.priority == "high" else (245,158,11)
        r = 18
        draw.ellipse([px-r,py-r,px+r,py+r], fill=(*c,35), outline=(*c,230), width=3)
        draw.ellipse([px-7,py-7,px+7,py+7], fill=(*c,200))
        draw.text((px-4, py-6), "?", fill="white")

    # ── Exit doors ───────────────────────────────────────────────
    for door in fp.doors:
        if door.is_exit:
            px, py = to_px(door.position)
            draw.rectangle([px-16,py-9,px+16,py+9], fill=(30,100,220,200), outline=(10,60,180), width=2)
            draw.text((px-12, py-6), "EXIT", fill="white")

    # Legend is rendered as HTML in the frontend — nothing to draw here.

    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()