#!/usr/bin/env python3
"""Create the public, optimized loading-photo catalog from loading/."""

import hashlib
import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageOps

MAX_PHOTOS = 64
MAX_WEBP_BYTES = 1_000_000
SOURCE = Path(__file__).resolve().parent.parent / "loading"
SUPPORTED = {".png", ".jpg", ".jpeg", ".webp"}
Image.MAX_IMAGE_PIXELS = 32_000_000


def webp(source):
    with Image.open(source, formats=("PNG", "JPEG", "WEBP")) as original:
        if original.width * original.height > Image.MAX_IMAGE_PIXELS:
            raise ValueError("source exceeds the pixel limit")
        photo = ImageOps.exif_transpose(original).convert("RGB")
    photo.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
    for quality in (85, 72, 60):
        with io.BytesIO() as encoded:
            photo.save(encoded, "WEBP", quality=quality, method=6)
            if encoded.tell() <= MAX_WEBP_BYTES:
                return encoded.getvalue()
    raise ValueError("optimized photo exceeds the byte limit")


def build(destination):
    photos = destination / "photos"
    photos.mkdir(parents=True, exist_ok=True)
    entries = {}
    for source in sorted(SOURCE.iterdir()):
        if not source.is_file() or source.is_symlink() or source.suffix.lower() not in SUPPORTED:
            continue
        if len(entries) == MAX_PHOTOS:
            break
        try:
            if len(source.name.encode("utf-8")) > 255 or any(ord(c) < 32 for c in source.name):
                raise ValueError("unsupported filename")
            data = webp(source)
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            print(f"Skipping {source.name!r}: {error}", file=sys.stderr)
            continue
        digest = hashlib.sha256(data).hexdigest()
        if digest in entries:
            continue
        (photos / f"{digest}.webp").write_bytes(data)
        entries[digest] = {"name": source.name, "sha256": digest, "size": len(data)}

    (destination / "manifest.json").write_text(
        json.dumps({"version": 1, "photos": list(entries.values())}, ensure_ascii=False, indent=2)
        + "\n",
        encoding="utf-8",
    )
    for old in photos.glob("*.webp"):
        if old.stem not in entries:
            old.unlink()
    print(f"Catalog built with {len(entries)} photos")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
