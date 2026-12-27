"""Integration probe for an actual server, including packaged builds."""

import base64
import json
import struct
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import cv2
from websockets.sync.client import connect

root = Path(__file__).resolve().parents[1]
url = urlsplit(sys.argv[1])
origin = f"{url.scheme}://{url.netloc}"
endpoint = origin.replace("http", "ws", 1) + "/stream"
im = cv2.resize(cv2.imread(str(root / "web/desk.png")), (640, 427))
jpg = cv2.imencode(".jpg", im, [1, 78])[1].tobytes()
empty = cv2.imencode(".jpg", im * 0)[1].tobytes()
with connect(endpoint, origin=origin, proxy=None) as ws:
    ws.send("invalid")
    assert "error" in json.loads(ws.recv())
with connect(endpoint, origin=origin, proxy=None) as ws:
    ws.send(url.fragment)
    assert json.loads(ws.recv())["ready"]

    def set_target(name, **kwargs):
        ws.send(json.dumps(dict(label=name, threshold=0.25, **kwargs)))
        msg = json.loads(ws.recv())
        assert msg.get("configured"), msg

    def send(seq, data=jpg):
        ws.send(struct.pack("!Id", seq, 20.5) + data)
        res = json.loads(ws.recv())
        assert res["seq"] == seq and res["client_time_ms"] == 20.5, res
        return res

    for part in ("eyes", "mouth", "right eyebrow"):
        set_target(part)
        assert not any(send(i)["detections"] for i in range(3)), part

    for name in [
        "headphones",
        "laptop",
        "cup",
        "notebook",
        "sunglasses",
        "mouse",
        "bottle",
        "photo",
    ]:
        args = (
            {}
            if name != "photo"
            else dict(
                photos=[
                    dict(
                        jpeg=base64.b64encode(jpg).decode(),
                        box=[0.30, 0.19, 0.69, 0.79],
                    )
                ],
                strict=True,
            )
        )
        set_target(name, **args)
        results = [send(i) for i in range(3)]
        found = results[-1]["state"] == "found"
        assert (name not in ("bottle", "mouse")) == found, (name, results[-1])
        if name == "headphones":
            box = results[-1]["detections"][0]["box"]
            assert 0.25 < box[0] < 0.36 and 0.62 < box[2] < 0.76, box
        assert all(r["state"] != "found" for r in results[:2])
        print(
            name,
            results[-1]["state"],
            [r["score"] for r in results[-1]["detections"] if r["is_target"]],
        )
    for scene, targets in {
        "coffee": {
            "cup": (0.50, 0.49),
            "banana": (0.20, 0.74),
            "book": (0.84, 0.27),
            "croissant": (0.15, 0.27),
            "glasses": (0.81, 0.75),
        },
        "camera": {
            "camera": (0.51, 0.46),
            "phone": (0.22, 0.76),
            "orange": (0.83, 0.69),
            "bag": (0.12, 0.35),
            "sunglasses": (0.79, 0.20),
        },
    }.items():
        frame = cv2.resize(cv2.imread(str(root / f"web/{scene}.png")), (640, 427))
        data = cv2.imencode(".jpg", frame, [1, 78])[1].tobytes()
        for name, (x, y) in targets.items():
            set_target(name)
            result = [send(i, data) for i in range(3)][-1]
            boxes = [d["box"] for d in result["detections"] if d["is_target"]]
            assert len(boxes) == 1, (name, boxes)
            left, top, right, bottom = boxes[0]
            assert left < x < right and top < y < bottom, (name, boxes)
        print(scene, "locations OK")
    for size in (416, 512):
        frame = cv2.resize(
            cv2.imread(str(root / "web/desk.png")), (size, round(size * 2 / 3))
        )
        data = cv2.imencode(".jpg", frame, [1, 78])[1].tobytes()
        set_target("mouse", size=size)
        assert not any(send(i, data)["detections"] for i in range(3)), size
        set_target("laptop", size=size)
        result = [send(i, data) for i in range(3)][-1]
        assert any(
            d["is_target"] and d["box"][0] < 0.1 and 0.18 < d["box"][2] < 0.4
            for d in result["detections"]
        ), (size, result)
        set_target("headphones", size=size)
        for i in range(3):
            result = send(i, data)
        assert result["state"] == "found", result
        targets = [d["box"] for d in result["detections"] if d["is_target"]]
        assert (
            len(targets) == 1
            and 0.25 < targets[0][0] < 0.36
            and 0.62 < targets[0][2] < 0.76
        ), (size, targets)
        start = time.monotonic()
        for i in range(30):
            send(i + 3, data)
        print(size, "processed fps", round(30 / (time.monotonic() - start), 1))
    set_target("headphones")
    for i in range(3):
        send(i)
    start = time.monotonic()
    for i in range(50):
        res = send(i)
    print("640 processed fps", round(50 / (time.monotonic() - start), 1))
    assert not send(51, empty)["detections"]
    time.sleep(2.05)
    assert send(52, empty)["state"] == "lost"
    assert send(53, empty)["state"] == "scanning"
    ws.send(b"xx")
    assert "error" in json.loads(ws.recv())
print("OK")
