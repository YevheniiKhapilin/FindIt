# FindIt

Find an object in a live camera view by typing its name or selecting it in a photo. When the search matches, a green box follows the object. The camera keeps running when the object leaves.

[Download FindIt](https://github.com/YevheniiKhapilin/FindIt/releases) · [Recognition tests](docs/recognition.md) · [Earlier tests](docs/testing.md)

![FindIt locating headphones in the sample scene](docs/preview.png)

## Run the app

- **Apple silicon with macOS 14 or newer** · Unzip and open FindIt.app. If macOS blocks this unnotarized build, check [Apple’s instructions](https://support.apple.com/en-us/102445) for approving an individual app.
- **Windows x64** · Extract the whole ZIP and start FindIt.exe. Keep the launcher open. Windows uses the default browser for the camera.
- **iPhone** · Open Connect phone on the computer. Follow the certificate steps in the included [guide](Guide.html), then scan the private QR code in Camera. Both devices must be on the same trusted Wi-Fi.

The downloads include Python, model weights and text embeddings. No installation or cloud API is needed. There is one active search at a time. The app keeps frames in memory. Phone sharing opens a private network listener only when requested. Stop sharing to revoke the link. The local certificate signer is discarded after it issues the server certificate.

## Search

Try the three thumbnails below the picture before starting the camera. Each scene opens with a search and four suggestions. Use **Open image** to search a picture of your own.

Enter an English name and press Return. Try a colour, relative size or shape. For example, “large white mug” checks the colour inside the segmented object and the size of its box. “Blue square” uses OpenCV contours. Small covers less than 5% of the frame, large covers at least 20%. These are apparent sizes, not physical measurements.

- **Eyes and mouth** · Keep the whole face in view. Try “eyes”, “right eye”, “eyebrows”, “iris”, “nose”, “lips”, “chin” or “face”. Left and right follow the picture. The outline stays clear of text. Partial faces, glare, covered features and strong angles can give unreliable landmarks.
- **Desk items** · Try “headphones”, “laptop”, “phone” or “monitor”. Keep the full outline in view, including the headband or the keyboard. Use Detail for small earbuds.
- **Vehicles and boxes** · “Vehicle” includes cars, bicycles, boats, aircraft and trains. Narrow it to “bus” or “truck” for a specific type. “Box” includes cartons and crates.
- **Anatomy drawings** · Show one illustration with a clear margin on a plain background. Try “brain”, “kidneys”, “lungs” or “heart diagram”. This experimental search often misses outline drawings. A camera cannot see internal organs through a body.

For your own item, outline it in one or more reference photos. Match appearance compares DINOv2 features. It can confuse copies of the same item. Pattern, brand, material and text recognition are not supported. The interface flags known unsupported details and warns when several words are treated as a single name. Open vocabulary does not guarantee every name or description will work.

## Camera controls

1. Choose a camera, then press **Start camera** and allow access. You can cancel while it opens.
2. Open **Search settings** to adjust the speed. Balanced works at 512 pixels. Fast uses 416 for quicker feedback. Detail uses 640 to give smaller objects more pixels. The preview keeps its own resolution. The fps indicator counts detector responses per second.
3. Raise **Minimum score** if unrelated objects light up. Lower it if you miss a target. Leave other labels off for better performance.
4. **Freeze frame** stops the camera and holds a picture in memory for further searches. Select **Sample scene** to discard it or **Start camera** to go live. Escape exits expanded view. **Stop camera** releases the device.

If the view is blank, check permissions, close other camera apps and try a different camera. The desktop app can search an image without camera access. See the [quick start guide](Guide.html) for pairing and troubleshooting.

## How it works

The camera preview runs independently from inference. The client sends a single JPEG at a time with a sequence number and timestamp. FastAPI authenticates the WebSocket and runs the detector on one worker. The desktop uses loopback. The phone uses TLS with a separate random token. The frontend discards changed regions and results older than 500 ms. A match needs three of five processed frames. Two seconds of absence reset the search.

YOLOE-26s proposes segmented regions using the published LVIS embeddings. A CLIP image and text comparison checks each candidate against the requested name and competing descriptions. The text encoder can score names outside the proposal vocabulary. Visual prompts use a second YOLOE instance. ByteTrack assigns target IDs. The green percentage is a detection score or contour fit, not a calibrated probability.

Facial searches load YuNet and a 478-point landmark model on demand. These run on the CPU and skip the general object and crop models for each frame. The face score gates the whole landmark fit. Individual points can still be wrong, especially on covered features. FindIt does not identify people or save face templates. For isolated anatomy drawings, a foreground mask locates the illustration and CLIP compares it with other subjects. Facial and diagram searches only mark the requested target.

## Development

Use Python 3.12 in a virtual environment. From the project root, run

```sh
python -m pip install -r requirements.txt
python scripts/models.py
python -m unittest discover -s tests
python tests/tls.py
python server.py
```

Open the loopback address printed by the server, including its private fragment. Keep that link to yourself. For local webcam or video processing, use the Python command line.

```sh
python cli.py "red car" 0
python cli.py "blue square" recording.mp4 --eval
```

For browser tests, install Chrome and run `npm install --no-save --no-package-lock playwright-core` followed by `node tests/camera.cjs` with the Python environment active. This launches a local test server and uses a simulated camera. To run the streaming checks directly, start the server and pass its complete private address in quotes to `python tests/stream.py`.

Set `FINDIT_DEVICE` to `cpu`, `mps` or `cuda` to override hardware selection. The CLI uses OpenCV capture. The desktop interface uses WebKit on Mac and the browser on Windows for device selection and permissions.

The developer Docker image runs an isolated encrypted streaming smoke test. Build it with `docker build -t findit .` and run `docker run --rm findit`. For NVIDIA, pass `--build-arg TORCH_INDEX=https://download.pytorch.org/whl/cu132` when building and `--gpus all` when running.

## Packaging

On Apple silicon with the command line tools and uv installed, run `bash scripts/build.sh` from a clean Git checkout. It creates a portable Python runtime, compiles the desktop launchers, archives the source, signs the Mac app ad hoc and builds both ZIPs under `dist/`. The Windows build uses Windows wheels and a cross-compiled x64 launcher. Use `--nvidia` to build the optional CUDA edition locally. Start from a clean build directory when changing dependency versions.

The Windows package uses a separate vocabulary in `scripts/windows/clip_vocab.npz`. To regenerate it, run `python -m engine.verifier` in the app directory with the Windows x64 runtime and copy the resulting `models/clip_vocab.npz` to that path. The quantized encoder can return different embeddings on Apple silicon and x64. Keep the two vocabularies separate.

## License and dependencies

FindIt is released under [AGPL-3.0](LICENSE). The app includes source for the running version. External dependencies retain their own licenses.

- [Ultralytics YOLOE](https://docs.ultralytics.com/models/yoloe/) and its [tokenizer](https://github.com/ultralytics/CLIP) provide region proposals, masks and visual prompts.
- [CLIP ViT-B/32](https://huggingface.co/Xenova/clip-vit-base-patch32) checks cropped regions. See the [CLIP license](licenses/CLIP.txt).
- [DINOv2 Small](https://huggingface.co/Xenova/dinov2-small) compares reference photos. See the [DINOv2 license](licenses/DINOv2.txt).
- [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) locates faces. Google MediaPipe [Face Mesh V2 converted to ONNX](https://huggingface.co/naklitechie/face-landmarks-onnx) locates visible facial features. See the [YuNet](licenses/YuNet.txt) and [Face Mesh](licenses/FaceMesh.txt) licenses.
- The model download script verifies [pinned checksums](models/SHA256SUMS). Weights and personal test footage are excluded from Git.
