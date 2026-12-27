"""Local landmark detection for visible facial features. No face identification."""

from pathlib import Path

import cv2
import numpy as np
import onnxruntime as rt

from .details import colors_ok, geometry, palette, size_ok

ROOT = Path(__file__).resolve().parents[1] / "models"
# MediaPipe Face Mesh V2 contour indices. Sides refer to the displayed image.
EYES = (
    (33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246),
    (362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398),
)
BROWS = (
    (46, 53, 52, 65, 55, 70, 63, 105, 66, 107),
    (276, 283, 282, 295, 285, 300, 293, 334, 296, 336),
)
MOUTH = (
    61,
    146,
    91,
    181,
    84,
    17,
    314,
    405,
    321,
    375,
    291,
    409,
    270,
    269,
    267,
    0,
    37,
    39,
    40,
    185,
)
NOSE = (168, 6, 197, 195, 5, 4, 1, 2, 98, 97, 327, 326, 94)
FACE = (
    10,
    338,
    297,
    332,
    284,
    251,
    389,
    356,
    454,
    323,
    361,
    288,
    397,
    365,
    379,
    378,
    400,
    377,
    152,
    148,
    176,
    149,
    150,
    136,
    172,
    58,
    132,
    93,
    234,
    127,
    162,
    21,
    54,
    103,
    67,
    109,
)
PARTS = {
    "face": (FACE,),
    "eye": EYES,
    "mouth": (MOUTH,),
    "nose": (NOSE,),
    "eyebrow": BROWS,
    "iris": ((469, 470, 471, 472), (474, 475, 476, 477)),
    "chin": ((17, 176, 148, 152, 377, 400),),
}
ALIASES = {
    "lips": "mouth",
    "lip": "mouth",
    "brows": "eyebrow",
    "brow": "eyebrow",
    "irises": "iris",
    "eyes": "eye",
    "eyebrows": "eyebrow",
    "mouths": "mouth",
    "noses": "nose",
    "faces": "face",
}


def feature(name):
    name = name.removeprefix("human ")
    side, _, rest = name.partition(" ")
    sided = side in ("left", "right")
    key = rest if sided else name
    key = ALIASES.get(key, key)
    if key not in PARTS or (sided and len(PARTS[key]) != 2):
        return None
    return (key, (0 if side == "left" else 1) if sided else None)


class FacialFeatures:
    def __init__(self):
        self.detector = cv2.FaceDetectorYN.create(
            str(ROOT / "yunet.onnx"), "", (320, 320), 0.62, 0.35, 500
        )
        opts = rt.SessionOptions()
        opts.intra_op_num_threads = 2
        self.mesh = rt.InferenceSession(
            str(ROOT / "mesh.onnx"), opts, providers=["CPUExecutionProvider"]
        )

    def landmarks(self, image, size, threshold):
        height, width = image.shape[:2]
        side = {416: 256, 512: 320, 640: 384}.get(size, 320)
        scale = side / max(height, width)
        w, h = max(1, round(width * scale)), max(1, round(height * scale))
        pad_x, pad_y = (side - w) // 2, (side - h) // 2
        canvas = np.full((side, side, 3), 114, np.uint8)
        canvas[pad_y : pad_y + h, pad_x : pad_x + w] = cv2.resize(image, (w, h))
        self.detector.setInputSize((side, side))
        _, faces = self.detector.detect(canvas)
        if faces is None:
            return
        for row in faces[:8]:
            if row[-1] < threshold:
                continue
            x, y = (row[:2] - [pad_x, pad_y]) / scale
            fw, fh = row[2:4] / scale
            if min(fw, fh) < 24:
                continue
            eye_delta = row[6:8] - row[4:6]
            angle = np.degrees(np.arctan2(eye_delta[1], eye_delta[0]))
            center = (float(x + fw / 2), float(y + fh / 2))
            transform = cv2.getRotationMatrix2D(
                center, float(angle), 256 / (max(fw, fh) * 1.45)
            )
            transform[:, 2] += [128 - center[0], 128 - center[1]]
            patch = cv2.warpAffine(
                image, transform, (256, 256), borderMode=cv2.BORDER_REPLICATE
            )
            inputs = (
                np.ascontiguousarray(patch[None, :, :, ::-1], dtype=np.float32) / 255
            )
            raw, logit = self.mesh.run(["Identity", "Identity_1"], {"input_12": inputs})
            presence = 1 / (1 + np.exp(-float(np.clip(logit.item(), -40, 40))))
            if (
                not np.isfinite(presence)
                or presence < max(threshold, 0.75)
                or not np.isfinite(raw).all()
            ):
                continue
            coords = raw.reshape(-1, 3)[:, :2]
            points = cv2.transform(coords[None], cv2.invertAffineTransform(transform))[
                0
            ]
            yield points, min(float(row[-1]), presence)

    def detect(self, image, query, label, threshold, size):
        key, side = feature(query.name)
        h, w = image.shape[:2]
        colors = palette(image) if query.colors else None
        hits = []
        for points, score in self.landmarks(image, size, threshold):
            for i, ids in enumerate(PARTS[key]):
                if side is not None and side != i:
                    continue
                region = points[list(ids)]
                lo = region.min(0)
                hi = region.max(0)
                if (hi - lo).max() < 4:
                    continue
                if query.shape or colors is not None:
                    hull = cv2.convexHull(np.rint(region).astype(np.int32))
                    if query.shape and geometry(hull)[0] != query.shape:
                        continue
                    if colors is not None:
                        mask = cv2.fillConvexPoly(np.zeros((h, w), np.uint8), hull, 1)
                        if not colors_ok(colors, mask, query.colors):
                            continue
                pad = np.maximum(0.5, (hi - lo) * (0.025 if key != "nose" else 0))
                box = np.clip(np.r_[lo - pad, hi + pad] / [w, h, w, h], 0, 1)
                if np.any(box[2:] <= box[:2]) or not size_ok(query.size, box):
                    continue
                hits.append(
                    dict(
                        box=box.round(5).tolist(),
                        score=round(score, 3),
                        label=label,
                        is_target=True,
                        feature=key,
                    )
                )
        return hits, []
