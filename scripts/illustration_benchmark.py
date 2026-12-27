"""Test isolated diagrams with two styles of public-domain Health Icons."""

import urllib.request

import cv2
import numpy as np
from benchmark import CACHE, frame, iou

from engine.illustrations import PARTS, Illustrations
from engine.verifier import Verifier

BASE = "https://raw.githubusercontent.com/resolvetosavelives/healthicons/df98bb14d121d5584aa8ea325785fe5fd3f213d9/public/icons/png"


def sample(style, name):
    asset = {"brain": "neurology", "heart": "heart-organ"}.get(name, name)
    file = CACHE / f"{style}-{asset}.png"
    if not file.exists():
        urllib.request.urlretrieve(f"{BASE}/{style}/body/{asset}@2x.png", file)
    im = cv2.imread(str(file), cv2.IMREAD_UNCHANGED)
    x, y, w, h = cv2.boundingRect(im[:, :, 3])
    alpha = im[:, :, 3:] / 255.0
    picture = ((1 - alpha) * 255 + im[:, :, :3] * alpha).astype(np.uint8)
    return frame(picture), np.array([x, y, x + w, y + h]) / np.tile(im.shape[1::-1], 2)


if __name__ == "__main__":
    CACHE.mkdir(parents=True, exist_ok=True)
    model = Illustrations(Verifier())
    for style in ("filled", "outline"):
        correct = wrong = 0
        for name in PARTS:
            img, ref = sample(style, name)
            for target in PARTS:
                hits, _ = model.detect(img, target, target, 0.25)
                if hits:
                    print(style, name, "matched", target)
                    if target == name:
                        correct += int(iou(ref, hits[0]["box"]) >= 0.5)
                    else:
                        wrong += 1
        print(
            style,
            correct,
            "of",
            len(PARTS),
            "located,",
            wrong,
            "false matches in",
            len(PARTS) * (len(PARTS) - 1),
            "absent searches",
        )
