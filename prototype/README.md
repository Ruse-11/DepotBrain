# DepotBrain prototype: counting people waiting at a stop

## What it does

1. Takes one frame every 5 seconds from a webcam or a video file.
2. Detects people (pretrained YOLOX-S, not yet tuned for bus stops).
3. Keeps only people standing inside the waiting zone you draw.
4. Counts only those who stay in about the same place for 10 seconds.
5. Prints a message with the count, a confidence value, the time and a status.

Frames stay in memory and are never saved. Messages are signed if a key is set.

## Setup

Needs Python 3.11 or newer.

```powershell
pip install -r requirements.txt
```

Download `yolox_s.onnx` (35.9 MB, Apache-2.0) into `prototype/models/` from the
official YOLOX release:
<https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_s.onnx>

Check a copy with `Get-FileHash models\yolox_s.onnx`. The copy used here (1 Dec 2026,
35,858,002 bytes) has SHA-256
`c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063`. The release page
publishes no checksum, so this only shows that two copies match.

## Use

Run these from the `prototype` folder.

Make your own settings file:

```powershell
Copy-Item config.example.json config.json
```

Draw the waiting zone (`0` is the first webcam; a video file path also works):

```powershell
python -m counting.zone_editor --config config.json --source 0
```

Count, with a preview window for testing:

```powershell
python -m counting.run --config config.json --source 0 --preview
```

Run the tests:

```powershell
python -m unittest discover -s tests
```

## Live camera and recordings

`--source` takes a camera number for live counting, or a video file path for a
recording. A zone belongs to one camera view, so keep one settings file per view,
for example `config.json` for the live camera and `config.video.json` for a recording.

A phone can act as the live camera through an app such as Camo Studio, which appears
as a camera number. If the app stops sending video it may show a placeholder picture,
which the counter does not yet recognise as a camera fault.

## Zone editor keys

Left click adds a point, **Enter** closes a shape, **`s` saves**, then `q` quits.
`i` switches between waiting zone and ignored area (posters, screens), `u` undoes
and `r` removes all. Quitting with unsaved changes asks for `q` a second time.

## Where to draw the zone

Only one point of each person is tested: with `anchor` set to `feet`, the bottom
middle of their box. The rest of the body may stick out of the zone. So draw the zone
on the floor where people stand, not around their bodies. If feet are below the
picture, the zone must reach the bottom edge (clicks near an edge snap to it).

If feet are usually hidden from your camera position, set `anchor` to `center` or
`head` and draw the zone where that point of a waiting person appears.

To stop a TV or poster being counted, press `i` and draw an ignored area around it.

In the preview, each detected person has a small circle at the tested point: orange
if accepted, pink if rejected. A filled green dot marks a person counted as waiting.

## Message

```json
{"v": 1, "stop_id": "mock-stop-01", "camera_id": "cam-1",
 "time": "2026-12-01T10:00:00+00:00", "status": "ok",
 "count": 12, "confidence": 0.81, "at_least": false, "sig": "..."}
```

- `status`: `ok`, `warming_up` (first 10 seconds) or `offline`. `count` is null
  unless the status is `ok`.
- `at_least`: the zone is crowded, so the true number is probably higher.
- The camera reports only what it sees. Blending with history is done at the depot.

To sign messages, set the environment variable `DEPOTBRAIN_KEY` to a long random
secret. Signing detects forged or altered messages; it does not encrypt them.

## Small and distant people

The model sees 640x640 pixels, so the detector looks only at the area around the
waiting zones, and with `detector.tiles` set to 2 also searches it in pieces.

| Setting | Use | Detector time per frame (laptop) |
|---|---|---|
| `"tiles": 2, "score_threshold": 0.3` (default) | laptop, better accuracy | about 2.2 s |
| `"tiles": 1, "score_threshold": 0.15` | slower hardware such as a Raspberry Pi | about 0.3 s |

## Measured accuracy

```powershell
python evaluation/evaluate.py --videos ../videos --config config.example.json --draw
```

This scores one frame from each of 17 crowd videos (13 Dec 2026) against 312 people
marked by eye. The videos are not in Git. `--draw` saves pictures to `evaluation/output/`:
green box found, red box extra, yellow circle missed.

| | People found | Detections that were right |
|---|---|---|
| Before (whole frame, threshold 0.35), 9 tuning frames | 76% | 99% |
| Before, 8 other frames | 46% | 97% |
| Now (default), 9 tuning frames | 98% | 97% |
| Now (default), 8 other frames | 81% | 96% |
| Now (one piece, threshold 0.15), 8 other frames | 80% | 92% |

The settings were chosen on the 9 tuning frames, so read the "8 other frames" rows.
Limits of these figures:

- The marks were made by Claude, not by an independent person, one frame per video.
  Three marking mistakes were corrected after seeing the detector's output.
- None of the videos is a Chennai bus stop, and none was filmed at night.
- A dense queue is the weak case: 21 of 38 found.
- They score finding people in one frame, not the waiting count after the dwell rule.

## Simulator (digital twin engine)

```powershell
python -m simulator.compare --days 20
```

Runs the same simulated days under today's timetable, the best fixed timetable and
DepotBrain. Passengers are invented; routes and run times come from the community
[ChennaiGTFS](https://github.com/ungalsoththu/ChennaiGTFS) feed. `simulator/network.json`
is rebuilt with `python -m simulator.build_network data/gtfs/chennai-unified-gtfs.zip`.
No screen yet. Settings were chosen on 8 days and judged on other days.

## Camera placement

A vehicle that pulls in between the camera and the queue hides people, and the count
drops. On one clip a tram took the zone from 18 detected people to 6. Mount the camera
so a bus at the stop does not block the view, for example above the shelter looking
along the platform. The depot should not read a count taken while a bus is at the stop
as demand.

## Not done yet

- No accuracy figure from a real bus stop or from the mounted camera.
- The confidence formula and its thresholds are uncalibrated guesses.
- Not tested on a Raspberry Pi. A USB webcam works through OpenCV; the Pi Camera
  Module needs a separate frame source.
- Sending messages to the depot.
- Fine-tuning the detector on bus-stop footage.

## Digital twin screen

    python -m simulator.record

then double-click `simulator/twin/twin.html` (one file, about 5 MB, no server or internet).
Five scenarios; switch between the morning timetable and DepotBrain, play the day, click a
stop or a bus. `simulator/twin/index.html` is the page without data. The camera view on the
"How is this data gathered?" button is a drawing, not a live feed.
