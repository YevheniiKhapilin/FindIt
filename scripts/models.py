"""Fetch the pinned model files, verify their bytes, and build local embeddings."""

import hashlib
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parents[1]
os.chdir(root)
Path(".build").mkdir(exist_ok=True)
clip = "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/6b7c523703ae26e39be4b03774966f8571c7f523/onnx/"
urls = {
    "yunet.onnx": "https://media.githubusercontent.com/media/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet/face_detection_yunet_2026may.onnx",
    "mesh.onnx": "https://huggingface.co/naklitechie/face-landmarks-onnx/resolve/575c33816c840c5b156398adb485e4f8d138adc2/face_landmarks.onnx",
    "clip_text.onnx": clip + "text_model_quantized.onnx",
    "clip_vision.onnx": clip + "vision_model_quantized.onnx",
    "dinov2.onnx": "https://huggingface.co/Xenova/dinov2-small/resolve/c2bb04a51fab207c420665f1946016107bffc701/onnx/model_quantized.onnx",
}
for line in Path("models/SHA256SUMS").read_text().splitlines():
    expected, name = line.split()
    dest = Path(".build" if name.endswith("-pf.pt") else "models") / name
    url = urls.get(
        name, "https://github.com/ultralytics/assets/releases/download/v8.4.0/" + name
    )
    if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest() == expected:
        continue
    part = dest.with_suffix(".part")
    print("Fetching", name, flush=True)
    with urllib.request.urlopen(url, timeout=120) as data, part.open("wb") as out:
        shutil.copyfileobj(data, out)
    if hashlib.sha256(part.read_bytes()).hexdigest() != expected:
        part.unlink()
        sys.exit(f"Checksum failed for {name}.")
    part.replace(dest)
os.environ.update(YOLO_OFFLINE="true", YOLO_AUTOINSTALL="false")
subprocess.run([sys.executable, "scripts/vocabulary.py"], check=True)
subprocess.run([sys.executable, "-m", "engine.verifier"], check=True)
