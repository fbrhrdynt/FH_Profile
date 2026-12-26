import io
import json
import secrets
import struct
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import env
from app.core.errors import ShopError

WIDTHS = (400, 800, 1600)
MAX_IMAGE = 12 * 1024 * 1024
MAX_MODEL = 5 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 50_000_000


def media_dir() -> Path:
    d = env().media_root / "media"
    d.mkdir(parents=True, exist_ok=True)
    return d


def private_dir() -> Path:
    d = env().media_root / "private"
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    return d


def _open(data: bytes) -> Image.Image:
    if len(data) > MAX_IMAGE:
        raise ShopError("Foto paling besar 12 MB.")
    try:
        img = Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"])
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError):
        raise ShopError("File ini bukan foto JPG, PNG, atau WebP yang utuh.") from None
    upright = ImageOps.exif_transpose(img)
    alpha = "A" in upright.getbands() or "transparency" in upright.info
    return upright.convert("RGBA" if alpha else "RGB")


def save_image(data: bytes) -> tuple[str, int, int]:
    """Re-encoded (EXIF dropped) in three widths. Returns the path without its width suffix."""
    img = _open(data)
    name = secrets.token_hex(12)
    for w in WIDTHS:
        copy = img.copy()
        copy.thumbnail((w, w * 2), Image.Resampling.LANCZOS)
        copy.save(media_dir() / f"{name}-{w}.webp", quality=82, method=5)
    return f"media/{name}", img.width, img.height


def save_cutout(path: str, data: bytes) -> None:
    """The product without its empty margin, so its image height matches its real height."""
    img = _open(data)
    box = img.getchannel("A").getbbox() if img.mode == "RGBA" else None
    if box:
        img = img.crop(box)
        img.thumbnail((1200, 960), Image.Resampling.LANCZOS)
        img.save(media_dir() / f"{path.removeprefix('media/')}-cut.webp", quality=82, method=5)


def save_frame(data: bytes) -> tuple[str, int, int]:
    img = _open(data)
    img.thumbnail((900, 1800), Image.Resampling.LANCZOS)
    name = secrets.token_hex(12)
    img.save(media_dir() / f"{name}.webp", quality=78, method=5)
    return f"media/{name}.webp", img.width, img.height


def save_model(data: bytes) -> str:
    if len(data) > MAX_MODEL:
        raise ShopError("Model 3D paling besar 5 MB.")
    try:
        magic, version, size = struct.unpack("<III", data[:12])
        length, kind = struct.unpack("<II", data[12:20])
        doc = json.loads(data[20 : 20 + length])
    except (struct.error, ValueError):
        raise ShopError("File ini bukan model GLB yang utuh.") from None
    if magic != 0x46546C67 or version != 2 or size != len(data) or kind != 0x4E4F534A:
        raise ShopError("File ini bukan model GLB yang utuh.")
    if any("uri" in x for key in ("buffers", "images") for x in doc.get(key, [])):
        raise ShopError("Model harus menyimpan semua datanya di dalam satu file GLB.")
    name = secrets.token_hex(12)
    (media_dir() / f"{name}.glb").write_bytes(data)
    return f"media/{name}.glb"


def save_proof(data: bytes) -> str:
    img = _open(data).convert("RGB")
    img.thumbnail((1600, 2400))
    name = f"{secrets.token_hex(16)}.jpg"
    img.save(private_dir() / name, quality=82)
    return name


def remove(path: str) -> None:
    """Only touches uploaded files. Sample models under static/ stay."""
    if not path.startswith("media/"):
        return
    base = media_dir() / path.removeprefix("media/")
    for f in [base, *(base.with_name(f"{base.name}-{w}.webp") for w in (*WIDTHS, "cut"))]:
        f.unlink(missing_ok=True)
