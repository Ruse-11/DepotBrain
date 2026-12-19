"""Draw the waiting zone (and ignored areas) on one frame and save it to the config.

    python -m counting.zone_editor --config config.json --source 0

Left click: add a point      Enter: finish the shape    u: undo
i: switch zone / ignore      r: remove all shapes       s: save     q: quit

The frame used for drawing is never written to disk.
"""

import argparse
import copy
import json
from pathlib import Path

import cv2
import numpy as np

from . import config as config_module
from .video import parse_source

WINDOW = "DepotBrain zone editor"
COLOURS = {"zones": (0, 220, 120), "ignore": (0, 0, 230)}
SNAP = 0.03  # a click this close to a picture edge means the edge itself


def snap(value):
    """Turn a click position (fraction of the picture) into a stored value."""
    if value <= SNAP:
        return 0.0
    if value >= 1 - SNAP:
        return 1.0
    return round(value, 4)


def grab_frame(source, at_seconds):
    capture = cv2.VideoCapture(source)
    try:
        if at_seconds:
            capture.set(cv2.CAP_PROP_POS_MSEC, at_seconds * 1000)
        # Webcams often return dark frames while adjusting exposure.
        for _ in range(15 if isinstance(source, int) else 1):
            ok, frame = capture.read()
    finally:
        capture.release()
    if not ok:
        raise RuntimeError(f"could not read a frame from {source}")
    return frame


def draw(frame, shapes, current, mode, status=""):
    height, width = frame.shape[:2]
    view = frame.copy()
    for kind, polygons in shapes.items():
        for polygon in polygons:
            points = np.array([(x * width, y * height) for x, y in polygon], np.int32)
            cv2.polylines(view, [points], True, COLOURS[kind], 2)
    for x, y in current:
        cv2.circle(view, (int(x * width), int(y * height)), 4, COLOURS[mode], -1)
    if len(current) > 1:
        points = np.array([(x * width, y * height) for x, y in current], np.int32)
        cv2.polylines(view, [points], False, COLOURS[mode], 1)
    label = "waiting zone" if mode == "zones" else "ignored area"
    lines = (
        (f"drawing: {label}", COLOURS[mode]),
        ("Enter: close shape   s: save   q: quit   u: undo   i: mode", (0, 255, 255)),
        (status, (0, 255, 255)),
    )
    for row, (text, colour) in enumerate(lines):
        position = (10, 28 + 30 * row)
        # A dark outline keeps the text readable on bright pictures.
        cv2.putText(view, text, position, 0, 0.6, (0, 0, 0), 4)
        cv2.putText(view, text, position, 0, 0.6, colour, 1)
    return view


def save(path, shapes):
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data.update(shapes)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Draw the waiting zone")
    parser.add_argument("--config", required=True)
    parser.add_argument("--source", required=True, help="webcam number or video file")
    parser.add_argument("--at", type=float, default=0, help="seconds into a video")
    args = parser.parse_args()

    config = config_module.load(args.config, require_zone=False)
    frame = grab_frame(parse_source(args.source), args.at)
    shapes = {"zones": list(config.zones), "ignore": list(config.ignore)}
    current, mode = [], "zones"

    def on_mouse(event, x, y, _flags, _param):
        if event == cv2.EVENT_LBUTTONDOWN:
            height, width = frame.shape[:2]
            current.append([snap(x / width), snap(y / height)])

    cv2.namedWindow(WINDOW)
    cv2.setMouseCallback(WINDOW, on_mouse)
    saved = copy.deepcopy(shapes)
    status, quit_warned = "", False
    while True:
        cv2.imshow(WINDOW, draw(frame, shapes, current, mode, status))
        key = cv2.waitKey(30) & 0xFF
        unsaved = bool(current) or shapes != saved
        if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
            if unsaved:
                print("Window closed: the changes were NOT saved.")
            break
        if key == ord("q"):
            if not unsaved or quit_warned:
                break
            status, quit_warned = "NOT SAVED. s: save   q again: quit anyway", True
            continue
        if key == 255:  # no key pressed
            continue
        status, quit_warned = "", False
        if key == 13 and len(current) >= 3:
            shapes[mode].append(list(current))
            current.clear()
            status = "shape closed, press s to save"
        elif key == ord("u"):
            if current:
                current.pop()
            elif shapes[mode]:
                shapes[mode].pop()
        elif key == ord("i"):
            mode = "ignore" if mode == "zones" else "zones"
            current.clear()
        elif key == ord("r"):
            shapes = {"zones": [], "ignore": []}
            current.clear()
        elif key == ord("s"):
            if current:
                status = "not saved: press Enter to close the shape, or u to undo"
            else:
                save(args.config, shapes)
                saved = copy.deepcopy(shapes)
                status = "SAVED, press q to quit"
                print(f"Saved to {args.config}")
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
