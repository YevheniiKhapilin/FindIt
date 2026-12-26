"""Report proposal and crop agreement across platforms on bundled samples."""

import os
import sys
from pathlib import Path

import cv2

root = Path(__file__).resolve().parents[1]
app = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else root
sys.path.insert(0, str(app))
os.environ.update(YOLO_OFFLINE="true", YOLO_AUTOINSTALL="false")
os.chdir(app / "models")
from engine.detector import Detector

model = Detector()
check = model.verifier.check


def report(image, box, now):
    sim, gap, best = check(image, box, now)
    if sim > 0.20:
        print("region", box.round(2).tolist(), round(sim, 4), round(gap, 4), best)
    return sim, gap, best


model.verifier.check = report
for scene, words in {
    "desk": "headphones laptop cup notebook sunglasses mouse bottle",
    "coffee": "cup banana book croissant glasses",
    "camera": "camera phone orange bag sunglasses",
}.items():
    image = cv2.imread(str(app / "web" / (scene + ".png")))
    for name in words.split():
        for size in [640, 512, 416] if name == "headphones" else [640]:
            img = cv2.resize(image, (size, round(size * 2 / 3)))
            img = cv2.imdecode(cv2.imencode(".jpg", img, [1, 78])[1], 1)
            model.configure(name, size=size)
            print("checking", scene, size, name)
            hits, _ = model.detect(img)
            print("found", name, [(h["score"], h["box"]) for h in hits])
