# Bus Stop Passenger Counting: Full Design Context

Project: "Dream Bus", demand aggregation for city bus transport (Chennai)
Purpose of this document: a complete record of what was proposed, what was rejected and why, where earlier answers were corrected, and the current design.
Compiled: 26 Nov 2026, from the design conversation.

---

## 1. Goal and constraints

**Goal:** know how many passengers are waiting at each bus stop, and roughly how many board, so that bus demand can be aggregated across a corridor (10-15 stops) in Chennai.

**Constraints that emerged during the discussion**
1. **No passenger involvement.** Anything needing the passenger to install an app, turn on Bluetooth, Wi-Fi or GPS, or accept a profile was ruled out as impractical, since most passengers will not do it.
2. **No dependence on telecom operators (ISPs)** if it can be avoided.
3. **Low processing cost.** Hardware cost is a one-time expense and acceptable. Ongoing processing cost (cloud, GPUs) must stay small.
4. **Approximate counts are acceptable.** Target: if 30 people are present, the system should report at least about 22 (roughly 75% recovery or better). Across a corridor of 10-15 stops, the aim is a reasonable total.
5. **Privacy.** No faces or identifiable images.
6. **Chennai conditions.** Heavy monsoon rain, dust, humidity, strong sun and heat (35-40 °C), footpath stops with lots of pedestrians walking past.

---

## 2. Starting point: why cameras were rejected

Problems the user identified with cameras:
- **Head occlusion:** people standing behind each other are hidden.
- **Passers-by:** people walking across the stop get counted.
- **Boarding detection:** working out who actually boarded after the bus arrives needs heavy processing.
- **Privacy concerns.**
- **Weather and lighting sensitivity.**
- **High processing cost** (neural networks, GPUs).

This led to the search for a non-camera way of counting.

---

## 3. Ideas explored and rejected

### 3.1 Detecting phones through a broadcast signal at the stop (Wi-Fi / Bluetooth)
**Idea:** a stop device broadcasts a signal, phones in range join it, and a phone leaving the area is assumed to have boarded a bus.

**Findings**
- Phones only respond if their radios are on, and many people keep Bluetooth or Wi-Fi off.
- Passive Wi-Fi probe sniffing is unreliable. Modern iOS and Android randomize MAC addresses, so one phone can look like several devices. Phones probe rarely when the screen is off or already connected.
- Bluetooth scanning is worse, since phones advertise little unless paired.

**Status:** rejected as the main method. Possible only as a rough auxiliary signal.

### 3.2 RFID or NFC to detect phones
- Phones carry no passive RFID tag, NFC works only over a few centimetres and needs a deliberate tap, and UHF RFID readers cannot detect a bare phone.

**Status:** rejected.

### 3.3 App-based detection (BLE beacon, GPS geofencing, Wi-Fi Aware, Wi-Fi RTT)
**Findings**
- An app can detect a phone at the stop with GPS geofencing (no Wi-Fi/Bluetooth needed, but Location permission and the app are needed). BLE beacons and Wi-Fi RTT give finer precision.
- Accuracy for GPS is about 5-15 m, and OS geofence triggers can lag by tens of seconds to minutes.

**Why rejected:** every option needs the passenger to install the app and grant permissions. The user decided this is not practical in real life. It would also count only app users.

### 3.4 Connecting phones to a private "bus stop tower" over the cellular band
This was discussed at length, and several of my answers were revised along the way (see section 5).

**User's idea:** place a small cellular tower at each stop, owned by the government (possibly using BSNL), and have phones connect to its broadcast. No data transfer is needed, only identification. Doppler shift could distinguish waiting from moving phones.

**Why it fails**
1. **Cell selection is controlled by the modem, not the user or an app.** The modem decides which cell to camp on using the SIM's allowed-network lists (home, equivalent and roaming operators). A tower broadcasting an unknown network ID is ignored by normal phones.
2. **Authentication happens at the operator's core network.** The SIM's secret key exists only in the SIM and the operator's subscriber database. A tower without access to that database cannot authenticate any SIM, so the attach is rejected.
3. **Android apps cannot use the cellular modem.** The baseband is a separate processor with locked vendor firmware. There is no API to connect to an arbitrary tower or to make the modem transmit on licensed bands. `TelephonyManager.getAllCellInfo()` is read-only and lists only real operator towers.
4. **Making phones attach to a non-operator tower is an IMSI-catcher / fake base station.** It is illegal in India (Telegraph Act and wireless licensing rules), and it can block phones' emergency calls.
5. **Spectrum is licensed.** The cellular bands belong to operators. Transmitting without licence is illegal.
6. **A BSNL-only tower would see only BSNL subscribers**, a small share of users.
7. **Doppler shift cannot separate waiting from walking by.** At ~1.8 GHz, a walking person (1.4 m/s) causes only ~8 Hz of shift, and a bus at 30 km/h about 50 Hz. Doppler measures only motion toward or away from the tower, so someone walking past at constant distance looks stationary, the same as someone waiting. Reflections add further noise, and idle phones do not transmit.
8. **Accuracy of cell-level location** is tens to hundreds of metres, too coarse to tell a stop from the road beside it.

