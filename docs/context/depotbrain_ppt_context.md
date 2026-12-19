# DepotBrain: Context File for PPT (Environment & Sustainability Track)

Use this file as the full project context to build the presentation. Everything here was decided in design discussions. Items marked **[TO MEASURE]** are NOT yet proven; do not present them as results.

---

## 1. One-line pitch
A demand-aware decision-support system for bus depots that replaces fixed-timetable dispatch with real-time, explainable dispatch based on how many passengers are actually waiting at stops, so fewer buses run empty or idle and fewer passengers are left stranded.

**Short pitch (30 sec):** Bus depots dispatch on a fixed schedule, blind to what is happening at the stops. You get packed buses on one route and empty buses on another, and on abnormal days (metro failure, festival, heavy rain, IPL match) the schedule cannot adapt. We put cameras at bus stops so the depot can see real-time demand and decide which corridor gets the next bus right now. Every corridor has a guaranteed maximum wait, and every dispatch decision can be explained.

**What it is NOT:** not a tracking app, not a passenger app, not a route optimizer. It is a decision engine for the depot dispatcher. Customer = the bus depot / transport authority. Passengers benefit indirectly.

## 2. Problem (Chennai / MTC context)
- Depots dispatch on static timetables with no knowledge of actual waiting demand.
- Consequences: long waits, overcrowding, underused buses on low-demand routes, poor fleet utilisation, fuel wastage, no response to sudden demand.
- Chennai-specific triggers: monsoon flooding and rain, Chennai Metro disruptions, IPL at Chepauk, festivals (Margazhi, Vinayagar Chaturthi, Marina crowds), college closing hours, road closures, accidents.
- Bus bunching is a known MTC complaint (2-3 buses arrive together, then a long gap).
- Chennai's transport agencies already deploy CCTV: MTC buses have cameras (front/rear entrances, gangway), depots/termini have cameras, and new Corporation shelters are being built with CCTV.

## 3. Environment & Sustainability angle
How better dispatch helps (qualitative; quantify only after simulation):
- **Less wasted fuel and emissions:** fewer near-empty buses running on low-demand corridors; fewer bus-km per passenger carried.
- **Less idling and bunching:** buses are sent where demand is, not on a fixed rhythm.
- **Higher bus load factor:** better occupancy makes each litre of fuel/each kWh serve more passengers.
- **Modal shift potential:** reliable, shorter waits make buses more attractive vs private vehicles, reducing car/two-wheeler emissions and congestion.
- **Resilience:** fast recovery on disruption days (rain, floods, metro failure) when people would otherwise switch to private vehicles.
- Works for diesel or electric fleets; for EV fleets, better dispatch reduces unnecessary kWh and charging pressure.

**Metrics to report once simulated [TO MEASURE]:** bus-km saved, fuel/energy per passenger-km, load factor/occupancy, average and 95th-percentile waiting time, % trips overcrowded, CO2 estimate from bus-km saved. Do NOT show numbers on slides unless they come from the simulator.

## 4. Solution: five-layer architecture
1. **Observation Layer:** cameras at stops count waiting passengers (primary sensing).
2. **Demand Intelligence Layer:** trusted count, corridor split estimation, aggregation.
3. **Decision Layer (Depot Brain):** bus requirement, interleaved dispatch, threshold dispatch, fleet awareness.
4. **Execution Layer:** dispatch instructions to drivers/depot (human-in-the-loop at first: the system recommends, the dispatcher confirms).
5. **Feedback Layer:** compare prediction to actual boarding, update the model.

Design principles: explainable (every dispatch states its reason), modular (every subsystem replaceable), simulation before deployment, engineering-first, AI only where it adds value, advisory/human-in-the-loop before any automation.

## 5. Core pipeline (one cycle, every few minutes)
1. **Trusted count per stop:** from camera count, confidence, timestamp, camera status.
   - Camera offline -> use historical expected count (stop, hour, day-type).
   - Low confidence -> blend: `trusted = conf * live + (1 - conf) * historical`.
   - Else use live count.
2. **Corridor split per stop:** share of waiting passengers heading to each corridor. Uses a historical split table by (stop, hour, day-type). The split is mostly stable, and only a ranking/relative weight is needed, not exact proportions.
3. **Stop corridor demand** = trusted count x split.
4. **Aggregate per corridor** = sum over all its stops. Random per-stop noise cancels out across stops; systematic bias does not, so audit per-corridor bias.
5. **Required buses** per corridor = ceil(corridor demand / bus capacity). These are the weights.
6. **Dispatch decision:** threshold check first, else weighted interleaving (below).
7. **Log the reason** for each dispatch.
8. **Feedback:** observe boarding, update split; push data to the long-term table after anomalies.

