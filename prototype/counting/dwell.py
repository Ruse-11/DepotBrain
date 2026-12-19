"""Dwell filter: count only people who stay in about the same place.

There is no identity tracking and no face or appearance data. Each "spot" is a
position where a person has been seen in consecutive samples. A spot is counted
once it has lasted long enough. Walkers move too far between samples to build one.

Known limit: on a busy footpath, different walkers can appear at the same place in
consecutive samples and look like one waiting person. Measure this on real footage.
"""

import math
from dataclasses import dataclass

# Samples never arrive exactly on time; allow this much slack on the dwell test.
TIME_TOLERANCE_S = 0.5


@dataclass
class Spot:
    x: float
    y: float
    height: float
    first_seen: float
    last_seen: float
    sightings: int = 1


class DwellFilter:
    def __init__(self, dwell_s=10.0, min_sightings=3, max_gap_s=11.0, match_radius=0.35):
        self.dwell_s = dwell_s
        self.min_sightings = min_sightings
        self.max_gap_s = max_gap_s
        # Allowed movement between samples, as a fraction of the person's box height,
        # so that distant (small) people get a smaller radius than near ones.
        self.match_radius = match_radius
        self.spots = []

    def reset(self):
        self.spots = []

    def update(self, people, now):
        """Add one sample. `people` is a list of (x, y, box_height) inside the zone."""
        self.spots = [s for s in self.spots if now - s.last_seen <= self.max_gap_s]

        pairs = []
        for si, spot in enumerate(self.spots):
            for pi, (x, y, height) in enumerate(people):
                distance = math.hypot(x - spot.x, y - spot.y)
                if distance <= self.match_radius * max(height, spot.height):
                    pairs.append((distance, si, pi))

        # Closest pairs first; each spot and each person is used at most once.
        used_spots, used_people = set(), set()
        for _, si, pi in sorted(pairs):
            if si in used_spots or pi in used_people:
                continue
            used_spots.add(si)
            used_people.add(pi)
            spot = self.spots[si]
            spot.x, spot.y, spot.height = people[pi]
            spot.last_seen = now
            spot.sightings += 1

        for pi, (x, y, height) in enumerate(people):
            if pi not in used_people:
                self.spots.append(Spot(x, y, height, now, now))

        return len(self.waiting())

    def waiting(self):
        """Spots that count as waiting people, including ones missed for a moment."""
        return [
            s
            for s in self.spots
            if s.sightings >= self.min_sightings
            and s.last_seen - s.first_seen >= self.dwell_s - TIME_TOLERANCE_S
        ]
