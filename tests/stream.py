"""Integration probe for an actual server, including packaged builds."""

import base64
import json
from pathlib import Path
import struct
import sys
import time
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
        assert (name not in ("bottle", "mouse")) == found, results[-1]
        if name == "headphones":
            box = results[-1]["detections"][0]["box"]
            assert 0.25 < box[0] < 0.36 and 0.62 < box[2] < 0.76, box
        assert all(r["state"] != "found" for r in results[:2])
        print(
            name,
            results[-1]["state"],
            [r["score"] for r in results[-1]["detections"] if r["is_target"]],
        )
    set_target("headphones")
    start = time.monotonic()
    for i in range(50):
        res = send(i)
    print("50 sequential frames/s", round(50 / (time.monotonic() - start), 1))
    assert not send(51, empty)["detections"]
    time.sleep(2.05)
    assert send(52, empty)["state"] == "lost"
    assert send(53, empty)["state"] == "scanning"
    ws.send(b"xx")
    assert "error" in json.loads(ws.recv())
print("OK")
