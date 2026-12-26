#!/bin/bash
# Build from a clean checkout on Apple silicon. The Windows target uses
# native Windows wheels with a cross-compiled GUI launcher.
set -euo pipefail
mkdir -p .build dist
uv python install 3.12.16 --install-dir .build/python --no-bin
py=.build/python/cpython-3.12.16-macos-aarch64-none/bin/python3
uv pip install --python "$py" --break-system-packages -r requirements.txt
"$py" scripts/models.py
"$py" -m unittest discover -s tests
git archive --format=zip -o source.zip HEAD
bash scripts/mac.sh
uv python install 3.12.16-windows-x86_64-none --install-dir .build/windows --no-bin
target=.build/windows/cpython-3.12.16-windows-x86_64-none/Lib/site-packages
windows_pip() {
    uv pip install --python-version 3.12 --python-platform windows "$@"
}
windows_pip --target "$target" -r requirements.txt
windows_pip --target .build/msvc msvc-runtime==14.51.36231
uv pip install --target .build/compiler ziglang==0.14.1
.build/compiler/ziglang/zig cc -s -target x86_64-windows-gnu -O2 -municode -Wl,--subsystem,windows scripts/windows.c -o .build/FindIt.exe
"$py" scripts/windows.py CPU
if [[ "${1:-}" == "--nvidia" ]]; then
    windows_pip --target .build/cuda --no-deps --index https://download.pytorch.org/whl/cu132 torch==2.16.0+cu132 torchvision==0.29.2+cu132
    windows_pip --target .build/nvidia 'cuda-toolkit[cublas,cudart,cufft,cufile,cupti,curand,cusolver,cusparse,nvjitlink,nvrtc,nvtx]==13.2.2' cuda-pathfinder==1.10.2 nvidia-cudnn-cu13==9.28.1.4 nvidia-cusparselt-cu13==0.8.1.post1
    "$py" scripts/windows.py NVIDIA
fi
(cd dist && shasum -a 256 *.zip >SHA256SUMS)
