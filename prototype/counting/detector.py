"""Person detector: a YOLOX ONNX model run with OpenCV (laptop or Raspberry Pi).

YOLOX is Apache-2.0 licensed. The pretrained weights know the COCO "person" class
and have not been tuned for bus stops.

The model sees only 640x640 pixels, so people who are small in the picture get lost.
To avoid that it looks only at the area around the waiting zones, once as a whole and
again in overlapping pieces (`tiles`), then drops the duplicates.

Any other detector can replace this one: it only needs a `detect(frame, zones)`
method that returns a list of Detection.
"""

from pathlib import Path

import cv2
import numpy as np

from .geometry import Detection, region_of_interest

STRIDES = (8, 16, 32)
PERSON_CLASS = 0
PAD_VALUE = 114
MIN_TILE = 384  # smaller pieces would only enlarge blur
TILE_OVERLAP = 0.25
EDGE = 3  # pixels: a box this close to a piece's inner edge has been cut off


def tile_spans(start, end, size):
    """Overlapping spans of length `size` that together cover start..end."""
    if end - start <= size:
        return [(start, end)]
    count = int(np.ceil((end - start - size) / (size * (1 - TILE_OVERLAP)))) + 1
    step = (end - start - size) / (count - 1)
    return [(int(start + i * step), int(start + i * step) + size) for i in range(count)]


def merge_duplicates(detections, overlap, covered):
    """Keep the best of boxes that describe the same person.

    Two boxes are the same person if they overlap a lot (intersection over union
    above `overlap`) or if one lies almost entirely inside the other (`covered`).
    """
    kept = []
    for det in sorted(detections, key=lambda d: -d.score):
        for other in kept:
            width = min(det.x2, other.x2) - max(det.x1, other.x1)
            height = min(det.y2, other.y2) - max(det.y1, other.y1)
            if width <= 0 or height <= 0:
                continue
            shared = width * height
            a, b = det.width * det.height, other.width * other.height
            if shared / (a + b - shared) > overlap or shared / min(a, b) > covered:
                break
        else:
            kept.append(det)
    return kept


def letterbox(frame, size):
    """Resize keeping the shape, then pad to a square. Returns the image and scale."""
    scale = min(size / frame.shape[0], size / frame.shape[1])
    width, height = round(frame.shape[1] * scale), round(frame.shape[0] * scale)
    canvas = np.full((size, size, 3), PAD_VALUE, dtype=np.uint8)
    canvas[:height, :width] = cv2.resize(frame, (width, height))
    return canvas, scale


def decode(output, input_size):
    """Turn raw YOLOX output (N, 85) into corner boxes and person scores."""
    grids, strides = [], []
    for stride in STRIDES:
        cells = input_size // stride
        xs, ys = np.meshgrid(np.arange(cells), np.arange(cells))
        grids.append(np.stack((xs, ys), axis=2).reshape(-1, 2))
        strides.append(np.full((cells * cells, 1), stride))
    grid, stride = np.concatenate(grids), np.concatenate(strides)
    if len(output) != len(grid):
        raise ValueError("model output does not match input_size")

    centers = (output[:, :2] + grid) * stride
    sizes = np.exp(output[:, 2:4]) * stride
    boxes = np.concatenate((centers - sizes / 2, centers + sizes / 2), axis=1)
    scores = output[:, 4] * output[:, 5 + PERSON_CLASS]
    return boxes, scores


class YoloxDetector:
    def __init__(self, settings):
        if not Path(settings.model).is_file():
            raise FileNotFoundError(
                f"model file not found: {settings.model} (see prototype/README.md)"
            )
        self.settings = settings
        self.net = cv2.dnn.readNetFromONNX(settings.model)

    def detect(self, frame, zones=None):
        """People in the area around `zones` (0..1 polygons; all of the frame if none)."""
        s = self.settings
        frame_height, frame_width = frame.shape[:2]
        x0, y0, x1, y1 = region_of_interest(zones, (frame_width, frame_height))
        views = [(x0, y0, x1, y1)]
        if s.tiles > 1:
            size = max(MIN_TILE, max(x1 - x0, y1 - y0) // s.tiles)
            views += [
                (left, top, right, bottom)
                for top, bottom in tile_spans(y0, y1, size)
                for left, right in tile_spans(x0, x1, size)
                if (left, top, right, bottom) != (x0, y0, x1, y1)
            ]

        found = []
        for left, top, right, bottom in views:
            for det in self._detect_one(frame[top:bottom, left:right]):
                # A box cut off by an inner edge is whole in another view.
                if (
                    (det.x1 < EDGE and left > x0)
                    or (det.y1 < EDGE and top > y0)
                    or (det.x2 > right - left - EDGE and right < x1)
                    or (det.y2 > bottom - top - EDGE and bottom < y1)
                ):
                    continue
                found.append(
                    Detection(
                        det.x1 + left, det.y1 + top,
                        det.x2 + left, det.y2 + top,
                        det.score,
                    )
                )
        return merge_duplicates(found, s.nms_threshold, s.duplicate_overlap)

    def _detect_one(self, frame):
        s = self.settings
        image, scale = letterbox(frame, s.input_size)
        # YOLOX expects BGR pixel values 0-255, without rescaling.
        self.net.setInput(cv2.dnn.blobFromImage(image))
        boxes, scores = decode(self.net.forward()[0], s.input_size)

        keep = scores >= s.score_threshold
        boxes, scores = boxes[keep] / scale, scores[keep]
        if not len(scores):
            return []
        xywh = np.concatenate((boxes[:, :2], boxes[:, 2:] - boxes[:, :2]), axis=1)
        chosen = cv2.dnn.NMSBoxes(
            xywh.tolist(), scores.tolist(), s.score_threshold, s.nms_threshold
        )
        height, width = frame.shape[:2]
        result = []
        for i in np.array(chosen).reshape(-1):
            x1, y1, x2, y2 = boxes[i]
            result.append(
                Detection(
                    float(max(0, x1)),
                    float(max(0, y1)),
                    float(min(width, x2)),
                    float(min(height, y2)),
                    float(scores[i]),
                )
            )
        return result
