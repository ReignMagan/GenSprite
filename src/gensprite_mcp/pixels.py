"""Bounded PNG decoding and native-grid transforms without storage or MCP."""

import base64
import binascii
import io
import struct
from collections import deque

from PIL import Image
from pydantic import TypeAdapter

from .models import Canvas, Color, Palette, normalize_palette
from .validation import MAX_PNG_BYTES

MAX_BASE64_LENGTH = 4 * ((MAX_PNG_BYTES + 2) // 3)
_PALETTE = TypeAdapter(Palette)
_COLOR = TypeAdapter(Color)
# Positive indices 0..255 followed by negative indices -255..-1.
_SQUARED_DIFFERENCES = tuple(n * n for n in (*range(256), *range(-255, 0)))


def bounded_integer(value: int, name: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer from {minimum} to {maximum}")
    return value


def parse_rgb(color: str) -> tuple[int, int, int]:
    color = _COLOR.validate_python(color, strict=True)
    return tuple(int(color[index : index + 2], 16) for index in (1, 3, 5))


def validate_palette(palette: list[str]) -> list[str]:
    return normalize_palette(_PALETTE.validate_python(palette, strict=True))


def decode_png(raw: bytes, max_dimension: int = 256) -> Image.Image:
    if len(raw) > MAX_PNG_BYTES:
        raise ValueError("PNG exceeds the 4 MiB limit")
    if len(raw) < 33 or raw[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
        raise ValueError("Input must be a valid PNG")
    width, height = struct.unpack(">II", raw[16:24])
    if not 8 <= width <= max_dimension or not 8 <= height <= max_dimension:
        raise ValueError(f"PNG canvas dimensions must be between 8 and {max_dimension} pixels")
    try:
        with Image.open(io.BytesIO(raw)) as image:
            if image.format != "PNG" or getattr(image, "n_frames", 1) != 1:
                raise ValueError("Import requires a single PNG frame; animated PNG is unsupported")
            if image.size != (width, height):
                raise ValueError("PNG dimensions disagree with the IHDR canvas")
            image.load()
            return image.convert("RGBA")
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError(f"Cannot decode valid PNG: {exc}") from exc


def decode_input(image: str, max_dimension: int = 256) -> tuple[Image.Image, bytes]:
    if not isinstance(image, str):
        raise ValueError("image must be base64 PNG text or a data:image/png;base64 URL")
    if image.startswith("data:"):
        prefix = "data:image/png;base64,"
        if not image.startswith(prefix):
            raise ValueError("Only data:image/png;base64 URLs are supported")
        image = image[len(prefix) :]
    if len(image) > MAX_BASE64_LENGTH:
        raise ValueError("PNG exceeds the 4 MiB limit")
    try:
        raw = base64.b64decode(image, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(
            "image must contain valid base64 PNG data; remote URLs are unsupported"
        ) from exc
    return decode_png(raw, max_dimension), raw


def apply_cutoff(image: Image.Image, alpha_cutoff: int | None) -> Image.Image:
    if alpha_cutoff is None:
        if any(image.getchannel("A").histogram()[1:255]):
            raise ValueError(
                "PNG has nonbinary alpha; supply an explicit alpha_cutoff from 1 to 255"
            )
        return image
    bounded_integer(alpha_cutoff, "alpha_cutoff", 1, 255)
    result = image.copy()
    result.putalpha(image.getchannel("A").point(lambda alpha: 255 if alpha >= alpha_cutoff else 0))
    return result


def apply_palette(image: Image.Image, palette: list[str]) -> Image.Image:
    palette = validate_palette(palette)
    colors = [parse_rgb(color) for color in palette]
    squares = _SQUARED_DIFFERENCES
    nearest: dict[tuple[int, int, int], tuple[int, int, int]] = {}
    pixels = []
    for red, green, blue, alpha in image.get_flattened_data():
        if not alpha:
            pixels.append((red, green, blue, 0))
            continue
        rgb = (red, green, blue)
        if rgb not in nearest:
            # Signed differences in -255..255 index the mirrored square table.
            best = 3 * 255 * 255 + 1
            for candidate in colors:
                r, g, b = candidate
                distance = squares[red - r] + squares[green - g] + squares[blue - b]
                if distance < best:
                    best = distance
                    nearest[rgb] = candidate
                    if not distance:
                        break
        pixels.append((*nearest[rgb], alpha))
    result = Image.new("RGBA", image.size)
    result.putdata(pixels)
    return result


def reduce_palette(image: Image.Image, max_colors: int) -> list[str]:
    bounded_integer(max_colors, "max_colors", 1, 32)
    visible = [pixel[:3] for pixel in image.get_flattened_data() if pixel[3]]
    if not visible:
        raise ValueError("Color reduction must preserve visible pixels")
    strip = Image.new("RGB", (len(visible), 1))
    strip.putdata(visible)
    reduced = strip.quantize(colors=max_colors, dither=Image.Dither.NONE).convert("RGB")
    return sorted({"#%02X%02X%02X" % color for color in reduced.get_flattened_data()})


def remove_matte(image: Image.Image, color: str, tolerance: int = 0) -> int:
    """Mutate a native-size image, removing only the border-connected matte."""
    matte = parse_rgb(color)
    bounded_integer(tolerance, "tolerance", 0, 255)
    pixels = image.load()
    queue = deque([(x, y) for x in range(image.width) for y in (0, image.height - 1)])
    queue.extend((x, y) for y in range(image.height) for x in (0, image.width - 1))
    visited = set()
    removed = 0
    # shortcut: simple border matte only; use agent-authored masks for complex backgrounds.
    while queue:
        x, y = queue.popleft()
        if (x, y) in visited:
            continue
        visited.add((x, y))
        pixel = pixels[x, y]
        if pixel[3] and any(abs(a - b) > tolerance for a, b in zip(pixel[:3], matte, strict=True)):
            continue
        if pixel[3]:
            pixels[x, y] = (*pixel[:3], 0)
            removed += 1
        queue.extend(
            (nx, ny)
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
            if 0 <= nx < image.width and 0 <= ny < image.height
        )
    return removed


def fit_source(
    image: Image.Image,
    width: int,
    height: int,
    padding: int,
    background_color: str | None = None,
    background_tolerance: int = 0,
) -> Image.Image:
    """Keep the full frame and aspect ratio so separately prepared poses stay aligned."""
    Canvas(width=width, height=height)
    bounded_integer(padding, "padding", 0, 32)
    if padding * 2 >= min(width, height):
        raise ValueError("padding must leave at least one pixel inside the canvas")
    bounded_integer(background_tolerance, "background_tolerance", 0, 255)
    if background_color is None and background_tolerance:
        raise ValueError("background_tolerance requires background_color")
    if background_color is not None:
        parse_rgb(background_color)
    scale = min((width - 2 * padding) / image.width, (height - 2 * padding) / image.height)
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    resized = image.resize(size, Image.Resampling.NEAREST)
    if background_color is not None:
        remove_matte(resized, background_color, background_tolerance)
    canvas = Image.new("RGBA", (width, height))
    canvas.paste(resized, ((width - size[0]) // 2, (height - size[1]) // 2))
    return canvas
