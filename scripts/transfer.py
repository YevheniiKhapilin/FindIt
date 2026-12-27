"""Reassemble local build outputs from previously published identical ZIP blocks."""

from pathlib import Path
import hashlib
import json
import struct
import zipfile
import zlib

for line in Path("scripts/preview-checksums.txt").read_text().splitlines():
    digest, name = line.split()
    assert name in ("FindIt-Mac.zip", "FindIt-Windows-CPU.zip")
    with zipfile.ZipFile(name + ".patch.zip") as patch:
        spans = json.loads(patch.read(name + ".json"))
        changed = zlib.decompress(patch.read(name + ".delta"))
    dest = Path("dist") / name
    with dest.open("wb") as out, (Path("previous") / name).open("rb") as old:
        pos = 0
        for count, offset, length in spans:
            out.write(changed[pos : pos + count])
            pos += count
            old.seek(offset)
            header = old.read(30)
            assert header.startswith(b"PK\x03\x04")
            old.seek(sum(struct.unpack("<HH", header[-4:])), 1)
            out.write(old.read(length))
        out.write(changed[pos:])
    with dest.open("rb") as archive:
        assert hashlib.file_digest(archive, "sha256").hexdigest() == digest
    with zipfile.ZipFile(dest) as z:
        assert z.testzip() is None
    print(name, "matches original archive", digest)
