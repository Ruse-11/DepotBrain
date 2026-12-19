"""How DepotBrain does against a fixed timetable, one kind of trouble at a time.

    python -m simulator.efficiency --days 12

fixed    the best timetable made in advance for an ordinary day
replan   the same method run again that morning, knowing the buses and recent demand
brain    live dispatch only
plan+    DepotBrain plan first: the replan, changed only when live data surprises

All demand, delays and breakdowns are invented.
"""

import argparse
import statistics

import numpy as np

from .demand import Demand, Surge, load_network
from .engine import Simulation
from .policies import TRIGGER, DepotBrain, PlanFirst, Timetable, best_static
from .sensing import Sensing

NETWORK = load_network()
FLEET = 50
# Share of trips lost for want of crew -> buses that let DepotBrain run about as many.
CREW_FLEET = {0.05: 42, 0.10: 37, 0.20: 32}


def plan(demand, history, trips):
    """Departure lists for a timetable built from `history`."""
    actual, demand.history = demand.history, history
    due = best_static(NETWORK, demand, trips).due
    demand.history = actual
    return [[m for m, c in due if c == k] for k in range(len(NETWORK["corridors"]))]


def measures(sim, result):
    worst = 0
    for c in range(len(NETWORK["corridors"])):
        waits = sorted((w, n) for w, n, k in sim.waits if k == c)
        total, seen = sum(n for _, n in waits), 0
        for w, n in waits:
            seen += n
            if seen >= 0.95 * total:
                worst = max(worst, w)
                break
    return (result["mean_wait"], result["p95_wait"], worst, result["left_behind"],
            result["trips"], result["bus_km"])


def one_day(seed, fleet=FLEET, demand_args=None, sim_args=None, short=0.0,
            old_brain=False, look_ahead=30, trigger=TRIGGER):
    """`short` is the share of planned trips lost today because crews are missing."""
    ordinary = Demand(NETWORK, seed)
    sim = Simulation(NETWORK, ordinary, DepotBrain(Sensing(NETWORK, ordinary, seed)), FLEET)
    usual_trips = sim.run()["trips"]

    demand = Demand(NETWORK, seed, **(demand_args or {}))
    brain_fleet = CREW_FLEET[short] if short else fleet
    extra = dict(sim_args or {}, seed=seed)
    current = demand.history
    if old_brain:  # DepotBrain has only the history the old timetable had
        demand.history = demand.old_history
    brain = Simulation(NETWORK, demand, DepotBrain(Sensing(NETWORK, demand, seed), look_ahead=look_ahead),
                       brain_fleet, **extra)
    out = {"brain": measures(brain, brain.run())}
    demand.history = current

    timetables = {
        "fixed": plan(demand, demand.old_history, usual_trips),
        "replan": plan(demand, current, round(usual_trips * (1 - short))),
    }
    if short:  # the planned trips with no crew simply do not run
        flat = [(m, c) for c, minutes in enumerate(timetables["fixed"]) for m in minutes]
        keep = np.random.default_rng(seed).permutation(len(flat))[round(short * len(flat)):]
        timetables["fixed"] = [sorted(flat[i][0] for i in keep if flat[i][1] == c)
                               for c in range(len(NETWORK["corridors"]))]
    for name, departures in timetables.items():
        sim = Simulation(NETWORK, demand, Timetable(departures), fleet, **extra)
        out[name] = measures(sim, sim.run())
    # With crews short there is nobody to drive an extra bus: departures can only move.
    policy = PlanFirst(
        timetables["replan"],
        Sensing(NETWORK, demand, seed),
        Sensing(NETWORK, demand, seed, camera_stops=0),
        trigger,
        extra=not short,
    )
    sim = Simulation(NETWORK, demand, policy, fleet, **extra)
    out["plan+"] = measures(sim, sim.run())
    return out


def crowd(corridor, start, end, factor):
    stops = {s["name"].strip() for s in NETWORK["corridors"][corridor]["out"]}
    return [Surge(s, start, end, factor) for s in sorted(stops)]


CASES = (
    ("ordinary day", {}),
    ("uneven day (corridors and hours vary 25%)", {"demand_args": {"day_spread": 0.25}}),
    ("very uneven day (vary 50%)", {"demand_args": {"day_spread": 0.5}}),
    ("demand drifted 1 year", {"demand_args": {"drift_years": 1}}),
    ("demand drifted 3 years", {"demand_args": {"drift_years": 3}}),
    ("demand drifted 5 years", {"demand_args": {"drift_years": 5}}),
    ("drifted 3 years, brain has old history too", {"demand_args": {"drift_years": 3}, "old_brain": True}),
    ("run times vary (bunching)", {"sim_args": {"delay": 0.5}}),
    ("run times vary a lot", {"sim_args": {"delay": 1.0}}),
    ("crew short: 5% of trips lost", {"short": 0.05}),
    ("crew short: 10% of trips lost", {"short": 0.10}),
    ("crew short: 20% of trips lost", {"short": 0.20}),
    ("8 buses break down (50 buses)", {"sim_args": {"breakdowns": 8}}),
    ("8 buses break down (40 buses)", {"fleet": 40, "sim_args": {"breakdowns": 8}}),
    ("rail failure crowds route 49", {"demand_args": {"surges": crowd(1, 960, 1140, 4.0)}}),
    ("festival crowd on route 12M", {"demand_args": {"surges": crowd(3, 660, 780, 8.0)}}),
    ("40 buses, uneven day", {"fleet": 40, "demand_args": {"day_spread": 0.25}}),
)

NAMES = ("fixed", "replan", "brain", "plan+")


def main():
    parser = argparse.ArgumentParser(description="Efficiency of DepotBrain")
    parser.add_argument("--days", type=int, default=12)
    parser.add_argument("--first-seed", type=int, default=200)
    args = parser.parse_args()
    labels = ("average wait", "95th pct", "worst route 95th", "left behind", "trips", "bus-km")
    print(f"{args.days} days per case. Each cell is fixed / replan / brain / plan+.\n")
    print(f"{'case':44}" + "".join(f"{name:>28}" for name in labels) + "   plan+ against replan: better / worse days")
    for title, options in CASES:
        runs = [one_day(args.first_seed + i, **options) for i in range(args.days)]
        cells = []
        for m in range(len(labels)):
            form = "{:.1f}" if m == 0 else "{:.0f}"
            cells.append(" / ".join(form.format(statistics.mean(r[n][m] for r in runs)) for n in NAMES))
        better = sum(r["plan+"][0] < r["replan"][0] - 0.05 for r in runs)
        worse = sum(r["plan+"][0] > r["replan"][0] + 0.05 for r in runs)
        print(f"{title:44}" + "".join(f"{c:>28}" for c in cells) + f"   {better} / {worse}", flush=True)


if __name__ == "__main__":
    main()
