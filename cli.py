"""Developer webcam/video player and deterministic full-frame evaluator."""

import argparse
import json
import os
import time
from pathlib import Path

import cv2
import numpy as np

from engine.pipeline import Latest

ROOT = Path(__file__).resolve().parent


def evaluate(model, cap, fps):
    start = time.monotonic()
    hits = frames = alarms = 0
    first = None
    found = False
    while True:
        ok, img = cap.read()
        if not ok:
            break
        result = model.process(img, frames / fps)
        if result["state"] == "found" and result["detections"]:
            hits += 1
            if not found:
                alarms += 1
            found = True
            if first is None:
                first = round(frames / fps, 3)
        if result["state"] != "found":
            found = False
        frames += 1
    return dict(
        frames=frames,
        green_frames=hits,
        events=alarms,
        first_green_s=first,
        processed_fps=round(frames / (time.monotonic() - start), 1),
    )


def play(model, cap, fps, file):
    latest = Latest(model.process)
    try:
        while True:
            start = time.monotonic()
            ok, img = cap.read()
            if not ok:
                break
            shown = img.copy()
            h, w = img.shape[:2]
            for d in latest.submit(img):
                x, y, r, b = np.rint(np.array(d["box"]) * [w, h, w, h]).astype(int)
                color = (70, 255, 90) if d["is_target"] else (185, 185, 185)
                cv2.rectangle(shown, (x, y), (r, b), color, 2)
                text = f"{d['label']} {d['score']:.0%}"
                cv2.putText(
                    shown,
                    text,
                    (x, max(20, y - 5)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    color,
                    2,
                )
            cv2.imshow("FindIt", shown)
            delay = (
                max(1, int(1000 * (1 / fps - time.monotonic() + start))) if file else 1
            )
            if cv2.waitKey(delay) & 255 in (27, ord("q")):
                break
    finally:
        latest.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("label")
    parser.add_argument("sources", nargs="*", default=["0"])
    parser.add_argument("--eval", action="store_true")
    parser.add_argument("--threshold", type=float, default=0.25)
    args = parser.parse_args()
    cwd = Path.cwd()
    os.environ.update(YOLO_OFFLINE="true", YOLO_AUTOINSTALL="false")
    os.chdir(ROOT / "models")
    from engine.detector import Detector

    model = Detector()
    for path in args.sources:
        model.configure(args.label.lower(), args.threshold)
        src = (
            int(path)
            if path.isdecimal()
            else path
            if "://" in path
            else str(cwd / path)
        )
        cap = cv2.VideoCapture(src)
        try:
            if not cap.isOpened():
                raise SystemExit(
                    "Cannot open source. Check the path and camera permissions."
                )
            fps = cap.get(cv2.CAP_PROP_FPS) or 30
            if args.eval:
                print(
                    json.dumps(dict(source=path, **evaluate(model, cap, fps))),
                    flush=True,
                )
            else:
                play(model, cap, fps, isinstance(src, str))
        finally:
            cap.release()
