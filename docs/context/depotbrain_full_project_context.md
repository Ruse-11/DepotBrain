# DepotBrain: Complete Project Context

Self-contained record of the whole design conversation: what the project is, every idea proposed, what was rejected and why, corrections made along the way, and the design we are in now. Written so a new chat with no history can continue the work.

**Conventions**
- **[TO MEASURE]** = not proven; needs the simulator or a pilot. Never present as a result.
- **[UNVERIFIED]** = from general knowledge or a single search result; check before relying on it.
- Status: **design stage only.** Nothing is built, simulated, deployed or measured yet. Do not claim otherwise (resume, PPT, pitch).

**Instructions for the assistant reading this:** the user explicitly wants a senior architect / systems engineer / AI engineer / transport-systems expert who does NOT blindly agree, critiques every decision, and relates choices to real ITS and operations-research principles. Keep that stance. Every design decision must answer: "Would a transport authority realistically deploy this?"

---

## 1. About the user and the goal
- 3rd-year CSE student at Easwari Engineering College (SRM Easwari), Ramapuram, Chennai; semester V, 2026-27.
- Calls this their "dream project". Strong belief in it, though many people seemed uninterested.
- Core aim: not theoretical. It must be **deployable and feasible** and genuinely help Chennai bus commuters (and other cities), in a form a government could adopt.
- Now preparing a PPT for a hackathon-style submission under the **Environment & Sustainability** track (other tracks offered: Women Empowerment, FinTech, Health Tech, Disaster Management, Agentic AI).
- Constraint noted: limited Claude usage credits; wants context files to continue in a Pro account chat.

## 2. The original brief (the "bus prompt")
- **Domain:** public bus transportation. **Customer:** the bus depot (passengers benefit indirectly).
- **Core problem:** depots dispatch on static schedules/timetables, blind to actual passenger demand at the stops they serve. Consequences: long waits, overcrowding, underused buses on low-demand routes, poor fleet utilisation, fuel wastage, no response to abnormal demand, low satisfaction.
- **Anomaly triggers named:** metro failure, festivals, sporting events, heavy rain, road closures, accidents, college closing hours, political gatherings.
- **Vision:** an Intelligent Decision Support System; each depot runs the **Depot Brain**, which receives demand from every stop on the corridors the depot serves and decides which corridor gets buses, how many, in what order, when low-demand corridors must still be served, and how to react to spikes.
- **Explicitly NOT:** a bus tracking app, a passenger counting app, or a route optimiser (those are supporting modules). The product is the depot decision engine.
- **Five layers:** Observation -> Demand Intelligence -> Decision -> Execution -> Feedback. Each modular and independently justifiable.
- **Principles:** every decision explainable; every assumption realistic; simulation before deployment; modular; engineering-first (architecture before implementation, algorithms before UI, data models before coding); AI only where it genuinely helps.
- **Roadmap (11 phases):** 1 Problem definition; 2 Requirements; 3 System architecture; 4 Data design; 5 Algorithm design; 6 Simulation framework; 7 Computer vision module; 8 Demand intelligence module; 9 Depot Brain; 10 Dashboard; 11 Evaluation (waiting-time reduction, occupancy, fleet utilisation, fairness, dispatch efficiency, anomaly response, throughput).

## 3. Early assessment of the problem statement (my first opinion)
**Strengths:** correct choice of customer (depot, not passenger app); separating three products (passenger app, route optimiser, dispatch engine) and keeping only the hard, valuable one (operations control); demand-aware vs schedule-aware framing matches headway/demand-responsive dispatch in ITS literature; counting vs destination-inference separated; interleaved + threshold dispatch is sound OR (weighted round-robin / fair queuing with aging). Note: references to TriMet/TfL were loose analogies [UNVERIFIED].

**Pushbacks raised:**
1. Camera as sole source of truth is a risk (occlusion, night, rain, uptime/maintenance, privacy/procurement). A **degraded-mode fallback** (historical demand + schedule prior) must exist from day one.
2. Corridor demand estimation is the hardest ML part: a camera cannot see destination; it must be inferred from history/context. Accuracy depends on how many corridors overlap at a stop.
3. Dispatch should include **deadhead / depot-to-corridor travel cost**.
4. The simulator must inject camera failure and occlusion noise, not just clean demand.
5. Pitch framing: lead with the felt pain and the fairness guarantee, not the layer diagram.

