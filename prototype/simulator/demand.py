"""Simulated passengers. Every number here is an assumption, not MTC data.

A day is generated once from a seed, before any bus moves, so every dispatch method
meets exactly the same people at the same stops at the same minutes.

A "queue" is (corridor index, direction, stop index): people at one stop waiting for
one corridor in one direction (0 = away from the depot, 1 = towards it).
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

OUT, BACK = 0, 1
DIRECTIONS = ("out", "back")
DAY_MINUTES = 26 * 60  # the last trips finish after midnight
FIRST_DEMAND = {OUT: 5 * 60, BACK: 6 * 60}
LAST_DEMAND = 21 * 60 + 30
BUS_CAPACITY = 60  # seated and standing; assumed
# Passengers a day per corridor: the feed's trips today x capacity x this.
BOARDINGS_PER_TRIP = 0.5 * BUS_CAPACITY
LEVELS = {"low": 0.8, "medium": 1.1, "high": 1.4}

INTERCHANGE = re.compile(r"terminus|bus stand|depot|junction|koyambedu|vadapalani|porur|guindy|saidapet", re.I)
STUDY = re.compile(r"college|school|university", re.I)


def load_network(path=None):
    path = path or Path(__file__).with_name("network.json")
    return json.loads(Path(path).read_text(encoding="utf-8"))


def stop_key(name):
    """One physical stop, whatever the corridor calls it."""
    if re.match(r"\s*iyy?a?p+anthangal|\s*iyyapanthangal", name, re.I):
        return "Iyyappanthangal"
    return name.strip()


def traffic(minute):
    """How much longer a run takes than the feed says (the feed has no peaks)."""
    hour = minute / 60
    return 1.35 if 8 <= hour < 10.5 or 17 <= hour < 20 else 1.0


def time_shape(direction, study, hour):
    """Relative demand by hour: towards town in the morning, back in the evening."""
    morning, evening = (2.4, 1.2) if direction == OUT else (1.2, 2.4)
    value = 1.0
    if 7 <= hour < 10:
        value = morning
    elif 17 <= hour < 20:
        value = evening
    elif hour < 6 or hour >= 21:
        value = 0.4
    if study and (8 <= hour < 9 or 15 <= hour < 17):
        value *= 2.0
    return value


@dataclass(frozen=True)
class Surge:
    """An unusual crowd at one stop, such as a metro failure or a festival."""

    stop: str
    start: int
    end: int
    factor: float
    corridor: int = None  # only people wanting this corridor; None means everyone


class Demand:
    def __init__(self, network, seed, level="medium", surges=(), factor=1.0,
                 day_spread=0.0, drift_years=0.0):
        """`day_spread` makes whole corridors and hours busier or quieter than usual
        today. `drift_years` changes where and how much people travel, as if the
        history in `old_history` were that many years old. Both sizes are assumed."""
        self.network = network
        layout = np.random.default_rng(1234)  # stop sizes: the same every day
        day = np.random.default_rng(seed)
        mood = np.random.default_rng(seed + 31)  # how unusual today is
        years = np.random.default_rng(77)  # how the city has changed, same every day
        self.keys, self.rates, self.history, self.shares = [], {}, {}, {}
        self.old_history = {}  # what a timetable made before the drift was based on

        for c, corridor in enumerate(network["corridors"]):
            whole_day = mood.lognormal(-day_spread**2 / 2, day_spread)
            by_hour = mood.lognormal(-day_spread**2 / 2, day_spread, DAY_MINUTES // 60)
            today_factor = whole_day * np.repeat(by_hour, 60)
            corridor_drift = years.lognormal(0.0, 0.15 * drift_years**0.5)
            daily = len(corridor["departures"]) * BOARDINGS_PER_TRIP * LEVELS[level] * factor
            for direction in (OUT, BACK):
                stops = corridor[DIRECTIONS[direction]]
                size = layout.lognormal(0.0, 0.5, len(stops))
                for i, stop in enumerate(stops):
                    if INTERCHANGE.search(stop["name"]):
                        size[i] *= 3.0
                size[-1] = 0.0  # nobody boards at the last stop
                size /= size.sum()
                minutes = np.arange(FIRST_DEMAND[direction], LAST_DEMAND)
                for i, stop in enumerate(stops[:-1]):
                    key = (c, direction, i)
                    study = bool(STUDY.search(stop["name"]))
                    shape = np.zeros(DAY_MINUTES)
                    shape[minutes] = [time_shape(direction, study, m / 60) for m in minutes]
                    usual = shape / shape.sum() * size[i] * daily
                    self.keys.append(key)
                    # What the depot has learnt from past days: close, not exact.
                    learnt = layout.lognormal(0.0, 0.15)
                    change = 1.04**drift_years * corridor_drift * years.lognormal(0.0, 0.12 * drift_years**0.5)
                    self.old_history[key] = usual * learnt
                    self.history[key] = usual * learnt * change
                    today = usual * change * today_factor
                    for surge in surges:
                        if stop_key(stop["name"]) == surge.stop and surge.corridor in (None, c):
                            today[surge.start:surge.end] *= surge.factor
                    self.rates[key] = today
                    # Where they get off: any later stop, big stops more often.
                    weights = layout.lognormal(0.0, 0.5, len(stops) - i - 1)
                    for j, later in enumerate(stops[i + 1:]):
                        if INTERCHANGE.search(later["name"]):
                            weights[j] *= 3.0
                    self.shares[key] = weights / weights.sum()

        # minute -> list of (queue, destination stop index, people)
        self.arrivals = [[] for _ in range(DAY_MINUTES)]
        self.total = 0
        for key in self.keys:
            counts = day.poisson(self.rates[key])
            for minute in np.nonzero(counts)[0]:
                split = day.multinomial(counts[minute], self.shares[key])
                for offset in np.nonzero(split)[0]:
                    people = int(split[offset])
                    self.arrivals[minute].append((key, key[2] + 1 + int(offset), people))
                    self.total += people
