"""Read-only native PNG checks shared by stills and animation frames."""

import hashlib
import io
from pathlib import Path
from typing import Any

from PIL import Image

from .models import Manifest, ValidationReport

MAX_PNG_BYTES = 4 * 1024 * 1024


def pixel_summary(image: Image.Image) -> tuple[set[int], list[str]]:
    """Count visible RGB values independently of hidden transparent colors."""
    unique = image.getcolors(maxcolors=image.width * image.height)
    alpha = {pixel[3] for _, pixel in unique}
    colors = sorted({f"#{r:02X}{g:02X}{b:02X}" for _, (r, g, b, a) in unique if a})
    return alpha, colors


def scan_png(
    path: Path, manifest: Manifest
) -> tuple[dict[str, Any], list[str], Image.Image | None]:
    errors: list[str] = []
    info: dict[str, Any] = {}
    try:
        if path.stat().st_size > MAX_PNG_BYTES:
            return info, ["PNG exceeds the 4 MiB file limit"], None
        with path.open("rb") as source:
            raw = source.read(MAX_PNG_BYTES + 1)
        if len(raw) > MAX_PNG_BYTES:
            return info, ["PNG exceeds the 4 MiB file limit"], None
        with Image.open(io.BytesIO(raw)) as image:
            info.update(
                format=image.format, mode=image.mode, width=image.width, height=image.height
            )
            if image.format != "PNG":
                errors.append("Image must be encoded as PNG")
            if image.mode != "RGBA":
                errors.append("Image must use RGBA mode")
            if image.size != (manifest.canvas.width, manifest.canvas.height):
                errors.append("Image dimensions do not match the manifest canvas")
            if image.width > 256 or image.height > 256:
                return info, errors + ["Image dimensions exceed the 256-pixel limit"], None
            if getattr(image, "n_frames", 1) != 1:
                errors.append("Expected a single PNG frame")
            rgba = image if image.mode == "RGBA" else image.convert("RGBA")
            alpha, colors = pixel_summary(rgba)
            info.update(colors=colors[:32], alpha_values=sorted(alpha))
            if len(colors) > 32:
                info.update(color_count=len(colors), colors_truncated=True)
                errors.append("Image exceeds the 32-color limit")
            if not alpha <= {0, 255}:
                errors.append("Image has nonbinary alpha; remove semitransparent pixels")
            if manifest.transparent and 0 not in alpha:
                errors.append("Image requires a transparent background")
            if not colors:
                errors.append("Image must contain visible pixels")
            if set(colors) - set(manifest.palette):
                errors.append("Image uses colors outside the locked palette")
        if hashlib.sha256(raw).hexdigest() != manifest.source_sha256:
            errors.append("PNG source digest changed; preserve the original and create a revision")
    except (OSError, Image.DecompressionBombError, ValueError, SyntaxError):
        errors.append("Cannot read valid PNG: missing or malformed image")
    return info, errors, None if errors else rgba


def validation_report(asset_id: str, errors: list[str]) -> dict[str, Any]:
    return ValidationReport(
        asset_id=asset_id,
        technical_status="failed" if errors else "passed",
        status="failed" if errors else "ready_for_export",
        errors=errors,
        approval_source=None if errors else "automated_technical_checks",
    ).model_dump()
