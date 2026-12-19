"""Count waiting people from a camera or a recording.

    python -m counting.run --config config.json --source 0 --preview

Each sample prints one JSON message. Frames are processed in memory and dropped.
--preview shows the camera picture on screen for setup and testing only.
"""

import argparse
import json
import sys
import time

import cv2
import numpy as np

from . import config as config_module
from . import message, video
from .detector import YoloxDetector
from .geometry import anchor_in_frame, scale_polygon
from .pipeline import CountingPipeline

WINDOW = "DepotBrain preview (testing only)"


def show(frame, config, pipeline, detections, result, took_s):
    view = frame.copy()
    height, width = view.shape[:2]
    for polygons, colour in ((config.zones, (0, 220, 120)), (config.ignore, (0, 0, 230))):
        for polygon in polygons:
            points = np.array(scale_polygon(polygon, width, height), np.int32)
            cv2.polylines(view, [points], True, colour, 2)
    # Every detection, with the one point that is tested against the zone:
    # orange means accepted, pink means outside the zone or in an ignored area.
    for det in detections:
        colour = (0, 200, 255) if det in pipeline.in_zone else (255, 0, 255)
        corner = (int(det.x1), int(det.y1))
        cv2.rectangle(view, corner, (int(det.x2), int(det.y2)), colour, 2)
        x, y = anchor_in_frame(det, config.anchor, (width, height))
        cv2.circle(view, (int(x), int(y) - 4), 8, colour, 2)
    for spot in pipeline.dwell.waiting():
        cv2.circle(view, (int(spot.x), int(spot.y)), 6, (0, 220, 120), -1)
    text = (
        f"{result['status']}  waiting={result['count']}  "
        f"in zone now={len(pipeline.in_zone)}  conf={result['confidence']}  {took_s:.2f}s"
    )
    cv2.putText(view, text, (10, 28), 0, 0.7, (0, 255, 255), 2)
    cv2.imshow(WINDOW, view)


def main():
    parser = argparse.ArgumentParser(description="Count people waiting at a stop")
    parser.add_argument("--config", required=True)
    parser.add_argument("--source", required=True, help="webcam number, file or URL")
    parser.add_argument("--out", help="also append messages to this file")
    parser.add_argument("--preview", action="store_true", help="testing only")
    args = parser.parse_args()

    try:
        config = config_module.load(args.config)
        detector = YoloxDetector(config.detector)
    except (OSError, ValueError) as problem:
        sys.exit(f"Cannot start: {problem}")
    pipeline = CountingPipeline(config)
    key = message.key_from_environment()
    if not key:
        print(
            f"Warning: {message.KEY_ENV} is not set, messages are unsigned.",
            file=sys.stderr,
        )

    out = open(args.out, "a", encoding="utf-8") if args.out else None
    source = video.parse_source(args.source)

    def quit_pressed():
        return cv2.waitKey(1) & 0xFF == ord("q")

    samples = video.sample(
        source, config.sample_interval_s, quit_pressed if args.preview else None
    )
    warned_slow = False
    try:
        for seconds, when, frame in samples:
            took = 0.0
            if frame is None:
                result = pipeline.offline(when)
            else:
                started = time.perf_counter()
                detections = detector.detect(frame, config.zones)
                took = time.perf_counter() - started
                if took > config.sample_interval_s and not warned_slow:
                    warned_slow = True
                    print(
                        f"Warning: one frame takes {took:.1f}s, longer than "
                        "sample_interval_s. Set detector.tiles to 1.",
                        file=sys.stderr,
                    )
                brightness, sharpness = video.measure(frame)
                size = (frame.shape[1], frame.shape[0])
                result = pipeline.step(
                    detections, size, brightness, sharpness, seconds, when
                )
            line = json.dumps(message.sign(result, key) if key else result)
            print(line, flush=True)
            if out:
                out.write(line + "\n")
                out.flush()
            if args.preview and frame is not None:
                show(frame, config, pipeline, detections, result, took)
                # Recordings are processed faster than real time; pause to watch.
                # For a live camera, `quit_pressed` handles the window and the q key.
                if not video.is_live(source) and cv2.waitKey(400) & 0xFF == ord("q"):
                    break
    except KeyboardInterrupt:
        pass
    finally:
        if out:
            out.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
