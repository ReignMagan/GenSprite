"""Bounded scene review and portable, revision-pinned tile mappings."""

from pathlib import Path
from typing import Literal
from uuid import uuid4

from PIL import Image
from pydantic import Field

from .assets import AssetStore
from .models import AssetId, Model
from .pixels import decode_png
from .storage import new_directory
from .validation import MAX_PNG_BYTES

LAYERS = ("Ground", "Architecture", "Props", "Actors", "Foreground", "Effects", "UI")


class Placement(Model):
    asset: AssetId
    x: int = Field(ge=0, lt=64)
    y: int = Field(ge=0, lt=64)
    layer: int = Field(ge=0, lt=len(LAYERS))
    tile: int | None = Field(default=None, ge=0, lt=1024)
    offset: int = Field(default=0, ge=0, le=255)
    spacing: int = Field(default=0, ge=0, le=64)
    pinned: bool = False
    flip: bool = False

    def bounds(self, image: Image.Image, cell: int) -> tuple[int, int, int, int]:
        if self.tile is None:
            return (0, 0, *image.size)
        stride = cell + self.spacing
        columns = (image.width - self.offset + self.spacing) // stride
        if columns < 1:
            raise ValueError("No complete tile fits this grid")
        left = self.offset + self.tile % columns * stride
        top = self.offset + self.tile // columns * stride
        if top + cell > image.height:
            raise ValueError(f"Tile {self.tile} falls outside the sheet")
        return left, top, left + cell, top + cell


class Scene(Model):
    version: Literal[1] = 1
    cell: int = Field(default=16, ge=8, le=64)
    columns: int = Field(default=12, ge=1, le=64)
    rows: int = Field(default=8, ge=1, le=64)
    placements: list[Placement] = Field(default_factory=list, max_length=4096)

    def model_post_init(self, context):
        if len({p.asset for p in self.placements}) > 128:
            raise ValueError("Scene source limit exceeded")

    def place(self, item: Placement, erase: bool = False) -> None:
        if item.x >= self.columns or item.y >= self.rows:
            raise ValueError("Outside scene")
        other = [p for p in self.placements if (p.layer, p.x, p.y) != (item.layer, item.x, item.y)]
        if not erase:
            other.append(item)
        if len(other) > 4096 or len({p.asset for p in other}) > 128:
            raise ValueError("Scene placement limit reached")
        self.placements = other

    def follow(self, old: str, new: str, image: Image.Image) -> None:
        targets = [p for p in self.placements if p.asset == old and not p.pinned]
        for item in targets:
            item.bounds(image, self.cell)
        for item in targets:
            item.asset = new

    def render(self, sources: dict[str, Image.Image], hidden=()) -> Image.Image:
        board = Image.new("RGBA", (self.columns * self.cell, self.rows * self.cell))
        for p in sorted(self.placements, key=lambda item: item.layer):
            if p.layer in hidden:
                continue
            if p.x >= self.columns or p.y >= self.rows or p.asset not in sources:
                raise ValueError("Invalid placement or missing scene source")
            source = sources[p.asset]
            tile = source.crop(p.bounds(source, self.cell))
            if p.flip:
                tile = tile.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            board.alpha_composite(tile, (p.x * self.cell, p.y * self.cell))
        return board


def edge_differences(tile: Image.Image) -> dict[str, list[int]]:
    """Identify differing opposite edges, without assuming that every edge must match."""

    def color(x, y):
        pixel = tile.getpixel((x, y))
        return pixel if pixel[3] else None

    return {
        "left_right_y": [y for y in range(tile.height) if color(0, y) != color(tile.width - 1, y)],
        "top_bottom_x": [x for x in range(tile.width) if color(x, 0) != color(x, tile.height - 1)],
    }


def open_snapshot(folder: Path) -> tuple[Scene, dict[str, Image.Image]]:
    def read(name, limit):
        path = folder / name
        if not path.is_file() or path.resolve().parent != folder.resolve():
            raise ValueError("Invalid snapshot path")
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Snapshot file exceeds size limit")
        return data

    scene = Scene.model_validate_json(read("scene.json", 1024 * 1024))
    ids = {p.asset for p in scene.placements}
    if len(ids) > 128:
        raise ValueError("At most 128 different scene sources")
    return scene, {key: decode_png(read(key + ".png", MAX_PNG_BYTES)) for key in ids}


def export_scene(store: AssetStore, scene: Scene) -> Path:
    ids = {p.asset for p in scene.placements}
    if not 1 <= len(ids) <= 128:
        raise ValueError("Place 1..128 distinct sources first")
    images = {key: store.load_sprite(key)[1] for key in ids}
    board = scene.render(images)
    parent = store.root / "exports"
    if parent.resolve() != parent:
        raise ValueError("Unsafe export folder")
    target = parent / ("scene_" + uuid4().hex)
    with new_directory(target):
        for key, image in images.items():
            image.save(target / (key + ".png"))
        (target / "scene.json").write_text(scene.model_dump_json(), encoding="utf-8")
        board.save(target / "preview.png")
        restored, sources = open_snapshot(target)
        if restored != scene or restored.render(sources).tobytes() != board.tobytes():
            raise ValueError("Scene reassembly failed")
        with Image.open(target / "preview.png") as preview:
            if preview.tobytes() != board.tobytes():
                raise ValueError("Scene preview changed")
    return target
