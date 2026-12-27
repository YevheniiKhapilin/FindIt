import unittest

from engine.categories import proposals


class Categories(unittest.TestCase):
    aliases = {
        "car",
        "bus",
        "school bus",
        "police cruiser",
        "motorcycle",
        "truck",
        "box",
        "carton",
        "crate",
        "bicycle",
        "glasses",
        "book",
    }

    def test_family(self):
        for name in ("vehicle", "vehicles"):
            matches = set(proposals(name, self.aliases))
            self.assertTrue({"police cruiser", "truck", "bicycle"} <= matches)
            self.assertTrue(matches.isdisjoint({"box", "book"}))
        self.assertNotIn("bicycle", proposals("motor vehicle", self.aliases))
        self.assertNotIn("bus", proposals("car", self.aliases))
        self.assertEqual(proposals("buses", self.aliases), ("bus", "school bus"))

    def test_plural(self):
        self.assertEqual(proposals("boxes", self.aliases), ("box", "carton", "crate"))
        self.assertEqual(proposals("glasses", self.aliases), ("glasses",))
        self.assertEqual(proposals("books", self.aliases), ("book",))
        self.assertEqual(proposals("unknown object", self.aliases), ())

    def test_device_names(self):
        names = {
            "laptop computer",
            "telephone",
            "cellular telephone",
            "headphone",
            "earphone",
            "headset",
            "earpiece",
        }
        for label in ("laptop", "laptops", "laptop computer"):
            self.assertEqual(proposals(label, names), ("laptop computer",))
        for label in ("headphones", "headphone", "headset", "earphones", "earbuds"):
            self.assertEqual(
                set(proposals(label, names)),
                {"headphone", "headset", "earphone", "earpiece"},
            )
        self.assertIn("cellular telephone", proposals("phone", names))
        self.assertNotIn("telephone", proposals("smartphone", names))
