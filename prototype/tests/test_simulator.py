import collections
import unittest

from simulator.demand import BACK, OUT, Demand, Surge, load_network
from simulator.engine import Simulation
from simulator.policies import DepotBrain, PlanFirst, SmoothRoundRobin, Timetable, best_static
from simulator.sensing import Sensing

NETWORK = load_network()


def brain_run(seed=1, fleet=50, **sensing):
    demand = Demand(NETWORK, seed)
    policy = DepotBrain(Sensing(NETWORK, demand, seed, **sensing))
    sim = Simulation(NETWORK, demand, policy, fleet)
    return demand, sim, sim.run()


class DemandTests(unittest.TestCase):
    def test_same_seed_gives_the_same_people(self):
        self.assertEqual(Demand(NETWORK, 5).arrivals, Demand(NETWORK, 5).arrivals)
        self.assertNotEqual(Demand(NETWORK, 5).arrivals, Demand(NETWORK, 6).arrivals)

    def test_a_surge_adds_people_but_not_to_history(self):
        usual = Demand(NETWORK, 5)
        surged = Demand(NETWORK, 5, surges=[Surge("Iyyappanthangal", 480, 600, 5.0)])
        self.assertGreater(surged.total, usual.total)
        for key in usual.keys:
            self.assertTrue((usual.history[key] == surged.history[key]).all())


class EngineTests(unittest.TestCase):
    def test_every_passenger_is_accounted_for(self):
        demand, sim, result = brain_run()
        self.assertEqual(result["passengers"], demand.total)
        self.assertTrue(all(n >= 0 for n in sim.waiting.values()))
        still = sum(g[2] for q in sim.queues.values() for g in q)
        self.assertEqual(still, result["stranded"])
        self.assertEqual(still, sum(sim.waiting.values()))

    def test_buses_return_and_are_reused(self):
        _, sim, result = brain_run(fleet=20)
        self.assertGreater(result["trips"], 40)
        uses = collections.Counter(bus for _, bus, _, _ in sim.log)
        self.assertGreater(max(uses.values()), 2)
        routes = collections.defaultdict(set)
        for _, bus, corridor, _ in sim.log:
            routes[bus].add(corridor)
        self.assertGreater(max(map(len, routes.values())), 1)

    def test_a_bus_is_never_overfull(self):
        demand = Demand(NETWORK, 2, "high")
        sim = Simulation(NETWORK, demand, DepotBrain(Sensing(NETWORK, demand, 2)), fleet=15)
        while sim.minute < 900:
            sim.step()
            self.assertTrue(all(0 <= b.on_board <= sim.capacity for b in sim.buses))

    def test_timetable_waits_for_a_free_bus(self):
        demand = Demand(NETWORK, 1)
        sim = Simulation(NETWORK, demand, Timetable([[300, 301], [], [], [], []]), fleet=1)
        result = sim.run()
        self.assertEqual(result["trips"], 2)
        first, second = sim.departures[0]
        self.assertGreater(second - first, 100)


