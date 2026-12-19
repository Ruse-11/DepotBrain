"""Record simulated days for the digital twin screen.

    python -m simulator.record

Writes simulator/twin/twin.html, one file that opens in any browser. Each scenario is
one invented day run twice with the same passengers: the timetable made that morning,
and DepotBrain (the same timetable, changed only on a surprise).
"""

import json
import statistics
from pathlib import Path

from .demand import BUS_CAPACITY, Demand, load_network, stop_key
from .efficiency import crowd, plan
from .engine import Simulation
from .policies import FIRST_DEPARTURE, PlanFirst, Timetable
from .sensing import Sensing

NETWORK = load_network()
PAGE = Path(__file__).with_name("twin") / "index.html"
OUT_FILE = PAGE.with_name("twin.html")
SHOW_SEED = 200  # the day on screen; the same for every scenario
AVERAGE_DAYS = 12
START, END, STEP = 5 * 60, 23 * 60, 3
TRIPS = 274
COLOURS = ("#3987e5", "#e66767", "#199e70", "#c98500", "#9085e9")

SCENARIOS = (
    ("ordinary", "Ordinary day", "Demand is close to its usual pattern.", {}, {}),
    ("uneven", "Very uneven day", "Whole routes and hours are much busier or quieter than usual.",
     {"day_spread": 0.5}, {}),
    ("rail", "Rail failure near route 49", "From 4 pm to 7 pm, four times the usual crowd on route 49.",
     {"surges": crowd(1, 960, 1140, 4.0)}, {}),
    ("festival", "Festival on route 12M", "From 11 am to 1 pm, a large crowd on route 12M.",
     {"surges": crowd(3, 660, 780, 8.0)}, {}),
    ("breakdowns", "Breakdowns, 40 buses", "Only 40 buses, and 8 of them break down during the day.",
     {}, {"fleet": 40, "breakdowns": 8}),
)


def build(seed, demand_args, sim_args, method):
    demand = Demand(NETWORK, seed, **demand_args)
    departures = plan(demand, demand.history, TRIPS)
    if method == "timetable":
        policy = Timetable(departures)
    else:
        policy = PlanFirst(departures, Sensing(NETWORK, demand, seed),
                           Sensing(NETWORK, demand, seed, camera_stops=0))
    return demand, Simulation(NETWORK, demand, policy, seed=seed, **sim_args)


def record(seed, demand_args, sim_args, method):
    demand, sim = build(seed, demand_args, sim_args, method)
    keys = demand.keys
    # a separate sensor, so that showing its readings cannot change the run
    viewer = Sensing(NETWORK, demand, seed) if method == "brain" else None
    runs, current, seen_times, seen_boardings = [], {}, {}, 0
    waiting, estimates, totals = [], [], []
    while sim.minute < END:
        sim.step()
        t = sim.minute - 1
        for bus in sim.buses:
            if bus.times and seen_times.get(bus.id) is not bus.times:
                seen_times[bus.id] = bus.times
                direction = 1 if bus.state == "back" or (bus.state == "rest") else 0
                current[bus.id] = len(runs)
                runs.append({"bus": bus.id, "c": bus.corridor, "d": direction,
                             "t": list(bus.times), "load": [0] * len(bus.times)})
        for _, key, _, _, _, bus_id, room in sim.boardings[seen_boardings:]:
            run = runs[current[bus_id]]
            run["load"][key[2]] = sim.capacity - room  # on board when leaving
        seen_boardings = len(sim.boardings)
        if t < START or (t - START) % STEP:
            continue
        waiting.append([sim.waiting[k] for k in keys])
        if viewer:
            estimate = viewer.estimate(sim)
            estimates.append([round(estimate[k]) for k in keys])
        people = sum(n for _, n, _ in sim.waits)
        minutes = sum(w * n for w, n, _ in sim.waits)
        for queue in sim.queues.values():
            for arrived, _, group, _ in queue:
                people += group
                minutes += (t - arrived) * group
        totals.append([round(minutes / max(1, people), 2), sim.left_behind,
                       sum(sim.trips.values()), sum(sim.waiting.values()),
                       sum(b.state == "idle" for b in sim.buses),
                       sum(b.state == "broken" for b in sim.buses)])
    while sim.minute < 26 * 60:
        sim.step()
    log = [[m, bus, c, reason] for m, bus, c, reason in sim.log if reason != "scheduled"]
    result = sim.results()
    return {
        "runs": runs, "waiting": waiting, "estimates": estimates, "totals": totals, "log": log,
        "final": {"wait": round(result["mean_wait"], 1), "left": result["left_behind"],
                  "trips": result["trips"]},
    }


def average(demand_args, sim_args, method):
    waits = []
    for i in range(AVERAGE_DAYS):
        _, sim = build(SHOW_SEED + i, demand_args, sim_args, method)
        waits.append(sim.run()["mean_wait"])
    return round(statistics.mean(waits), 1)


def main():
    demand = Demand(NETWORK, SHOW_SEED)
    cameras = Sensing(NETWORK, demand, SHOW_SEED).cameras
    queues = []
    for c, direction, i in demand.keys:
        stops = NETWORK["corridors"][c]["out" if direction == 0 else "back"]
        queues.append([c, direction, i, stop_key(stops[i]["name"])])
    data = {
        "start": START, "step": STEP, "capacity": BUS_CAPACITY, "firstDeparture": FIRST_DEPARTURE,
        "corridors": [
            {"id": c["id"], "name": c["name"], "colour": COLOURS[n], "out": c["out"], "back": c["back"]}
            for n, c in enumerate(NETWORK["corridors"])
        ],
        "queues": queues,
        "cameras": sorted(cameras),
        "averageDays": AVERAGE_DAYS,
        "scenarios": [],
    }
    for key, title, text, demand_args, sim_args in SCENARIOS:
        entry = {"key": key, "title": title, "text": text, "fleet": sim_args.get("fleet", 50)}
        for method in ("timetable", "brain"):
            entry[method] = record(SHOW_SEED, demand_args, sim_args, method)
            entry[method]["average"] = average(demand_args, sim_args, method)
        data["scenarios"].append(entry)
        print(f"{title:32} day shown {entry['timetable']['final']['wait']} v "
              f"{entry['brain']['final']['wait']} min   {AVERAGE_DAYS}-day average "
              f"{entry['timetable']['average']} v {entry['brain']['average']}", flush=True)
    page = PAGE.read_text(encoding="utf-8")
    script = "<script>window.TWIN = " + json.dumps(data, separators=(",", ":")).replace("</", "<\\/") + ";</script>"
    OUT_FILE.write_text(page.replace('<script src="data.js"></script>', script), encoding="utf-8")
    print(f"wrote {OUT_FILE} ({OUT_FILE.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
