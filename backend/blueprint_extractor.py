"""
blueprint_extractor.py

Converts a PDF blueprint page to a structured FloorPlan using GPT-4o vision.
Key principle: LLM identifies and labels elements, code handles coordinates.
"""

import base64
import json
import logging
from pathlib import Path

import fitz  # pymupdf
from openai import OpenAI
from PIL import Image
import io

from models import FloorPlan, Room, Door, Point, HazardLevel, ExistingExtinguisher

logger = logging.getLogger(__name__)

# Render PDF at high resolution for vision accuracy
PDF_DPI = 200
# Normalize all coords to this grid for consistent downstream geometry
COORD_SCALE = 1000


EXTRACTION_SYSTEM_PROMPT = """You are an expert architectural plan reader specializing in fire safety analysis.
Your job is to analyze floor plan images and extract structured spatial data.

Extract the following with high precision:
1. All rooms/spaces with their labels, approximate boundaries as polygon vertices, and room types
2. All doors (location, whether they are exit doors to outside)
3. Any existing fire extinguishers if visible
4. The scale of the drawing if indicated (e.g. "1 inch = 20 feet")
5. Total approximate floor area

COORDINATE SYSTEM:
- The image is normalized to a 1000x1000 grid
- x=0 is left edge, x=1000 is right edge
- y=0 is top edge, y=1000 is bottom edge
- Provide all positions as {x: float, y: float} objects in this coordinate system

ROOM TYPES to use: office, corridor, lobby, kitchen, bathroom, stairwell, 
electrical, mechanical, storage, conference, server_room, utility, open_plan, unknown

IMPORTANT RULES:
- Be conservative: if you can't clearly identify something, mark it as unknown
- For room polygons, provide at least 4 vertices (rectangles) or more for complex shapes
- Mark any room containing cooking equipment, electrical panels, or fuel storage as is_hazardous: true
- Estimate area_sqft based on visible dimensions or proportional estimates
- Report your confidence from 0.0 to 1.0 and note any ambiguities

Respond ONLY with valid JSON matching this exact schema - no markdown, no explanation:
{
  "scale_ft_per_unit": <float, feet per coordinate unit. If unknown, estimate from typical room sizes>,
  "rooms": [
    {
      "id": "room_1",
      "label": "<visible label or best description>",
      "room_type": "<type>",
      "polygon": [{"x": <float>, "y": <float>}, ...],
      "area_sqft": <float or null>,
      "hazard_level": "light|ordinary|extra|unknown",
      "is_hazardous": <bool>
    }
  ],
  "doors": [
    {
      "id": "door_1",
      "position": {"x": <float>, "y": <float>},
      "connects_rooms": ["room_id_1", "room_id_2"],
      "is_exit": <bool>,
      "width_in": <float or null>
    }
  ],
  "existing_extinguishers": [
    {
      "id": "ext_1",
      "position": {"x": <float>, "y": <float>},
      "label": "<label if visible or null>"
    }
  ],
  "total_area_sqft": <float or null>,
  "extraction_confidence": <0.0-1.0>,
  "extraction_notes": "<any ambiguities, assumptions, or warnings>"
}"""


def pdf_page_to_image(pdf_path: str | Path, page_num: int = 0) -> tuple[bytes, int, int]:
    """
    Render a PDF page to a high-res PNG image.
    Returns (image_bytes, width_px, height_px).
    """
    doc = fitz.open(str(pdf_path))
    page = doc[page_num]

    mat = fitz.Matrix(PDF_DPI / 72, PDF_DPI / 72)
    pix = page.get_pixmap(matrix=mat, alpha=False)

    img_bytes = pix.tobytes("png")
    doc.close()

    return img_bytes, pix.width, pix.height


def image_to_base64(img_bytes: bytes) -> str:
    return base64.b64encode(img_bytes).decode("utf-8")


def extract_floor_plan(
    pdf_path: str | Path,
    client: OpenAI,
    page_num: int = 0,
) -> FloorPlan:
    """
    Main extraction pipeline:
    1. Render PDF page to image
    2. Send to GPT-4o vision with structured extraction prompt
    3. Parse response into FloorPlan model
    4. Add image dimensions for downstream coordinate normalization
    """
    logger.info(f"Extracting floor plan from {pdf_path}, page {page_num}")

    # Step 1: render PDF to image
    img_bytes, width_px, height_px = pdf_page_to_image(pdf_path, page_num)
    logger.info(f"Rendered PDF at {width_px}x{height_px}px")

    # Step 2: send to GPT-4o vision
    b64_image = image_to_base64(img_bytes)

    response = client.chat.completions.create(
        model="gpt-4o",
        max_tokens=4096,
        messages=[
            {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{b64_image}",
                            "detail": "high",  # use high detail for blueprints
                        },
                    },
                    {
                        "type": "text",
                        "text": "Extract the complete floor plan structure from this blueprint. Focus on accuracy of room boundaries, door positions, and exit locations.",
                    },
                ],
            },
        ],
    )

    raw = response.choices[0].message.content
    logger.debug(f"GPT-4o raw response: {raw[:500]}...")

    # Step 3: parse JSON response
    # Strip any accidental markdown fences
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse GPT-4o response as JSON: {e}")
        logger.error(f"Raw response: {raw}")
        raise ValueError(f"GPT-4o returned invalid JSON: {e}") from e

    # Step 4: build FloorPlan model
    rooms = [
        Room(
            id=r["id"],
            label=r["label"],
            room_type=r["room_type"],
            polygon=[Point(x=p["x"], y=p["y"]) for p in r["polygon"]],
            area_sqft=r.get("area_sqft"),
            hazard_level=HazardLevel(r.get("hazard_level", "unknown")),
            is_hazardous=r.get("is_hazardous", False),
        )
        for r in data.get("rooms", [])
    ]

    doors = [
        Door(
            id=d["id"],
            position=Point(x=d["position"]["x"], y=d["position"]["y"]),
            connects_rooms=d.get("connects_rooms", []),
            is_exit=d.get("is_exit", False),
            width_in=d.get("width_in"),
        )
        for d in data.get("doors", [])
    ]

    existing_exts = [
        ExistingExtinguisher(
            id=e["id"],
            position=Point(x=e["position"]["x"], y=e["position"]["y"]),
            label=e.get("label"),
        )
        for e in data.get("existing_extinguishers", [])
    ]

    floor_plan = FloorPlan(
        scale_ft_per_unit=data.get("scale_ft_per_unit", 0.1),
        image_width_px=width_px,
        image_height_px=height_px,
        rooms=rooms,
        doors=doors,
        existing_extinguishers=existing_exts,
        total_area_sqft=data.get("total_area_sqft"),
        extraction_confidence=data.get("extraction_confidence", 0.0),
        extraction_notes=data.get("extraction_notes", ""),
    )

    logger.info(
        f"Extracted {len(rooms)} rooms, {len(doors)} doors, "
        f"{len(existing_exts)} existing extinguishers. "
        f"Confidence: {floor_plan.extraction_confidence:.2f}"
    )

    return floor_plan, img_bytes