**Pitch (tightened):** "Bus depots dispatch on a fixed schedule, blind to what is happening at the stops. We put cameras at stops so the depot can see real-time demand and decide which corridor gets the next bus right now, with a guaranteed maximum wait for every corridor and an explanation for every decision. It is a decision engine for the dispatcher, not a tracking app." One-liner: "We're building the decision engine that tells a bus depot which corridor needs a bus right now, based on real demand at stops, not fixed timetables."

## 4. Core pipeline (the centerpiece; one cycle every few minutes)
```
FOR EACH STOP:
 1. trusted_count = f(camera_count, confidence, timestamp, camera_status)
 2. current_split = anomaly_mode ? last_updated_split : historical_split_table(stop, hour, day_type)
 3. stop_corridor_demand[c] = trusted_count * current_split[c]
FOR EACH CORRIDOR:
 4. corridor_demand[c] = SUM over its stops
 5. required_buses[c] = ceil(corridor_demand[c] / bus_capacity)   (limited by fleet) -> the WEIGHTS
 6. waiting_time[c] = time since last dispatch
DISPATCH (once per cycle):
 7. if any waiting_time[c] > threshold: force_dispatch(c)   (bypasses weights)
    else: next = weighted_round_robin(required_buses)
 8. dispatch + LOG exact reason
ON BUS ARRIVAL (async):
 9. if stop in anomaly mode: observed_fraction = boarded/waiting_before;
    updated_split = bayesian_blend(...); STORE it (persists to next cycles); w_hist *= decay
10. when anomaly subsides: anomaly_mode=False; push observed data to long-term table (slow update)
```
Five questions it answers: how many people are really here (trusted count) -> which corridor do they want (split) -> how much does each corridor need (aggregate -> weights) -> what is the fair order (interleaving) -> is anyone starving (threshold).

### 4.1 Trusted count (deterministic, no ML)
Inputs: Passenger Count, Confidence, Timestamp, Camera Status.
```
if camera offline:      trusted = historical_expected(stop, hour, day_type); source = fallback
elif confidence < 0.6:  trusted = conf*live + (1-conf)*historical;            source = blended
else:                   trusted = live;                                         source = live
```
`historical_expected` = lookup table of past averages by (stop, hour, day-of-week/holiday flag). Never reach for ML where a lookup works.

