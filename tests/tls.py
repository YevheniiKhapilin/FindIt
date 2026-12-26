"""Exercise the phone service on loopback with an ephemeral trust store."""

import base64
import ipaddress
import json
import os
from pathlib import Path
import ssl
import struct
import sys
import tempfile
import time

import cv2
import numpy as np
from websockets.sync.client import connect

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
with tempfile.TemporaryDirectory() as folder:
    os.environ["FINDIT_DATA"] = folder
    import phone
    import server

    phone.local_address = lambda: ipaddress.ip_address("127.0.0.1")
    server.detector = server.pool.submit(server.load)
    server.detector.result(timeout=90)
    try:
        info = server.phone.start(server.app)
        image = cv2.imdecode(np.frombuffer(base64.b64decode(info["qr"]), np.uint8), 1)
        url = cv2.QRCodeDetector().detectAndDecode(image)[0]
        origin, token = url.split("/#")
        assert origin == "https://" + info["host"]
        ctx = ssl.create_default_context(cadata=server.phone.public.read_bytes())

        def stream():
            return connect(
                "wss://" + info["host"] + "/stream", ssl=ctx, origin=origin, proxy=None
            )

        with stream() as client:
            client.send("invalid")
            assert "error" in json.loads(client.recv())
        with stream() as client:
            client.send(token)
            assert json.loads(client.recv())["ready"]
            client.send(json.dumps(dict(label="headphones", threshold=0.25)))
            assert json.loads(client.recv())["configured"]
            jpg = cv2.imencode(
                ".jpg",
                cv2.resize(cv2.imread(str(root / "web/desk.png")), (640, 427)),
                [1, 78],
            )[1].tobytes()
            with stream() as other:
                other.send(token)
                assert json.loads(other.recv())["ready"]
                other.send(json.dumps(dict(label="bag", threshold=0.25)))
                assert "Another" in json.loads(other.recv())["error"]
            timings = []
            for n in range(10):
                t = time.monotonic()
                client.send(struct.pack("!Id", n, 100.0) + jpg)
                state = json.loads(client.recv())["state"]
                timings.append(1000 * (time.monotonic() - t))
                assert (state == "found") == (n >= 2)
            print(
                "QR, TLS, token, concurrency, 10 frames OK. Local median ms",
                round(np.median(timings)),
            )
    finally:
        server.phone.stop()
