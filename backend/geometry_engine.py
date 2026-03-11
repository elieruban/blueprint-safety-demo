"""
geometry_engine.py

All spatial computations using shapely.
LLM gives us the layout — we do the math.

Coordinates are on a 0-1000 normalized grid.
Distances in real feet via scale_ft_per_unit conversion.
"""

import logging
from typing import Optional
import networkx as nx
from shapely.geometry import Point as ShapelyPoint, Polygon, LineString, MultiPolygon
from shapely.ops import unary_union

from models import FloorPlan, Room, Door, Point

logger = logging.getLogger(__name__)


def to_shapely_polygon(room: Room) -> Optional[Polygon]:
    """Convert a Room's polygon points to a Shapely Polygon."""
    if len(room.polygon) < 3:
        logger.warning(f"Room {room.id} has fewer than 3 vertices, skipping")
        return None
    coords = [(p.x, p.y) for p in room.polygon]
    try:
        poly = Polygon(coords)
        if not poly.is_valid:
            poly = poly.buffer(0)  # attempt auto-repair
        return poly
    except Exception as e:
        logger.warning(f"Could not create polygon for room {room.id}: {e}")
        return None


def to_shapely_point(p: Point) -> ShapelyPoint:
    return ShapelyPoint(p.x, p.y)


def coord_distance_to_feet(dist_units: float, scale: float) -> float:
    """Convert coordinate distance to real feet."""
    return dist_units * scale


def feet_to_coord_distance(feet: float, scale: float) -> float:
    """Convert real feet to coordinate units."""
    return feet / scale


