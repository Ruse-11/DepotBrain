"""How much does it matter to know which corridor each waiting person wants?

    python -m simulator.split_test --days 12

A camera only counts people. The same days are run with four ways of sharing that
count between corridors, ending with the true shares as the upper limit.
"""

import argparse
import statistics

from .demand import Demand, Surge, load_network
from .efficiency import plan
from .engine import Simulation
from .policies import DepotBrain, PlanFirst
from .sensing import Sensing

NETWORK = load_network()
SPLITS = ("even", "daily share", "since last bus", "true")


def only(corridor, start, end, factor):
    """A crowd wanting one corridor, at stops it may share with others."""
    stops = {s["name"].strip() for s in NETWORK["corridors"][corridor]["out"]}
    return [Surge(s, start, end, factor, corridor) for s in sorted(stops)]


CASES = (
    ("ordinary day", {}),
    ("very uneven day", {"day_spread": 0.5}),
    ("crowd wanting route 49 only", {"surges": only(1, 960, 1140, 4.0)}),
    ("crowd wanting route 37G only", {"surges": only(2, 960, 1140, 6.0)}),
)


def run(seed, demand_args, split):
    demand = Demand(NETWORK, seed, **demand_args)
    results = {}
    live = Sensing(NETWORK, demand, seed, split=split)
    sim = Simulation(NETWORK, demand, DepotBrain(live))
    results["live only"] = sim.run()
    departures = plan(demand, demand.history, 274)
    policy = PlanFirst(departures, Sensing(NETWORK, demand, seed, split=split),
                       Sensing(NETWORK, demand, seed, camera_stops=0))
    sim = Simulation(NETWORK, demand, policy)
    results["plan first"] = sim.run()
    return results


def main():
    parser = argparse.ArgumentParser(description="Effect of the corridor split")
    parser.add_argument("--days", type=int, default=12)
    args = parser.parse_args()
    print(f"Average wait in minutes (people left behind), {args.days} days.\n")
    print(f"{'case':32}{'method':12}" + "".join(f"{s:>18}" for s in SPLITS))
    for title, demand_args in CASES:
        runs = {s: [run(200 + i, demand_args, s) for i in range(args.days)] for s in SPLITS}
        for method in ("plan first", "live only"):
            cells = [
                f"{statistics.mean(r[method]['mean_wait'] for r in runs[s]):.2f}"
                f" ({statistics.mean(r[method]['left_behind'] for r in runs[s]):.0f})"
                for s in SPLITS
            ]
            print(f"{title:32}{method:12}" + "".join(f"{c:>18}" for c in cells), flush=True)


if __name__ == "__main__":
    main()
