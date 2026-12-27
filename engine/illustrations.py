"""Find one isolated anatomical illustration against a plain background."""

import cv2
import numpy as np

from .verifier import embed, patch

PARTS = (
    "bladder",
    "colon",
    "gallbladder",
    "heart",
    "intestine",
    "kidneys",
    "liver",
    "lungs",
    "brain",
    "pancreas",
    "spleen",
    "stomach",
    "thyroid",
    "tooth",
    "ear",
)
DISTRACTORS = (
    "person",
    "face",
    "animal",
    "flower",
    "company",
    "vehicle",
    "object",
    "hand",
    "bone",
    "skull",
    "head",
    "foot",
    "clothing",
    "letter",
    "number",
    "building",
    "food",
    "tree",
    "tool",
    "shoe",
    "medicine",
    "map",
    "finger",
    "cell phone",
    "smiley",
    "container",
)


def illustration(name):
    key = name.removesuffix(" diagram").removesuffix(" icon")
    if name == key and key in ("heart", "ear", "tooth", "teeth"):
        return None  # These also have everyday meanings or appear in photos.
    key = {
        "kidney": "kidneys",
        "lung": "lungs",
        "intestines": "intestine",
        "teeth": "tooth",
    }.get(key, key)
    return key if key in PARTS else None


def bounds(image):
    h, w = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    edges = np.concatenate((gray[0], gray[-1], gray[:, 0], gray[:, -1]))
    background = int(np.median(edges))
    if np.mean(np.abs(edges.astype(np.int16) - background) > 20) > 0.02:
        return None
    mask = cv2.absdiff(gray, background) > 38
    if not 0.006 < mask.mean() < 0.6:
        return None
    mask = cv2.morphologyEx(
        mask.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)
    )
    x, y, bw, bh = cv2.boundingRect(mask)
    if min(bw, bh) < 24 or min(x, y, w - x - bw, h - y - bh) < 2:
        return None
    return np.array([x / w, y / h, (x + bw) / w, (y + bh) / h])


class Illustrations:
    def __init__(self, verifier):
        self.verifier = verifier
        labels = PARTS + DISTRACTORS
        icons = embed(verifier.text, ["black and white " + n + " icon" for n in labels])
        diagrams = embed(verifier.text, ["diagram of a human " + n for n in labels])
        self.prompts = (icons + diagrams) / 2

    def detect(self, image, key, label, threshold):
        box = bounds(image)
        if box is None:
            return [], []
        scores = self.prompts @ self.verifier.encode(patch(image, box, 0.10))
        idx = PARTS.index(key)
        similarity = float(scores[idx])
        gap = similarity - float(np.partition(scores, -2)[-2])
        if not np.isfinite(scores).all() or similarity < 0.28 or gap < 0.003:
            return [], []
        score = min(0.99, gap / 0.03 + 0.2)
        if score < threshold:
            return [], []
        return [
            dict(
                box=box.round(5).tolist(),
                label=label,
                score=round(score, 3),
                is_target=True,
            )
        ], []