### 4.2 Corridor split
- Camera cannot see destinations, so split is a **learned prior from history**, with training labels from **boarding data** (ticket/smart-card taps, conductor counts, GPS-linked occupancy deltas, or a manual survey bootstrap; availability at MTC unknown).
- **Stage 1 (ships first):** historical proportion table per (stop, hour-bucket, day-type). Explainable: "Corridor A got 3 buses because historically 55% of waiting passengers here at this hour go to A."
- **Stage 2:** gradient-boosted trees (LightGBM/XGBoost), not deep learning (small tabular data; explainable). Features: stop, hour, day, holiday/event flag, count trend, weather, anomaly flags. Needed mainly where history breaks (anomalies).
- **Stage 3 cold start:** route-network prior (split by corridor's system-wide demand share); never return "no data".
- **Key simplification (user's insight):** we need only a **ranking / relative weight** per corridor, not an exact distribution ("a decision-sufficient statistic"). Scores (weights), not just an order, because interleaving needs weights.
- **Aggregation insight (user's):** summing over the many stops of a corridor cancels *random* per-stop error (variance of a sum grows ~sqrt(n)). It does NOT cancel *systematic bias* (compounds). So validate per-corridor bias over many days, and calibrate.
- "Should work perfectly" was rejected as a goal: target is "better than a fixed schedule, degrades gracefully, every decision traceable", with fairness mechanisms absorbing estimation error.

## 5. Dispatch algorithms
**Interleaved (weighted) dispatch:** A needs 5, B 3, C 2. Not AAAAABBCC but e.g. `A B A C A B A C A B`. High demand gets more slots, others never ignored. Same class as weighted round-robin / largest remainder / weighted fair queuing. Procedure: each corridor has a credit = weight; pick highest credit; reduce the picked corridor's credit by the total weight so others get turns; repeat (smooth weighted round-robin).

**Threshold dispatch:** each corridor has a max-wait threshold; if exceeded, force a dispatch regardless of weights (prevents starvation). Interleaving alone cannot guarantee fairness for persistently low-demand corridors.

**Fleet awareness:** track available, dispatched, returning, reserve buses; dispatch only what exists; account for deadhead travel from depot to corridor (opportunity cost of forced dispatches).

**Explainability examples:** "Dispatched to Corridor A: weight 5, rotation slot 2." / "Dispatched to Corridor C: waiting time exceeded threshold."

## 6. Static schedule vs dynamic system (the user's biggest worry)
User asked: if split is consistent, why not a well-engineered statistical static schedule? Does that kill the project?
- **Answer: no, but it is the real baseline and the strongest competitor.** Real timetables are already built from ridership studies.
- **Decomposition:** corridor split = low volatility (stable, learnable); **passenger volume = high volatility** (what a schedule cannot see). Anomalies are mostly **volume shocks**, not split shocks (a stranded metro rider still wants the same direction, but hundreds more are present). Live demand = historical split x live count -> fundamentally dynamic.
- Third independent reason: **live fleet state** (which buses are actually available) cannot be precomputed; also bunching/delays break timetables daily (MTC bunching complaint).
- Secondary: some anomalies also skew the split (metro failure pushes riders to parallel corridors).
- **Honest claim:** modest gain on normal days, large on disruption days **[TO MEASURE]**. Possible real threats: very predictable demand + enough buses; short fleet (dispatch cannot create buses); noisy camera data causing overreaction; hard constraints (driver duty, maintenance, depot-to-corridor time); depot only controls departures, not buses already on the road.
- **Design response:** use the best engineered static schedule as the default and fallback; let live demand override only at high confidence; benchmark the simulator against the *best* static schedule on normal, high-variance and anomaly days separately; measure real demand variability on a corridor with manual counts.
- User thought software with real-time data and (later) depot-to-depot coordination would beat the schedule "very well". My view: plausible on disruption days, not guaranteed overall; depot-to-depot is a later phase, prove single-depot first.

## 7. Anomaly handling (metro failure, festival, IPL, rain, accident)
**Problem:** volume shock + behavioural shift (unusual crowds may not follow the historical split). Volume is directly measurable; corridor preference is not, and the historical model is exactly what is invalid. So do NOT predict the unknowable and do NOT apply the stale split blindly: **detect quickly, assume conservatively, correct fast.**

**Three stages**
1. **Detection:** live count vs historical baseline per stop (z-score or % deviation). No ML, no destination knowledge.
2. **Context resolution:** match to external signals (metro status feeds, event calendars, weather API, road closures). Known causes become rule-based overrides (e.g., metro down -> stops near that line, corridors parallel to it). Recurring events (a stadium with fixed matches) get their own learned split profile over time. Unresolved anomalies go to stage 3 with fallback.
3. **Fast online correction:** first response bus uses the last regular split, flagged **low-confidence / anomaly mode** (explainable: "dispatched using pre-anomaly split, awaiting boarding data"). Observe boarding when it arrives; blend:
```
observed_fraction_A = k_A / N_before          (k_A boarded corridor A; N_before waiting)
updated_split_A = (w_hist * p_hist_A + w_obs * observed_fraction_A) / (w_hist + w_obs)
```
- `w_hist` deliberately small in anomaly mode (e.g., equals ~2 samples vs normal ~60) and/or decays: `w_hist(t+1) = decay * w_hist(t)`, decay ~0.3. `w_obs` proportional to sample size N_before.
- Same form as a Beta-Binomial / Bayesian conjugate update, exponential smoothing, Kalman-style prior+evidence blending; no trained model, fully auditable.
- **Censored data caveat:** if the bus filled and people were left behind, k_A is only a lower bound; lower its confidence instead of treating it as exact.
- **Worked example:** historical split A = 0.50. Anomaly: w_hist = 2. Cycle 1: N=90, k=63, fraction 0.70, w_obs = 9 -> (2*0.50 + 9*0.70)/11 = **0.664**. Cycle 2: w_hist decays to 0.6; N=75, k=54, fraction 0.72, w_obs 7.5 -> (0.6*0.664 + 7.5*0.72)/8.1 = **0.716**. Converges in about two bus cycles.
- **Persistence:** the updated split is stored as per-stop state and reused every cycle until the anomaly ends (it is not a one-off); afterwards the observed boarding data is pushed into the long-term historical table (slow, days/weeks; the original Phase 8 feedback loop). Recurring anomaly types eventually get their own profile.
- While confidence is low, interleaving + threshold dispatch protect other corridors from a wrong estimate. The two layers compensate each other's blind spots.
- Dispatch recommendation first (human-in-the-loop), not unsupervised action.

## 8. "AI brain" framing (user wanted DepotBrain to be an autonomous AI)
My pushback (accepted as the working stance): the described capabilities (anomaly detection, reaction, stop-level diversion, "optimal decisions") are already the modular pipeline above; relabelling it "an autonomous AI" adds risk, not capability.
- Breaks explainability (a stated principle) and regulatory acceptability.
- Autonomous physical rerouting is safety-critical; real ITS keeps **human-in-the-loop** (system recommends, dispatcher confirms); autonomy is earned later.
- "Optimal" needs an objective function; trade-offs (wait time vs fairness) are explicit design choices; say "explainable, fairness-constrained dispatch".
- Anomalies are detectable and correctable, not predictable.
- Legitimate ML parts: corridor split estimation, anomaly-type classification, recency-weighted updates, all inside transparent dispatch logic.
- Suggested staged-autonomy roadmap: advisory-only first, automation later after a track record.

## 9. Sensing: the long journey (full record)

### 9.1 Why cameras were first rejected by the user
Occlusion of heads, posters/passers-by being counted, boarding detection needing heavy processing, privacy, weather/lighting sensitivity, high compute (GPUs) for many stops continuously.

### 9.2 Ideas explored and rejected (from the user's research document, "Dream Bus")
**Constraints that emerged:** (1) no passenger involvement (no app, Bluetooth, Wi-Fi, GPS, profile), (2) avoid dependence on telecom operators, (3) low ongoing processing cost (one-time hardware cost acceptable), (4) approximate counts acceptable (target: report at least ~22 when 30 are present, about 75%), (5) privacy: no faces/identifiable images, (6) Chennai conditions: heavy monsoon rain, dust, humidity, strong sun/heat (35-40 C), footpath stops with many passers-by.

| Idea | Why rejected |
|---|---|
| Stop broadcasts Wi-Fi/Bluetooth; phones join; leaving phone = boarded | Many phones keep radios off; MAC randomisation (iOS/Android) makes one phone look like many; probes rare; BLE worse. Only a weak auxiliary signal. |
| RFID / NFC | Phones have no passive RFID; NFC is cm-range and needs a tap; UHF readers cannot see a bare phone |
| App-based (BLE beacon, GPS geofence, Wi-Fi Aware/RTT) | Needs install + permissions; GPS 5-15 m, geofence lag tens of seconds to minutes; counts only app users |
| Private cell "bus stop tower" (user's idea, maybe BSNL) | Modem (not user/app) chooses cells from SIM-allowed lists; auth needs operator core network; Android apps cannot control the baseband; fake base station / IMSI catcher is illegal in India (Telegraph Act, licensing) and can block emergency calls; spectrum licensed; BSNL-only sees few users; Doppler cannot tell waiting from passing (walker at 1.8 GHz ~8 Hz shift, bus ~50 Hz, radial motion only); cell-level location tens-hundreds of m |
| Emergency (no-SIM) mode / cell broadcast | True that SIM-less phones listen and can emergency-attach, but SIM phones stay on their operator; phones only transmit on dialing emergency; broadcast is one-way; collecting IMEI = personal data (DPDP Act) |
| Wi-Fi Passpoint / OpenRoaming | Needs Wi-Fi on and one-time setup; violates no-passenger-effort; covers only opted-in |
| Operator partnership (multi-operator small cell) | Technically possible, but needs Jio, Airtel, Vi, BSNL at every stop; 10s of metres range counts passers-by/shops; idle phones logged only at area boundaries; cannot tell boarding; DPDP/Telecom Act; huge cost. A single-operator 3-5 stop pilot was the only sensible test; user judged it a dead end. |

### 9.3 Direction that survived at that point: count bodies, not devices
Active sensors (radar, LiDAR/ToF, ultrasound, thermal) send a wave and time the echo (distance = speed x time / 2), giving 3D data with no faces.
- mmWave radar (60/77 GHz): weather-proof, dark-proof, tiny data, cheap; weak: coarse resolution, stationary people can fade, crowds merge.
- LiDAR/ToF: dense 3D; degraded by heavy rain, fog, dust, sun; costlier.
- Thermal array: works at night, cheap low-res; low contrast near body temperature.
- Ultrasound (~40 kHz): very cheap; good for presence not counting; wind/temperature/noise issues.
- **Overhead mounting** largely removes head occlusion. mmWave favoured for Chennai (TI IWR6843/IWR1843, Infineon BGT60 with on-chip processing). Rough per-stop hardware guess Rs 8,000-20,000 [UNVERIFIED].
- mmWave weaknesses: still people (clutter filtering removes zero-velocity; workarounds: breathing micro-motion, background subtraction, tracker keeping stationary tracks); crowds (angular resolution ~15 deg, ~0.8 m floor cell at 3 m vs people ~0.4-0.5 m apart; workarounds: overhead height separation, occupied-area to headcount calibration curve, two sensors, ToF at busy stops). Expected: good at 1-10 people, 10-25% undercount at 10-25, worse beyond [UNVERIFIED].
- "Enter, track, remove" with 3D mapping: works for sparse stops, breaks in crowds (sparse point cloud, merged clusters, lost tracks, drift).

### 9.4 The "box" design (boundary-crossing net count)
Stop as a box; sensors at each entry boundary count in/out; net inside = in - out. Right: same principle as bus door counters; avoids separating crowds; tiny processing. Problems: direction needs two beams; open sides 3-5 m too wide for beams (overhead ToF/mmWave at each entrance ~90-95% at door widths); footpath pass-through inflates count; unseen crossings (road side, two-wheelers, hawkers, gaps); groups/umbrellas; **drift** (e.g., 5% miss over 300 crossings/day -> 10-15 people error). Fix: re-anchor with a presence sensor when the stop is empty, or area-based occupancy estimate for busy stops. Fit by stop type: enclosed (good), semi-open (fair), open pole stop (poor); open stops use one overhead mmWave area-based occupancy. Calibrate against manual counts at a few stops.
- User's variant: three sides (back enclosed); side sensors count in/out; front (bus steps) sensor counts alighting and transmits to the stop.

### 9.5 My critique of the box and the pivot back to cameras
- The user's context doc rejected cameras partly on assumptions of centralised compute; but **edge processing makes compute per stop small** and only counts leave the device.
- **Net count is an integrator -> drift**; reset works worst at busy stops that never empty. Needs several sensors per stop x thousands of stops. Alternatives: use entry rate (gross arrivals) instead of net count; re-anchor at every bus departure (leftover count after a departure with room is a strong anchor).
- **Accuracy target should be derived from the dispatch logic**, not arbitrary (the 22/30 figure): inject sensor noise/bias in the simulator and measure how dispatch quality degrades.
- Tiered sensing: instrument interchanges/high-variance stops, estimate others from history and neighbours; use bus-side data (ticketing, door counters, load at departure).
- **Keep sensing pluggable:** the Observation Layer interface (count, confidence, timestamp, status) is the same whatever the sensor.
- I proposed measuring the **stock** (one overhead sensor giving current occupancy, no drift, saturation = "at least N, crowded") instead of flows; first leaned mmWave, then, after user questions and research, **camera became primary** (the user found it the most convincing).

## 10. FINAL sensing design: edge camera counting (current state)
User's three primary issues + one extra, with conclusions:

**Issue 1: Mounting.** Do not mount across the road (traffic, kerb, bus bodies block view). Mount **under the roof's front edge inside the shelter, tilted down ~45-60 degrees** to see heads/shoulders from above/inside (less lower-body occlusion; works with a head-focused detector). Perfect coverage not required: a consistent undercount is calibratable. Long shelters: 2 cameras with **non-overlapping zones** (sum, no cross-camera matching; if overlapping, calibrate to a common floor plan and merge by floor position, no faces needed). Ad panels/posters must be masked. Before buying: tape a phone to a pole at 2-3 candidate positions for a day.

**Issue 2: Compute.** Local at each stop; only count + confidence + timestamp transmitted; no video bandwidth, no central GPU servers. Need ~1 frame per 5-10 s. Reference points from search [UNVERIFIED, retail only]: Raspberry Pi 5 CPU running YOLO26n (NCNN) ~67 ms/image (~15 FPS); Raspberry Pi AI Kit (Hailo-8L, 13 TOPS) was ~$70 + Pi 5 ~$80, kit now discontinued (replaced by AI HAT+); Jetson Orin Nano module $199-$299, 30-60+ FPS on YOLO-class. Start with Pi 5; move up only if tests show need. Benchmark on the real board.

**Issue 3: Count only waiting people.** Draw a floor polygon; count only positions that stay in the zone for **10-15 s** (a walker crosses 3-6 m in ~2-4 s; the user's 30 s is longer than needed). Position-based dwell (not identity tracking). Dwell-time/zone rules are standard in video analytics. Posters: reference empty-stop image, mask static detections, add negatives; head detector instead of full-body; density estimation for packed crowds; report "crowded, at least N" when saturated (enough for ranking).
- **Transfer passengers ARE demand.** I wrongly said alighting passengers are not demand; corrected: anyone who stays in the zone past the dwell threshold counts, however they arrived. Do NOT freeze the count when a bus is at the stop; let it settle shortly after departure. A step/door sensor counting alighters gives an early signal of incoming transfer demand (useful at interchanges). Transferees may need a different split (condition on which bus just arrived), only after a pilot shows the transfer share is big.

**Weather/faults.** Counting models degrade in rain/haze (ICCV 2023 "Counting Crowds in Bad Weather"; rain images ~3% of JHU-Crowd++; MQCL method cut adverse-weather error 22%). Mitigation: fine-tune on own rainy/night footage, synthetic rain augmentation, lens hood/coating, IR at night, vented/desiccant housing (condensation and wind-driven rain/dust still occur even inside a shelter; correcting the user's assumption that the lens will not fog), periodic cleaning, and a **confidence value that drops with blur/darkness/erratic counts**, triggering the historical fallback. Chennai: rain, dust, humidity; no snow. Camera offline -> fallback to historical count.

**Privacy.** Process frames in memory, store nothing, send only numbers; high overhead angle makes faces hard to see; DPDP Act concerns if identifiable video is stored/transmitted; confirm approval route with the authority.

**Depot / open stops.** Most intermediate stops are enclosed; depot stops mostly open space. Handle with multiple cameras on poles/gantries with non-overlapping zones; harder (fuzzy boundaries, passers-by). Terminus bays may be route-specific, simplifying the split. MTC already has depot/terminus cameras [security cameras; reuse needs permission].

**Accuracy [TO MEASURE]:** an older bus-stop study reported ~80% accuracy outdoors vs ~97% indoors (older methods; newer detectors should be better, but measure). Real accuracy in crowds/night/rain is unknown until a pilot.

**Issue 4: Boarding estimate and learning.**
- Stop-side: `boarded ~ count before arrival + arrivals during stop - count after departure`. Noise: people waiting for other routes stay; some walk away; full buses leave people (leftover count = direct unmet-demand evidence, and boarding is then a lower bound).
- Bus-side (better labels, needs MTC cooperation): MTC buses carry cameras (front and rear entrances, gangway); research shows door line-crossing counts with YOLO + tracking on existing onboard CCTV, tying boardings to a bus and route. Live/recorded access unverified. Use the stop-side before/after as an independent cross-check.
- **Not reinforcement learning:** boarding counts are labels; the update is the confidence-weighted blend.

**Chennai infrastructure facts found [from news search, check currency]:** CCTV + panic buttons + loudspeakers on ~2,330 MTC buses (second phase) with 63 depots/terminus camera locations and 6,990 CCTV cameras installed on buses; 66 locations covering termini and bus stops; project funded ~Rs 72.25 crore under the Nirbhaya Fund; ICCC at MTC HQ. New Greater Chennai Corporation shelters (e.g., six in Perambur) are being built with CCTV linked to police HQ and the Corporation's ICCC; AC shelters with CCTV under CSR. A TCE "smart bus shelter" specification calls for one IP bullet camera with IR and one IP dome camera per shelter, powered over Ethernet. Mounting points, power and network may already exist, but those cameras are for security and reuse needs permission.

## 11. Pilot plan (next real-world step)
1. One enclosed shelter (ideally near campus if permissions are hard; film only from a safe, legal position with permission).
2. Pi + camera under roof front edge at 2-3 candidate positions (test with a phone first).
3. Record ~1 week including a rainy day and night hours.
4. Hand-count ~100 sample frames (including crowded ones); compare with system counts.
5. Measure error by crowd level / night / rain; fit an undercount correction curve; test the dwell threshold; test confidence drop and fallback.
6. Use the measured error to set the noise model in the simulator.
Also (from the mmWave plan, if used as a comparison): reference counts 2-3 h peak and off-peak, volunteer tests with 5-20 still people, drift with/without resets over a day, boarding estimate vs bus door counters.

## 12. Simulator (Phase 6) requirements
- Demand scenarios (normal day, high-variance day, anomalies: metro failure, festival, IPL, rain), different fleet sizes, camera noise/bias/occlusion/failure injection, and confidence behaviour.
- **Baselines:** the best engineered static schedule (and a naive timetable), evaluate normal / high-variance / anomaly days separately.
- Measure: waiting time (mean, 95th percentile), overcrowding, occupancy/load factor, fleet utilisation, fairness (max wait per corridor), dispatch efficiency, anomaly response time, throughput; for sustainability add bus-km, fuel/energy per passenger-km, CO2 estimate.
- Use it to find the **required** counting accuracy (sensitivity test) instead of assuming 75%.
- Seed with Chennai parameters (route structure, headways, rough volumes from public sources/manual counts).

## 13. Chennai grounding and deployability ideas
- Anchor to one real MTC corridor cluster (e.g., feeding Tambaram, Koyambedu or T Nagar) instead of "Corridor A/B/C".
- Chennai-specific anomaly triggers: monsoon flooding on low-lying stretches, Marina/temple festival crowds (Vinayagar Chaturthi, Margazhi), IPL at Chepauk, college-hour surges (Anna University/SRM corridors), Chennai Metro disruptions.
- Be honest about the data gap: MTC boarding/validator data likely not accessible to a student; bootstrap labels via manual counting pilots, a few instrumented stops, simulation first.
- Deployment safety: engineered schedule as default and fallback; live demand overrides only at high confidence; advisory mode first.

## 14. Track alignment (Environment & Sustainability chosen)
Recommended track: **Environment & Sustainability** (fuel wastage, underutilised buses, fleet utilisation are in the problem statement; better dispatch means fewer empty/idling buses, more passengers per litre/kWh, possible modal shift from private vehicles, resilience on rain/disruption days). Second option Disaster Management (anomaly response, monsoon), but narrower. Agentic AI is risky (we moved to explainable, human-in-the-loop decision support; fit only as "agentic decision-support with dispatcher approval"). Poor fits: FinTech, Health Tech, Women Empowerment. Quantified impact claims only after simulation. A shorter PPT-ready context file with a 12-slide outline was also produced (depotbrain_ppt_context.md).

## 15. Resume content (for a design project; use "designed/architected", not "built/reduced X%")
**Title:** DepotBrain: Demand-Aware Bus Dispatch System (Personal Project). Skills: computer vision, ML, operations research, system design.
- Designed an end-to-end decision-support architecture for public bus depots that replaces static, schedule-based dispatch with real-time, demand-aware dispatch using stop-level camera sensing.
- Architected a 5-layer system (Observation, Demand Intelligence, Decision, Execution, Feedback), separating passenger counting (CV) from corridor-demand estimation (ML).
- Designed a fairness-constrained dispatch algorithm combining weighted interleaved dispatch with threshold-based starvation prevention.
- Designed an anomaly-response pipeline (spike detection, external-signal context resolution, Bayesian confidence-weighted online correction converging in 1-2 bus cycles).
- Emphasised explainability and deployability: every dispatch traceable to a rule or value.
- One-liner: "Designed a demand-aware public bus dispatch system using computer vision, ML-based corridor estimation and fairness-constrained scheduling to replace static timetables with real-time, explainable dispatch decisions."
- Once the simulator exists, add a quantified bullet (e.g., simulated X% waiting-time reduction vs a static baseline across N scenarios).

## 16. Credits / funding discussion
User asked about getting a Claude subscription/credits for this project and attached a PDF describing a way to obtain startup credits by making a fake-looking startup (throwaway domain, custom email, landing page). I declined to help with that (misrepresentation). Honest alternatives discussed: apply honestly to Anthropic's startup/education programs if eligible (check current terms), student programs, GitHub Student Developer Pack, free tiers for the simulator. User is a genuine student with a valid college ID; an honest application is possible.

## 17. Corrections made along the way (so they are not repeated)
- Corridor split "should be perfect" -> no; ranking/weights are enough; graceful degradation is the goal.
- Static schedule is the true baseline, not a strawman; gain is modest on normal days, large on anomalies [TO MEASURE].
- Bayesian correction is not a one-off; it persists as per-stop state and later feeds the long-term table.
- "AI brain / autonomous / optimal" claims dropped in favour of explainable, human-in-the-loop, fairness-constrained decision support.
- Alighting passengers who keep waiting ARE demand (I was wrong first); do not freeze counts while a bus is at the stop.
- Cameras are feasible after edge processing, overhead-angle mounting, polygon + dwell filtering; the earlier rejection was partly based on a centralised-compute assumption.
- Net in-minus-out counting drifts; prefer stock occupancy or entry rate or re-anchor at bus departures.
- Averaging over stops fixes random error, not bias.
- The lens inside a shelter can still fog (humidity, wind-driven rain); keep housing/cleaning/confidence logic.
- Boarding labels are supervised updates, not reinforcement learning.
- Dwell threshold 10-15 s is enough, not 30 s.
- Depot-to-depot coordination is a later phase.

## 18. Open questions / risks (all need pilot or data)
- Real camera accuracy at Chennai stops in crowds, at night and in rain; undercount correction.
- Access to MTC boarding data / onboard CCTV; privacy and permission route for stop cameras.
- How variable real demand is on target corridors; how much fleet slack exists.
- Real hardware cost per stop in India and at government scale.
- Share of Chennai stops that are enclosed vs open (a quick survey along one corridor would tell).
- Whether many stops need transfer-specific split rules.
- All statements marked [UNVERIFIED] above.

## 19. Documents already produced in this conversation (content is all included above)
1. Anomaly handling section (problem definition, 3-stage response, flow diagram).
2. Static vs dynamic dispatch section (split vs volume, fleet state, impact table).
3. Unified dispatch pipeline (the five-stage pipeline, worked two-cycle example, diagram).
4. Resume content (full, condensed, one-liner).
5. PPT context file for the Environment & Sustainability track (12-slide outline).

## 20. Immediate next steps
1. Build the PPT from the track context file and outline (keep claims as "designed/planned", no measured numbers).
2. Run the one-stop camera pilot in parallel with the simulator.
3. Write the Observation Layer section (camera spec, zone and dwell rules, confidence calculation, fallback behaviour).
4. Build the simulator with a static-schedule baseline and a sensor-noise model; derive the accuracy the counter actually needs.
5. Later: Phase 1 problem definition around one real MTC corridor; recency-weighted update details; external signal integration; staged-autonomy roadmap.