## 6. Dispatch algorithms
**Interleaved (weighted) dispatch:** if A needs 5 buses, B 3, C 2, do not send AAAAABBCC. Interleave, e.g. A B A C A B A C A B, so every corridor keeps getting service while high-demand corridors get more. Same family as weighted round-robin / fair queuing. Mechanism: each corridor holds a credit equal to its weight; pick the highest credit; reduce the picked corridor's credit so others get turns.

**Threshold dispatch (starvation prevention):** each corridor has a max-waiting-time threshold. If time since the last dispatch exceeds it, force a dispatch for that corridor regardless of demand weights. Guarantees no corridor is ignored.

**Fleet awareness:** track available, dispatched, returning and reserve buses. Dispatch only what exists. Account for depot-to-corridor travel time (deadhead cost) when forcing a dispatch.

**Example explanation shown to the dispatcher:** "Bus sent to Corridor A: weight 5, rotation slot 2." / "Bus sent to Corridor C: waiting time exceeded threshold."

## 7. Anomaly handling (metro failure, festival, IPL, rain, accident)
Key insight: anomalies are mostly **volume shocks** (many more people than usual), not changes in where people want to go. The camera sees volume directly. The corridor split of unusual crowds is not predictable, so the system does not pretend to predict it.

Three stages: **detect quickly, assume conservatively, correct fast.**
1. **Detection:** compare live count to the historical baseline (z-score or % deviation) per stop.
2. **Context resolution:** match to external signals (metro status, event calendar, weather, road closures). Recurring known events (e.g. matches at the same stadium) can get their own learned profile over time.
3. **Fast online correction:** dispatch the first bus using the last regular split, flagged low-confidence / anomaly mode. When the bus boards, observe the real boarding share and update:
   `updated_split = (w_hist * p_hist + w_obs * observed_fraction) / (w_hist + w_obs)`
   `observed_fraction = boarded_for_this_corridor / waiting_before_bus`, `w_obs` grows with sample size, `w_hist` is set low in anomaly mode and decays each cycle. Result: the estimate converges within 1-2 bus cycles. This is classical Bayesian-style weighted estimation (no heavy ML needed), fully auditable. If the bus was full, the boarding count is a lower bound (censored data), so lower its confidence.
   The updated split is stored as state and reused for the following cycles until the anomaly ends; afterwards the data goes into the long-term table.
During uncertainty, interleaving + threshold dispatch protect other corridors from a wrong estimate.

## 8. Sensing: why cameras, how they work (decision after research)
Alternatives that were researched and REJECTED: phone detection via Wi-Fi/Bluetooth/app/private cell tower/emergency mode/Doppler (needs passenger effort or operator cooperation; MAC randomization; illegal to impersonate towers; privacy law), RFID/NFC. mmWave radar/ToF remain a possible fallback or complement.

**Chosen primary: edge camera counting.**
- **Mounting:** under the roof's front edge of the enclosed shelter, tilted down about 45-60 degrees (heads/shoulders visible, less occlusion). Do not mount across the road (traffic and buses block the view). Long shelter -> 2 cameras with non-overlapping zones (no double counting).
- **Compute:** runs locally on a small board per stop (Raspberry Pi 5 class, optionally with an accelerator; Jetson Orin Nano class as a higher option). Only a count + confidence + timestamp is sent to the depot: no video streaming, no central GPU servers. Frame rate needed is only about one frame every 5-10 seconds. [Hardware prices/performance need verification; retail figures only.]
- **Counting only waiting people:** draw a floor polygon for the waiting zone; count only people whose position stays in the zone for 10-15 seconds (walkers cross in about 2-4 seconds). Position-based dwell is robust to tracking ID loss. Mask posters/ad panels and train with negative examples. Use density estimation when too crowded to detect individuals.
- **Transfer passengers:** people who alight and keep waiting for another bus ARE demand; the dwell filter counts them automatically.
- **Weather:** rain/haze degrade counting models (research shows this); mitigate with fine-tuning on own rainy/night footage, synthetic rain augmentation, lens hood/coating, IR at night, vented housing for humidity, and a confidence value that drops when image quality is poor. Chennai has rain/dust/humidity, not snow.
- **Camera fault / low confidence:** fall back to historical expected count (degraded mode built in from day one).
- **Privacy:** process frames in memory, store nothing, transmit only counts (confirm with the authority; DPDP Act considerations).
- **Open depot stops:** multiple cameras with non-overlapping zones on poles; harder (no walls, more passers-by). Terminus bays may be route-specific, which simplifies the split.
- **Accuracy [TO MEASURE]:** real accuracy at Chennai stops in crowds/night/rain is unknown until a pilot (hand-count about 100 frames, one week of footage including a rainy day, compare). Undercounting in crowds is expected and is corrected by calibration against manual counts.

