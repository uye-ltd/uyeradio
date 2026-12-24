"""Tiny pictures and audio files built in memory."""

import io
import struct
from pathlib import Path
from typing import Any, Final

from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3
from PIL import Image

# One silent MPEG-1 layer III frame: 128 kbit/s, 44.1 kHz.
MP3_FRAME: Final[bytes] = b"\xff\xfb\x90\x00" + bytes(413)


def picture(
    size: tuple[int, int] = (8, 4),
    color: str = "red",
    kind: str = "PNG",
    **options: Any,  # noqa: ANN401 - passed through to Pillow
) -> bytes:
    return encode(Image.new("RGB", size, color), kind, **options)


def encode(image: Image.Image, kind: str, **options: Any) -> bytes:  # noqa: ANN401 - as above
    output = io.BytesIO()
    image.save(output, kind, **options)
    return output.getvalue()


def open_picture(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))


def write_mp3(path: Path, *covers: tuple[int, bytes]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(MP3_FRAME * 8)
    tags = ID3()
    for number, (kind, data) in enumerate(covers):
        tags.add(APIC(encoding=3, mime="image/png", type=kind, desc=str(number), data=data))
    tags.save(path)
    return path


def write_flac(path: Path, *covers: tuple[int, bytes]) -> Path:
    # STREAMINFO: block sizes, frame sizes, then 44.1 kHz stereo 16 bit with no samples.
    info = struct.pack(">HH", 4096, 4096) + bytes(6)
    info += ((44100 << 44) | (1 << 41) | (15 << 36)).to_bytes(8) + bytes(16)
    path.write_bytes(b"fLaC" + bytes([0x80, 0, 0, len(info)]) + info)
    audio = FLAC(path)
    for kind, data in covers:
        cover = Picture()
        cover.type, cover.mime, cover.data = kind, "image/png", data
        audio.add_picture(cover)
    audio.save()
    return path
