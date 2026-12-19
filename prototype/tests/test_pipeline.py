import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from counting import config as config_module
from counting import message
from counting.config import Config
from counting.geometry import Detection
from counting.pipeline import CountingPipeline
from counting.quality import assess

WHEN = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
ZONE = [[0.0, 0.0], [0.5, 0.0], [0.5, 1.0], [0.0, 1.0]]
SIZE = (1000, 500)


def make_pipeline():
    return CountingPipeline(Config("stop", "cam", zones=[ZONE]))


def step(pipeline, detections, now, brightness=120.0, sharpness=200.0):
    return pipeline.step(detections, SIZE, brightness, sharpness, now, WHEN)


WAITING = Detection(100, 200, 150, 400, 0.9)  # left half: inside the zone
ACROSS_ROAD = Detection(800, 200, 850, 400, 0.9)  # right half: outside


class PipelineTests(unittest.TestCase):
    def test_warm_up_then_counts_only_the_zone(self):
        pipeline = make_pipeline()
        results = [step(pipeline, [WAITING, ACROSS_ROAD], t) for t in (0, 5, 10)]
        self.assertEqual(
            [r["status"] for r in results], ["warming_up", "warming_up", "ok"]
        )
        self.assertEqual([r["count"] for r in results], [None, None, 1])
        self.assertEqual(results[-1]["confidence"], 1.0)

    def test_offline_has_no_count(self):
        result = make_pipeline().offline(WHEN)
        self.assertEqual(
            (result["status"], result["count"], result["confidence"]),
            ("offline", None, 0.0),
        )

    def test_long_gap_restarts_the_warm_up(self):
        pipeline = make_pipeline()
        for t in (0, 5, 10):
            step(pipeline, [WAITING], t)
        self.assertEqual(step(pipeline, [WAITING], 60)["status"], "warming_up")

    def test_dark_or_blurred_pictures_lower_confidence(self):
        clear, _ = assess(120, 200, [])
        dark, _ = assess(20, 200, [])
        blurred, _ = assess(120, 10, [])
        glare, _ = assess(250, 200, [])
        self.assertEqual(clear, 1.0)
        for poor in (dark, blurred, glare):
            self.assertLess(poor, 0.6)

    def test_packed_zone_is_marked_as_at_least(self):
        crowd = [Detection(i * 10, 0, i * 10 + 40, 100, 0.9) for i in range(10)]
        confidence, crowded = assess(120, 200, crowd)
        self.assertTrue(crowded)
        self.assertLess(confidence, 0.6)


class MessageTests(unittest.TestCase):
    def test_signed_message_detects_changes_and_wrong_keys(self):
        body = message.build("stop", "cam", WHEN, "ok", 12, 0.8)
        signed = message.sign(body, "secret")
        received = json.loads(json.dumps(signed))
        self.assertTrue(message.verify(received, "secret"))
        self.assertFalse(message.verify({**received, "count": 90}, "secret"))
        self.assertFalse(message.verify(received, "other"))
        self.assertFalse(message.verify(body, "secret"))

    def test_message_carries_only_numbers_and_labels(self):
        body = message.build("stop", "cam", WHEN, "ok", 12, 0.8)
        self.assertEqual(
            set(body),
            {"v", "stop_id", "camera_id", "time", "status", "count",
             "confidence", "at_least"},
        )


class ConfigTests(unittest.TestCase):
    def load(self, data, **kwargs):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            return config_module.load(path, **kwargs)

    def test_example_file_is_valid_and_needs_a_zone(self):
        example = Path(__file__).parent.parent / "config.example.json"
        config_module.load(example, require_zone=False)
        with self.assertRaisesRegex(ValueError, "zone"):
            config_module.load(example)

    def test_bad_settings_are_rejected(self):
        base = {"stop_id": "s", "camera_id": "c", "zones": [ZONE]}
        for change in (
            {"zones": [[[0, 0], [1, 1]]]},
            {"zones": [[[0, 0], [2, 0], [1, 1]]]},
            {"anchor": "nose"},
            {"max_gap_s": 1},
            {"dwel_s": 10},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.load({**base, **change})


if __name__ == "__main__":
    unittest.main()
