# """
# main.py — FastAPI backend for Blueprint Safety Demo

# Endpoints:
#   POST /analyze   — upload PDF, run full pipeline, return ComplianceReport + annotated image
#   GET  /health    — health check
# """

# import base64
# import io
# import logging
# import os
# from pathlib import Path

# from dotenv import load_dotenv
# from fastapi import FastAPI, File, UploadFile, HTTPException
# from fastapi.middleware.cors import CORSMiddleware
# from fastapi.responses import JSONResponse
# from openai import OpenAI
# from PIL import Image, ImageDraw, ImageFont

# from blueprint_extractor import extract_floor_plan
# from compliance_engine import ComplianceEngine, load_rules
# from geometry_engine import GeometryEngine
# from models import ComplianceReport, Point
# from recommendation_agent import generate_recommendations

# load_dotenv()
# logging.basicConfig(level=logging.INFO)
# logger = logging.getLogger(__name__)

# app = FastAPI(
#     title="Blueprint Safety Compliance API",
#     description="AI-powered fire safety advisory analysis for building blueprints.",
#     version="1.0.0",
# )

# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["*"],  # tighten for production
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

# # Initialize once at startup
# _openai_client: OpenAI | None = None
# _compliance_engine: ComplianceEngine | None = None


# def get_openai_client() -> OpenAI:
#     global _openai_client
#     if _openai_client is None:
#         api_key = os.getenv("OPENAI_API_KEY")
#         if not api_key:
#             raise ValueError("OPENAI_API_KEY environment variable not set")
#         _openai_client = OpenAI(api_key=api_key)
#     return _openai_client


# def get_compliance_engine() -> ComplianceEngine:
#     global _compliance_engine
#     if _compliance_engine is None:
#         rules = load_rules()
#         _compliance_engine = ComplianceEngine(rules)
#     return _compliance_engine


# # ── Annotation colors ────────────────────────────────────────────────────────
# COLORS = {
#     "extinguisher_existing": (0, 180, 80),     # green
#     "extinguisher_recommended": (255, 80, 0),  # orange-red
#     "violation_critical": (220, 30, 30),       # red
#     "violation_warning": (255, 160, 0),        # amber
#     "exit_door": (0, 120, 255),                # blue
#     "hazardous_room": (255, 100, 0),           # orange
# }

# ICON_RADIUS = 12


# def annotate_floor_plan(
#     img_bytes: bytes,
#     report: ComplianceReport,
# ) -> str:
#     """
#     Draw extinguisher positions and violation markers on the blueprint image.
#     Returns base64-encoded PNG.
#     """
#     img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
#     draw = ImageDraw.Draw(img, "RGBA")

#     w, h = img.size
#     fp = report.floor_plan

#     def coord_to_px(point: Point) -> tuple[int, int]:
#         """Convert normalized 0-1000 coords to pixel coords."""
#         px = int((point.x / 1000) * w)
#         py = int((point.y / 1000) * h)
#         return px, py

#     # Draw hazardous room outlines
#     for room in fp.rooms:
#         if room.is_hazardous and len(room.polygon) >= 3:
#             poly_px = [coord_to_px(p) for p in room.polygon]
#             draw.polygon(poly_px, fill=(255, 100, 0, 40), outline=(255, 100, 0, 180))

#     # Draw exit doors
#     for door in fp.doors:
#         if door.is_exit:
#             px, py = coord_to_px(door.position)
#             r = ICON_RADIUS
#             draw.rectangle(
#                 [px - r, py - r, px + r, py + r],
#                 fill=(0, 120, 255, 180),
#                 outline=(0, 80, 200),
#             )
#             draw.text((px - 6, py - 6), "EXIT", fill="white")

#     # Draw existing extinguishers
#     for ext in fp.existing_extinguishers:
#         px, py = coord_to_px(ext.position)
#         r = ICON_RADIUS
#         draw.ellipse(
#             [px - r, py - r, px + r, py + r],
#             fill=(*COLORS["extinguisher_existing"], 220),
#             outline=(0, 100, 40),
#             width=2,
#         )
#         draw.text((px - 5, py - 7), "🧯", fill="white")

