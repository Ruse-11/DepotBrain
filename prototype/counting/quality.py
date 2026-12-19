"""How much to trust a count.

The detector's own scores are not used: a detector can be sure about the people it
sees while missing hidden ones. Trust drops with darkness, glare, blur and overlap.

These formulas and thresholds are starting guesses. They are NOT calibrated and
must be fitted against hand counts from the real camera.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class QualitySettings:
    good_brightness: float = 70.0  # mean grey level (0-255) that is bright enough
    glare_brightness: float = 200.0  # above this the image is washing out
    good_sharpness: float = 60.0  # variance of the Laplacian for a clear image
    crowd_penalty: float = 0.5  # trust lost when every box overlaps another
    crowded_min_people: int = 8
    crowded_overlap: float = 0.5


def _clamp(value):
    return max(0.0, min(1.0, value))


def _iou(a, b):
    width = min(a.x2, b.x2) - max(a.x1, b.x1)
    height = min(a.y2, b.y2) - max(a.y1, b.y1)
    if width <= 0 or height <= 0:
        return 0.0
    shared = width * height
    return shared / (a.width * a.height + b.width * b.height - shared)


def overlap_fraction(detections, threshold=0.15):
    """Share of boxes that noticeably overlap at least one other box."""
    if not detections:
        return 0.0
    overlapping = sum(
        any(i != j and _iou(a, b) > threshold for j, b in enumerate(detections))
        for i, a in enumerate(detections)
    )
    return overlapping / len(detections)


def assess(brightness, sharpness, detections, settings=QualitySettings()):
    """Return (confidence 0..1, crowded flag). Crowded means "at least this many"."""
    light = _clamp(brightness / settings.good_brightness)
    if brightness > settings.glare_brightness:
        light = _clamp((255.0 - brightness) / (255.0 - settings.glare_brightness))
    clarity = _clamp(sharpness / settings.good_sharpness)
    overlap = overlap_fraction(detections)
    confidence = min(light, clarity) * (1.0 - settings.crowd_penalty * overlap)
    crowded = (
        len(detections) >= settings.crowded_min_people
        and overlap >= settings.crowded_overlap
    )
    return round(confidence, 2), crowded
