"""One large annotated instance per available LVIS validation class."""

import argparse
import concurrent.futures
import csv
import hashlib
import json
import os
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
CACHE = ROOT / ".build/bench"
ARCHIVE = "https://dl.fbaipublicfiles.com/LVIS/lvis_v1_val.json.zip"
DIGEST = "5cae9a3c79aadb667550c2b5dcf7f4d86e059a41ec91ef690225b667e28e9ba5"


def electronics(images, boxes):
    """Test the short names someone might type at a desk."""
    names = {
        409: "headphones",
        551: "headphones",
        631: "laptop",
        230: "phone",
        296: "keyboard",
        705: "mouse",
        698: "monitor",
        189: "camera",
        1035: "sunglasses",
        881: "remote",
    }
    cases = {key: {} for key in names}
    for (key, image), regions in boxes.items():
        if key in cases:
            cases[key][image] = max((r - x) * (b - y) for x, y, r, b in regions)

    def job(key, image, regions):
        return dict(
            category=key,
            name=names[key],
            image=image,
            split=images[image]["coco_url"].split("/")[-2],
            boxes=regions,
        )

    positive = []
    for key, areas in cases.items():
        order = [
            i for i in sorted(areas, key=lambda i: (-areas[i], i)) if areas[i] > 0.001
        ]
        if key == 631 and len(order) > 40:
            middle = len(order) // 2
            order = order[:20] + order[middle : middle + 20]
        else:
            order = order[: 40 if names[key] == "headphones" else 12]
        positive.extend(job(key, i, boxes[key, i]) for i in order)
    known = {j["image"] for j in positive}
    negative = []
    for key in (409, 631, 230, 698, 189, 1035):
        ids = [
            i
            for i, im in images.items()
            if key in im["neg_category_ids"]
            and i not in known
            and not (key == 409 and i in cases[551])
        ]
        negative.extend(job(key, i, []) for i in ids[:30])
    return {"tech": positive, "techneg": negative}


