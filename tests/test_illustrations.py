import unittest

import numpy as np

from engine.illustrations import bounds, illustration


class IllustrationsTest(unittest.TestCase):
    def test_only_intended_searches(self):
        self.assertEqual(illustration("lung"), "lungs")
        self.assertEqual(illustration("heart diagram"), "heart")
        self.assertEqual(illustration("brain icon"), "brain")
        for text in ("heart", "teeth", "toothbrush", "ear", "kidney beans", "eye"):
            self.assertIsNone(illustration(text))

    def test_bounds(self):
        picture = np.full((100, 200, 3), 255, np.uint8)
        self.assertIsNone(bounds(picture))
        picture[20:70, 50:150] = 20
        np.testing.assert_allclose(bounds(picture), [0.25, 0.2, 0.75, 0.7])
        np.testing.assert_allclose(bounds(255 - picture), [0.25, 0.2, 0.75, 0.7])
        picture[:30, 50:150] = 20
        self.assertIsNone(bounds(picture))
