"""Render packaged, indexed shapes on an integer design grid."""

import json
from importlib.resources import files

from PIL import Image, ImageDraw

PRESETS = json.loads(files(__package__).joinpath("presets.json").read_text(encoding="utf-8"))


def render_template(
    template: str,
    width: int,
    height: int,
    palette: list[str],
    motion: str | None = None,
    frame: int = 0,
) -> Image.Image:
    """Scale polygon vertices and inclusive rectangle edges without resampling."""
    preset = PRESETS[template]
    if not palette or any(
        type(n) is not int or not preset["minimum"] <= n <= 256 for n in (width, height)
    ):
        raise ValueError("Invalid template palette or canvas")
    indices = preset["master"]
    if motion is not None:
        if motion not in preset["motions"]:
            raise ValueError("Unsupported template motion")
        frames = preset["motions"][motion]["frames"]
        indices = frames[frame % len(frames)]
    grid = preset["grid"]
    image = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(image)
    for index in indices:
        kind, slot, coords = preset["shapes"][index]
        color = palette[min(slot, len(palette) - 1)]
        if kind == "rectangle":
            x, y, right, bottom = coords
            draw.rectangle(
                (
                    x * width // grid,
                    y * height // grid,
                    (right + 1) * width // grid - 1,
                    (bottom + 1) * height // grid - 1,
                ),
                fill=color,
            )
        elif kind == "polygon":
            draw.polygon(
                [
                    (x * width // grid, y * height // grid)
                    for x, y in zip(coords[::2], coords[1::2], strict=True)
                ],
                fill=color,
            )
        else:
            raise ValueError(f"Unknown template shape: {kind}")
    return image
