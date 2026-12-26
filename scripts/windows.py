"""Pack portable CPython and native Windows wheels, preserving their DLL layout."""

import sys
import zipfile
from pathlib import Path
import shutil

base = Path(".build")
runtime = next((base / "windows").glob("cpython-3.12.16-*"))
for edition in sys.argv[1:]:
    gpu = edition == "NVIDIA"
    prefix = "FindIt/"
    cache = base / (edition + "-runtime.zip")
    if not cache.exists():
        with zipfile.ZipFile(
            cache, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=5
        ) as z:
            seen = set()

            def add(src, dest, ignore=()):
                for p in src.rglob("*"):
                    rel = p.relative_to(src)
                    if (
                        not p.is_file()
                        or "__pycache__" in rel.parts
                        or p.name == "direct_url.json"
                        or p.suffix in (".pyc", ".pdb", ".lib", ".h", ".hpp")
                    ):
                        continue
                    if any(
                        part in ("tests", "test", "idlelib", "ensurepip")
                        for part in rel.parts[:-1]
                    ):
                        continue
                    if any(str(rel).startswith(i) for i in ignore):
                        continue
                    item = prefix + dest + rel.as_posix()
                    if item.lower() not in seen:
                        z.write(p, item)
                        seen.add(item.lower())

            lib = "runtime/Lib/site-packages/"
            if gpu:
                add(base / "cuda", lib)
                add(base / "nvidia", lib)
            add(base / "msvc", "runtime/")
            add(
                runtime,
                "runtime/",
                tuple(
                    "Lib/site-packages/" + mod
                    for mod in (
                        "torch/",
                        "torch-",
                        "torchvision",
                        "functorch/",
                        "torchgen/",
                    )
                )
                if gpu
                else (),
            )
    if not Path("source.zip").exists():
        continue
    dest = Path("dist") / ("FindIt-Windows-" + edition + ".zip")
    shutil.copyfile(cache, dest)
    with zipfile.ZipFile(
        dest, "a", compression=zipfile.ZIP_DEFLATED, compresslevel=4
    ) as z:
        z.write(base / "FindIt.exe", prefix + "FindIt.exe")
        z.write("Guide.html", prefix + "Guide.html")
        for f in (
            "server.py",
            "phone.py",
            "source.zip",
            "LICENSE",
            "licenses",
            "engine",
            "web",
            "models",
        ):
            path = Path(f)
            for p in path.rglob("*") if path.is_dir() else [path]:
                if p.is_file() and "__pycache__" not in p.parts:
                    # The quantized text encoder produces different vectors on x64.
                    src = (
                        Path("scripts/windows/clip_vocab.npz")
                        if p == Path("models/clip_vocab.npz")
                        else p
                    )
                    z.write(src, prefix + "app/" + p.as_posix())
    print(dest, dest.stat().st_size)
