"""Frame sources and image quality measures. Frames stay in memory only."""

import time
from datetime import datetime, timedelta, timezone

import cv2

REOPEN_WAIT_S = 2.0


def parse_source(text):
    """"0" means the first webcam; anything else is a file path or stream address."""
    return int(text) if text.isdigit() else text


def is_live(source):
    return isinstance(source, int) or "://" in source


def measure(frame):
    """Return (brightness, sharpness) for the quality check."""
    grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return float(grey.mean()), float(cv2.Laplacian(grey, cv2.CV_64F).var())


def sample_file(path, interval_s):
    """Yield (seconds, clock time, frame) from a recording, using the video's time."""
    capture = cv2.VideoCapture(path)
    if not capture.isOpened():
        raise FileNotFoundError(f"cannot open video: {path}")
    fps = capture.get(cv2.CAP_PROP_FPS)
    if fps <= 0:
        capture.release()
        raise ValueError(f"video has no frame rate: {path}")
    start = datetime.now(timezone.utc)
    index, due = 0, 0.0
    try:
        while capture.grab():
            seconds = index / fps
            index += 1
            if seconds + 1e-9 < due:
                continue
            due += interval_s
            ok, frame = capture.retrieve()
            if ok:
                yield seconds, start + timedelta(seconds=seconds), frame
    finally:
        capture.release()


def sample_live(source, interval_s, idle=None):
    """Yield samples from a camera; the frame is None while it is offline.

    `idle` is called between samples, so a preview window can stay responsive.
    Sampling stops when it returns True.
    """
    capture = cv2.VideoCapture(source)
    due = time.monotonic()
    try:
        while not (idle and idle()):
            # Read continuously so that the sampled frame is current, not buffered.
            ok = capture.grab()
            now = time.monotonic()
            if now >= due:
                frame = None
                if ok:
                    ok, frame = capture.retrieve()
                due = max(due + interval_s, now)
                yield now, datetime.now(timezone.utc), frame if ok else None
            if not ok:
                capture.release()
                time.sleep(min(REOPEN_WAIT_S, interval_s))
                capture = cv2.VideoCapture(source)
    finally:
        capture.release()


def sample(source, interval_s, idle=None):
    if is_live(source):
        return sample_live(source, interval_s, idle)
    return sample_file(source, interval_s)
