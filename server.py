"""Loopback launcher and opt-in private HTTPS endpoint."""

import os
import sys
from pathlib import Path

if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = sys.stdout
if sys.platform == "win32":
    os.environ.setdefault(
        "FINDIT_DATA", str(Path(os.environ["LOCALAPPDATA"]) / "FindIt")
    )
ROOT = Path(__file__).resolve().parent
os.environ.update(
    YOLO_OFFLINE="true",
    YOLO_AUTOINSTALL="false",
    YOLO_VERBOSE="false",
    YOLO_CONFIG_DIR=os.getenv("FINDIT_DATA", str(Path.home() / ".findit")),
)
os.chdir(ROOT / "models")

import asyncio
import json
import secrets
import socket
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from phone import Phone

web = ROOT / "web"
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
pool = ThreadPoolExecutor(max_workers=1)
active = threading.Lock()
phone_control = threading.Lock()
phone = Phone()
local_token = secrets.token_urlsafe(32)
local_host = None
stats = {"frames": 0, "ms": 0}


def load():
    from engine.detector import Detector

    return Detector()


def configure(data):
    from engine.details import parse
    from engine.protocol import target

    config = target(data)
    q = parse(config[0], config[4] or bool(config[2]))
    if q.unsupported or not q.name:
        return dict(details=vars(q), blocked=True)
    model = detector.result()
    model.configure(*config)
    return dict(
        details=vars(q),
        configured=True,
        facial=model.face_search,
        diagram=bool(model.diagram),
    )


def process(data):
    from engine.protocol import frame

    seq, when, image = frame(data)
    start = time.monotonic()
    result = detector.result().process(image)
    stats.update(
        frames=stats["frames"] + 1, ms=round(1000 * (time.monotonic() - start))
    )
    return dict(seq=seq, client_time_ms=when, **result)


def authorized(conn, token, local_only=False):
    scheme = conn.url.scheme
    host = conn.headers.get("host", "")
    local = (
        host == local_host
        and scheme in ("ws", "http")
        and conn.client.host == "127.0.0.1"
    )
    if not local and (local_only or scheme != "wss" or phone.host != host):
        return False
    expected = local_token if local else phone.token
    return bool(
        expected
        and isinstance(token, str)
        and token.isascii()
        and secrets.compare_digest(expected, token)
    )


@app.middleware("http")
async def guard(request, call_next):
    if request.headers.get("host") not in (local_host, phone.host):
        from fastapi.responses import Response

        return Response(status_code=403)
    response = await call_next(request)
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; connect-src 'self' ws: wss:; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
            "Permissions-Policy": "camera=(self), microphone=()",
        }
    )
    return response


@app.get("/healthz")
def health():
    return dict(
        ready=detector.done() and detector.exception() is None,
        failed=detector.done() and detector.exception() is not None,
    )


@app.get("/metrics")
def metrics(request: Request):
    if not authorized(request, request.headers.get("x-findit"), True):
        raise HTTPException(403)
    return stats


@app.post("/phone/{action}")
def sharing(action: str, request: Request):
    if not authorized(request, request.headers.get("x-findit"), True):
        raise HTTPException(403)
    with phone_control:
        if action == "certificate" and phone.server:
            return FileResponse(phone.public, filename="FindIt.cer")
        if action == "stop":
            phone.stop()
            return {}
        if action == "start":
            try:
                return phone.start(app)
            except (OSError, ValueError) as e:
                raise HTTPException(400, str(e))
        raise HTTPException(404)


