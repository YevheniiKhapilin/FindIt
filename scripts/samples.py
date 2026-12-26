"""Generate repeatable motion tests from caller-supplied photographs."""

import math
import sys
from pathlib import Path
import cv2


def generate(path):
    img = cv2.imread(str(path))
    h, w = img.shape[:2]
    frame = cv2.resize(
        img,
        (round(w * 480 / max(h, w)), round(h * 480 / max(h, w))),
        interpolation=cv2.INTER_AREA,
    )
    h, w = frame.shape[:2]
    writer = cv2.VideoWriter(
        str(path.with_suffix(".avi")), cv2.VideoWriter_fourcc(*"MJPG"), 15, (640, 480)
    )
    for i in range(60):
        angle = i / 60 * math.tau
        m = cv2.getRotationMatrix2D(
            (w / 2, h / 2), 10 * math.sin(angle), 0.95 + 0.19 * math.cos(angle)
        )
        m[:, 2] += [320 - w / 2 + 40 * math.sin(angle), 240 - h / 2]
        writer.write(
            cv2.warpAffine(
                frame,
                m,
                (640, 480),
                borderMode=cv2.BORDER_CONSTANT,
                borderValue=(207, 207, 207),
            )
        )
    writer.release()


for arg in sys.argv[1:]:
    generate(Path(arg))
