"""The three ways of sending buses out of the depot."""

import collections

from .demand import BACK, DIRECTIONS, OUT

FIRST_DEPARTURE, LAST_DEPARTURE = 4 * 60 + 30, 21 * 60 + 45
CHECK_EVERY = 5
MIN_LOAD = 10  # people without a seat before an extra bus is worth sending
LOOK_AHEAD = 30  # minutes of expected arrivals added to the count
RESERVE_HORIZON = 60  # keep enough buses for the maximum waits due this soon
MIN_GAP = 3  # an extra or moved bus does not leave this close to another on its route ...
FULL_MEMORY = 30  # ... unless that route's buses left people behind in the last minutes
TRIGGER = 20  # people more than usual before the plan is changed


class Timetable:
    """Departures at fixed times. A late bus leaves as soon as one is free."""

    def __init__(self, departures, name="timetable"):
        """`departures` is one list of minutes per corridor."""
        self.name = name
        self.due = sorted((m, c) for c, minutes in enumerate(departures) for m in minutes)
        self.next = 0
        self.waiting = collections.deque()

    def decide(self, sim):
        while self.next < len(self.due) and self.due[self.next][0] <= sim.minute:
            self.waiting.append(self.due[self.next])
            self.next += 1
        while self.waiting and sim.dispatch(self.waiting[0][1], "timetable"):
            self.waiting.popleft()


