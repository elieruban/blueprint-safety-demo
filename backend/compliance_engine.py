"""
compliance_engine.py

Evaluates a FloorPlan against NFPA 10 rules.
Pure rule checking — no LLM involved here.
"""

import logging
import yaml
from pathlib import Path

from models import FloorPlan, Violation, Point
from geometry_engine import GeometryEngine

logger = logging.getLogger(__name__)

RULES_PATH = Path(__file__).parent / "nfpa10_rules.yaml"


def load_rules(path: Path = RULES_PATH) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


class ComplianceEngine:
    """
    Evaluates a floor plan against NFPA 10 fire extinguisher placement rules.
    All rule logic is explicit and traceable — no LLM reasoning here.
    """

    def __init__(self, rules: dict | None = None):
        self.rules = rules or load_rules()
        self.placement_rules = self.rules["ruleset"]["extinguisher_placement"] \
            if "extinguisher_placement" in self.rules.get("ruleset", {}) \
            else self.rules.get("extinguisher_placement", {})

        # Flatten rules for easier access
        raw = self.rules
        self.max_travel_dist = raw.get("extinguisher_placement", {}).get("max_travel_distance_ft", 75)
        self.max_travel_class_b = raw.get("extinguisher_placement", {}).get("max_travel_distance_class_b_ft", 50)
        self.max_area_light = raw.get("coverage", {}).get("max_area_per_unit_sqft_light", 3000)
        self.max_area_ordinary = raw.get("coverage", {}).get("max_area_per_unit_sqft_ordinary", 1500)
        self.hazardous_keywords = raw.get("hazardous_room_keywords", [])
        self.max_egress_travel = raw.get("egress", {}).get("max_travel_distance_to_exit_ft", 200)
        self.min_corridor_width = raw.get("egress", {}).get("min_corridor_width_in", 44)

    def evaluate(self, floor_plan: FloorPlan, geo: GeometryEngine) -> list[Violation]:
        """
        Run all compliance checks. Returns list of violations.
        """
        violations = []

        # Check 1: extinguisher coverage by travel distance
        violations.extend(self._check_travel_distance(floor_plan, geo))

        # Check 2: area coverage (sq ft per unit)
        violations.extend(self._check_area_coverage(floor_plan, geo))

        # Check 3: hazardous room proximity
        violations.extend(self._check_hazardous_rooms(floor_plan, geo))

        # Check 4: exit door coverage
        violations.extend(self._check_exit_coverage(floor_plan, geo))

        # Check 5: egress path to exits
        violations.extend(self._check_egress(floor_plan, geo))

        logger.info(f"Compliance check complete: {len(violations)} violations found")
        return violations

    def _check_travel_distance(
        self, fp: FloorPlan, geo: GeometryEngine
    ) -> list[Violation]:
        """NFPA 10 6.1.3: No point in a building more than 75ft from extinguisher."""
        violations = []

        all_ext_positions = [e.position for e in fp.existing_extinguishers]

        for room in fp.rooms:
            centroid = geo.get_room_centroid(room.id)
            if centroid is None:
                continue

            # Find nearest extinguisher
            nearest_dist = float("inf")
            for ext_pos in all_ext_positions:
                dist = geo.travel_distance_feet(centroid, ext_pos)
                nearest_dist = min(nearest_dist, dist)

            if not all_ext_positions:
                nearest_dist = float("inf")

            limit = (
                self.max_travel_class_b
                if room.is_hazardous
                else self.max_travel_dist
            )

            if nearest_dist > limit or not all_ext_positions:
                severity = "critical" if nearest_dist > limit * 1.5 else "warning"
                violations.append(
                    Violation(
                        rule_id="NFPA10-6.1.3",
                        severity=severity,
                        description=(
                            f"Room '{room.label}' is {nearest_dist:.0f}ft from nearest "
                            f"extinguisher (max {limit}ft). "
                            if all_ext_positions
                            else f"Room '{room.label}' has no extinguisher within {limit}ft."
                        ),
                        affected_area=room.label,
                        location=centroid,
                    )
                )

        return violations

    def _check_area_coverage(
        self, fp: FloorPlan, geo: GeometryEngine
    ) -> list[Violation]:
        """NFPA 10 6.1.1: One extinguisher per X sqft depending on hazard level."""
        violations = []

        total_area = geo.total_floor_area_sqft()
        num_extinguishers = len(fp.existing_extinguishers)

        if total_area == 0:
            return violations

        # Use light hazard as default for office/commercial
        required_units = max(1, int(total_area / self.max_area_light))

        if num_extinguishers < required_units:
            violations.append(
                Violation(
                    rule_id="NFPA10-6.1.1",
                    severity="critical",
                    description=(
                        f"Floor area {total_area:.0f} sqft requires at least "
                        f"{required_units} extinguisher(s). "
                        f"Only {num_extinguishers} identified."
                    ),
                    affected_area="Entire floor",
                )
            )

        return violations

    def _check_hazardous_rooms(
        self, fp: FloorPlan, geo: GeometryEngine
    ) -> list[Violation]:
        """NFPA 10: Extinguisher within 30ft of any hazardous area."""
        violations = []
        HAZARDOUS_MAX_DIST_FT = 30.0

        hazardous_rooms = [r for r in fp.rooms if r.is_hazardous]
        all_ext_positions = [e.position for e in fp.existing_extinguishers]

        for room in hazardous_rooms:
            centroid = geo.get_room_centroid(room.id)
            if centroid is None:
                continue

            if not all_ext_positions:
                violations.append(
                    Violation(
                        rule_id="NFPA10-5.5",
                        severity="critical",
                        description=(
                            f"Hazardous area '{room.label}' requires an extinguisher "
                            f"within {HAZARDOUS_MAX_DIST_FT}ft. None present."
                        ),
                        affected_area=room.label,
                        location=centroid,
                    )
                )
                continue

            nearest_dist = min(
                geo.travel_distance_feet(centroid, ep) for ep in all_ext_positions
            )

            if nearest_dist > HAZARDOUS_MAX_DIST_FT:
                violations.append(
                    Violation(
                        rule_id="NFPA10-5.5",
                        severity="critical",
                        description=(
                            f"Hazardous area '{room.label}' has nearest extinguisher "
                            f"at {nearest_dist:.0f}ft (max {HAZARDOUS_MAX_DIST_FT}ft)."
                        ),
                        affected_area=room.label,
                        location=centroid,
                    )
                )

        return violations

    def _check_exit_coverage(
        self, fp: FloorPlan, geo: GeometryEngine
    ) -> list[Violation]:
        """
        Best practice: extinguisher within 30ft of each exit door.
        Not a hard NFPA 10 mandate, but strongly recommended.
        """
        violations = []
        EXIT_PROXIMITY_FT = 30.0

        exit_doors = [d for d in fp.doors if d.is_exit]
        all_ext_positions = [e.position for e in fp.existing_extinguishers]

        for door in exit_doors:
            if not all_ext_positions:
                violations.append(
                    Violation(
                        rule_id="NFPA10-BEST-PRACTICE",
                        severity="warning",
                        description=f"Exit door '{door.id}' has no extinguisher nearby (recommend within {EXIT_PROXIMITY_FT}ft).",
                        location=door.position,
                    )
                )
                continue

            nearest_dist = min(
                geo.travel_distance_feet(door.position, ep)
                for ep in all_ext_positions
            )

            if nearest_dist > EXIT_PROXIMITY_FT:
                violations.append(
                    Violation(
                        rule_id="NFPA10-BEST-PRACTICE",
                        severity="warning",
                        description=(
                            f"Exit door has nearest extinguisher at {nearest_dist:.0f}ft "
                            f"(recommend within {EXIT_PROXIMITY_FT}ft)."
                        ),
                        location=door.position,
                    )
                )

        return violations

    def _check_egress(
        self, fp: FloorPlan, geo: GeometryEngine
    ) -> list[Violation]:
        """NFPA 101: Check that each room has a connected path to an exit."""
        violations = []

        exit_doors = [d for d in fp.doors if d.is_exit]
        if not exit_doors:
            violations.append(
                Violation(
                    rule_id="NFPA101-7.1",
                    severity="critical",
                    description="No exit doors identified in the floor plan.",
                    affected_area="Entire floor",
                )
            )
            return violations

        # Check connectivity: each room should have path to at least one exit
        for room in fp.rooms:
            if room.room_type in ("corridor",):
                continue  # corridors are the path, not the destination

            has_exit_path = False
            for door in exit_doors:
                # Check if room connects to exit via doors
                for d in fp.doors:
                    if room.id in d.connects_rooms:
                        has_exit_path = True
                        break
                if has_exit_path:
                    break

            if not has_exit_path and len(fp.doors) > 0:
                violations.append(
                    Violation(
                        rule_id="NFPA101-7.1",
                        severity="warning",
                        description=(
                            f"Room '{room.label}' may not have a clear egress path to an exit. "
                            "Verify door connections."
                        ),
                        affected_area=room.label,
                        location=geo.get_room_centroid(room.id),
                    )
                )

        return violations