@app.websocket("/stream")
async def stream(ws: WebSocket):
    origin = ("https://" if ws.url.scheme == "wss" else "http://") + ws.headers.get(
        "host", ""
    )
    if ws.headers.get("origin") != origin:
        return await ws.close()
    await ws.accept()
    claimed = False
    try:
        token = await asyncio.wait_for(ws.receive_text(), 5)
        if not authorized(ws, token):
            await ws.send_json(
                dict(
                    error="Session expired. Open FindIt again or scan the new QR code."
                )
            )
            return
        await ws.send_json(dict(ready=True))
        loop = asyncio.get_running_loop()
        while True:
            msg = await asyncio.wait_for(ws.receive(), 120)
            if msg["type"] == "websocket.disconnect":
                return
            if not authorized(ws, token):
                await ws.send_json(
                    dict(error="Phone sharing has stopped. Scan a new QR code.")
                )
                return
            if msg.get("text") is not None:
                if not claimed:
                    claimed = active.acquire(blocking=False)
                    if not claimed:
                        await ws.send_json(
                            dict(
                                error="Another camera is searching. Stop it and try again."
                            )
                        )
                        return
                info = await loop.run_in_executor(
                    pool, configure, json.loads(msg["text"])
                )
                del msg
                await ws.send_json(info)
                if info.get("blocked"):
                    return
            elif claimed and msg.get("bytes"):
                result = await loop.run_in_executor(pool, process, msg["bytes"])
                del msg
                await ws.send_json(result)
            else:
                raise ValueError()
    except (WebSocketDisconnect, asyncio.TimeoutError):
        return
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        await ws.send_json(
            dict(error="Could not read the target or image. Try a different one.")
        )
    except Exception:
        traceback.print_exc()
        await ws.send_json(dict(error="The detector stopped. Try restarting FindIt."))
    finally:
        if claimed:
            if detector.done() and detector.exception() is None:
                pool.submit(detector.result().clear)
            active.release()
        try:
            await ws.close()
        except (RuntimeError, OSError):
            pass


@app.get("/source.zip")
def source():
    if not (ROOT / "source.zip").is_file():
        return RedirectResponse("https://github.com/YevheniiKhapilin/FindIt")
    return FileResponse(ROOT / "source.zip", filename="FindIt-source.zip")


app.mount("/", StaticFiles(directory=web, html=True))


def windows_window(url):
    import tkinter as tk
    import webbrowser

    window = tk.Tk()
    window.title("FindIt")
    window.geometry("420x235")
    window.configure(bg="#151917")
    tk.Label(
        window, text="FindIt", font=("Segoe UI", 22, "bold"), bg="#151917", fg="#85f7a4"
    ).pack(pady=12)
    status = tk.Label(
        window,
        text="Starting the detector…",
        bg="#151917",
        fg="white",
        font=("Segoe UI", 11),
    )
    status.pack(pady=6)
    tk.Button(
        window, text="Open FindIt in browser", command=lambda: webbrowser.open(url)
    ).pack(pady=6)
    tk.Button(window, text="Stop and quit", command=window.destroy).pack(pady=6)

    def refresh():
        if detector.done():
            status["text"] = (
                "Start failed. Try the CPU edition."
                if detector.exception()
                else "Ready. Keep this window open while searching."
            )
        else:
            window.after(300, refresh)

    refresh()
    webbrowser.open(url)
    window.mainloop()


if __name__ == "__main__":
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    local_host = f"127.0.0.1:{sock.getsockname()[1]}"
    detector = pool.submit(load)
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            log_level="error",
            proxy_headers=False,
            ws_per_message_deflate=False,
            ws_max_size=8_000_000,
            ws_max_queue=1,
        )
    )

    def ready():
        while not server.started:
            time.sleep(0.02)
        print(f"FINDIT http://{local_host}/#{local_token}", flush=True)
        if "--app" in sys.argv:
            sys.stdin.buffer.read(1)
            os._exit(0)

    if "--windows" in sys.argv:
        worker = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        worker.start()
        while worker.is_alive() and not server.started:
            time.sleep(0.025)
        if not server.started:
            sys.exit(1)
        windows_window(f"http://{local_host}/#{local_token}")
        os._exit(0)
    else:
        threading.Thread(target=ready, daemon=True).start()
        server.run(sockets=[sock])
