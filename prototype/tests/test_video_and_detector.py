"""These need numpy and OpenCV. They do not need the model file."""

import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from counting import video
from counting.detector import decode, letterbox
from counting.zone_editor import snap


class DecodeTests(unittest.TestCase):
    def test_one_cell_decodes_to_the_expected_box(self):
        size = 64  # grids of 8x8, 4x4 and 2x2 cells
        output = np.zeros((64 + 16 + 4, 85), dtype=np.float32)
        index = 2 * 8 + 3  # stride 8, column 3, row 2
        output[index, :4] = [0.5, 0.5, np.log(2), np.log(4)]
        output[index, 4] = 0.9  # something is here
        output[index, 5] = 0.8  # and it is a person
        boxes, scores = decode(output, size)
        np.testing.assert_allclose(boxes[index], [20, 4, 36, 36], rtol=1e-5)
        self.assertAlmostEqual(float(scores[index]), 0.72, places=5)
        self.assertEqual(int((scores > 0).sum()), 1)

    def test_wrong_input_size_is_reported(self):
        with self.assertRaisesRegex(ValueError, "input_size"):
            decode(np.zeros((84, 85)), 128)

    def test_letterbox_keeps_the_shape(self):
        image, scale = letterbox(np.zeros((100, 200, 3), np.uint8), 64)
        self.assertEqual(image.shape, (64, 64, 3))
        self.assertAlmostEqual(scale, 0.32)
        self.assertEqual(image[40, 10, 0], 114)  # padding below the picture
        self.assertEqual(image[10, 10, 0], 0)


class VideoTests(unittest.TestCase):
    def test_recording_is_sampled_by_its_own_clock(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "clip.avi")
            writer = cv2.VideoWriter(
                path, cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48)
            )
            self.assertTrue(writer.isOpened())
            for _ in range(120):  # 12 seconds
                writer.write(np.full((48, 64, 3), 100, np.uint8))
            writer.release()
            times = [seconds for seconds, _, _ in video.sample(path, 5.0)]
        self.assertEqual(times, [0.0, 5.0, 10.0])

    def test_live_sampling_stops_when_idle_asks(self):
        with tempfile.TemporaryDirectory() as folder:
            # A missing camera: it should report offline, then stop when told.
            calls = iter([False, True])
            samples = list(
                video.sample_live(
                    str(Path(folder) / "no-camera.avi"), 0.01, lambda: next(calls)
                )
            )
        self.assertEqual([frame for _, _, frame in samples], [None])

    def test_flat_picture_has_no_sharpness(self):
        brightness, sharpness = video.measure(np.full((48, 64, 3), 100, np.uint8))
        self.assertAlmostEqual(brightness, 100, delta=1)
        self.assertEqual(sharpness, 0)

    def test_clicks_near_an_edge_snap_to_it(self):
        self.assertEqual(
            [snap(v) for v in (-0.1, 0.02, 0.5, 0.98, 1.2)], [0.0, 0.0, 0.5, 1.0, 1.0]
        )

    def test_source_kinds(self):
        self.assertEqual(video.parse_source("0"), 0)
        self.assertTrue(video.is_live(0))
        self.assertTrue(video.is_live("rtsp://camera/stream"))
        self.assertFalse(video.is_live("clip.mp4"))


if __name__ == "__main__":
    unittest.main()
