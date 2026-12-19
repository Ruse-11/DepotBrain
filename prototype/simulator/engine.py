"""Buses and passengers, minute by minute. The dispatch method only chooses when a
bus leaves the depot and for which corridor; everything else is identical.

A bus runs out, turns round, serves the way back and returns to the depot's free pool,
from which it can be sent on any corridor.
"""

import collections
import math

import numpy as np

from .demand import BACK, BUS_CAPACITY, DAY_MINUTES, DIRECTIONS, OUT, traffic

FLEET = 50
TURN_MINUTES = 5  # at the far end, and again at the depot


class Bus:
    def __init__(self, ident):
        self.id = ident
        self.state = "idle"  # idle, out, turn, back, rest
        self.corridor = None
        self.next = 0  # next stop index on the current run
        self.times = []
        self.ready = 0
        self.load = collections.Counter()  # destination stop -> people

    @property
    def on_board(self):
        return sum(self.load.values())


class Simulation:
    def __init__(self, network, demand, policy, fleet=FLEET, capacity=BUS_CAPACITY,
                 delay=0.0, breakdowns=0, seed=0):
        """`delay` spreads the run time of each stretch between stops (bunching).
        `breakdowns` buses leave service at random times. Both use `seed`, so that
        every dispatch method meets the same trouble."""
        self.delay, self.seed = delay, seed
        rng = np.random.default_rng(seed + 101)
        self.failures = sorted(int(m) for m in rng.integers(5 * 60, 19 * 60, breakdowns))
        self.failing = set()
        self.network, self.demand, self.policy = network, demand, policy
        self.corridors = network["corridors"]
        self.capacity = capacity
        self.buses = [Bus(i + 1) for i in range(fleet)]
        # queue -> [arrival minute, destination, people, already left behind]
        self.queues = {key: collections.deque() for key in demand.keys}
        self.waiting = collections.Counter()
        self.last_passed = {key: None for key in demand.keys}
        self.minute = 0
        self.waits = []  # (minutes, people, corridor)
        self.left_behind = 0
        self.trips = collections.Counter()
        self.bus_km = 0.0
        self.log = []  # dispatches: minute, bus, corridor, reason
        self.departures = collections.defaultdict(list)
        self.bus_freed = False
        # what ticket machines and bus GPS would report, stop by stop:
        # (minute, queue, boarded, when a bus last passed before, people left, bus, free seats)
        self.boardings = []

    def idle(self):
        return [b for b in self.buses if b.state == "idle"]

    def _start_run(self, bus, direction):
        stops = self.corridors[bus.corridor][DIRECTIONS[direction]]
        factor = traffic(self.minute)
        bus.state = DIRECTIONS[direction]
        bus.next = 0
        minutes = [s["minute"] for s in stops]
        if self.delay:
            rng = np.random.default_rng([self.seed, bus.corridor, direction, self.minute])
            spread = rng.lognormal(-self.delay**2 / 2, self.delay, len(stops) - 1)
            minutes = np.concatenate(([0.0], np.cumsum(np.diff(minutes) * spread)))
        bus.times = [self.minute + math.floor(m * factor + 0.5) for m in minutes]
        self.bus_km += stops[-1]["km"]

    def free_by(self, minute):
        """How many busy buses will be back in the depot pool by `minute`."""
        count = 0
        for bus in self.buses:
            if bus.state in ("idle", "broken") or bus.id in self.failing:
                continue
            if bus.state == "rest":
                back = bus.ready
            elif bus.state == "back":
                back = bus.times[-1] + TURN_MINUTES
            else:  # still going out, or turning round
                run = self.corridors[bus.corridor]["back"][-1]["minute"]
                start = bus.ready if bus.state == "turn" else bus.times[-1] + TURN_MINUTES
                back = start + run * traffic(start) + TURN_MINUTES
            count += back <= minute
        return count

    def dispatch(self, corridor, reason):
        free = self.idle()
        if not free:
            return False
        bus = min(free, key=lambda b: (b.ready, b.id))
        bus.corridor = corridor
        self._start_run(bus, OUT)
        self.trips[corridor] += 1
        self.departures[corridor].append(self.minute)
        self.log.append((self.minute, bus.id, corridor, reason))
        self._serve(bus)  # the first stop is the depot itself
        return True

    def _serve(self, bus):
        direction = OUT if bus.state == "out" else BACK
        while bus.next < len(bus.times) and bus.times[bus.next] <= self.minute:
            stop = bus.next
            bus.load.pop(stop, None)
            queue = self.queues.get((bus.corridor, direction, stop))
            if queue is not None:
                self._board(bus, (bus.corridor, direction, stop), queue)
            bus.next += 1
        if bus.next == len(bus.times):
            bus.load.clear()
            bus.state = "turn" if bus.state == "out" else "rest"
            bus.ready = self.minute + TURN_MINUTES

    def _board(self, bus, key, queue):
        room = before = self.capacity - bus.on_board
        previous = self.last_passed[key]
        while queue and room > 0:
            group = queue[0]
            taken = min(room, group[2])
            self.waits.append((self.minute - group[0], taken, bus.corridor))
            bus.load[group[1]] += taken
            self.waiting[key] -= taken
            group[2] -= taken
            room -= taken
            if not group[2]:
                queue.popleft()
        for group in queue:  # counted once per person, at the first full bus
            if not group[3]:
                group[3] = True
                self.left_behind += group[2]
        self.last_passed[key] = self.minute
        left = sum(group[2] for group in queue)
        self.boardings.append((self.minute, key, before - room, previous, left, bus.id, room))

    def step(self):
        t = self.minute
        while self.failures and self.failures[0] <= t:
            self.failures.pop(0)
            working = [b for b in self.buses if b.state != "broken" and b.id not in self.failing]
            if working:  # it finishes its run, then does not come back
                self.failing.add(working[len(self.failures) % len(working)].id)
        for bus in self.buses:
            if bus.state == "idle" and bus.id in self.failing:
                bus.state = "broken"
        for key, destination, people in self.demand.arrivals[t]:
            self.queues[key].append([t, destination, people, False])
            self.waiting[key] += people
        for bus in self.buses:
            if bus.state in ("out", "back"):
                self._serve(bus)
            elif bus.state == "turn" and bus.ready <= t:
                self._start_run(bus, BACK)
                self._serve(bus)
            elif bus.state == "rest" and bus.ready <= t:
                bus.state, bus.corridor = "idle", None
                self.bus_freed = True
        self.policy.decide(self)
        self.bus_freed = False
        self.minute += 1

    def run(self):
        while self.minute < DAY_MINUTES:
            self.step()
        return self.results()

    def results(self):
        """Waits include people never picked up, counted up to 23:00."""
        waits = [(w, n, c) for w, n, c in self.waits]
        stranded = 0
        for (c, _, _), queue in self.queues.items():
            for arrived, _, people, _ in queue:
                waits.append((max(0, 23 * 60 - arrived), people, c))
                stranded += people
        waits.sort()
        total = sum(n for _, n, _ in waits)

        def percentile(share):
            seen = 0
            for w, n, _ in waits:
                seen += n
                if seen >= share * total:
                    return w
            return 0

        by_corridor = []
        for c in range(len(self.corridors)):
            mine = [(w, n) for w, n, k in waits if k == c]
            by_corridor.append(sum(w * n for w, n in mine) / max(1, sum(n for _, n in mine)))
        return {
            "passengers": total,
            "mean_wait": sum(w * n for w, n, _ in waits) / max(1, total),
            "p95_wait": percentile(0.95),
            "left_behind": self.left_behind,
            "stranded": stranded,
            "trips": sum(self.trips.values()),
            "bus_km": self.bus_km,
            "corridor_wait": by_corridor,
        }
