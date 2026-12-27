import unittest

import numpy as np

from engine.details import parse
from engine.facial import EYES, FacialFeatures, feature


class Features(unittest.TestCase):
    def test_names(self):
        for name in ("eye", "eyes", "human eyes"):
            self.assertEqual(feature(name), ("eye", None))
        self.assertEqual(feature("right eyebrow"), ("eyebrow", 1))
        self.assertEqual(feature("lips"), ("mouth", None))
        for name in ("left mouth", "eye drops", "eyeglasses", "camera", "lipstick"):
            self.assertIsNone(feature(name))

    def test_sides_and_clipping(self):
        model = FacialFeatures.__new__(FacialFeatures)
        points = np.zeros((478, 2), np.float32)
        for i, ids in enumerate(EYES):
            points[list(ids)] = [[80 * i - 2, 40], [80 * i + 22, 52]] * (len(ids) // 2)
        model.landmarks = lambda *args: [(points, 0.95)]

        def hits(q):
            return model.detect(
                np.zeros((100, 100, 3), np.uint8), parse(q), q, 0.25, 512
            )[0]

        self.assertEqual(len(hits("eyes")), 2)
        self.assertEqual(hits("left eye")[0]["box"][0], 0)
        self.assertEqual(hits("right eye")[0]["box"][2], 1)
        self.assertFalse(hits("large eyes"))
        self.assertFalse(hits("mouth"))
