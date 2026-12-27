"""Independent validation of candidate regions with a CLIP ViT-B/32 encoder."""

from pathlib import Path

import clip
import cv2
import numpy as np
import onnxruntime as rt

ROOT = Path(__file__).resolve().parents[1] / "models"


def session(part):
    opts = rt.SessionOptions()
    opts.intra_op_num_threads = 3
    return rt.InferenceSession(
        str(ROOT / f"clip_{part}.onnx"), opts, providers=["CPUExecutionProvider"]
    )


def normalize(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-8)


def embed(model, words):
    tokens = (
        clip.tokenize(["a photo of a " + name for name in words], truncate=True)
        .numpy()
        .astype("int64")
    )
    n = (tokens != 0).sum(axis=1).max()
    return normalize(model.run(None, {"input_ids": tokens[:, :n]})[0])


def cache_background():
    from ultralytics.utils import ROOT as ULTRA
    from ultralytics.utils import YAML

    names = YAML.load(ULTRA / "cfg/datasets/lvis.yaml")["names"].values()
    words = list(
        dict.fromkeys(
            word for name in names for word in name.split("/") if len(word) < 30
        )
    )
    text = session("text")
    bg = np.concatenate(
        [embed(text, words[i : i + 32]) for i in range(0, len(words), 32)]
    )
    np.savez(ROOT / "clip_vocab.npz", names=words, vectors=bg)


def patch(image, box, pad=0.26):
    h, w = image.shape[:2]
    x, y, r, b = np.array(box) * [w, h, w, h]
    dx, dy = (r - x) * pad, (b - y) * pad
    region = image[
        max(int(y - dy), 0) : int(b + dy) + 1, max(int(x - dx), 0) : int(r + dx) + 1
    ]
    return cv2.resize(region, (224, 224), interpolation=cv2.INTER_CUBIC)[:, :, ::-1]


class Verifier:
    def __init__(self):
        self.text = session("text")
        self.vision = session("vision")
        with np.load(ROOT / "clip_vocab.npz") as data:
            self.words = data["names"].tolist()
            self.bg = data["vectors"]
        from ultralytics.utils import ROOT as ULTRA
        from ultralytics.utils import YAML

        groups = YAML.load(ULTRA / "cfg/datasets/lvis.yaml")["names"].values()
        self.synonyms = {
            word: group.split("/") for group in groups for word in group.split("/")
        }
        self.word_index = {word: i for i, word in enumerate(self.words)}
        self.cache = []

    def encode(self, rgb):
        normalized = (
            rgb.astype(np.float32) / 255.0 - [0.48145466, 0.4578275, 0.40821073]
        ) / [0.26862954, 0.26130258, 0.27577711]
        return normalize(
            self.vision.run(
                None,
                {"pixel_values": normalized.transpose(2, 0, 1)[None].astype("float32")},
            )[0]
        )[0]

    def configure(self, name, variants=()):
        self.prompts = embed(self.text, self.synonyms.get(name, [name]))
        extra = [
            self.word_index[w] for w in variants if w != name and w in self.word_index
        ]
        if extra:
            self.prompts = np.concatenate([self.prompts, self.bg[extra]])
        scores = (self.bg @ self.prompts.T).max(axis=1)
        self.affinities = dict(zip(self.words, scores))
        self.cache.clear()

    def nearest(self, aliases):
        similarities = self.bg @ self.prompts[0]
        for j in similarities.argsort()[::-1]:
            if self.words[j] in aliases:
                return aliases[self.words[j]]
        raise RuntimeError("Missing vocabulary")

    def related(self, word, threshold=0.81):
        return self.affinities.get(word, 0) > threshold

    def check(self, image, box, now):
        rgb = patch(image, box, 0.14)
        thumb = cv2.resize(rgb, (16, 16), interpolation=cv2.INTER_AREA)
        for when, old_box, old_thumb, result in reversed(self.cache):
            if now - when > 0.45:
                break
            if (
                np.abs(box - old_box).max() < 0.035
                and cv2.absdiff(thumb, old_thumb).mean() < 9
            ):
                return result
        vector = self.encode(rgb)
        scores = self.bg @ vector
        idx = int(scores.argmax())
        similarity = float((self.prompts @ vector).max())
        result = (similarity, float(scores[idx]) - similarity, self.words[idx])
        self.cache.append((now, box, thumb, result))
        self.cache = self.cache[-32:]
        return result


if __name__ == "__main__":
    cache_background()