class DispatchTests(unittest.TestCase):
    def test_round_robin_interleaves_five_three_two(self):
        rotation = SmoothRoundRobin()
        order = "".join(rotation.pick({"A": 5, "B": 3, "C": 2}) for _ in range(10))
        self.assertEqual(order, "ABCAABACBA")

    def test_static_timetable_uses_about_the_trips_asked_for(self):
        demand = Demand(NETWORK, 1)
        trips = len(best_static(NETWORK, demand, 200).due)
        self.assertLess(abs(trips - 200), 15)

    def test_seats_already_coming_reduce_unmet_demand(self):
        demand = Demand(NETWORK, 1)
        brain = DepotBrain(Sensing(NETWORK, demand, 1), look_ahead=0)
        sim = Simulation(NETWORK, demand, Timetable([[]] * 5))
        estimate = {key: 0.0 for key in demand.keys}
        estimate[0, OUT, 10] = 100.0
        self.assertEqual(brain.unmet_demand(sim, 0, estimate), 100)
        sim.dispatch(0, "test")
        self.assertEqual(brain.unmet_demand(sim, 0, estimate), 100 - sim.capacity)
        sim.buses[0].next = 11  # the bus has gone past that stop
        self.assertEqual(brain.unmet_demand(sim, 0, estimate), 100)
        estimate = {key: 0.0 for key in demand.keys}
        estimate[0, BACK, 3] = 40.0  # the same bus will serve the way back
        self.assertEqual(brain.unmet_demand(sim, 0, estimate), 0)

    def test_maximum_wait_holds_when_buses_are_plentiful(self):
        _, sim, _ = brain_run()
        for c, corridor in enumerate(NETWORK["corridors"]):
            times = [t for t in sim.departures[c] if 360 <= t <= 1260]
            self.assertLessEqual(max(b - a for a, b in zip(times, times[1:])), corridor["max_wait"])

    def test_a_fuller_bus_leaves_more_demand_unmet(self):
        demand = Demand(NETWORK, 1)
        brain = DepotBrain(Sensing(NETWORK, demand, 1), look_ahead=0)
        sim = Simulation(NETWORK, demand, Timetable([[]] * 5))
        estimate = {key: 0.0 for key in demand.keys}
        estimate[0, OUT, 10] = 100.0
        sim.dispatch(0, "test")
        sim.buses[0].load[20] = 25
        self.assertEqual(brain.unmet_demand(sim, 0, estimate), 100 - (sim.capacity - sim.buses[0].on_board))

    def test_failed_camera_falls_back_to_history(self):
        demand = Demand(NETWORK, 1)
        cameras = Sensing(NETWORK, demand, 1).cameras
        down = Sensing(NETWORK, demand, 1, failures=[(s, 0, 1600) for s in cameras])
        none = Sensing(NETWORK, demand, 1, camera_stops=0)
        sim = Simulation(NETWORK, demand, Timetable([[]] * 5))
        for _ in range(480):
            sim.step()
        self.assertEqual(down.estimate(sim), none.estimate(sim))


class TroubleTests(unittest.TestCase):
    def test_drift_changes_today_but_not_old_history(self):
        plain, drifted = Demand(NETWORK, 3), Demand(NETWORK, 3, drift_years=3)
        for key in plain.keys:
            self.assertTrue((plain.history[key] == drifted.old_history[key]).all())
        self.assertNotEqual(plain.total, drifted.total)

    def test_every_method_meets_the_same_delays_and_breakdowns(self):
        demand = Demand(NETWORK, 1)

        def run():
            sim = Simulation(NETWORK, demand, Timetable([[300, 900], [], [], [], []]),
                             fleet=10, delay=0.8, breakdowns=3, seed=4)
            sim.run()
            return [b.state for b in sim.buses], sim.waits

        first = run()
        self.assertEqual(first, run())
        self.assertEqual(first[0].count("broken"), 3)


class PlanFirstTests(unittest.TestCase):
    def run_both(self, surges=(), trigger=20, fleet=80):
        demand = Demand(NETWORK, 1, surges=surges)
        due = best_static(NETWORK, demand, 274).due
        departures = [[m for m, c in due if c == k] for k in range(5)]
        plain = Simulation(NETWORK, demand, Timetable(departures), fleet)
        plain.run()
        policy = PlanFirst(departures, Sensing(NETWORK, demand, 1),
                           Sensing(NETWORK, demand, 1, camera_stops=0), trigger)
        live = Simulation(NETWORK, demand, policy, fleet)
        live.run()
        return plain, live, policy

    def test_without_a_surprise_it_is_exactly_the_timetable(self):
        plain, live, _ = self.run_both(trigger=10**9)
        # two departures due in the same minute may swap which bus takes which
        self.assertEqual(plain.departures, live.departures)
        self.assertEqual(sorted(plain.waits), sorted(live.waits))

    def test_short_of_buses_the_most_overdue_route_goes_first(self):
        demand = Demand(NETWORK, 1)
        policy = PlanFirst([[], [], [], [], []], Sensing(NETWORK, demand, 1),
                           Sensing(NETWORK, demand, 1, camera_stops=0), 10**9)
        sim = Simulation(NETWORK, demand, policy, fleet=1)
        policy.waiting = [(290, 2), (300, 0)]  # route 2 has been due longer
        sim.minute = 360  # but route 0 is far closer to its maximum wait
        policy.decide(sim)
        self.assertEqual([corridor for _, _, corridor, _ in sim.log], [0])
        self.assertEqual(policy.waiting, [(290, 2)])

    def test_a_crowd_gets_extra_or_moved_buses(self):
        stops = {s["name"].strip() for s in NETWORK["corridors"][1]["out"]}
        _, live, policy = self.run_both([Surge(s, 960, 1140, 4.0) for s in stops])
        self.assertGreater(policy.added + policy.moved, 0)
        self.assertGreaterEqual(live.trips[1], 1)


if __name__ == "__main__":
    unittest.main()