#     # Draw violation markers
#     for v in report.violations:
#         if v.location:
#             px, py = coord_to_px(v.location)
#             color = (
#                 COLORS["violation_critical"]
#                 if v.severity == "critical"
#                 else COLORS["violation_warning"]
#             )
#             r = ICON_RADIUS - 2
#             # X marker for violations
#             draw.line([px - r, py - r, px + r, py + r], fill=color, width=3)
#             draw.line([px - r, py + r, px + r, py - r], fill=color, width=3)
#             draw.ellipse([px - r, py - r, px + r, py + r], outline=color, width=2)

#     # Draw recommended extinguisher positions
#     for rec in report.recommendations:
#         px, py = coord_to_px(rec.position)
#         r = ICON_RADIUS + 3
#         priority_color = (
#             (220, 30, 30) if rec.priority == "high"
#             else (255, 140, 0) if rec.priority == "medium"
#             else (100, 160, 100)
#         )
#         # Dashed-style circle (draw arc segments)
#         draw.ellipse(
#             [px - r, py - r, px + r, py + r],
#             fill=(*priority_color, 60),
#             outline=(*priority_color, 230),
#             width=3,
#         )
#         draw.text((px - 5, py - 8), "🧯?", fill="white")

#     # Legend
#     legend_x, legend_y = 10, h - 120
#     draw.rectangle([legend_x, legend_y, legend_x + 220, h - 10],
#                    fill=(0, 0, 0, 160))
#     items = [
#         ("🟢 Existing extinguisher", (0, 180, 80)),
#         ("🔴 Recommended placement", (220, 60, 60)),
#         ("🔵 Exit door", (0, 120, 255)),
#         ("⚠ Violation marker", (255, 160, 0)),
#     ]
#     for i, (label, color) in enumerate(items):
#         draw.text(
#             (legend_x + 8, legend_y + 8 + i * 26),
#             label,
#             fill=(*color, 255),
#         )

#     # Encode to base64
#     buf = io.BytesIO()
#     img.save(buf, format="PNG")
#     return base64.b64encode(buf.getvalue()).decode("utf-8")


# @app.get("/health")
# def health():
#     return {"status": "ok", "version": "1.0.0"}


# @app.post("/analyze")
# async def analyze_blueprint(file: UploadFile = File(...)):
#     """
#     Full pipeline:
#     1. Receive PDF upload
#     2. Extract floor plan via GPT-4o vision
#     3. Run geometry engine
#     4. Evaluate compliance rules
#     5. Generate recommendations via GPT-4o reasoning
#     6. Annotate floor plan image
#     7. Return full report + annotated image
#     """
#     if not file.filename.lower().endswith(".pdf"):
#         raise HTTPException(status_code=400, detail="Only PDF files are supported")

#     # Save upload to temp file
#     pdf_bytes = await file.read()
#     tmp_path = Path(f"/tmp/{file.filename}")
#     tmp_path.write_bytes(pdf_bytes)

#     try:
#         client = get_openai_client()
#         compliance_engine = get_compliance_engine()

#         logger.info(f"Starting analysis for {file.filename} ({len(pdf_bytes)/1024:.1f}KB)")

#         # Step 1: Extract floor plan
#         floor_plan, img_bytes = extract_floor_plan(tmp_path, client, page_num=0)

#         # Step 2: Build geometry engine
#         geo = GeometryEngine(floor_plan)

#         # Step 3: Evaluate compliance
#         violations = compliance_engine.evaluate(floor_plan, geo)

#         # Step 4: Suggest positions via geometry
#         suggested_positions = geo.suggest_extinguisher_positions(
#             max_travel_distance_ft=75.0,
#             coverage_area_sqft=3000.0,
#         )

#         # Step 5: Coverage analysis
#         all_positions = (
#             [e.position for e in floor_plan.existing_extinguishers]
#             + suggested_positions
#         )
#         covered, uncovered = geo.find_uncovered_rooms(all_positions)

#         # Step 6: Generate LLM recommendations
#         report = generate_recommendations(
#             floor_plan=floor_plan,
#             violations=violations,
#             suggested_positions=suggested_positions,
#             geo=geo,
#             compliant_rooms=covered,
#             uncovered_rooms=uncovered,
#             client=client,
#         )

#         # Step 7: Annotate image
#         annotated_b64 = annotate_floor_plan(img_bytes, report)

