import unittest

import cv2
import numpy as np

from engine.details import colors_ok, flat_shapes, palette, parse, size_ok


class DetailsTests(unittest.TestCase):
    def test_description(self):
        q = parse("small round black button")
        self.assertEqual(
            (q.name, q.shape, q.size, q.colors),
            ("button", "circle", "small", ["black"]),
        )
        q = parse("a striped red and white bag")
        self.assertEqual(q.colors, ["red", "white"])
        self.assertIn("striped", q.unsupported)
        self.assertTrue(parse("10 cm object").unsupported)

    def test_colour_noun(self):
        self.assertEqual(parse("orange").name, "orange")
        self.assertEqual(parse("orange bag").colors, ["orange"])

    def test_mask(self):
        scene = np.full((120, 120, 3), (10, 10, 205), np.uint8)
        scene[40:80, 40:80] = (165, 40, 15)
        mask = np.zeros((120, 120), np.uint8)
        mask[40:80, 40:80] = 1
        self.assertTrue(colors_ok(palette(scene), mask, ["blue"]))
        self.assertFalse(colors_ok(palette(scene), mask, ["red"]))

    def test_size(self):
        self.assertTrue(size_ok("small", [0, 0, 0.2, 0.2]))
        self.assertTrue(size_ok("large", [0, 0, 0.7, 0.7]))
        self.assertFalse(size_ok("large", [0, 0, 0.2, 0.2]))

    def test_flat(self):
        scene = np.full((480, 640, 3), 235, np.uint8)
        cv2.rectangle(scene, (20, 20), (90, 90), (240, 0, 0), -1)
        cv2.rectangle(scene, (200, 210), (460, 470), (240, 0, 0), -1)
        cv2.circle(scene, (490, 90), 70, (240, 0, 0), -1)
        cv2.rectangle(scene, (200, 20), (300, 120), (0, 0, 230), -1)
        for text, expected in [
            ("blue square", 2),
            ("blue circle", 1),
            ("red square", 1),
            ("small blue square", 1),
            ("large blue square", 1),
            ("red circle", 0),
        ]:
            self.assertEqual(
                len(flat_shapes(scene, parse(text), text, 0.25)), expected, text
            )
