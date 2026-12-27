import struct
import time
import unittest

import cv2
import numpy as np

from engine.pipeline import Latest, similar
from engine.protocol import frame, target
from engine.state import SearchState, compete


class EngineTests(unittest.TestCase):
    def test_competing_part(self):
        from engine.detector import part_of_other

        region = [0.2, 0.2, 0.9, 0.9]
        part = [0.25, 0.25, 0.5, 0.5]
        self.assertTrue(part_of_other(part, "headphone", [(region, "headphone")]))
        self.assertTrue(part_of_other(part, "headset", [(region, "headphone")]))
        self.assertFalse(part_of_other(part, "cup", [(region, "headphone")]))
        self.assertFalse(part_of_other(part, "headphone", [(part, "headphone")]))
        self.assertFalse(
            part_of_other(part, "headphone", [([0.6, 0.6, 1, 1], "headphone")])
        )

    def test_confirm(self):
        st = SearchState()
        self.assertEqual(
            [st.update(v, i * 0.2) for i, v in enumerate([1, 0, 1, 0, 1, 0])],
            ["candidate"] * 4 + ["found"] * 2,
        )
        self.assertEqual(st.update(False, 2.81), "lost")
        self.assertEqual(st.update(False, 3), "scanning")
        self.assertEqual(st.update(True, 3.1), "candidate")

    def test_isolated(self):
        st = SearchState()
        for i in range(20):
            self.assertNotEqual(st.update(i % 3 == 0, i * 0.2), "found")

    def test_compete(self):
        self.assertFalse(compete(0.24, 0.1, 0.25))
        self.assertTrue(compete(0.41, 0.45, 0.25))
        self.assertFalse(compete(0.41, 0.47, 0.25))

    def test_protocol(self):
        image = np.zeros((80, 120, 3), np.uint8)
        jpg = cv2.imencode(".jpg", image)[1].tobytes()
        seq, when, decoded = frame(struct.pack("!Id", 23, 1.9) + jpg)
        self.assertEqual((seq, when, decoded.shape), (23, 1.9, image.shape))
        for bad in (b"", bytes(90), struct.pack("!Id", 1, float("nan")) + jpg):
            with self.assertRaises(ValueError):
                frame(bad)
        with self.assertRaises(ValueError):
            target(
                dict(label="object", threshold=0.25, photos=[dict(box=[0, 0, 2, 2])])
            )

    def test_camera_profiles(self):
        for size in (416, 512, 640):
            self.assertEqual(
                target(dict(label="book", threshold=0.25, size=size))[-2], size
            )
        for size in ("416", [], 0, 416.0, 99999):
            with self.assertRaises(ValueError):
                target(dict(label="book", threshold=0.25, size=size))

    def test_scene_change(self):
        image = np.zeros((100, 100, 3), np.uint8)
        self.assertFalse(similar(image, image + 200, [0.1, 0.1, 0.9, 0.9]))

    def test_slow_model(self):
        calls = []

        def slow(img):
            calls.append(img[0, 0, 0])
            time.sleep(1)
            return {"detections": [dict(box=[0, 0, 1, 1])]}

        stage = Latest(slow)
        start = time.monotonic()
        try:
            for i in range(34):
                self.assertEqual(stage.submit(np.full((20, 20, 3), i, np.uint8)), [])
                time.sleep(1 / 30)
            self.assertLess(time.monotonic() - start, 1.7)
            self.assertEqual(len(calls), 2)
            self.assertGreater(calls[1], 22)
        finally:
            stage.close()
