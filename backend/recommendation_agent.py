"""
recommendation_agent.py

GPT-4o reasoning layer that takes structured compliance violations
and geometry suggestions, and produces human-readable recommendations.

The LLM gets clean structured input — it does reasoning, not math.
"""

import json
import logging
from openai import OpenAI

from models import (
    FloorPlan, Violation, ExtinguisherRecommendation,
    ComplianceReport, Point
)
from geometry_engine import GeometryEngine

logger = logging.getLogger(__name__)

RECOMMENDATION_SYSTEM_PROMPT = """You are a certified fire safety advisor reviewing an AI-generated blueprint analysis.

You will receive:
1. Floor plan summary (rooms, hazards, exits)
2. Compliance violations found by rule engine
3. Suggested extinguisher positions from geometry engine

Your job:
- Write clear, actionable placement recommendations in plain English
- Explain WHY each position is recommended
- Identify which rooms each unit covers
- Assign priority (high/medium/low) based on hazard proximity and violation severity
- Write a 2-3 sentence executive summary
- Determine overall risk level: low / medium / high / critical

IMPORTANT: You are providing ADVISORY guidance only. Always be clear this is not a certified inspection.

Respond ONLY with valid JSON — no markdown:
{
  "recommendations": [
    {
      "id": "rec_1",
      "position": {"x": <float>, "y": <float>},
      "position_description": "<plain language location>",
      "reason": "<why this location>",
      "covers_rooms": ["<room_label>", ...],
      "rating": "2A:10B:C",
      "priority": "high|medium|low"
    }
  ],
  "overall_risk_level": "low|medium|high|critical",
  "summary": "<2-3 sentences plain language>"
}"""


def build_context_payload(
    floor_plan: FloorPlan,
    violations: list[Violation],
    suggested_positions: list[Point],
    geo: GeometryEngine,
) -> str:
    """Build a compact JSON context for the recommendation agent."""

    rooms_summary = [
        {
            "id": r.id,
            "label": r.label,
            "type": r.room_type,
            "is_hazardous": r.is_hazardous,
            "area_sqft": round(geo.get_room_area_sqft(r), 0),
        }
        for r in floor_plan.rooms
    ]

    exits = [
        {"id": d.id, "position": {"x": round(d.position.x, 1), "y": round(d.position.y, 1)}}
        for d in floor_plan.doors
        if d.is_exit
    ]

    existing_exts = [
        {"id": e.id, "position": {"x": round(e.position.x, 1), "y": round(e.position.y, 1)}}
        for e in floor_plan.existing_extinguishers
    ]

    violations_summary = [
        {
            "rule": v.rule_id,
            "severity": v.severity,
            "description": v.description,
            "area": v.affected_area,
        }
        for v in violations
    ]

    suggested_summary = [
        {"x": round(p.x, 1), "y": round(p.y, 1)}
        for p in suggested_positions
    ]

    payload = {
        "floor_plan": {
            "total_area_sqft": round(geo.total_floor_area_sqft(), 0),
            "rooms": rooms_summary,
            "exits": exits,
            "existing_extinguishers": existing_exts,
            "extraction_confidence": floor_plan.extraction_confidence,
            "extraction_notes": floor_plan.extraction_notes,
        },
        "violations": violations_summary,
        "suggested_extinguisher_positions": suggested_summary,
        "scale_ft_per_coord_unit": floor_plan.scale_ft_per_unit,
    }

    return json.dumps(payload, indent=2)


def generate_recommendations(
    floor_plan: FloorPlan,
    violations: list[Violation],
    suggested_positions: list[Point],
    geo: GeometryEngine,
    compliant_rooms: list[str],
    uncovered_rooms: list[str],
    client: OpenAI,
) -> ComplianceReport:
    """
    Call GPT-4o with structured compliance data to generate
    human-readable recommendations and overall risk assessment.
    """

    context = build_context_payload(floor_plan, violations, suggested_positions, geo)

    logger.info("Calling GPT-4o recommendation agent...")

    response = client.chat.completions.create(
        model="gpt-4o",
        max_tokens=2000,
        messages=[
            {"role": "system", "content": RECOMMENDATION_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Analyze this fire safety compliance data and provide "
                    f"placement recommendations:\n\n{context}"
                ),
            },
        ],
    )

    raw = response.choices[0].message.content.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse recommendation response: {e}")
        # Fallback: build basic recommendations from geometry suggestions
        data = _fallback_recommendations(suggested_positions, violations)

    recommendations = [
        ExtinguisherRecommendation(
            id=r["id"],
            position=Point(x=r["position"]["x"], y=r["position"]["y"]),
            position_description=r["position_description"],
            reason=r["reason"],
            covers_rooms=r.get("covers_rooms", []),
            rating=r.get("rating", "2A:10B:C"),
            priority=r.get("priority", "medium"),
        )
        for r in data.get("recommendations", [])
    ]

    report = ComplianceReport(
        floor_plan=floor_plan,
        violations=violations,
        recommendations=recommendations,
        compliant_areas=compliant_rooms,
        uncovered_areas=uncovered_rooms,
        overall_risk_level=data.get("overall_risk_level", "medium"),
        summary=data.get("summary", "Analysis complete. Review recommendations above."),
    )

    logger.info(
        f"Generated {len(recommendations)} recommendations. "
        f"Risk level: {report.overall_risk_level}"
    )

    return report


def _fallback_recommendations(
    suggested_positions: list[Point],
    violations: list[Violation],
) -> dict:
    """Minimal fallback if GPT-4o fails to parse."""
    return {
        "recommendations": [
            {
                "id": f"rec_{i+1}",
                "position": {"x": p.x, "y": p.y},
                "position_description": f"Suggested position {i+1}",
                "reason": "Identified by geometric coverage analysis",
                "covers_rooms": [],
                "rating": "2A:10B:C",
                "priority": "high" if i == 0 else "medium",
            }
            for i, p in enumerate(suggested_positions)
        ],
        "overall_risk_level": "high" if any(v.severity == "critical" for v in violations) else "medium",
        "summary": f"Analysis identified {len(violations)} compliance issues. {len(suggested_positions)} extinguisher positions recommended.",
    }
