"""YOLOE-26s. One worker owns the live model, prompts, tracker and state."""

import os
import time
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import torch
from ultralytics import YOLOE
from ultralytics.engine.results import Boxes
from ultralytics.trackers.byte_tracker import BYTETracker

from .categories import DESK_ITEMS, proposals
from .details import flat_shapes, parse, verify
from .facial import FacialFeatures, feature
from .illustrations import Illustrations, illustration
from .state import SearchState, compete
from .verifier import Verifier

MODELS = Path(__file__).resolve().parents[1] / "models"


def prepare(image, size=640):
    h, w = image.shape[:2]
    scale = size / max(w, h)
    w, h = max(1, round(w * scale)), max(1, round(h * scale))
    x, y = (size - w) // 2, (size - h) // 2
    canvas = np.full((size, size, 3), 114, np.uint8)
    canvas[y : y + h, x : x + w] = cv2.resize(image, (w, h))
    tensor = (
        torch.from_numpy(canvas[:, :, ::-1].copy()).permute(2, 0, 1)[None].float() / 255
    )
    return tensor, np.array([x, y, x, y]), np.array([w, h, w, h])


def crop(image, box):
    h, w = image.shape[:2]
    x, y, r, b = np.rint(np.array(box) * [w, h, w, h]).astype(int)
    return image[y : max(b, y + 1), x : max(r, x + 1)]


def area(box):
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def nested(a, b):
    inter = area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))
    return inter > 0.86 * min(area(a), area(b)) or inter > 0.35 * (area(a) + area(b))


def part_of_other(box, alternative, regions):
    """Reject an ambiguous part when the whole supports the same competing name."""
    return any(
        # A crop of an earpiece and the full pair can use different LVIS labels.
        (label == alternative or {label, alternative} == {"headset", "headphone"})
        and area(outer) > 1.8 * area(box)
        and nested(box, outer)
        for outer, label in regions
    )


