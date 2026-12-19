# DepotBrain

Demand-aware bus dispatch for Chennai (MTC) public transport. Cameras at bus stops count
waiting passengers; a depot decision engine recommends which corridor gets the next bus and
says why. Suresh R's dream project, from a problem faced as a bus passenger. Earlier name:
"Dream Bus".

This project is separate from everything else on the D: drive. It has its own Git repository
in this folder. Do not use or push to the `SIH_Project` repository at `D:\`.

## Status (13 December 2026)

Early prototype. First accuracy check done on borrowed footage, not on a real bus stop.

- Written: first version of stop-side counting in `prototype/counting/` (zone editor, zone
  and ignore areas, dwell filter, uncalibrated confidence, signed message, YOLOX detector
  through OpenCV).
- Checked: 29 unit tests pass. YOLOX-S is in `prototype/models/` (not in Git). On one
  installed sample picture it detected the 4 people in view; counting on a still clip made
  from that picture gave 4 for the whole frame and 3 for a left-side zone. About 0.6 s per
  frame on the laptop.
- First live trial (Suresh, indoors, phone camera through Camo Studio, camera number 2):
  the zone editor and live counting ran and detected a person; people on a TV screen were
  also counted. A bug that rejected people whose feet were out of view was then fixed
  (31 tests pass); the fix is not yet retried live.
- Test footage (2 Dec 2026, in `prototype/footage/`, not in Git, third-party, private use
  only): three Pexels bus-stop clips and MOT20-02 (non-commercial licence, no training).
  First run with the whole frame as the zone: the counter gave plausible counts of 6-9 on
  the night bus-stop clip and 10-22 on the busy MOT20 station clip. Nobody has hand-counted
  these, so they are not accuracy figures. Walkers in a dense crowd may be counted as waiting.
- Accuracy check (13 Dec): one frame from each of 17 crowd videos (`videos/`, not in Git),
  312 people marked by eye by Claude. The detector now searches the zone area in pieces
  (`detector.tiles`, threshold 0.3). On 8 frames not used to choose settings it found 81%
  of people (before: 46%) and 96% of its detections were right. On the 9 tuning frames:
  98% found. Weakest case: a dense queue, 21 of 38. Detector time on the laptop about
  2.2 s per frame; one-piece setting (threshold 0.15) 0.3 s and 80% found. 36 tests pass.
  Repeat with `prototype/evaluation/evaluate.py`; limits are listed in `prototype/README.md`.
- Seen on a clip: a tram pulling in hid the zone (18 detected fell to 6). Camera
  placement must avoid this.
- Not yet: no figure from a real bus stop or at night; the waiting count after the dwell
  rule is not measured; not tested on a Raspberry Pi; frozen or placeholder camera feeds
  are not detected.
- Nothing committed to Git.
- Simulator (13 Dec): first engine in `prototype/simulator/`.
  Five corridors (26R, 49, 37G, 12M, 37) cut from the community ChennaiGTFS feed into
  `network.json`; full feed in `prototype/data/` (not in Git). Passenger demand is invented.
  Design: `docs/simulator_design.md`. Average wait, DepotBrain against the best fixed
  timetable with the same trips, on simulated days:
  normal day, 50 buses: 8.5 v 8.4 min (no gain); large corridor crowd (rail failure):
  11.3 v 14.5; festival route crowd: 8.2 v 9.4; only 18 buses: 25.1 v 30.5; sudden rush at
  the depot stop: 8.8 v 8.5 (slightly worse). (Live-only version.) With cameras off the rail-failure figure is
  13.9, and bus load data adds little. With 18 buses the gain comes from the dispatch
  rules, not the cameras. These are model results with assumed demand, not Chennai evidence.
  Riders caught in a surge (`python -m simulator.stress`): rail failure on route 49, average
  wait 33 v 20 min with 50 buses, 61 v 43 with 30. Festival on 12M with 50 buses: no gain.
  Daily failure found: MTC short of crew (about 320 of 3,233 services a day not run, DT Next
  July 2025). In the twin, re-planning the timetable each morning did as well as or better
  than live DepotBrain for this (9.4 v 9.6 min at 10% lost). Proposed two layers: morning
  plan plus live response. Not yet approved by Suresh.
- 14 Dec: checked Suresh's static-timetable report and ran its test plan
  (`docs/static_timetable_verification.md`, `python -m simulator.efficiency`). Live dispatch
  clearly wins only when days are very uneven (vary 50%: 10.7 v 16.5 min) or a corridor gets
  a large crowd. Ordinary day, drift, delays, breakdowns: tie or small gain; re-planning the
  timetable covers missing crew and drift.
  Plan-first version (`PlanFirst`): in 17 simulated cases (12 days each), average wait never
  worse than the morning re-plan; ordinary day identical, rail failure 13.4 v 15.2 min, very
  uneven day 10.6 v 16.5 (live only is better on the rail failure, 11.0). It now corrects
  corridor shares from today's boardings (needs ticket data) and keeps 3 min between buses
  on a route unless they are full. 53 tests pass. (An earlier "18 cases" was a miscount.)
  Do not compare with "today's timetable" (20 min): the feed looks incomplete for route 37.
- Twin screen (14 Dec): `python -m simulator.record` writes `simulator/twin/twin.html` (open
  by double-click). Five scenarios, timetable against DepotBrain. Checked in the app browser
  with a trimmed copy of the data; Suresh has not tried it yet. Camera view is a drawing.
- Corridor split (14 Dec): design in `docs/corridor_split_model.md`. Only the rule "usual
  arrivals since each corridor's bus last passed" is built. In the twin, true shares would
  help only when a crowd wants one corridor (13.9 to 12.7 min).

## How to work with Suresh

Act as a senior architect and systems, AI and transport engineer. Do not agree blindly:
critique decisions and tie them to real ITS and operations-research practice. Test every
design choice with: "Would a transport authority realistically deploy this?" Suresh is new
to Claude Code, so explain app steps simply.

## Two chats

| Chat | Purpose | Edits |
|---|---|---|
| DepotBrain - Hackathon PPTs | Decks and submissions | `hackathon*/` |
| DepotBrain - Prototype | Design and code | `prototype/`, `docs/` |

The chats do not share memory. Pass information through files: after meaningful progress,
update "Status" below with the date. The PPT chat claims only what Status records as built
or measured. Do not edit the other chat's folders. Both chats share this folder, so commit
only your own files and do not switch branches.

## Layout

- `prototype/`: code; see `prototype/README.md`
- `docs/context/depotbrain_full_project_context.md`: complete design history. Read first.
- `docs/context/depotbrain_ppt_context.md` (27 Nov 2026): short context for slides
- `docs/context/bus_stop_passenger_counting_design_context.md` (26 Nov 2026): sensing research
- `hackathon/`: K! Hacks 4.0 submission
- `hackathon_scix/`: SciX Stage 1 submission

## Decisions that override the context files

Where these differ from `docs/context/`, follow this list.

- The prototype is independent of any hackathon (Suresh, 1 Dec). Hackathon plans and
  deadlines, including the SciX four-week demo, do not drive its design or order of work.
- The prototype is built by Suresh with Claude. Shriram gives insights, and Suresh shares
  progress with him.
- Build order (Suresh, 1 Dec): passenger counting first, then the simulator.
- Detector: YOLOX (Apache-2.0) run through OpenCV, avoiding AGPL-licensed packages that
  would complicate use by a transport authority. To be confirmed by tests.
- DepotBrain **replaces** the fixed timetable with demand-driven departures (Suresh's decision,
  27 Nov). This overrides "engineered schedule as default" in section 10 of the PPT context
  and sections 6 and 13 of the full context. The best static schedule remains the simulator
  baseline.
- Minimum buses per corridor = ceil(round trip time / target maximum wait), evenly spaced.
  Say "target maximum wait", not a guarantee.
- Fall back to history when a camera fails. Crew duties are planned in advance.
- Rollout order: simulator, shadow mode, limited trial, wider use.
- Primary sensing is an edge camera. The mmWave/ToF choice in the 26 Nov file is superseded
  (kept only as a fallback option).

- Plan first (Suresh, 14 Dec): DepotBrain builds the timetable each morning and runs it,
  changing it only when live data shows more people than usual. It must do everything the
  static timetable does, plus better. This refines the 27 Nov "replace the timetable".

## Design fixes

- Unmet demand = people waiting minus free seats on buses still approaching each stop
  (needs bus GPS). Summed corridor demand only ranks corridors; it overstates the bus count.
- Interleave with smooth weighted round-robin: each step, add every corridor's weight to its
  credit, pick the highest, subtract the total weight from it. Weights 5,3,2 give
  A B C A A B A C B A. The context files' "credit" wording omits the adding step.
- Anomalies: detection can be immediate, but the response is delayed by travel time.
  Fast correction is "designed for, to be tested".
- A full bus gives censored boarding data (a lower bound).
- Measure fuel per passenger-km.

## Pipeline

- Count only people who stay in the waiting zone for 10-15 s; one frame every 5-10 s.
- Send only count, confidence and time. Do not store video.
- Trusted count: camera offline, use history; confidence below 0.6, use
  c * live + (1 - c) * history (c = 0.5, live 30, history 20 gives 25); otherwise use live.
  The 0.6 threshold is a starting value to be tested. The SciX deck example (c = 0.6 giving
  26) sits on the boundary.
- Corridor split table keyed by (stop, hour, day type); sum over stops.
- Split update: (w_hist * p_hist + w_obs * observed) / (w_hist + w_obs).
- Starting accuracy target: at least 22 of 30 waiting people counted (about 75%).

## Rules for claims

- The only measurement is the 13 Dec detector check (borrowed footage, Claude's own marks);
  quote it only with those limits. Mark impact and all else as planned or to be tested.
- Stop-camera dispatch is **not new**: US patent 10,176,443 (Conduent, granted 2019) counts
  waiting people with stop cameras and sends a reserve bus past a threshold. IEEE Xplore
  10475621 covers counting at bus stops on edge hardware (seen only as a search excerpt).
- The angle to present: fair sharing across corridors, subtracting seats already coming,
  explained decisions, history fallback. Only a limited search was done.

## Team and hackathons

Suresh R (Team Lead), Shriram S (Co-Lead, AI/CV), Santhosh K (Data and Simulation),
Srijith T (Dashboard). CSE, 3rd year, Easwari Engineering College. Suresh and Shriram are
the main members.

- K! Hacks 4.0, Environment and Sustainability track, team "4Peru". Final files:
  `hackathon/DepotBrain_KHacks4_final.*`. Submission not confirmed.
- SciX Stage 1, Engineering category, team "Fantastic 4", deadline 30 Nov 2026. Final files:
  `hackathon_scix/DepotBrain_Fantastic4_final.*` (the files without `_final` are a rejected
  version). Submission not confirmed.
- SciX deck commits to a four-week demo: zone-based counting on a Raspberry Pi 5 at a campus
  mock stop, a three-corridor simulator against a fixed timetable, and a dashboard.

## Presentation style

Dark navy background with lime and teal accents, using the K! Hacks architecture diagram.
A white background was rejected.