#         # Serialize report + image
#         response_data = {
#             "report": report.model_dump(),
#             "annotated_image_b64": annotated_b64,
#             "original_image_b64": base64.b64encode(img_bytes).decode("utf-8"),
#         }

#         logger.info(
#             f"Analysis complete. "
#             f"{len(violations)} violations, {len(report.recommendations)} recommendations. "
#             f"Risk: {report.overall_risk_level}"
#         )

#         return JSONResponse(content=response_data)

#     except ValueError as e:
#         raise HTTPException(status_code=422, detail=str(e))
#     except Exception as e:
#         logger.exception(f"Analysis failed: {e}")
#         raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")
#     finally:
#         tmp_path.unlink(missing_ok=True)

"""
main.py — FastAPI backend for Blueprint Safety Demo

Endpoints:
  POST /analyze   — upload PDF, run full pipeline, return ComplianceReport + annotated image
  GET  /health    — health check
"""

import base64
import io
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from openai import OpenAI
from PIL import Image, ImageDraw, ImageFont

from blueprint_extractor import extract_floor_plan
from compliance_engine import ComplianceEngine, load_rules
from geometry_engine import GeometryEngine
from models import ComplianceReport, Point
from recommendation_agent import generate_recommendations

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Set to True to skip all OpenAI API calls and return realistic fake data
MOCK_MODE = os.getenv("MOCK_MODE", "true").lower() == "true"