def dataset():
    archive = CACHE / "val.zip"
    if not archive.exists():
        urllib.request.urlretrieve(ARCHIVE, archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Unexpected validation archive")
    with zipfile.ZipFile(archive) as z:
        data = json.load(z.open("lvis_v1_val.json"))
    images = {im["id"]: im for im in data["images"]}
    best = {}
    boxes = {}
    for ann in data["annotations"]:
        key = ann["category_id"]
        im = images[ann["image_id"]]
        w, h = im["width"], im["height"]
        x, y, bw, bh = ann["bbox"]
        if min(bw, bh) <= 0:
            continue
        boxes.setdefault((key, im["id"]), []).append(
            [x / w, y / h, (x + bw) / w, (y + bh) / h]
        )
        rank = (ann["area"] / (w * h), -im["id"])
        if key not in best or rank > best[key][0]:
            best[key] = (rank, im)
    names = np.load(ROOT / "models/vocab.npz")["names"].tolist()
    jobs = []
    for key, (_, im) in sorted(best.items()):
        split = im["coco_url"].split("/")[-2]
        assert split in ("train2017", "val2017")
        jobs.append(
            dict(
                category=key,
                name=names[key - 1],
                split=split,
                image=im["id"],
                boxes=boxes[key, im["id"]],
            )
        )
    known = {j["image"] for j in jobs}
    negative = {}
    for im in images.values():
        if im["id"] not in known:
            continue
        for cid in im["neg_category_ids"]:
            negative.setdefault(cid, im)
    neg = [
        dict(
            j,
            image=negative[j["category"]]["id"],
            split=negative[j["category"]]["coco_url"].split("/")[-2],
            boxes=[],
        )
        for j in jobs
        if j["category"] in negative
    ]
    print(len(neg), "negatives", flush=True)

    categories = {
        j["category"]: j["name"]
        for j in jobs
        if j["name"]
        in [
            "box",
            "car",
            "truck",
            "train",
            "bus",
            "bicycle",
            "motorcycle",
            "boat",
            "airplane",
            "chair",
            "cup",
            "bottle",
            "book",
            "person",
            "cellular telephone",
            "laptop computer",
            "backpack",
            "cat",
            "dog",
            "pen",
        ]
    }
    groups = {}
    for a in data["annotations"]:
        cid = a["category_id"]
        if cid not in categories or a["image_id"] in known:
            continue
        im = images[a["image_id"]]
        w, h = im["width"], im["height"]
        x, y, bw, bh = a["bbox"]
        groups.setdefault(cid, {}).setdefault(im["id"], []).append(
            [x / w, y / h, (x + bw) / w, (y + bh) / h]
        )
    extra = []
    for cid, name in categories.items():
        cases = groups[cid]

        def area(i):
            return max((r - x) * (b - y) for x, y, r, b in cases[i])

        ids = [i for i in sorted(cases) if area(i) > 0.025 and i not in known]
        for i in ids[:10]:
            known.add(i)
            extra.append(
                dict(
                    category=cid,
                    name=name,
                    image=i,
                    split=images[i]["coco_url"].split("/")[-2],
                    boxes=cases[i],
                )
            )
    transport = {
        "car",
        "truck",
        "train",
        "bus",
        "bicycle",
        "motorcycle",
        "boat",
        "airplane",
    }
    vehicles = [dict(j, name="vehicle") for j in extra if j["name"] in transport]
    return {
        "jobs": jobs,
        "extra": extra,
        "negative": neg,
        "vehicles": vehicles,
        **electronics(images, boxes),
    }


def fetch(job):
    file = f"{job['image']:012}.jpg"
    path = CACHE / "images" / file
    if path.exists():
        return
    for attempt in range(4):
        try:
            url = (
                f"https://s3.amazonaws.com/images.cocodataset.org/{job['split']}/{file}"
            )
            with urllib.request.urlopen(url, timeout=25) as res:
                raw = res.read()
            if not raw.startswith(b"\xff\xd8"):
                raise ValueError("Not a JPEG")
            path.write_bytes(raw)
            return
        except Exception as exc:
            if attempt == 3:
                print("Failed", file, str(exc), flush=True)
            else:
                time.sleep(2**attempt)


def download():
    (CACHE / "images").mkdir(parents=True, exist_ok=True)
    subsets = dataset()
    for name, jobs in subsets.items():
        (CACHE / (name + ".json")).write_text(json.dumps(jobs))
    unique = {job["image"]: job for jobs in subsets.values() for job in jobs}
    print(len(subsets["jobs"]), "classes", len(unique), "images", flush=True)
    with concurrent.futures.ThreadPoolExecutor(12) as pool:
        for i, _ in enumerate(pool.map(fetch, unique.values()), 1):
            if i % 100 == 0:
                print(i, flush=True)


def iou(a, b):
    x, y, r, d = a
    l, t, w, h = b
    overlap = max(min(r, w) - max(x, l), 0) * max(min(d, h) - max(y, t), 0)
    return overlap / max((r - x) * (d - y) + (w - l) * (h - t) - overlap, 1e-8)


def frame(image):
    h, w = image.shape[:2]
    frame = cv2.resize(image, (round(w * 640 / max(w, h)), round(h * 640 / max(w, h))))
    return cv2.imdecode(cv2.imencode(".jpg", frame, [1, 78])[1], 1)


def run(output, subset="jobs", resume=False):
    from engine.detector import Detector

    jobs = json.loads((CACHE / (subset + ".json")).read_text())
    output = output.resolve()
    os.chdir(ROOT / "models")
    model = Detector()
    skip = sum(1 for _ in output.open()) - 1 if resume and output.exists() else 0
    with output.open("a" if skip else "w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        if not skip:
            writer.writerow(
                [
                    "category",
                    "target",
                    "image",
                    "predictions",
                    "best_iou",
                    "configure_ms",
                    "inference_ms",
                ]
            )
        for i, j in enumerate(jobs):
            if i < skip:
                continue
            path = CACHE / "images" / f"{j['image']:012}.jpg"
            if not path.exists():
                raise FileNotFoundError(path)
            img = frame(cv2.imread(str(path)))
            t = time.perf_counter()
            try:
                model.configure(j["name"])
            except ValueError:
                model.configure(j["name"], literal=True)
            start = time.perf_counter()
            hits, _ = model.detect(img)
            end = time.perf_counter()
            best = max((iou(d["box"], b) for d in hits for b in j["boxes"]), default=0)
            writer.writerow(
                [
                    j["category"],
                    j["name"],
                    j["image"],
                    len(hits),
                    round(best, 5),
                    round((start - t) * 1000, 2),
                    round((end - start) * 1000, 2),
                ]
            )
            stream.flush()
            if i % 50 == 0:
                print(i, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--subset",
        choices=("jobs", "negative", "extra", "vehicles", "tech", "techneg"),
        default="jobs",
    )
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.download:
        download()
    if args.output:
        run(args.output, args.subset, args.resume)