def best_static(network, demand, trips):
    """The strongest fixed timetable: `trips` departures shared by expected demand.

    Every corridor first gets the departures its maximum wait needs. Each further trip
    goes to the corridor and hour where it cuts the most waiting (square-root rule).
    It knows the usual demand for each hour, but not what happens today.
    """
    hours = range(FIRST_DEPARTURE // 60, LAST_DEPARTURE // 60 + 1)
    need, count = {}, {}
    for c, corridor in enumerate(network["corridors"]):
        for h in hours:
            need[c, h] = sum(
                demand.history[k][h * 60:(h + 1) * 60].sum() for k in demand.keys if k[0] == c
            )
            count[c, h] = 60 / corridor["max_wait"]
    spare = trips - sum(count.values())
    while spare >= 1:
        best = max(count, key=lambda k: need[k] / (count[k] * (count[k] + 1)))
        count[best] += 1
        spare -= 1
    departures = []
    for c in range(len(network["corridors"])):
        minutes, credit = [], 1.0
        for h in hours:
            for m in range(h * 60, (h + 1) * 60):
                credit += count[c, h] / 60
                if credit >= 1 and FIRST_DEPARTURE <= m <= LAST_DEPARTURE:
                    minutes.append(m)
                    credit -= 1
        departures.append(minutes)
    return Timetable(departures, "best static")


class SmoothRoundRobin:
    """Add every weight to its credit, pick the highest, subtract the total weight."""

    def __init__(self):
        self.credit = collections.defaultdict(float)

    def pick(self, weights):
        for name, weight in weights.items():
            self.credit[name] += weight
        chosen = max(weights, key=lambda n: self.credit[n])
        self.credit[chosen] -= sum(weights.values())
        return chosen


class DepotBrain:
    name = "DepotBrain"

    def __init__(self, sensing, min_load=MIN_LOAD, check_every=CHECK_EVERY, look_ahead=LOOK_AHEAD):
        self.sensing = sensing
        self.look_ahead = look_ahead
        self.min_load = min_load
        self.check_every = check_every
        self.rotation = SmoothRoundRobin()
        self.unmet = {}  # corridor -> people without a seat, at the last check

    def unmet_demand(self, sim, corridor, estimate):
        """People waiting minus free seats already on the way, stop by stop."""
        total = 0.0
        for direction in (OUT, BACK):
            stops = sim.corridors[corridor][DIRECTIONS[direction]]
            # [first stop this bus can still serve, free seats]
            seats = [
                [bus.next, sim.capacity - bus.on_board]
                for bus in sim.buses
                if bus.corridor == corridor and bus.state == DIRECTIONS[direction]
            ]
            if direction == BACK:  # buses still on the way out will return
                seats += [
                    [0, sim.capacity]
                    for bus in sim.buses
                    if bus.corridor == corridor and bus.state in ("out", "turn")
                ]
            for i in range(len(stops) - 1):
                left = estimate[corridor, direction, i]
                if self.look_ahead:  # people who will arrive before a new bus does
                    reach = min(self.look_ahead, int(stops[i]["minute"]))
                    left += self.sensing.expected((corridor, direction, i), sim.minute, reach)
                # use the bus that can serve the fewest later stops first
                for seat in sorted(seats, key=lambda s: -s[0]):
                    if seat[0] <= i and left > 0:
                        used = min(left, seat[1])
                        seat[1] -= used
                        left -= used
                total += left
        return total

    def late_corridor(self, sim):
        """The most overdue corridor, if any has reached its maximum wait."""
        late = {}
        for c, corridor in enumerate(sim.corridors):
            last = sim.departures[c][-1] if sim.departures[c] else FIRST_DEPARTURE - corridor["max_wait"]
            gap = sim.minute - last
            if gap >= corridor["max_wait"]:
                late[c] = gap / corridor["max_wait"]
        return max(late, key=late.get) if late else None

    def spare_buses(self, sim):
        """Idle buses not needed to keep every maximum wait over the next while."""
        now = sim.minute
        due = []  # times at which some corridor must get its next departure
        for c, corridor in enumerate(sim.corridors):
            last = sim.departures[c][-1] if sim.departures[c] else now
            due += range(last + corridor["max_wait"], now + RESERVE_HORIZON + 1, corridor["max_wait"])
        short = max((n - sim.free_by(t) for n, t in enumerate(sorted(due), 1)), default=0)
        return len(sim.idle()) - max(0, short)

    def decide(self, sim):
        t = sim.minute
        if not FIRST_DEPARTURE <= t <= LAST_DEPARTURE:
            return
        while sim.idle():
            chosen = self.late_corridor(sim)
            if chosen is None:
                break
            limit = sim.corridors[chosen]["max_wait"]
            sim.dispatch(chosen, f"maximum wait of {limit} min reached")
        if (t % self.check_every and not sim.bus_freed) or not sim.idle():
            return
        estimate = self.sensing.estimate(sim)
        unmet = {c: self.unmet_demand(sim, c, estimate) for c in range(len(sim.corridors))}
        self.unmet = dict(unmet)
        while sim.idle() and self.spare_buses(sim) > 0:
            weights = {c: u for c, u in unmet.items() if u >= self.min_load}
            if not weights:
                break
            chosen = self.rotation.pick(weights)
            sim.dispatch(chosen, f"{unmet[chosen]:.0f} people would be without a seat")
            unmet[chosen] = self.unmet_demand(sim, chosen, estimate)


class PlanFirst:
    """DepotBrain that starts from the morning timetable and leaves it only for a reason.

    The plan's departures run as written. The live data is compared with what history
    alone would expect at the same moment; the difference is the surprise. Only when a
    corridor's surprise reaches `trigger` people does the depot act: it moves a planned
    departure to that corridor (never breaking another corridor's maximum wait), or, if
    crews and buses are spare, sends an extra one. When buses run short, the corridor
    closest to its maximum wait goes first.
    """

    name = "plan first"

    def __init__(self, departures, live, usual, trigger=TRIGGER, extra=True):
        """`live` and `usual` are Sensing objects with and without cameras."""
        self.departures = departures
        self.brain = DepotBrain(live)
        self.usual = usual
        self.trigger = trigger
        self.extra = extra
        self.due = sorted((m, c) for c, minutes in enumerate(departures) for m in minutes)
        self.next = 0
        self.waiting = []
        self.moved = self.added = 0

    def surprise(self, sim):
        live = self.brain.sensing.estimate(sim)
        usual = self.usual.estimate(sim)
        return {
            c: self.brain.unmet_demand(sim, c, live) - self.brain.unmet_demand(sim, c, usual)
            for c in range(len(sim.corridors))
        }

    def gap_if_skipped(self, sim, corridor):
        """Minutes without a bus on a corridor if its departure due now is given away."""
        later = [m for m in self.departures[corridor] if m > sim.minute]
        last = sim.departures[corridor][-1] if sim.departures[corridor] else sim.minute
        return later[0] - last if later else float("inf")

    def spare_buses(self, sim):
        """Idle buses that no planned departure in the next hour will need."""
        ahead = [m for m, _ in self.due[self.next:] if m <= sim.minute + RESERVE_HORIZON]
        short = max((n - sim.free_by(t) for n, t in enumerate(ahead, 1)), default=0)
        return len(sim.idle()) - len(self.waiting) - max(0, short)

    def too_close(self, sim, corridor):
        """A bus has just left for this corridor, or is planned to in a few minutes, and
        buses there have not been too full to take everyone (the second would run empty)."""
        for minute, key, _, _, left, _, _ in reversed(sim.boardings):
            if minute < sim.minute - FULL_MEMORY:
                break
            if key[0] == corridor and left:
                return False
        gone = sim.departures[corridor]
        if gone and sim.minute - gone[-1] < MIN_GAP:
            return True
        return any(sim.minute <= m < sim.minute + MIN_GAP for m in self.departures[corridor]
                   if m > sim.minute)

    def neediest(self, sim, surprise):
        open_to = {c: s for c, s in surprise.items() if not self.too_close(sim, c)}
        return max(open_to, key=open_to.get) if open_to else None

    def urgency(self, sim, item):
        due, corridor = item
        last = sim.departures[corridor][-1] if sim.departures[corridor] else due
        return (sim.minute - last) / sim.corridors[corridor]["max_wait"]

    def decide(self, sim):
        t = sim.minute
        while self.next < len(self.due) and self.due[self.next][0] <= t:
            self.waiting.append(self.due[self.next])
            self.next += 1
        check = not (t % self.brain.check_every) or sim.bus_freed or self.waiting
        if not check or not sim.idle() or not FIRST_DEPARTURE <= t <= 23 * 60:
            return
        surprise = self.surprise(sim)
        while self.waiting and sim.idle():
            item = max(self.waiting, key=lambda i: self.urgency(sim, i))
            self.waiting.remove(item)
            planned = item[1]
            target = self.neediest(sim, surprise)
            if (
                target is not None
                and target != planned
                and surprise[target] >= self.trigger
                and surprise[target] - surprise[planned] >= self.trigger
                and self.gap_if_skipped(sim, planned) <= sim.corridors[planned]["max_wait"]
            ):
                sim.dispatch(target, f"moved from {sim.corridors[planned]['id']}: "
                                     f"{surprise[target]:.0f} more waiting than usual")
                self.moved += 1
                surprise = self.surprise(sim)
            else:
                sim.dispatch(planned, "planned departure")
        while self.extra and t <= LAST_DEPARTURE and self.spare_buses(sim) > 0:
            target = self.neediest(sim, surprise)
            if target is None or surprise[target] < self.trigger:
                break
            sim.dispatch(target, f"extra bus: {surprise[target]:.0f} more waiting than usual")
            self.added += 1
            surprise = self.surprise(sim)
