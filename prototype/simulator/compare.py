"""Run the same simulated days under each dispatch method and print the averages.

    python -m simulator.compare --days 20 --level medium
"""

import argparse
import statistics

from .demand import Demand, load_network
from .engine import FLEET, Simulation
from .policies import CHECK_EVERY, LOOK_AHEAD, MIN_LOAD, DepotBrain, Timetable, best_static
from .sensing import CAMERA_STOPS, Sensing

METRICS = (
    ("mean_wait", "average wait (min)"),
    ("p95_wait", "95th percentile wait (min)"),
    ("left_behind", "left behind by a full bus"),
    ("stranded", "never picked up"),
    ("trips", "trips run"),
    ("bus_km", "bus-km"),
)


def day(network, seed, level="medium", fleet=FLEET, min_load=MIN_LOAD, static_trips=None,
        surges=(), failures=(), cameras=CAMERA_STOPS, check_every=CHECK_EVERY,
        look_ahead=LOOK_AHEAD):
    """Results of one day for each method. The static timetable gets as many trips as
    DepotBrain used, unless `static_trips` says otherwise."""
    demand = Demand(network, seed, level, surges)
    sensing = Sensing(network, demand, seed, cameras, failures)
    brain = Simulation(network, demand, DepotBrain(sensing, min_load, check_every, look_ahead), fleet).run()
    today = Timetable([c["departures"] for c in network["corridors"]], "today")
    return {
        "today": Simulation(network, demand, today, fleet).run(),
        "best static": Simulation(
            network, demand, best_static(network, demand, static_trips or brain["trips"]), fleet
        ).run(),
        "DepotBrain": brain,
    }


def main():
    parser = argparse.ArgumentParser(description="Compare dispatch methods")
    parser.add_argument("--days", type=int, default=20)
    parser.add_argument("--first-seed", type=int, default=100)
    parser.add_argument("--level", default="medium", choices=("low", "medium", "high"))
    parser.add_argument("--fleet", type=int, default=FLEET)
    parser.add_argument("--min-load", type=float, default=MIN_LOAD)
    args = parser.parse_args()

    network = load_network()
    runs = [
        day(network, args.first_seed + i, args.level, args.fleet, args.min_load)
        for i in range(args.days)
    ]
    names = list(runs[0])
    print(f"{args.days} simulated days, {args.level} demand, {args.fleet} buses, "
          f"about {statistics.mean(r['today']['passengers'] for r in runs):.0f} passengers a day")
    print(f"{'':30}" + "".join(f"{n:>14}" for n in names))
    for key, label in METRICS:
        print(f"{label:30}" + "".join(f"{statistics.mean(r[n][key] for r in runs):14.1f}" for n in names))
    for c, corridor in enumerate(network["corridors"]):
        label = f"  wait on {corridor['id']} {corridor['name']}"
        print(f"{label:30}" + "".join(f"{statistics.mean(r[n]['corridor_wait'][c] for r in runs):14.1f}" for n in names))
    wins = sum(r["DepotBrain"]["mean_wait"] < r["best static"]["mean_wait"] for r in runs)
    print(f"DepotBrain had a shorter average wait than best static on {wins} of {args.days} days")


if __name__ == "__main__":
    main()
