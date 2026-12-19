"""Load and check the settings for one camera."""

import json
from dataclasses import dataclass, field, fields
from pathlib import Path

from .geometry import ANCHORS
from .quality import QualitySettings


@dataclass
class DetectorSettings:
    model: str = "models/yolox_s.onnx"
    input_size: int = 640
    score_threshold: float = 0.3
    nms_threshold: float = 0.5
    # 1 searches the zone area once. 2 also searches it in half-size pieces: it finds
    # more small people and takes about seven times longer.
    tiles: int = 2
    duplicate_overlap: float = 0.9  # a box this far inside another is a duplicate


@dataclass
class Config:
    stop_id: str
    camera_id: str
    zones: list = field(default_factory=list)  # polygons in 0..1 image coordinates
    ignore: list = field(default_factory=list)
    anchor: str = "feet"
    sample_interval_s: float = 5.0
    dwell_s: float = 10.0
    min_sightings: int = 3
    max_gap_s: float = 11.0
    match_radius: float = 0.35
    detector: DetectorSettings = field(default_factory=DetectorSettings)
    quality: QualitySettings = field(default_factory=QualitySettings)

    def validate(self, require_zone=True):
        if require_zone and not self.zones:
            raise ValueError("no waiting zone yet: draw one with counting.zone_editor")
        for polygon in self.zones + self.ignore:
            if len(polygon) < 3:
                raise ValueError("a zone needs at least 3 points")
            if any(not (0 <= v <= 1) for point in polygon for v in point):
                raise ValueError("zone points must be between 0 and 1")
        if self.anchor not in ANCHORS:
            raise ValueError(f"anchor must be one of {ANCHORS}")
        if self.sample_interval_s <= 0 or self.dwell_s <= 0:
            raise ValueError("sample_interval_s and dwell_s must be positive")
        if self.max_gap_s < self.sample_interval_s:
            raise ValueError("max_gap_s must be at least sample_interval_s")
        if not isinstance(self.detector.tiles, int) or self.detector.tiles < 1:
            raise ValueError("detector.tiles must be a whole number, 1 or more")
        if self.min_sightings < 2:
            raise ValueError("min_sightings must be 2 or more")


def _make(cls, data, where):
    unknown = set(data) - {f.name for f in fields(cls)}
    if unknown:
        raise ValueError(f"unknown setting in {where}: {', '.join(sorted(unknown))}")
    return cls(**data)


def load(path, require_zone=True):
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    detector = _make(DetectorSettings, data.pop("detector", {}), "detector")
    quality = _make(QualitySettings, data.pop("quality", {}), "quality")
    config = _make(Config, {**data, "detector": detector, "quality": quality}, "config")
    # A relative model path is relative to the config file, not the current folder.
    config.detector.model = str(path.parent / config.detector.model)
    config.validate(require_zone)
    return config
