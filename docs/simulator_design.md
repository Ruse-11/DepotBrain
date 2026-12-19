# Digital twin design (draft, 13 December 2026)

Status: engine built (13 December 2026), screen not started. Results are from invented demand.

## Goal (agreed with Suresh)

Use the depot's available buses as efficiently as possible. The twin must let a jury
understand the whole idea without being overwhelmed. It is for Iyyappanthangal depot (IY).

## Comparison

Two sides get the same passengers, buses, traffic and random seed:

1. Today's timetable (from the ChennaiGTFS feed), and later the best fixed schedule.
2. DepotBrain.

Measured: average and 95th percentile wait, people left behind, longest wait per corridor,
bus-km, fuel per passenger-km, idle buses. Run many random days and show the range.

## Corridors (proposed)

26R Royapuram, 49 Thiruvanmiyur, 37G Vallalar Nagar, 12M Mandaveli, 37 Poonamallee.
Fleet: about 45 buses plus reserve, the same on both sides.

Each corridor has its own target maximum wait (a target, not a guarantee). Starting values
to be tested: 26R 15 min, 49 20, 37G 60, 12M 75, 37 60.

## Demand (simulated, and labelled so)

- Every stop has its own arrivals that change with the time of day.
- Stop types set the shape: homes (morning peak), offices (evening peak), college, school,
  market, interchange. Random variation around the curve.
- Events on top: rain, festival, metro disruption.
- Each stop has a split of passengers by corridor.
- Show low, medium and high demand. Do not tune demand to make DepotBrain win.

## Sensing shown in the twin

- Cameras only at high-boarding stops; other stops use history. The map marks which is which.
- Click a stop: waiting count, confidence, source (camera or history), corridor split.
- Button "How is this counted?": a recorded clip processed by our real counter, with zone,
  boxes, count and the message sent to the depot. Use our own footage for any public showing.

## Dispatch

- Counts arrive continuously. The depot checks every 5 minutes, and when a bus becomes
  free; it sends a bus only if the rules call for one. A demand summary per corridor is
  shown every 15 minutes. (Claude's choice, delegated by Suresh; test 2, 5, 10 and 15.)
- Unmet demand = people waiting minus free seats already approaching. Seats used at
  earlier stops are not available later; a bus that has passed a stop does not count.
- Route view: follow one bus along its stops. Each stop shows waiting, seats coming and
  unmet. A bus log lists time, stop, boarded, left behind and free seats. A real depot
  needs bus GPS and ticket or boarding data for this.
- Order of rules: target maximum wait first, then weighted round-robin by unmet demand.
- Added while building: count the people expected in the next 30 minutes (from history),
  keep enough buses back to honour the maximum waits, and use each bus's current load.
  Tested (12 days each): in a rail-failure crowd the cameras matter (13.9 min without,
  11.3 with); bus load adds little (11.6 without it). With only 18 buses neither changes
  the result: the gain there comes from the dispatch rules.
- Camera offline: history. Confidence below 0.6: blend with history.
- A bus moves only with a crew on duty. Version 1 controls departures from the depot only.
- The chosen corridor lights up, the bus leaves, and a one-line reason appears. Click for
  the calculation.

## Plan first (Suresh, 14 December): the design DepotBrain now follows

DepotBrain does everything the static timetable does, and more.

1. Each morning it builds the timetable from current demand history and the crews and buses
   actually present.
2. It runs that plan as written.
3. Live data is compared with what history alone would expect. When a corridor has 20 or
   more people above that, it moves a planned departure to it (never breaking another
   corridor's maximum wait) or sends a spare bus.

Department rules this needs: crews and buses can change route during the day, a few can be
held spare, and passengers are told when a departure moves.

Two later rules: shares between corridors are corrected from the last hour's boardings
(needs the department's ticket data), and an extra or moved bus does not leave within 3
minutes of another on its route unless buses there have been leaving people behind.

`python -m simulator.efficiency` (column plan+, 12 days): average wait never worse than the
re-planned timetable in any of 17 cases (a single worse day in three). Rail failure 13.4
against 15.2 min (live only: 11.0). Very uneven day 10.6 against 16.5. Ordinary day
identical. Extra trips on crowd days: about 7 on average. Invented demand.

## The twin screen

`python -m simulator.record` writes `prototype/simulator/twin/twin.html`: five scenarios,
timetable against DepotBrain on the same passengers, buses on a map, stop and bus details,
the depot's decisions with reasons, and how the camera data reaches the depot (a drawing).

## What the engine showed (live only, the earlier design)

- Normal day with enough buses: no better than a well-planned fixed timetable.
- The gain is on unusual crowds along a corridor and when buses are short.
- A sudden rush at the depot stop came out slightly worse. Still to be understood.
- So the story should lead with the disruption and short-fleet scenes, and show the normal
  day honestly as a tie.

## What the riders caught in a surge see

`python -m simulator.stress` (12 days, best fixed timetable against DepotBrain).

| Case | Their average wait, min | Largest queue on the route |
|---|---|---|
| Rail failure, route 49, 50 buses | 33 v 20 | 1107 v 732 |
| Same, 30 buses | 61 v 43 | 1691 v 1319 |
| Crowd on 26R, 30 buses | 42 v 27 | 1495 v 1107 |
| Festival, route 12M, 50 buses | 14.5 v 14.8 (no gain) | 99 v 103 |

Lead with these, not with the all-day average. How often such days happen is unknown, and
it decides what the system is worth.

## Everyday failures of a fixed timetable (searched 13 December 2026)

| Failure | How often | Source | Twin |
|---|---|---|---|
| Trips not run for lack of crew: about 320 of 3,233 a day | daily | [DT Next, Jul 2025](https://www.dtnext.in/news/chennai/staff-crunch-hits-mtc-services-over-2000-drivers-and-conductors-to-be-outsourced-841307) | tested |
| Short routes cancelled to keep long ones running | reported practice, 2023 | [Citizen Matters](https://citizenmatters.in/chennai-mtc-drivers-depot-crew-shortage-delay-funds-union/) | tested |
| Metro and drain works narrowing Porur to Vadapalani | daily during works | [DT Next](https://www.dtnext.in/news/chennai/arcot-road-bruised-by-swd-construction-slammed-by-rain) | not modelled |
| Monsoon flooding and diversions | seasonal | older news only | not modelled |

Crew shortage (`python -m simulator.crew_shortage`, 12 days, average wait in minutes):

| Trips lost | Cancelled from a fixed plan | Re-planned that morning | DepotBrain live |
|---|---|---|---|
| 10% | 10.3 | 9.4 | 9.6 |
| 20% | 13.2 | 10.8 | 11.4 |

So the daily value comes mostly from planning for the crew actually present, which needs
no camera. Proposed (not yet approved): a morning plan layer plus the live layer for
surges. This changes the 27 November decision to replace the timetable fully.

## Assumptions to state openly

Demand, traffic delays (the feed has the same run time all day), crew duties and which
routes the depot really operates.

## Open

- Corridor list and maximum waits.
- Demo length the jury allows.
- Any real ticket or boarding figures from the depot.