**Status:** rejected.

### 3.5 Emergency (no-SIM) mode and Cell Broadcast as a hook
**User's finding:** phones with no SIM still listen to tower broadcast channels and can make emergency calls using the IMEI, and government cell-broadcast alerts reach SIM-less phones.

**Assessment:** the finding is accurate, but it does not help counting.
- Limited-service mode applies only when a phone has no suitable network. A phone with a working SIM and coverage stays on its own operator.
- In that state the phone only camps and listens. It transmits an emergency attach only when the user dials an emergency number.
- The only ways to push SIM phones off their operator are jamming or impersonation, both illegal, and both risk breaking emergency calls.
- Cell broadcast is one-way. Phones never reply, so the sender learns nothing about who received it.
- Collecting IMEIs is personal data under the DPDP Act, and handling emergency-attach traffic is for licensed operators.

**Status:** rejected.

### 3.6 Wi-Fi with Passpoint / OpenRoaming (one-time opt-in)
**Idea:** the user accepts a profile once, then the phone auto-joins the stop's access point forever.

**Why rejected by the user:** Wi-Fi must be on all the time, and people will not do the first-time setup or keep Wi-Fi on. Any passenger action is not acceptable. It would also cover only people who opted in.

**Status:** rejected as the primary method.

### 3.7 Operator partnership (multi-operator small cell)
**What it is:** the government places a small cell at each stop, connected to each operator's core network. Phones attach normally (no SIM, phone or firmware change). Operators authenticate and log, and send anonymous counts per stop.

**Assessment**
- Technically possible, and the only phone-based method needing nothing from passengers.
- But it needs four operators (Jio, Airtel, Vi, BSNL) to integrate and configure at every stop, which is a very large commercial and regulatory project.
- Range of tens of metres means passers-by and nearby shops get counted.
- Idle phones are logged only at cell or tracking-area boundaries, not continuously.
- It cannot tell whether a phone leaving boarded a bus.
- Operators hold device identifiers, so DPDP Act and Telecom Act obligations apply.
- Cost and scale are heavy, with thousands of stops in a city.

**Status:** judged technically feasible but impractical. A single-operator pilot at 3-5 stops, compared against an overhead sensor, was suggested as the only sensible way to test it. The user concluded it was a dead end.

---

## 4. Direction that survived: count bodies, not devices

Because any phone-based method needs either the passenger or the operator, the design moved to **sensors that count people directly**, with no involvement from passengers.

### 4.1 Active sensing (the user's intuition)
A camera passively collects light, so it gets a flat 2D image. Radar, LiDAR and ultrasound send a wave and time the echo (distance = wave speed × time ÷ 2), producing a 3D point cloud without needing faces or details.

| Sensor | Wave | Strengths | Weaknesses at a Chennai stop |
|---|---|---|---|
| mmWave radar (60/77 GHz) | radio, ~4-5 mm | Weather-proof, works in dark, measures motion, tiny data, low cost | Coarse resolution, stationary people can fade, crowds merge |
| LiDAR / ToF depth | infrared light | Dense accurate 3D, separates people by head and shoulder shape | Heavy rain, fog, dust and strong sun degrade it, costlier |
| Thermal array | heat (long-wave IR) | Passive, works at night, cheap at low resolution | Low contrast when air temperature is near body temperature, low resolution |
| Ultrasound (~40 kHz) | sound | Very cheap | Wide beam, poor separation, affected by wind, temperature and noise |

- Ultrasound is good for presence, not counting.
- **Top-down (overhead) mounting** largely removes the head-occlusion problem, because people stand beside each other as seen from above and appear at different heights.
- Processing drops from millions of pixels per frame to a few hundred points per frame, which a small board can handle.
- Privacy is much easier, since a point cloud cannot be turned into a face.

### 4.2 Why mmWave was favoured for Chennai
- Unaffected by rain, dust, humidity and sunlight.
- Radar chips such as TI IWR6843/IWR1843 and Infineon BGT60 have on-chip processing, so only a count per minute needs to be sent (a few bytes over a cheap cellular modem).
- Rough hardware guess per stop: radar module + small controller (ESP32 or Pi Zero class) + cellular modem + power or solar, roughly ₹8,000-20,000. This is an estimate and must be checked against current prices.