app = FastAPI(
    title="Blueprint Safety Compliance API",
    description="AI-powered fire safety advisory analysis for building blueprints.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten for production
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize once at startup
_openai_client: OpenAI | None = None
_compliance_engine: ComplianceEngine | None = None


def get_openai_client() -> OpenAI:
    global _openai_client
    if _openai_client is None:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY environment variable not set")
        _openai_client = OpenAI(api_key=api_key)
    return _openai_client


def get_compliance_engine() -> ComplianceEngine:
    global _compliance_engine
    if _compliance_engine is None:
        rules = load_rules()
        _compliance_engine = ComplianceEngine(rules)
    return _compliance_engine


# ── Annotation colors ────────────────────────────────────────────────────────
COLORS = {
    "extinguisher_existing": (0, 180, 80),     # green
    "extinguisher_recommended": (255, 80, 0),  # orange-red
    "violation_critical": (220, 30, 30),       # red
    "violation_warning": (255, 160, 0),        # amber
    "exit_door": (0, 120, 255),                # blue
    "hazardous_room": (255, 100, 0),           # orange
}

ICON_RADIUS = 12


def annotate_floor_plan(
    img_bytes: bytes,
    report: ComplianceReport,
) -> str:
    """
    Draw extinguisher positions and violation markers on the blueprint image.
    Returns base64-encoded PNG.
    """
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    draw = ImageDraw.Draw(img, "RGBA")

    w, h = img.size
    fp = report.floor_plan

    def coord_to_px(point: Point) -> tuple[int, int]:
        """Convert normalized 0-1000 coords to pixel coords."""
        px = int((point.x / 1000) * w)
        py = int((point.y / 1000) * h)
        return px, py

    # Draw hazardous room outlines
    for room in fp.rooms:
        if room.is_hazardous and len(room.polygon) >= 3:
            poly_px = [coord_to_px(p) for p in room.polygon]
            draw.polygon(poly_px, fill=(255, 100, 0, 40), outline=(255, 100, 0, 180))

    # Draw exit doors
    for door in fp.doors:
        if door.is_exit:
            px, py = coord_to_px(door.position)
            r = ICON_RADIUS
            draw.rectangle(
                [px - r, py - r, px + r, py + r],
                fill=(0, 120, 255, 180),
                outline=(0, 80, 200),
            )
            draw.text((px - 6, py - 6), "EXIT", fill="white")

    # Draw existing extinguishers
    for ext in fp.existing_extinguishers:
        px, py = coord_to_px(ext.position)
        r = ICON_RADIUS
        draw.ellipse(
            [px - r, py - r, px + r, py + r],
            fill=(*COLORS["extinguisher_existing"], 220),
            outline=(0, 100, 40),
            width=2,
        )
        draw.text((px - 5, py - 7), "🧯", fill="white")

    # Draw violation markers
    for v in report.violations:
        if v.location:
            px, py = coord_to_px(v.location)
            color = (
                COLORS["violation_critical"]
                if v.severity == "critical"
                else COLORS["violation_warning"]
            )
            r = ICON_RADIUS - 2
            # X marker for violations
            draw.line([px - r, py - r, px + r, py + r], fill=color, width=3)
            draw.line([px - r, py + r, px + r, py - r], fill=color, width=3)
            draw.ellipse([px - r, py - r, px + r, py + r], outline=color, width=2)

    # Draw recommended extinguisher positions
    for rec in report.recommendations:
        px, py = coord_to_px(rec.position)
        r = ICON_RADIUS + 3
        priority_color = (
            (220, 30, 30) if rec.priority == "high"
            else (255, 140, 0) if rec.priority == "medium"
            else (100, 160, 100)
        )
        # Dashed-style circle (draw arc segments)
        draw.ellipse(
            [px - r, py - r, px + r, py + r],
            fill=(*priority_color, 60),
            outline=(*priority_color, 230),
            width=3,
        )
        draw.text((px - 5, py - 8), "🧯?", fill="white")

    # Legend
    legend_x, legend_y = 10, h - 120
    draw.rectangle([legend_x, legend_y, legend_x + 220, h - 10],
                   fill=(0, 0, 0, 160))
    items = [
        ("🟢 Existing extinguisher", (0, 180, 80)),
        ("🔴 Recommended placement", (220, 60, 60)),
        ("🔵 Exit door", (0, 120, 255)),
        ("⚠ Violation marker", (255, 160, 0)),
    ]
    for i, (label, color) in enumerate(items):
        draw.text(
            (legend_x + 8, legend_y + 8 + i * 26),
            label,
            fill=(*color, 255),
        )

    # Encode to base64
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("utf-8")


@app.get("/health")
def health():
    return {"status": "ok", "version": "1.0.0"}


@app.post("/analyze")
async def analyze_blueprint(file: UploadFile = File(...)):
    """
    Full pipeline:
    1. Receive PDF upload
    2. Extract floor plan via GPT-4o vision
    3. Run geometry engine
    4. Evaluate compliance rules
    5. Generate recommendations via GPT-4o reasoning
    6. Annotate floor plan image
    7. Return full report + annotated image
    """
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    # Save upload to temp file
    pdf_bytes = await file.read()
    tmp_path = Path(f"/tmp/{file.filename}")
    tmp_path.write_bytes(pdf_bytes)

    try:
        logger.info(f"Starting analysis for {file.filename} | mock={MOCK_MODE}")

        from blueprint_extractor import pdf_page_to_image
        img_bytes, _, _ = pdf_page_to_image(tmp_path, page_num=0)

        if MOCK_MODE:
            from mock_analysis import get_mock_floor_plan, get_mock_report, render_mock_annotated_image
            floor_plan = get_mock_floor_plan()
            report = get_mock_report(floor_plan)
            annotated_b64 = render_mock_annotated_image(img_bytes, report)
            logger.info("Mock mode: no API calls made")
        else:
            client = get_openai_client()
            compliance_engine = get_compliance_engine()
            floor_plan, img_bytes = extract_floor_plan(tmp_path, client, page_num=0)
            geo = GeometryEngine(floor_plan)
            violations = compliance_engine.evaluate(floor_plan, geo)
            suggested_positions = geo.suggest_extinguisher_positions(75.0, 3000.0)
            all_positions = [e.position for e in floor_plan.existing_extinguishers] + suggested_positions
            covered, uncovered = geo.find_uncovered_rooms(all_positions)
            report = generate_recommendations(
                floor_plan=floor_plan, violations=violations,
                suggested_positions=suggested_positions, geo=geo,
                compliant_rooms=covered, uncovered_rooms=uncovered, client=client,
            )
            annotated_b64 = annotate_floor_plan(img_bytes, report)

        response_data = {
            "report": report.model_dump(),
            "annotated_image_b64": annotated_b64,
            "original_image_b64": base64.b64encode(img_bytes).decode("utf-8"),
        }
        logger.info(f"Analysis complete. Risk: {report.overall_risk_level}")
        return JSONResponse(content=response_data)

    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.exception(f"Analysis failed: {e}")
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")
    finally:
        tmp_path.unlink(missing_ok=True)
