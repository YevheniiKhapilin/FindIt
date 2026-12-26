#!/bin/bash
set -euo pipefail
app="dist/FindIt.app"
r="$app/Contents/Resources"
mkdir -p "$r/app" "$r/runtime" "$app/Contents/MacOS" .build/FindIt.iconset
swift mac/icon.swift
iconutil -c icns .build/FindIt.iconset -o "$r/FindIt.icns"
swiftc -target arm64-apple-macos14.0 -O mac/FindIt.swift -o "$app/Contents/MacOS/FindIt"
cp mac/Info.plist "$app/Contents/"
rsync -a --exclude '__pycache__' --exclude '*.pyc' --exclude 'direct_url.json' --exclude '*.h' --exclude '*.hpp' --exclude 'tests/' --exclude '*/site-packages/pip/' --exclude '*/site-packages/pip-*.dist-info/' --exclude 'python3.12/test/' .build/python/cpython-3.12.16-macos-aarch64-none/lib "$r/runtime/"
# Make the packaged runtime independent of the build directory.
install_name_tool -id @rpath/libpython3.12.dylib "$r/runtime/lib/libpython3.12.dylib"
codesign --force -s - "$r/runtime/lib/libpython3.12.dylib"
runtime=.build/python/cpython-3.12.16-macos-aarch64-none
"$runtime/bin/python3.12" - "$r/runtime/lib/python3.12/_sysconfigdata__darwin_darwin.py" <<'PYTHON'
import sys
from pathlib import Path
path = Path(sys.argv[1])
config = path.read_text().replace(sys.base_prefix, "@runtime@")
config += """
import sys
build_time_vars = {k: v.replace('@runtime@', sys.base_prefix) if isinstance(v, str) else v
                   for k, v in build_time_vars.items()}
"""
path.write_text(config)
PYTHON
mkdir -p "$r/runtime/bin"
cp .build/python/cpython-3.12.16-macos-aarch64-none/bin/python3.12 "$r/runtime/bin/"
rsync -a --exclude '__pycache__' engine models web server.py phone.py LICENSE licenses "$r/app/"
if [ -f source.zip ]; then cp source.zip "$r/app/"; fi
codesign --force --sign - "$app"
codesign --verify --strict "$app"
if [ -f Guide.html ]; then
  mkdir -p .build/Mac/FindIt
  rsync -a --delete "$app" .build/Mac/FindIt/
  cp Guide.html .build/Mac/FindIt/
  ditto -c -k --norsrc --keepParent .build/Mac/FindIt dist/FindIt-Mac.zip
fi
