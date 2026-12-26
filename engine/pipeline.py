"""One inference at a time. Never enqueue frames while the model is busy."""

import time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np


def similar(old, live, box):
    if old.shape != live.shape:
        return False
    h, w = live.shape[:2]
    x, y, r, b = np.rint(np.array(box) * [w, h, w, h]).astype(int)
    if r <= x or b <= y:
        return False
    a, c = [
        cv2.resize(img[y:b, x:r], (16, 16), interpolation=cv2.INTER_AREA)
        for img in (old, live)
    ]
    return np.mean(cv2.absdiff(a, c)) < 28


class Latest:
    def __init__(self, process):
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.process = process
        self.pending = self.completed = None

    def submit(self, image, now=None):
        now = time.monotonic() if now is None else now
        if self.pending and self.pending[2].done():
            at, frame, job = self.pending
            self.completed = at, frame, job.result()
            self.pending = None
        if not self.pending:
            self.pending = (now, image, self.pool.submit(self.process, image))
        if self.completed:
            at, frame, result = self.completed
            if now - at < 0.5:
                return [
                    d for d in result["detections"] if similar(frame, image, d["box"])
                ]
        return []

    def close(self):
        self.pool.shutdown(cancel_futures=True)