### 4.3 Known weaknesses of mmWave (discussed in detail)
**Still people**
- Many radar pipelines remove zero-velocity clutter, which can delete a motionless person.
- Workarounds: breathing and micro-motion detection (chest movement of 1-12 mm is visible at ~5 mm wavelength), background subtraction against a recorded empty stop, a tracker that keeps a track alive when a person stops moving, and the fact that real waiting involves fidgeting.
- Breathing detection works best at short range with line of sight, and is masked in a crowd.

**Crowds**
- Angular resolution of small chips is roughly 15°. From 3 m overhead, that is a floor cell of ~0.8 m, while people in a packed stop stand ~0.4-0.5 m apart, so clusters merge.
- Workarounds: overhead mounting (height separation), counting occupied area instead of individuals and converting to headcount with a calibration curve, two sensors from different angles, ToF array only at the busiest stops.
- Expected accuracy: good at 1-10 people, moderate undercounting (10-25%) at 10-25 people, larger undercounting at 25+.

### 4.4 The accuracy target and corridor aggregation
- Target: at least ~22 reported for 30 actual people.
- **Important correction to the user's reasoning:** averaging or summing across 10-15 stops cancels *random* error, not *bias*. If crowded stops are consistently undercounted, the corridor total is consistently low. The fix is calibration: count manually at a few stops for a few hours, plot measured against true, and apply a correction factor.
- Whether 22 of 30 is reached depends on shelter size and sensor placement, and needs a measured test. It cannot be promised in advance.

### 4.5 "Enter, track, remove" with full 3D mapping
**User's idea:** the radar maps the space, tracks anyone who enters, and removes them when they leave.
**Assessment:** works for sparse stops, breaks in crowds. mmWave gives a sparse point cloud, not a dense map. Clusters merge, tracks are lost, and a running count (entries minus exits) drifts because each missed entry or false exit is never corrected.

---

## 5. Where earlier answers were corrected or contradicted

| Topic | Earlier statement | Correction / refinement |
|---|---|---|
| Phone attach without SIM approval | I said the modem will not even start an attach without a SIM-approved network. | Too strong. An unauthenticated emergency attach exists (limited service). It still cannot be used for counting, because it only happens when the user dials an emergency number and only when no normal network is available. |
| "User permission" for cellular | User assumed that with user consent, the phone could connect to a private tower. | The user has no control at the layer that decides. Consent exists at the app layer, but cell selection is in locked modem firmware. Manual network selection exists, but attach is rejected without operator authentication, and it cuts the person off from real service. |
| Doppler idea | User proposed Doppler shift to find real waiting people. | Doppler measures only radial motion, so a passer-by at constant distance looks the same as someone standing still. It cannot separate waiting from walking by. |
| Wi-Fi "auto-join" | I proposed Passpoint (one-time opt-in) as realistic. | The user correctly pointed out it still needs Wi-Fi to be on and a first-time action, which fails the no-passenger-effort rule. Kept only as an auxiliary, not primary, signal. |
| mmWave and standing people | Earlier presented mmWave as the answer. | Detailed later with its two real weaknesses (stationary people, crowds), each with workarounds rather than a guarantee. |
| Averaging across stops | User reasoned that totals over 10-15 stops reduce error. | True for random error only. Bias needs calibration. |
| Running count by boundary crossings | Presented as a proven method. | Sound in principle but drifts without re-anchoring (see section 6). |

---

## 6. Current design: the "box" (boundary-crossing net count)

### 6.1 The idea
Treat the bus stop as a square box beside the road. Do not map the space and do not track individuals. Place sensors on each entry boundary (left, right, front, including where passengers step off a bus), count people **in** and **out** at each, and compute:

**Net people inside = total in − total out**

### 6.2 What is right about it
- It is the same principle as bus door counters, so it is proven.
- It avoids separating people inside a crowd, fixing the crowd problem.
- Processing is tiny (a few bytes per crossing), so it runs in real time on a cheap microcontroller at low cost.

### 6.3 Where it breaks in practice
1. **Direction needs two beams.** One IR or ultrasonic beam only says "something crossed". Two beams a few cm apart per boundary, with the trigger order giving in versus out.
2. **Open sides are too wide for beams.** A door is 1-2 m, but a bus stop's open side may be 3-5 m with no walls. A horizontal beam misses short or tall people and children, and one person blocks another, which brings back occlusion. Overhead ToF or mmWave modules at each entrance (like bus door counters) fix this, with roughly 90-95% accuracy at doorway widths.
3. **Footpath pass-through.** People walking through the left and right boundaries count as "in" then "out" seconds later. They mostly cancel but inflate the count while inside. A pure counter cannot apply a dwell-time filter.
4. **Unseen crossings.** People stepping in from the road side, off two-wheelers, hawkers, and gaps beside the shelter are permanent errors if not instrumented.
5. **Groups and umbrellas.** Side-by-side entries and a parent carrying a child often count as one. Monsoon umbrellas change the overhead shape.
6. **Drift (the real problem).** Each missed or doubled crossing shifts the count permanently. For example, a 5% miss rate over 300 crossings a day can drift the count by 10-15 people.

