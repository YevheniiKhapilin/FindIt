"""Parse English visual attributes and verify them on segmented pixels."""

import re
from dataclasses import dataclass

import cv2
import numpy as np

COLORS = (
    "red",
    "orange",
    "yellow",
    "green",
    "cyan",
    "blue",
    "purple",
    "pink",
    "brown",
    "white",
    "gray",
    "black",
)
SHAPES = ("square", "circle", "triangle", "rectangle", "oval")
SIZES = ("small", "medium", "large")
ALIAS = dict(
    grey="gray",
    round="circle",
    circular="circle",
    triangular="triangle",
    rectangular="rectangle",
    big="large",
    little="small",
    tiny="small",
    squares="square",
    circles="circle",
    triangles="triangle",
    rectangles="rectangle",
    ovals="oval",
)
UNSUPPORTED = set(
    (
        "striped spotted dotted polka dots checked checkered plaid patterned wooden wood metal metallic "
        "plastic glass leather cotton ceramic shiny matte transparent translucent golden silver gold "
        "dark light navy turquoise beige maroon violet crimson lime bright multicolored logo brand "
        "printed written labelled labeled patterned wool denim rubber"
    ).split()
)


@dataclass
class Query:
    name: str
    colors: list
    size: str
    shape: str
    unsupported: list

    @property
    def flat(self):
        return self.name in SHAPES


def parse(text, literal=False):
    if literal:
        return Query(text, [], "", "", [])
    words = re.findall(r"[\w'.]+", text.lower())
    names, colors, unknown = [], [], []
    size = shape = ""
    for i, word in enumerate(words):
        word = ALIAS.get(word, word)
        if word in ("a", "an", "the", "and", "colored", "coloured", "of"):
            continue
        if word in (
            "with",
            "saying",
            "made",
            "reading",
            "featuring",
            "without",
            "from",
            "or",
            "that",
        ):
            unknown += words[i:]
            break
        if word in COLORS:
            if word not in colors:
                colors.append(word)
        elif word in SHAPES:
            if shape and shape != word:
                unknown.append(shape)
            shape = word
        elif word in SIZES:
            if size and size != word:
                unknown.append(size)
            size = word
        elif (word in UNSUPPORTED and i < len(words) - 1) or re.match(r"^\d", word):
            unknown.append(word)
        else:
            names.append(word)
    if not names and not shape and len(colors) == 1 and not unknown:
        # A standalone colour word can be a noun.
        names = colors
        colors = []
    if not names and shape:
        names = [shape]
    return Query(" ".join(names), colors, size, shape, unknown)


def size_ok(size, box):
    area = (box[2] - box[0]) * (box[3] - box[1])
    return (
        not size
        or ("small" if area < 0.05 else "large" if area >= 0.20 else "medium") == size
    )


def palette(image):
    # Hue is less sensitive to shadows than RGB. Estimate a bounded white balance
    # from bright, nearly neutral pixels. Avoid tinting strongly coloured scenes.
    pixels = image[::5, ::5].reshape(-1, 3)
    neutrals = pixels[(pixels.min(1) > 155) & (np.ptp(pixels, axis=1) < 50)]
    if len(neutrals) > 40:
        mean = neutrals.mean(0)
        image = cv2.convertScaleAbs(
            cv2.multiply(
                image, tuple(np.clip(mean.mean() / mean, 0.88, 1.14).tolist()) + (1,)
            )
        )
    h, s, v = cv2.split(cv2.cvtColor(image, cv2.COLOR_BGR2HSV))
    ids = np.searchsorted([7, 20, 36, 83, 99, 130, 155, 172], h).astype(np.uint8)
    ids[ids == 8] = 0
    ids[(h >= 6) & (h <= 21) & (v < 158) & (s > 75)] = 8
    ids[s < 51] = 10
    ids[(s < 58) & (v >= 170)] = 9
    ids[(v < 52) | ((v < 72) & (s < 64))] = 11
    return ids


