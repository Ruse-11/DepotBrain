"""Boxes, polygons and the rule for which detections are inside the waiting zone."""

from dataclasses import dataclass

ANCHORS = ("feet", "center", "head")


@dataclass(frozen=True)
class Detection:
    """One detected person, as a box in pixels."""

    x1: float
    y1: float
    x2: float
    y2: float
    score: float

    @property
    def width(self):
        return self.x2 - self.x1

    @property
    def height(self):
        return self.y2 - self.y1

    def anchor(self, kind="feet"):
        """The single point that decides where this person is standing."""
        x = (self.x1 + self.x2) / 2
        if kind == "feet":
            return x, self.y2
        if kind == "center":
            return x, (self.y1 + self.y2) / 2
        if kind == "head":
            return x, self.y1 + 0.1 * self.height
        raise ValueError(f"unknown anchor: {kind}")


def point_in_polygon(point, polygon):
    """Ray casting: an odd number of edge crossings means the point is inside."""
    x, y = point
    inside = False
    j = len(polygon) - 1
    for i in range(len(polygon)):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def scale_polygon(polygon, width, height):
    """Turn a 0..1 polygon from the config into pixels for this frame size."""
    return [(x * width, y * height) for x, y in polygon]


def region_of_interest(zones, frame_size):
    """The part of the picture worth searching, as whole pixels (x0, y0, x1, y1).

    It is the box around all zones (0..1 polygons), with a small margin at the sides
    and a large one above, because people standing in a floor zone rise above it.
    """
    width, height = frame_size
    if not zones:
        return 0, 0, width, height
    xs = [x for zone in zones for x, _ in zone]
    ys = [y for zone in zones for _, y in zone]
    return (
        int(max(0.0, min(xs) - 0.04) * width),
        int(max(0.0, min(ys) - 0.2) * height),
        int(min(1.0, max(xs) + 0.04) * width),
        int(min(1.0, max(ys) + 0.02) * height),
    )


def fraction_inside(detection, polygon, samples=5):
    """Roughly how much of a box lies inside a polygon, using a grid of points."""
    hits = 0
    for row in range(samples):
        for col in range(samples):
            x = detection.x1 + detection.width * (col + 0.5) / samples
            y = detection.y1 + detection.height * (row + 0.5) / samples
            hits += point_in_polygon((x, y), polygon)
    return hits / (samples * samples)


def anchor_in_frame(detection, kind, frame_size):
    """The anchor, kept just inside the picture.

    When feet are out of view the box ends on the bottom edge, which would otherwise
    count as outside every zone, even one drawn right up to that edge.
    """
    x, y = detection.anchor(kind)
    width, height = frame_size
    return min(max(x, 0), width - 1), min(max(y, 0), height - 1)


def filter_to_zone(
    detections, zones, ignore, frame_size, anchor="feet", ignore_fraction=0.8
):
    """Keep people whose anchor is in a zone and who are not mostly in an ignored area.

    Ignored areas are for posters and screens. A real person standing in front of a
    poster usually extends well beyond it, so only boxes mostly inside are dropped.
    """
    kept = []
    for det in detections:
        point = anchor_in_frame(det, anchor, frame_size)
        if not any(point_in_polygon(point, z) for z in zones):
            continue
        if any(fraction_inside(det, area) >= ignore_fraction for area in ignore):
            continue
        kept.append(det)
    return kept
