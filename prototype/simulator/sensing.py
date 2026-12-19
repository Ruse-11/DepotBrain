"""What the depot knows about each queue. It never sees the true numbers.

Busy stops have a camera (one for each side of the road). It undercounts like the real
detector and cannot tell which corridor a person wants, so the count is split using
history. Other stops, and failed cameras, use history: the usual arrival rate times the
minutes since a bus last passed.
"""

import collections

import numpy as np

from .demand import DIRECTIONS, stop_key

CAMERA_STOPS = 20
SEEN = 0.85  # share of people the counter finds (13 Dec 2026 check: 0.81)
MIN_CONFIDENCE = 0.6
LOOK_BACK = 90  # minutes of history when no bus has passed yet
CORRECT = True  # same-day correction from ticket data; needs the department to share it
CORRECTION_WEIGHT = 100
CORRECTION_WINDOW = 60  # minutes of boardings that count


class Sensing:
    def __init__(self, network, demand, seed, camera_stops=CAMERA_STOPS, failures=(),
                 split="since last bus", correct=CORRECT, weight=CORRECTION_WEIGHT):
        """`failures` is a list of (stop name, first minute, end minute).

        `split` is how a camera count is shared between corridors:
        "since last bus"  usual arrivals since each corridor's bus last passed
        "daily share"     each corridor's share of the whole day
        "even"            the same for every corridor at the stop
        "true"            the real shares, which no depot can know (the upper limit)

        `correct` shifts the shares using today's boardings (ticket data): a corridor
        boarding more than usual gets a larger share. `weight` is how many people of
        history that evidence has to outweigh."""
        self.split = split
        self.correct, self.weight = correct, weight
        self._seen = 0
        self._recent = collections.deque()  # (minute, corridor, boarded, expected)
        self.demand = demand
        self.failures = failures
        self.rng = np.random.default_rng(seed + 7919)
        self.sides = {}  # (stop, direction) -> queues
        busy = {}
        for key in demand.keys:
            c, direction, i = key
            name = stop_key(network["corridors"][c][DIRECTIONS[direction]][i]["name"])
            self.sides.setdefault((name, direction), []).append(key)
            busy[name] = busy.get(name, 0.0) + demand.history[key].sum()
        self.cameras = set(sorted(busy, key=busy.get, reverse=True)[:camera_stops])
        self._usual = {k: np.concatenate(([0.0], np.cumsum(demand.history[k]))) for k in demand.keys}

    def usual_waiting(self, key, minute, last_passed):
        since = last_passed if last_passed is not None else minute - LOOK_BACK
        since = max(0, minute - LOOK_BACK, since)
        return float(self._usual[key][minute + 1] - self._usual[key][since + 1])

    def expected(self, key, minute, ahead):
        """Usual arrivals at a queue in the next `ahead` minutes."""
        end = min(minute + ahead, len(self._usual[key]) - 2)
        return float(self._usual[key][end + 1] - self._usual[key][minute + 1])

    def factors(self, simulation):
        """corridor -> how busy it has been lately compared with usual (1 = as usual)."""
        for minute, key, boarded, previous, left, _, _ in simulation.boardings[self._seen:]:
            expected = self.usual_waiting(key, minute, previous)
            # A full bus boards only some of those waiting, so it cannot show a quiet day.
            if left:
                boarded = max(boarded + 0.0, expected)
            self._recent.append((minute, key[0], boarded, expected))
        self._seen = len(simulation.boardings)
        while self._recent and self._recent[0][0] < simulation.minute - CORRECTION_WINDOW:
            self._recent.popleft()
        seen, usual = collections.Counter(), collections.Counter()
        for _, corridor, boarded, expected in self._recent:
            seen[corridor] += boarded
            usual[corridor] += expected
        return {c: (self.weight + seen[c]) / (self.weight + usual[c]) for c in usual}

    def camera(self, stop, direction, true_total, minute):
        """(count, confidence), or None when the camera is down."""
        if any(s == stop and a <= minute < b for s, a, b in self.failures):
            return None
        confidence = self.rng.uniform(0.3, 0.6) if self.rng.random() < 0.08 else self.rng.uniform(0.65, 0.95)
        spread = 0.08 if confidence >= MIN_CONFIDENCE else 0.3
        count = max(0, round(true_total * self.rng.normal(SEEN, spread)))
        return count, float(confidence)

    def estimate(self, simulation):
        """queue -> people the depot believes are waiting."""
        t = simulation.minute
        factor = self.factors(simulation) if self.correct else {}
        result = {}
        for (stop, direction), keys in self.sides.items():
            usual = [self.usual_waiting(k, t, simulation.last_passed[k]) for k in keys]
            values = usual
            if stop in self.cameras:
                truth = sum(simulation.waiting[k] for k in keys)
                reading = self.camera(stop, direction, truth, t)
                if reading is not None:
                    count, confidence = reading
                    live = count / SEEN  # correct the known undercount
                    if confidence < MIN_CONFIDENCE:
                        live = confidence * live + (1 - confidence) * sum(usual)
                    if self.split == "since last bus":
                        parts = usual
                    elif self.split == "daily share":
                        parts = [float(self._usual[k][-1]) for k in keys]
                    elif self.split == "even":
                        parts = [1.0] * len(keys)
                    else:
                        parts = [float(simulation.waiting[k]) for k in keys]
                    parts = [p * factor.get(k[0], 1.0) for p, k in zip(parts, keys)]
                    whole = sum(parts)
                    values = [live * (p / whole if whole else 1 / len(keys)) for p in parts]
            result.update(zip(keys, values))
        return result
