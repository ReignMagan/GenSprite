"""Equal-scale revision review, UI states, parallax and effect compositing."""

from typing import Literal

from PIL import Image
from pydantic import Field

from .models import AssetId, Model

ROLES = ("Member", "Normal", "Selected", "Disabled", "Background", "Foreground", "Effect")


class Member(Model):
    asset: AssetId
    role: Literal["Member", "Normal", "Selected", "Disabled", "Background", "Foreground", "Effect"]
    approved: bool = False
    wrap: bool = False
    speed: int = Field(default=100, ge=0, le=200)


def contact_sheet(images: list[Image.Image]) -> Image.Image:
    """Keep every member at native scale with common baselines."""
    if not 1 <= len(images) <= 16:
        raise ValueError("Choose 1..16 assets")
    columns = min(4, len(images))
    w = max(i.width for i in images) + 4
    h = max(i.height for i in images) + 4
    result = Image.new("RGBA", (columns * w, ((len(images) + columns - 1) // columns) * h))
    for i, image in enumerate(images):
        result.paste(
            image,
            (i % columns * w + (w - image.width) // 2, (i // columns + 1) * h - image.height - 2),
        )
    return result


def composite(members: list[Member], images: dict[str, Image.Image], camera: int) -> Image.Image:
    """The first plane sets the viewport. Only explicitly wrapping planes repeat."""
    if not members:
        raise ValueError("Add a background and foreground to the pack")
    board = Image.new("RGBA", images[members[0].asset].size)
    for item in members:
        image = images[item.asset]
        x = -(camera * item.speed // 100)
        if item.wrap:
            x = -(abs(x) % image.width)
        while x < board.width:
            board.alpha_composite(image, (x, board.height - image.height))
            if not item.wrap:
                break
            x += image.width
    return board


def effect_compare(image: Image.Image) -> Image.Image:
    panels = []
    for color in ("#202630", "#eee8de"):
        panel = Image.new("RGBA", image.size, color)
        panel.alpha_composite(image)
        panels.append(panel)
    return contact_sheet(panels)
