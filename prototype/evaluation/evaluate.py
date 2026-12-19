"""Score the detector against people marked by eye on single video frames.

    python evaluation/evaluate.py --videos ../videos --config config.example.json

Run from the `prototype` folder. It tests finding people in the zone on one frame.
It does not test the dwell rule. Add --draw to save pictures of hits and misses in
evaluation/output/ (ignored by Git).

recall     share of marked people that were found
precision  share of detections that are a marked person
count      people detected divided by people marked
error      average difference in the count per frame, as a share of people marked
"""

import argparse
import json
import sys
import time
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from counting import config as config_module  # noqa: E402
from counting.detector import YoloxDetector  # noqa: E402
from counting.geometry import filter_to_zone, scale_polygon  # noqa: E402


def match(people, detections, low):
    """Pair each marked head with at most one box, as many pairs as possible."""
    choices = []
    for x, y in people:
        near = []
        for j, d in enumerate(detections):
            if (
                d.x1 - 0.1 * d.width <= x <= d.x2 + 0.1 * d.width
                and d.y1 - 0.12 * d.height <= y <= d.y1 + low * d.height
            ):
                dx, dy = x - (d.x1 + d.x2) / 2, y - (d.y1 + 0.1 * d.height)
                near.append(((dx * dx + dy * dy) ** 0.5 / d.height, j))
        choices.append([j for _, j in sorted(near)])

    owner = {}

    def place(i, seen):
        for j in choices[i]:
            if j not in seen:
                seen.add(j)
                if j not in owner or place(owner[j], seen):
                    owner[j] = i
                    return True
        return False

    for i in range(len(people)):
        place(i, set())
    return owner


def score(mark, frame, detector):
    height, width = frame.shape[:2]
    unsure = [
        (a * width, b * height, c * width, d * height)
        for a, b, c, d in mark["unsure"]
    ]

    def is_unsure(x, y):
        return any(a <= x <= c and b <= y <= d for a, b, c, d in unsure)

    zones = [scale_polygon(z, width, height) for z in mark["zones"]]
    started = time.perf_counter()
    detections = detector.detect(frame, mark["zones"])
    took = time.perf_counter() - started
    detections = filter_to_zone(detections, zones, [], (width, height))
    people = [(x * width, y * height) for x, y in mark["people"]]
    people = [p for p in people if not is_unsure(*p)]
    owner = match(people, detections, 1.0 if mark["head_anywhere_in_box"] else 0.5)
    extra = [
        d
        for j, d in enumerate(detections)
        if j not in owner and not is_unsure((d.x1 + d.x2) / 2, d.y1 + 0.1 * d.height)
    ]
    found = set(owner.values())
    return {
        "took": took,
        "people": len(people),
        "hit": len(owner),
        "extra": extra,
        "matched": [detections[j] for j in owner],
        "missed": [p for i, p in enumerate(people) if i not in found],
    }


def summary(rows):
    people = sum(r["people"] for r in rows)
    hit = sum(r["hit"] for r in rows)
    extra = sum(len(r["extra"]) for r in rows)
    error = sum(abs(r["hit"] + len(r["extra"]) - r["people"]) for r in rows)
    return (
        f"recall {hit / people:.2f}  precision {hit / max(1, hit + extra):.2f}  "
        f"count {(hit + extra) / people:.2f}  error {error / people:.2f}  "
        f"({people} people, {len(rows)} frames)"
    )


def draw(frame, result, path):
    for d in result["matched"]:
        cv2.rectangle(frame, (int(d.x1), int(d.y1)), (int(d.x2), int(d.y2)), (0, 255, 0), 2)
    for d in result["extra"]:
        cv2.rectangle(frame, (int(d.x1), int(d.y1)), (int(d.x2), int(d.y2)), (0, 0, 255), 3)
    radius = max(6, frame.shape[1] // 200)
    for x, y in result["missed"]:
        cv2.circle(frame, (int(x), int(y)), radius, (0, 255, 255), 3)
    cv2.imwrite(str(path), frame)


def main():
    parser = argparse.ArgumentParser(description="Score the person detector")
    parser.add_argument("--videos", required=True, help="folder with the videos")
    parser.add_argument("--config", required=True, help="detector settings to test")
    parser.add_argument("--draw", action="store_true")
    args = parser.parse_args()

    settings = config_module.load(args.config, require_zone=False).detector
    detector = YoloxDetector(settings)
    marks = json.loads((HERE / "marks.json").read_text(encoding="utf-8"))["frames"]
    output = HERE / "output"
    if args.draw:
        output.mkdir(exist_ok=True)

    results = {"tune": [], "check": []}
    for mark in marks:
        capture = cv2.VideoCapture(str(Path(args.videos) / mark["video"]))
        capture.set(cv2.CAP_PROP_POS_FRAMES, mark["frame"])
        ok, frame = capture.read()
        capture.release()
        if not ok:
            print(f"skipped, cannot read {mark['video']}", file=sys.stderr)
            continue
        result = score(mark, frame, detector)
        results[mark["split"]].append(result)
        print(
            f"{mark['video'][:34]:34} people {result['people']:3}  "
            f"found {result['hit']:3}  extra {len(result['extra']):2}"
        )
        if args.draw:
            draw(frame, result, output / (Path(mark["video"]).stem + ".jpg"))

    for name, rows in results.items():
        if rows:
            print(f"{name:6} {summary(rows)}")
    times = sorted(r["took"] for rows in results.values() for r in rows)
    if times:
        print(f"detector: {times[len(times) // 2]:.1f} s per frame on this computer (median)")


if __name__ == "__main__":
    main()