def colors_ok(ids, mask, colors):
    if not colors:
        return True
    pixels = ids[mask > 0]
    if len(pixels) < 24:
        return False
    counts = np.bincount(pixels, minlength=len(COLORS)) / len(pixels)
    # Downweight neutral trim, glass, highlights and shadows for chromatic objects.
    chroma = counts[:9]
    for color in colors:
        k = COLORS.index(color)
        if len(colors) > 1:
            if counts[k] < 0.12:
                return False
        elif k < 9:
            if counts[k] < 0.17:
                return False
            if counts[k] < 0.55 * chroma.sum():
                # On filled containers the contents can dominate the centre.
                # Require strong support around the inside of the silhouette.
                width = max(1, round(np.sqrt(len(pixels)) * 0.08))
                inner = cv2.erode(
                    mask.astype(np.uint8),
                    np.ones((2 * width + 1, 2 * width + 1), np.uint8),
                )
                rim = ids[(mask > 0) & (inner == 0)]
                if len(rim) >= 24 and (rim == k).mean() >= 0.48:
                    continue
                return False
        elif (
            counts[k] < 0.38 or counts[k] < chroma.max() or counts[k] < counts[9:].max()
        ):
            return False
    return True


def geometry(contour):
    length = cv2.arcLength(contour, True)
    area = cv2.contourArea(contour)
    if length == 0 or area < 60:
        return "", 0.0
    poly = cv2.approxPolyDP(contour, 0.025 * length, True)
    (_, _), (w, h), _ = cv2.minAreaRect(contour)
    ratio = min(w, h) / max(1, w, h)
    fill = area / max(1, w * h)
    if len(poly) == 3 and cv2.isContourConvex(poly):
        return "triangle", min(1.0, fill * 2)
    if len(poly) == 4 and fill > 0.83:
        return ("square" if ratio > 0.84 else "rectangle"), min(1.0, fill)
    circularity = 4 * np.pi * area / (length * length)
    if len(poly) >= 6 and 0.66 < fill < 0.9 and circularity > 0.52:
        return ("circle" if ratio >= 0.82 else "oval"), min(1.0, circularity)
    return "", 0.0


def flat_shapes(image, query, label, threshold):
    h, w = image.shape[:2]
    ids = palette(image)
    hits = []
    for color in query.colors or COLORS:
        binary = (ids == COLORS.index(color)).astype(np.uint8) * 255
        binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        for contour in cv2.findContours(
            binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )[0]:
            if cv2.contourArea(contour) < max(90, h * w * 0.0005):
                continue
            shape, score = geometry(contour)
            if shape != query.name or score < threshold:
                continue
            x, y, a, b = cv2.boundingRect(contour)
            box = [x / w, y / h, (x + a) / w, (y + b) / h]
            if a * b > 0.94 * w * h or not size_ok(query.size, box):
                continue
            mask = cv2.drawContours(np.zeros_like(binary), [contour], -1, 1, -1)
            if not colors_ok(ids, mask, query.colors or [color]):
                continue
            hits.append(
                dict(box=box, label=label, score=round(score, 3), is_target=True)
            )
    return hits[:60]


def verify(query, image, box, proto, weights, pad, dims):
    if not size_ok(query.size, box):
        return False
    if not query.colors and not query.shape:
        return True
    # Reconstruct the instance mask from the YOLOE mask coefficients and prototypes.
    logits = weights @ proto.reshape(len(weights), -1)
    logits = logits.reshape(proto.shape[1:])
    x, y = pad[:2]
    w, h = dims[:2]
    side = max(w, h)
    logits = cv2.resize(logits, (side, side))[y : y + h, x : x + w]
    mask = (cv2.resize(logits, (image.shape[1], image.shape[0])) > 0).astype(np.uint8)
    l, t, r, b = np.rint(box * np.array([image.shape[1], image.shape[0]] * 2)).astype(
        int
    )
    mask[:t] = mask[b:] = 0
    mask[:, :l] = mask[:, r:] = 0
    if query.colors and not colors_ok(palette(image), mask, query.colors):
        return False
    if query.shape:
        contours = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
        if (
            not contours
            or geometry(max(contours, key=cv2.contourArea))[0] != query.shape
        ):
            return False
    return True