class Identity:
    def __init__(self):
        import onnxruntime as rt

        opts = rt.SessionOptions()
        opts.intra_op_num_threads = 3
        self.model = rt.InferenceSession(
            str(MODELS / "dinov2.onnx"), opts, providers=["CPUExecutionProvider"]
        )

    def vector(self, image):
        rgb = cv2.resize(image, (224, 224))[:, :, ::-1] / 255.0
        norm = (rgb - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
        vector = self.model.run(
            None, {"pixel_values": norm.transpose(2, 0, 1)[None].astype("float32")}
        )[0][0, 0]
        return vector / max(np.linalg.norm(vector), 1e-8)


class Detector:
    def __init__(self):
        torch.set_num_threads(min(os.cpu_count() or 2, 4))
        cv2.setNumThreads(1)
        device = os.getenv("FINDIT_DEVICE", "auto")
        if device == "auto":
            device = (
                "cuda"
                if torch.cuda.is_available()
                else "mps"
                if torch.backends.mps.is_available()
                else "cpu"
            )
        self.device = device
        self.default_size = int(os.getenv("FINDIT_IMGSZ", "640"))
        path = MODELS / "yoloe-26s-seg.pt"
        self.encoder = None
        self.model = YOLOE(path).model.eval().fuse(verbose=False)
        with np.load(MODELS / "vocab.npz") as data:
            self.names = data["names"].tolist()
            self.aliases = {
                term: i
                for i, group in enumerate(data["groups"].tolist())
                for term in group.split("/")
            }
            self.background = torch.from_numpy(data["vectors"])
        self.facial = None
        self.illustrations = None
        self.identity = None
        self.verifier = Verifier()
        self.clear()
        try:
            self.model.to(self.device)
            self.configure("object")
            self.detect(np.zeros((480, 640, 3), np.uint8))
        except RuntimeError:
            if self.device == "cpu":
                raise
            self.device = "cpu"
            self.model.cpu()
            self.configure("object")
            self.detect(np.zeros((480, 640, 3), np.uint8))

    def clear(self):
        self.references = None
        self.verifier.cache.clear()
        self.state = SearchState()
        if hasattr(self, "model"):
            self.model.pe = None
        self.tracker = BYTETracker(
            SimpleNamespace(
                track_high_thresh=0.1,
                track_low_thresh=0.05,
                new_track_thresh=0.1,
                track_buffer=30,
                match_thresh=0.8,
                fuse_score=True,
            )
        )

    @torch.inference_mode()
    def configure(
        self,
        label,
        threshold=0.25,
        photos=(),
        strict=False,
        literal=False,
        size=None,
        others=False,
    ):
        self.clear()
        self.size = size or self.default_size
        self.others = others
        self.threshold = threshold
        self.label = label
        self.photo = bool(photos)
        self.query = parse(label, literal or bool(photos))
        if self.query.unsupported or not self.query.name:
            raise ValueError("Unverified details. Simplify the name or use photos.")
        self.face_search = not self.photo and feature(self.query.name) is not None
        self.diagram = None
        if not (self.photo or self.query.shape or self.query.colors or self.query.size):
            self.diagram = illustration(self.query.name)
        if self.diagram:
            if self.illustrations is None:
                self.illustrations = Illustrations(self.verifier)
            return
        if self.face_search:
            if self.facial is None:
                self.facial = FacialFeatures()
            return
        if self.query.flat and not photos:
            return
        if photos:
            if self.encoder is None:
                self.encoder = YOLOE(MODELS / "yoloe-26s-seg.pt").model.eval()
            embeddings, refs = [], []
            if strict and not self.identity:
                self.identity = Identity()
            for image, box in photos:
                tensor, pad, dims = prepare(image)
                x, y, r, b = np.rint((np.array(box) * dims + pad) / 8).astype(int)
                mask = torch.zeros(1, 1, 80, 80)
                mask[:, :, y : max(y + 1, b), x : max(x + 1, r)] = 1
                embeddings.append(self.encoder.get_visual_pe(tensor, mask))
                if strict:
                    refs.append(self.identity.vector(crop(image, box)))
            prompts = torch.cat(embeddings, dim=1)
            if strict:
                self.references = np.stack(refs)
        else:
            name = self.query.name
            words = proposals(name, self.aliases)
            self.verifier.configure(name, words)
            self.exact = bool(words)
            self.names_for_query = words
            self.desk_item = bool(DESK_ITEMS.intersection(words))
            indices = list(dict.fromkeys(self.aliases[w] for w in words))
            if not indices:
                indices = [self.verifier.nearest(self.aliases)]
            prompts = self.background[:, indices]
        self.count = prompts.shape[1]
        vectors = torch.cat([prompts, self.background], dim=1)
        self.model.set_classes(
            [label] * self.count + self.names, vectors.to(self.device)
        )

    def _second_look(self, image, compact, pad, dims):
        """Check only the best discarded proposal against the independent crop model."""
        idx = compact[:, 4].argmax()
        x, y, w, h, fg, bg, strongest = compact[idx]
        if fg < 0.04 or (fg >= self.threshold and fg + 0.05 >= bg):
            return None
        box = np.clip(
            (np.array([x - w / 2, y - h / 2, x + w / 2, y + h / 2]) - pad) / dims, 0, 1
        )
        if min(box[2:] - box[:2]) < 0.02:
            return None
        sim, gap, best = self.verifier.check(image, box, time.monotonic())
        # Keep low scoring regions only with independent visual evidence.
        agrees = self.names[int(strongest)] in self.names_for_query
        margin = 0.028 if agrees and fg >= 0.15 else 0.018 if fg >= 0.08 else 0.008
        if sim < 0.265 or gap > margin:
            return None
        score = min(0.60, float(fg) + max(0, sim - 0.23) * 3.2)
        if score < self.threshold:
            return None
        return dict(
            box=box.round(5).tolist(),
            score=round(score, 3),
            label=self.label,
            is_target=True,
            rank=sim - 0.65 * gap + 0.16 * float(fg),
            alternative=best if gap > 0 else None,
        )

    @torch.inference_mode()
    def detect(self, image):
        if self.diagram:
            return self.illustrations.detect(
                image, self.diagram, self.label, self.threshold
            )
        if self.face_search:
            return self.facial.detect(
                image, self.query, self.label, self.threshold, self.size
            )
        if self.query.flat and not self.photo:
            return flat_shapes(image, self.query, self.label, self.threshold), []
        tensor, pad, dims = prepare(image, self.size)
        # Native segmentation head, before NMS: xywh, class scores, mask coefficients.
        prediction, proto = self.model(tensor.to(self.device))[0]
        raw = prediction[0]
        if self.query.colors or self.query.shape:
            proto = proto[0].cpu().numpy()
            weights = raw[4 + self.count + len(self.names) :].T.cpu().numpy()
        fg = raw[4 : 4 + self.count].amax(0)
        bg, ids = raw[4 + self.count : 4 + self.count + len(self.names)].max(0)
        compact = (
            torch.cat([raw[:4], fg[None], bg[None], ids.float()[None]]).cpu().numpy().T
        )
        indices = np.flatnonzero(
            np.maximum(compact[:, 4], compact[:, 5]) >= self.threshold
        )
        proposals = compact[indices]
        hits, others, seen = [], [], []
        competing_regions = []
        if len(proposals):
            xywh = proposals[:, :4].copy()
            xywh[:, :2] -= xywh[:, 2:] / 2
            scores = proposals[:, 4:6].max(1)
            now = time.monotonic()
            for i in cv2.dnn.NMSBoxes(
                xywh.tolist(), scores.tolist(), 0.0, 0.7, top_k=500
            ):
                x, y, w, h = xywh[i]
                box = np.clip(([x, y, x + w, y + h] - pad) / dims, 0, 1)
                if min(box[2:] - box[:2]) < 0.008:
                    continue
                # Recover the strongest competing name and prompt over this entire group.
                l = np.maximum(xywh[:, :2], [x, y])
                r = np.minimum(xywh[:, :2] + xywh[:, 2:], [x + w, y + h])
                inter = np.maximum(r - l, 0).prod(1)
                overlap = inter / np.maximum(
                    w * h + xywh[:, 2] * xywh[:, 3] - inter, 1e-6
                )
                group = proposals[overlap > 0.7]
                if not len(group):
                    continue
                fg = float(group[:, 4].max())
                _, _, _, _, _, bg, idx = group[group[:, 5].argmax()]
                target = compete(fg, float(bg), self.threshold, self.photo)
                if (
                    not self.photo
                    and fg >= max(0.40, self.threshold)
                    and fg + (0.17 if fg >= 0.62 else 0.11) >= bg
                ):
                    target = True
                other_label = self.names[int(idx)]
                # A closely related proposal may use a more specific name.
                related = not self.photo and self.verifier.related(other_label, 0.90)
                minimum = 0.30 if related else 0.44
                if not target and bg < minimum:
                    continue
                if any(np.abs(box - b).max() < 0.035 for b in seen):
                    continue
                seen.append(box)
                if not self.photo:
                    # An isolated part can score above the requested object's name.
                    # Compare the padded region against independently encoded alternatives.
                    direct = target and self.exact
                    if not direct and (box[2] - box[0]) * (box[3] - box[1]) > 0.80:
                        continue
                    # Avoid a CLIP pass for regions that cannot meet the class gate.
                    if (
                        not self.others
                        and self.exact
                        and not direct
                        and fg < 0.025
                        and not related
                    ):
                        continue
                    evidence = fg
                    if direct or (
                        len(seen) <= 12 and bg >= max(self.threshold, minimum)
                    ):
                        sim, deficit, best = self.verifier.check(image, box, now)
                        # Prefer independent evidence over the appearance of an isolated part.
                        margin = (
                            0.045
                            if direct and fg > 0.80
                            else 0.018
                            if direct
                            else 0.012
                        )
                        if direct and (
                            (fg > 0.82 and self.verifier.related(best))
                            or self.query.colors
                        ):
                            margin = 0.065
                        if self.query.name in best.split():
                            margin = max(margin, 0.045)
                        if (direct or fg > 0.15) and bg > 0.80:
                            margin = max(margin, 0.028)
                        # A box and its contents often share the crop. When the
                        # region model independently agrees on the category,
                        # allow a stronger competing description in the crop.
                        if direct and other_label in self.names_for_query:
                            if fg >= 0.85:
                                margin = max(margin, 0.08)
                            elif fg >= 0.65:
                                margin = max(margin, 0.055)
                            elif fg >= 0.40:
                                margin = max(margin, 0.04)
                        elif direct and fg >= 0.72 and fg + 0.035 >= bg:
                            margin = max(margin, 0.055 if fg < 0.85 else 0.08)
                        # A confident, unrelated crop description can expose a
                        # misleading part even when the parent box flickers out.
                        if (
                            direct
                            and sim + deficit >= 0.31
                            and not self.verifier.related(best)
                            and self.query.name not in best.split()
                        ):
                            margin = min(margin, 0.035)
                        target = (
                            sim >= (0.20 if direct else 0.251) and deficit <= margin
                        )
                        if not target and deficit > 0.025 and sim + deficit >= 0.26:
                            competing_regions.append((box, best))
                        if not direct and target:
                            # For a known class, require some detector evidence in the
                            # same region as the image-text match.
                            if (
                                self.exact
                                and fg < 0.025
                                and not (
                                    related and sim > 0.28 and best == self.query.name
                                )
                            ):
                                continue
                            # A high score for a different object (such as
                            # a mouse on an earcup) must not outrank a whole
                            # device with independent proposal support.
                            if self.desk_item:
                                fg = max(evidence, min(float(bg), sim))
                                if fg < self.threshold:
                                    continue
                            else:
                                fg = float(bg)
                        if not target:
                            if (
                                best == self.query.name
                                or other_label == self.query.name
                                or sim + deficit < 0.26
                            ):
                                continue
                            other_label = best
                    else:
                        continue
                    if target and (
                        self.query.colors or self.query.shape or self.query.size
                    ):
                        coeffs = (
                            weights[indices[i]]
                            if self.query.colors or self.query.shape
                            else None
                        )
                        if not verify(self.query, image, box, proto, coeffs, pad, dims):
                            continue
                if not target and (not self.others or bg < 0.53):
                    continue
                if target and self.references is not None:
                    if (
                        self.references @ self.identity.vector(crop(image, box))
                    ).max() < 0.61:
                        continue
                item = dict(
                    box=box.round(5).tolist(),
                    score=round(fg if target else float(bg), 3),
                    label=self.label if target else other_label,
                    is_target=target,
                )
                if target:
                    if (
                        not self.photo
                        and deficit > 0
                        and best
                        not in self.verifier.synonyms.get(
                            self.query.name, (self.query.name,)
                        )
                    ):
                        item["alternative"] = best
                    # Whole objects often carry a stronger proposal than their parts.
                    # Include that evidence when two crop scores are close.
                    item["rank"] = (
                        fg
                        if self.photo
                        else sim
                        - 0.65 * deficit
                        + 0.16 * (evidence if self.desk_item else fg)
                        + (0.04 if direct else 0)
                    )
                (hits if target else others).append(item)
                if len(seen) >= 30:
                    break
        if (
            not self.photo
            and self.threshold <= 0.60
            and self.desk_item
            and not (self.query.shape or self.query.colors or self.query.size)
        ):
            extra = self._second_look(image, compact, pad, dims)
            if extra and not any(nested(extra["box"], hit["box"]) for hit in hits):
                hits.append(extra)
                others = [o for o in others if not nested(o["box"], extra["box"])]
        hits = [
            hit
            for hit in hits
            if not part_of_other(
                hit["box"], hit.pop("alternative", None), competing_regions
            )
        ]
        if len(hits) > 1:
            # Drop duplicate boxes around the same item, preserving adjacent instances.
            kept = []
            for item in sorted(hits, key=lambda d: -d["rank"]):
                if not any(nested(item["box"], k["box"]) for k in kept):
                    kept.append(item)
            hits = kept
        for hit in hits:
            hit.pop("rank")
        h, w = image.shape[:2]
        dataset = np.array(
            [[*(np.array(d["box"]) * [w, h, w, h]), d["score"], 0] for d in hits],
            dtype="float32",
        ).reshape(-1, 6)
        for track in self.tracker.update(Boxes(dataset, (h, w))):
            hits[int(track[-1])]["track_id"] = int(track[4])
        return hits, others

    def process(self, image, now=None):
        hits, others = self.detect(image)
        state = self.state.update(bool(hits), time.monotonic() if now is None else now)
        return dict(state=state, detections=hits if state == "found" else others)