## 9. Boarding estimation and learning loop
- Stop-side: `boarded ~ count before arrival + arrivals during stop - count after departure` (approximate; people waiting for other routes remain; a full bus leaves people behind, and that leftover count is direct evidence of unmet demand).
- Bus-side (better labels, needs MTC cooperation): MTC buses already carry door/gangway cameras; research shows door line-crossing counts with detection+tracking on existing onboard CCTV. Gives boarding per bus/route. Access to live/recorded footage is unverified.
- Feedback loop: prediction -> actual boarding -> error -> update. This is supervised/online estimation, not reinforcement learning.

## 10. Why not just a well-engineered static schedule? (expect this question)
- Corridor split is relatively stable; a static schedule already captures averages. We concede that.
- What a static schedule cannot see: **live passenger volume** (anomalies), **bunching/delays**, and **live fleet availability**. Anomalies are mostly volume events.
- Honest claim: modest gain on normal days, large gain on disruption days **[TO MEASURE in simulator]**. The simulator must use the best engineered static schedule as the baseline.
- Safe design: default to the engineered schedule; deviate only when live demand is high-confidence. Schedule = fallback if cameras fail.
- Limits: dispatch cannot create buses; if the whole fleet is short, gains are smaller.

## 11. "Is it AI?" framing
DepotBrain is a decision-support system: ML where it adds value (corridor split estimation, anomaly-type context), wrapped in transparent, auditable operations-research logic (weighted interleaving, threshold fairness, fleet constraints). Explainable by design; automation of physical dispatch comes later after a track record. Avoid claiming "fully autonomous" or "optimal"; say "explainable, fairness-constrained dispatch decisions."

## 12. Roadmap (phases)
1 Problem definition -> 2 Requirements -> 3 Architecture -> 4 Data design -> 5 Algorithm design -> 6 **Simulator** (demand scenarios, fleet sizes, anomalies, camera noise/failure, static-schedule baseline) -> 7 Computer vision module (counting) -> 8 Demand intelligence module -> 9 Depot Brain -> 10 Dashboard -> 11 Evaluation (waiting time, occupancy, fleet utilisation, fairness, dispatch efficiency, anomaly response, throughput; plus fuel/bus-km/emissions for this track).
Next steps: one-stop camera pilot (near campus if permissions are hard) in parallel with the simulator; the simulator also finds how accurate counting must be (inject sensor noise/bias and see dispatch quality).
Long-term (later, not now): depot-to-depot coordination across the whole network; prove the single-depot case first.

## 13. Honest risks and limits (include a short version in the deck)
- Camera accuracy in crowds/night/rain unproven (pilot needed).
- Boarding labels depend on MTC data access.
- Privacy/approval path for stop cameras.
- Gains depend on demand variability and fleet slack.
- No results yet: the project is at design stage with a simulator and pilot planned. Do NOT claim built/deployed/measured improvements.

## 14. Suggested slide outline (about 10-12 slides)
1. Title + one-line pitch + track (Environment & Sustainability)
2. Problem: static timetables are blind (Chennai examples: bunching, monsoon, metro failure, IPL)
3. Environmental cost: empty/idle buses, fuel waste, passengers pushed to private vehicles
4. Solution overview: DepotBrain (what it is / is not)
5. Architecture: five layers diagram
6. Real-time demand: camera at stop -> count -> corridor split -> aggregation
7. Fair dispatch: interleaving + threshold (with the A/B/C example)
8. Anomaly response: detect -> resolve -> fast correct (1-2 bus cycles)
9. Feasibility: edge compute, privacy, cost, fallback when cameras fail, human-in-the-loop
10. Why not just a better timetable? (baseline comparison)
11. Sustainability impact and evaluation plan (metrics, simulator; mark as planned)
12. Roadmap + risks + ask/next step (pilot with a transport authority)
Design tip: one diagram for architecture, one for the dispatch example, one for the anomaly flow; keep text short.
