"""Measure face-part localization against the PyTorch tutorial's 68 landmarks."""

import argparse
import csv
import hashlib
import io
import time
import urllib.request
import zipfile

import cv2
import numpy as np
from benchmark import CACHE, ROOT, frame, iou


def images():
    CACHE.mkdir(parents=True, exist_ok=True)
    file = CACHE / "faces.zip"
    if not file.exists():
        urllib.request.urlretrieve(
            "https://download.pytorch.org/tutorial/faces.zip", file
        )
    if (
        hashlib.sha256(file.read_bytes()).hexdigest()
        != "d340aa8dbc389d7b7b593d5ae64ee971562a6c40bbefeee133882da2be10c56f"
    ):
        raise ValueError("Unexpected face archive")
    with zipfile.ZipFile(file) as z:
        rows = csv.reader(io.StringIO(z.read("faces/face_landmarks.csv").decode()))
        next(rows)
        for row in rows:
            image = cv2.imdecode(np.frombuffer(z.read("faces/" + row[0]), np.uint8), 1)
            points = np.asarray(row[1:], float).reshape(-1, 2) / image.shape[1::-1]
            yield frame(image), points


def test(model, size, check):
    samples = list(images())
    for name, ranges in {
        "eye": [(36, 42), (42, 48)],
        "mouth": [(48, 60)],
        "nose": [(27, 36)],
        "eyebrow": [(17, 22), (22, 27)],
    }.items():
        model.configure(name, size=size)
        correct, targets, elapsed, predictions = 0, 0, [], 0
        for original, points in samples:
            h, w = original.shape[:2]
            img = cv2.resize(
                original, (round(w * size / max(h, w)), round(h * size / max(h, w)))
            )
            t = time.perf_counter()
            hits, _ = model.detect(img)
            elapsed.append(1000 * (time.perf_counter() - t))
            predictions += len(hits)
            boxes = [h["box"] for h in hits]
            for a, b in ranges:
                pts = points[a:b]
                ref = np.r_[pts.min(0), pts.max(0)]
                targets += 1
                scores = [iou(ref, box) for box in boxes]
                if scores and max(scores) >= 0.50:
                    correct += 1
                    boxes.pop(int(np.argmax(scores)))
        print(
            name,
            correct,
            "/",
            targets,
            "IoU >= 0.50",
            predictions,
            "predicted",
            round(np.median(elapsed), 2),
            "ms median",
            flush=True,
        )

        if check and (correct < 0.6 * targets or predictions > targets * 1.1):
            raise AssertionError(f"Check {name} localization")
        if check:
            for file in ("camera", "coffee", "desk"):
                if model.detect(frame(cv2.imread(str(ROOT / "web" / (file + ".png")))))[
                    0
                ]:
                    raise AssertionError(f"Unexpected {name} in {file}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", choices=(416, 512, 640), default=640, type=int)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    from engine.detector import Detector

    test(Detector(), args.size, args.check)
