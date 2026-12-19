"""Stress cases, seen by the riders caught in them and by everyone else.

    python -m simulator.stress --days 12

The same simulated days are run under the best fixed timetable and DepotBrain, with
the same number of trips. All demand is invented.
"""

import argparse
import statistics

from .demand import Demand, Surge, load_network
from .engine import Simulation
from .policies import DepotBrain, best_static
from .sensing import Sensing

END_OF_SERVICE = 23 * 60


class Recording(Simulation):
    """Also notes when each rider arrived, so one crowd can be followed."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.riders = []  # (arrived, waited, people, corridor)
        self.peak = [0] * len(self.corridors)

    def _board(self, bus, key, queue):
        before = len(self.waits)
        super()._board(bus, key, queue)
        for waited, people, corridor in self.waits[before:]:
            self.riders.append((self.minute - waited, waited, people, corridor))

    def step(self):
        super().step()
        now = [0] * len(self.corridors)
        for (corridor, _, _), people in self.waiting.items():
            now[corridor] += people
        self.peak = [max(a, b) for a, b in zip(self.peak, now)]

    def everyone(self):
        left = [
            (g[0], max(0, END_OF_SERVICE - g[0]), g[2], key[0])
            for key, queue in self.queues.items()
            for g in queue
        ]
        return self.riders + left


def summary(riders):
    total = sum(p for _, _, p, _ in riders)
    return {
        "wait": sum(w * p for _, w, p, _ in riders) / total,
        "over30": 100 * sum(p for _, w, p, _ in riders if w > 30) / total,
        "people": total,
        "hours": sum(w * p for _, w, p, _ in riders) / 60,
    }


def stops_of(network, ident):
    corridor = next(i for i, c in enumerate(network["corridors"]) if c["id"] == ident)
    return corridor, sorted({s["name"].strip() for s in network["corridors"][corridor]["out"]})


def measure(network, seed, fleet, ident=None, window=None, factor=1.0):
    surges, corridor = [], None
    if ident:
        corridor, stops = stops_of(network, ident)
        surges = [Surge(s, window[0], window[1], factor) for s in stops]
    demand = Demand(network, seed, "medium", surges)
    brain = Recording(network, demand, DepotBrain(Sensing(network, demand, seed)), fleet)
    trips = brain.run()["trips"]
    static = Recording(network, demand, best_static(network, demand, trips), fleet)
    static.run()
    result = {}
    for name, sim in (("fixed", static), ("brain", brain)):
        riders = sim.everyone()
        result[name] = {"all": summary(riders)}
        if ident:
            caught = [r for r in riders if r[3] == corridor and window[0] <= r[0] < window[1]]
            result[name]["caught"] = summary(caught)
            result[name]["others"] = summary([r for r in riders if r[3] != corridor])
            result[name]["peak"] = sim.peak[corridor]
    return result


CASES = (
    ("Rail failure, route 49, 4 pm to 7 pm, 4x riders", "49", (960, 1140), 4.0),
    ("Festival, route 12M, 11 am to 1 pm, 8x riders", "12M", (660, 780), 8.0),
    ("Huge crowd, route 26R, 4 pm to 7 pm, 3x riders", "26R", (960, 1140), 3.0),
)


def main():
    parser = argparse.ArgumentParser(description="Stress the two dispatch methods")
    parser.add_argument("--days", type=int, default=12)
    args = parser.parse_args()
    network = load_network()
    seeds = range(100, 100 + args.days)

    def mean(runs, *path):
        values = []
        for run in runs:
            for part in path:
                run = run[part]
            values.append(run)
        return statistics.mean(values)

    for label, ident, window, factor in CASES:
        for fleet in (50, 30):
            runs = [measure(network, s, fleet, ident, window, factor) for s in seeds]
            print(f"\n{label} | {fleet} buses        fixed   DepotBrain")
            for title, path in (
                ("riders caught: how many", ("caught", "people")),
                ("riders caught: average wait (min)", ("caught", "wait")),
                ("riders caught: waited over 30 min (%)", ("caught", "over30")),
                ("largest queue on that route (people)", ("peak",)),
                ("other routes: average wait (min)", ("others", "wait")),
                ("all riders: hours spent waiting", ("all", "hours")),
            ):
                print(f"  {title:40}{mean(runs, 'fixed', *path):8.1f}{mean(runs, 'brain', *path):10.1f}")

    print("\nNormal day, fewer buses (average wait, % waiting over 30 min)")
    for fleet in (50, 40, 30, 24, 18, 14):
        runs = [measure(network, s, fleet) for s in seeds]
        print(
            f"  {fleet:2} buses   fixed {mean(runs, 'fixed', 'all', 'wait'):5.1f} min {mean(runs, 'fixed', 'all', 'over30'):5.1f}%"
            f"   DepotBrain {mean(runs, 'brain', 'all', 'wait'):5.1f} min {mean(runs, 'brain', 'all', 'over30'):5.1f}%"
        )


if __name__ == "__main__":
    main()