### 6.4 The fix: re-anchoring
Add one cheap presence sensor (PIR or a single mmWave presence module). Whenever it reports the stop **empty**, reset the running count to zero. If a busy stop never fully empties, use a periodic occupancy estimate (for example, area-based from an overhead mmWave sensor) to pull the count back toward reality when the two disagree beyond a threshold.

### 6.5 Fit by stop type in Chennai

| Stop type | Fit |
|---|---|
| Enclosed shelter with 1-3 clear openings | Good |
| Shelter with open front, walls on the sides | Fair, since the front is wide and bus arrival causes bursts of crossings |
| Open footpath stop with only a pole or sign | Poor, because there are no defined boundaries |

### 6.6 Recommended configuration per type
- **Enclosed or semi-enclosed stops:** overhead counters at each opening, plus one presence sensor for reset.
- **Open stops:** one overhead mmWave sensor measuring the occupancy of the whole zone (area-based estimate) instead of a perimeter.
- **Both:** calibrate against manual counts at a few stops, then apply the same correction to similar stops along the corridor.

### 6.7 Boarding estimate (without tracking individuals)
Take the waiting count just before each bus arrives and just after it leaves (arrival and departure times from the bus's GPS). The drop, adjusted for people who arrived during the stop (from the entry counts), approximates boardings. Cross-check against door counters on buses or ticketing machine data where available.

---

## 7. Final state: where we are now

**Settled**
- Phone-based and cellular-based detection are dead ends under the constraints (no passenger effort, no operator dependence).
- The system will count **bodies**, using overhead sensors (mmWave radar and/or ToF) that need nothing from passengers.
- The current working design is the **boundary-crossing "box"**: in/out counters at each entrance, net count inside, with a **presence sensor to reset drift**, and an **area-based occupancy estimate** for open stops.
- Corridor accuracy will come from **manual calibration** at representative stops, not from averaging alone.

**Still open (needs a pilot, cannot be answered by reasoning)**
- Real accuracy of the overhead counters at Chennai stop widths and crowd levels.
- How badly the crowded case undercounts, and whether 22 of 30 is achieved.
- Handling of pass-through footpath traffic at open stops.
- Exact sensor choice and placement per stop type.
- Real hardware cost per stop (the ₹8,000-20,000 figure is a rough guess).
- Exact chip specifications (range, field of view, angular resolution, tracking limits), which must be checked against current datasheets and reference designs.

---

## 8. Suggested pilot plan

1. **Pick one stop of each type:** enclosed shelter, semi-open shelter, open pole stop.
2. **Install:** overhead counters at each opening (or one overhead mmWave sensor for open stops), plus a presence sensor.
3. **Run the reference count:** a person manually counts for 2-3 hours at peak and 2-3 hours off-peak, plus a test with 5-20 volunteers standing still and a deliberate crowded case.
4. **Fit the correction curve** (measured vs true) per stop type, and note where it saturates.
5. **Test the re-anchor rule:** compare drift with and without resets over a full day.
6. **Check boarding estimates** against bus door counters or ticketing data on a few trips.
7. **Roll out** to the remaining stops on the corridor, spot-checking one or two stops periodically (placement and metal structures change readings).

---

## 9. Other points raised along the way

- **DPDP Act 2023:** collecting device identifiers (IMEI, MAC, IMSI) without consent is personal data processing. Body-counting sensors that store no images or identifiers avoid most of this, which is another reason the final design is attractive.
- **Reliability of this document:** the technical details reflect general knowledge of cellular standards, Android and radar chips, not fresh web research. Licensing points (DoT, Telegraph Act, captive private network rules) and chip datasheets should be verified before any commitment.

---

## 10. One-paragraph summary

We began by trying to detect passengers' phones at the stop, using broadcast signals, Wi-Fi, Bluetooth, apps, a private cellular tower, emergency mode and Doppler shifts, and rejected all of them because they need either passenger effort or operator cooperation, and the phone modem will not join unauthorised towers. We moved to sensors that count bodies directly (overhead mmWave radar and ToF), which avoid the camera's occlusion, weather, privacy and processing problems. After examining mmWave's weaknesses (still people, crowds), we arrived at a simple "box" design: count people entering and leaving through each boundary and compute the net count inside, with a presence sensor to reset accumulated drift and an area-based estimate for open stops. Corridor-level accuracy depends on calibrating against manual counts at a few stops, and a pilot is the next step.
