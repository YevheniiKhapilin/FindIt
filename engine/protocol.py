import base64
import io
import math
import struct

import cv2
import numpy as np
from PIL import Image


def decode(data):
    if not 30 <= len(data) <= 850_000:
        raise ValueError("Image size is out of range.")
    try:
        with Image.open(io.BytesIO(data), formats=["JPEG"]) as image:
            if min(image.size) < 12 or max(image.size) > 1536:
                raise ValueError("Invalid image dimensions.")
            # Reject oversized inputs from the header before allocating the frame.
            width, height = image.size
        decoded = cv2.imdecode(
            np.frombuffer(data, np.uint8),
            cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION,
        )
        if decoded is None or decoded.shape[:2] != (height, width):
            raise ValueError("Invalid image data.")
        return decoded
    except (OSError, cv2.error, Image.DecompressionBombError) as err:
        raise ValueError("Invalid JPEG image.") from err


def frame(packet):
    if len(packet) < 13:
        raise ValueError("Incomplete frame.")
    seq, when = struct.unpack_from("!Id", packet)
    if not math.isfinite(when):
        raise ValueError("Invalid timestamp.")
    return seq, when, decode(packet[12:])


def target(data):
    size = data.get("size")
    if size is not None and (type(size) is not int or size not in (416, 512, 640)):
        raise ValueError("Invalid detector size.")
    label = data["label"].strip().lower()
    threshold = float(data["threshold"])
    if (
        not 0 < len(label) <= 120
        or not label.isprintable()
        or not 0.1 <= threshold <= 0.9
    ):
        raise ValueError("Check the name and confidence level.")
    photos = []
    items = data.get("photos", [])
    if len(items) > 10:
        raise ValueError("Choose up to 10 photos.")
    for item in items:
        x, y, r, b = map(float, item["box"])
        if not (
            0 <= x < r <= 1 and 0 <= y < b <= 1 and r - x >= 0.03 and b - y >= 0.03
        ):
            raise ValueError("Draw a larger box around the object.")
        photos.append(
            (decode(base64.b64decode(item["jpeg"], validate=True)), (x, y, r, b))
        )
    return (
        label,
        threshold,
        photos,
        bool(data.get("strict")),
        bool(data.get("literal")),
        size,
        bool(data.get("others")),
    )
