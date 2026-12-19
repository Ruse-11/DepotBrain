"""One sample in, one message out. No camera or model code here, so it is testable."""

from . import message
from .dwell import TIME_TOLERANCE_S, DwellFilter
from .geometry import anchor_in_frame, filter_to_zone, scale_polygon
from .quality import assess


class CountingPipeline:
    def __init__(self, config):
        self.config = config
        self.dwell = DwellFilter(
            config.dwell_s, config.min_sightings, config.max_gap_s, config.match_radius
        )
        self._started = None
        self._last = None
        self._samples = 0
        self.in_zone = []  # last in-zone detections

    def offline(self, when):
        """The camera gave no frame. The depot should fall back to history."""
        self.in_zone = []
        return self._message(when, "offline", None, 0.0)

    def step(self, detections, frame_size, brightness, sharpness, now, when):
        """`now` is a steadily increasing time in seconds; `when` is the clock time."""
        config = self.config
        # After a long break the old positions mean nothing, so start again.
        if self._last is None or now - self._last > config.max_gap_s:
            self.dwell.reset()
            self._started, self._samples = now, 0
        self._last = now
        self._samples += 1

        width, height = frame_size
        zones = [scale_polygon(p, width, height) for p in config.zones]
        ignore = [scale_polygon(p, width, height) for p in config.ignore]
        self.in_zone = filter_to_zone(
            detections, zones, ignore, frame_size, config.anchor
        )
        people = [
            (*anchor_in_frame(d, config.anchor, frame_size), d.height)
            for d in self.in_zone
        ]
        count = self.dwell.update(people, now)

        confidence, crowded = assess(brightness, sharpness, self.in_zone, config.quality)
        warming_up = (
            now - self._started < config.dwell_s - TIME_TOLERANCE_S
            or self._samples < config.min_sightings
        )
        if warming_up:
            return self._message(when, "warming_up", None, 0.0)
        return self._message(when, "ok", count, confidence, crowded)

    def _message(self, when, status, count, confidence, at_least=False):
        return message.build(
            self.config.stop_id,
            self.config.camera_id,
            when,
            status,
            count,
            confidence,
            at_least,
        )