class GeometryEngine:
    """
    Handles all spatial computations for compliance analysis.
    Operates on normalized 0-1000 coordinate space.
    """

    def __init__(self, floor_plan: FloorPlan):
        self.fp = floor_plan
        self.scale = floor_plan.scale_ft_per_unit

        # Build shapely geometries once
        self.room_polygons: dict[str, Polygon] = {}
        for room in floor_plan.rooms:
            poly = to_shapely_polygon(room)
            if poly:
                self.room_polygons[room.id] = poly

        # Build room lookup
        self.room_by_id: dict[str, Room] = {r.id: r for r in floor_plan.rooms}

        # Build navigation graph for travel distance calculation
        self._nav_graph = self._build_navigation_graph()

        logger.info(
            f"GeometryEngine initialized: {len(self.room_polygons)} rooms, "
            f"scale={self.scale:.4f} ft/unit"
        )

    def _build_navigation_graph(self) -> nx.Graph:
        """
        Build a graph where nodes are room centroids and doors,
        edges are walkable connections with real-foot weights.
        Used for travel distance calculation via shortest path.
        """
        G = nx.Graph()

        # Add room centroid nodes
        for room_id, poly in self.room_polygons.items():
            cx, cy = poly.centroid.x, poly.centroid.y
            G.add_node(f"room_{room_id}", x=cx, y=cy, node_type="room", room_id=room_id)

        # Add door nodes and edges
        for door in self.fp.doors:
            door_node = f"door_{door.id}"
            G.add_node(door_node, x=door.position.x, y=door.position.y,
                       node_type="door", is_exit=door.is_exit)

            # Connect door to adjacent rooms
            for room_id in door.connects_rooms:
                if room_id in self.room_polygons:
                    room_node = f"room_{room_id}"
                    room_poly = self.room_polygons[room_id]
                    door_pt = ShapelyPoint(door.position.x, door.position.y)

                    # Distance from room centroid to door
                    dist_units = room_poly.centroid.distance(door_pt)
                    dist_feet = coord_distance_to_feet(dist_units, self.scale)

                    G.add_edge(room_node, door_node, weight=dist_feet)

        # Connect adjacent rooms through shared doors
        for door in self.fp.doors:
            if len(door.connects_rooms) == 2:
                r1, r2 = door.connects_rooms[0], door.connects_rooms[1]
                door_node = f"door_{door.id}"
                if G.has_node(f"room_{r1}") and G.has_node(f"room_{r2}"):
                    # Zero-cost through door (already counted in room→door edges)
                    G.add_edge(door_node, f"room_{r2}", weight=0)
                    G.add_edge(door_node, f"room_{r1}", weight=0)

        return G

    def travel_distance_feet(self, from_point: Point, to_point: Point) -> float:
        """
        Euclidean distance in feet between two coordinate points.
        NOTE: For simple single-floor plans this is acceptable.
        For corridor-constrained paths, use graph_travel_distance_feet.
        """
        dx = from_point.x - to_point.x
        dy = from_point.y - to_point.y
        dist_units = (dx**2 + dy**2) ** 0.5
        return coord_distance_to_feet(dist_units, self.scale)

    def graph_travel_distance_feet(
        self, from_room_id: str, to_room_id: str
    ) -> Optional[float]:
        """
        Travel distance between two rooms via the navigation graph.
        Accounts for corridor routing. Returns None if no path exists.
        """
        src = f"room_{from_room_id}"
        dst = f"room_{to_room_id}"
        if not self._nav_graph.has_node(src) or not self._nav_graph.has_node(dst):
            return None
        try:
            return nx.shortest_path_length(self._nav_graph, src, dst, weight="weight")
        except nx.NetworkXNoPath:
            return None

    def get_room_area_sqft(self, room: Room) -> float:
        """
        Return room area in sqft.
        Uses extracted value if available, otherwise computes from polygon geometry.
        """
        if room.area_sqft:
            return room.area_sqft

        poly = self.room_polygons.get(room.id)
        if poly is None:
            return 0.0

        # Polygon area in coordinate units squared → convert to sqft
        area_units_sq = poly.area
        area_sqft = area_units_sq * (self.scale ** 2)
        return area_sqft

    def find_uncovered_rooms(
        self,
        extinguisher_positions: list[Point],
        max_travel_distance_ft: float = 75.0,
    ) -> tuple[list[str], list[str]]:
        """
        For each room, check if any extinguisher is within max_travel_distance_ft.
        Returns (covered_room_ids, uncovered_room_ids).
        """
        covered = []
        uncovered = []

        max_dist_units = feet_to_coord_distance(max_travel_distance_ft, self.scale)

        for room in self.fp.rooms:
            poly = self.room_polygons.get(room.id)
            if poly is None:
                continue

            room_center = poly.centroid
            is_covered = False

            for ext_pos in extinguisher_positions:
                ext_pt = ShapelyPoint(ext_pos.x, ext_pos.y)
                dist_units = room_center.distance(ext_pt)

                if dist_units <= max_dist_units:
                    is_covered = True
                    break

            if is_covered:
                covered.append(room.id)
            else:
                uncovered.append(room.id)

        return covered, uncovered

    def suggest_extinguisher_positions(
        self,
        max_travel_distance_ft: float = 75.0,
        coverage_area_sqft: float = 3000.0,
    ) -> list[Point]:
        """
        Greedy placement algorithm:
        1. Prioritize exit door locations and hazardous room entrances
        2. Then cover largest uncovered areas
        3. Repeat until all rooms are within max_travel_distance_ft

        Returns list of suggested extinguisher positions (coordinate units).
        """
        suggested = []

        # Start with exit doors as high-priority positions
        candidate_positions = []

        for door in self.fp.doors:
            if door.is_exit:
                candidate_positions.insert(0, door.position)  # exits first

        # Add hazardous room centroids as high-priority candidates
        for room in self.fp.rooms:
            if room.is_hazardous:
                poly = self.room_polygons.get(room.id)
                if poly:
                    candidate_positions.insert(
                        0, Point(x=poly.centroid.x, y=poly.centroid.y)
                    )

        # Add all door positions as candidates
        for door in self.fp.doors:
            if not door.is_exit:
                candidate_positions.append(door.position)

        # Add room centroids as fallback candidates
        for room in self.fp.rooms:
            poly = self.room_polygons.get(room.id)
            if poly:
                candidate_positions.append(
                    Point(x=poly.centroid.x, y=poly.centroid.y)
                )

        # Greedy coverage loop
        current_positions = list(suggested)
        all_existing = [e.position for e in self.fp.existing_extinguishers]
        current_positions.extend(all_existing)

        max_iterations = len(self.fp.rooms) + 5  # safety cap

        for _ in range(max_iterations):
            _, uncovered = self.find_uncovered_rooms(
                current_positions, max_travel_distance_ft
            )
            if not uncovered:
                break

            # Find candidate that covers the most uncovered rooms
            best_pos = None
            best_count = 0

            for candidate in candidate_positions:
                test_positions = current_positions + [candidate]
                covered, _ = self.find_uncovered_rooms(
                    test_positions, max_travel_distance_ft
                )
                # Count how many previously uncovered rooms this covers
                new_covered = sum(1 for r in covered if r in uncovered)
                if new_covered > best_count:
                    best_count = new_covered
                    best_pos = candidate

            if best_pos is None or best_count == 0:
                # No candidate improves coverage — place at centroid of most
                # distant uncovered room
                if uncovered:
                    room_id = uncovered[0]
                    poly = self.room_polygons.get(room_id)
                    if poly:
                        best_pos = Point(x=poly.centroid.x, y=poly.centroid.y)

            if best_pos:
                suggested.append(best_pos)
                current_positions.append(best_pos)
            else:
                break

        logger.info(f"Suggested {len(suggested)} extinguisher positions")
        return suggested

    def get_room_centroid(self, room_id: str) -> Optional[Point]:
        poly = self.room_polygons.get(room_id)
        if poly:
            return Point(x=poly.centroid.x, y=poly.centroid.y)
        return None

    def total_floor_area_sqft(self) -> float:
        """Total floor area, excluding corridors or including them."""
        total = 0.0
        for room in self.fp.rooms:
            total += self.get_room_area_sqft(room)
        return total
