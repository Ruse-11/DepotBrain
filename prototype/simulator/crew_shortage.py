"""Crew shortage: some planned departures are never run. Compare with DepotBrain
given fewer buses, so that it runs about as many trips."""
import statistics as st
import numpy as np
from simulator.demand import Demand, load_network
from simulator.engine import Simulation
from simulator.policies import DepotBrain, Timetable, best_static
from simulator.sensing import Sensing
N = load_network(); seeds = range(100, 112); C = len(N["corridors"])
def brain(d, s, fleet):
    sim = Simulation(N, d, DepotBrain(Sensing(N, d, s)), fleet); return sim, sim.run()
def plan(d, trips):
    due = best_static(N, d, trips).due
    return [[m for m, c in due if c == k] for k in range(C)]
def run_plan(d, p):
    sim = Simulation(N, d, Timetable(p), 50); return sim, sim.run()
def over30(sim):
    w = [(a, b) for a, b, _ in sim.waits] + [(max(0, 1380 - g[0]), g[2]) for q in sim.queues.values() for g in q]
    return 100 * sum(n for x, n in w if x > 30) / sum(n for _, n in w)
def cancel(p, share, rng, short_first):
    flat = [(m, c) for c in range(C) for m in p[c]]
    drop = round(share * len(flat))
    if short_first:  # the practice reported for MTC: drop the short route's trips first
        order = sorted(range(len(flat)), key=lambda i: (N["corridors"][flat[i][1]]["id"] != "37", rng.random()))
    else:
        order = list(rng.permutation(len(flat)))
    gone = set(order[:drop])
    return [[m for i, (m, k) in enumerate(flat) if k == c and i not in gone] for c in range(C)]
full = [brain(Demand(N, s), s, 50)[1]["trips"] for s in seeds]
print("full service trips", round(st.mean(full)))
for share, fleet in ((0.10, 38), (0.20, 32)):
    rows = {}
    for s, t in zip(seeds, full):
        d = Demand(N, s); p = plan(d, t); rng = np.random.default_rng(s)
        for name, (sim, r) in (
            ("planned timetable, trips cancelled", run_plan(d, cancel(p, share, rng, False))),
            ("same, short route cancelled first", run_plan(d, cancel(p, share, rng, True))),
            ("timetable re-planned that morning", run_plan(d, plan(d, round(t * (1 - share))))),
            (f"DepotBrain, {fleet} buses", brain(d, s, fleet)),
        ):
            rows.setdefault(name, []).append((r["mean_wait"], over30(sim), r["trips"], max(r["corridor_wait"])))
    print(f"\n{share:.0%} of trips lost        wait  over30%  trips  worst route wait")
    for name, v in rows.items():
        a, b, c, e = (st.mean(x) for x in zip(*v))
        print(f"  {name:38}{a:6.1f}{b:8.1f}{c:7.0f}{e:8.1f}")
