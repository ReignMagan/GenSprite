"""Studio project session. Only the owning worker may perform project I/O."""

from contextlib import ExitStack
from pathlib import Path

from PIL import Image
from pydantic import Field

from .art_direction import Family
from .assets import AssetStore
from .catalog import Catalog
from .exports import ExportStore
from .image_ops import import_png
from .jobs import JobManager
from .models import AssetId, ClipSettings, Duration, Model, Palette, Size
from .packs import Member
from .pixels import apply_cutoff, apply_palette, decode_png, fit_source, reduce_palette
from .storage import own_store, replace_record
from .validation import MAX_PNG_BYTES, pixel_summary
from .world import Scene


class Style(Model):
    name: str = Field(default="Untitled", max_length=80)
    description: str = Field(default="", max_length=4000)
    family: Family = "general"
    camera: str = "topdown"
    width: Size = 32
    height: Size = 32
    palette: Palette | None = None
    direction: str = Field(default="", max_length=500)
    reference: AssetId | None = None


class Workspace(Model):
    styles: list[Style] = Field(default_factory=list, max_length=32)
    pack: list[Member] = Field(default_factory=list, max_length=16)
    scene: Scene = Field(default_factory=Scene)
    style: Style = Field(default_factory=Style)
    last: AssetId | None = None
    target: str = "generic"
    motion: str = Field(default="motion", max_length=128)
    loop: bool = True
    settings: ClipSettings = Field(default_factory=ClipSettings)
    poses: list[tuple[AssetId, Duration]] = Field(default_factory=list, max_length=16)


def read_png(path: Path) -> bytes:
    if path.suffix.lower() != ".png" or not path.is_file():
        raise ValueError("Select a local PNG file")
    with path.open("rb") as stream:
        data = stream.read(MAX_PNG_BYTES + 1)
    if len(data) > MAX_PNG_BYTES:
        raise ValueError("PNG exceeds 4 MiB")
    return data


def preview_png(
    raw: bytes,
    width: int,
    height: int,
    padding: int,
    cutoff: int,
    count: int,
    palette: list[str] | None,
) -> Image.Image:
    source = decode_png(raw, 4096)
    fitted = apply_cutoff(fit_source(source, width, height, padding), cutoff)
    return apply_palette(fitted, palette or reduce_palette(fitted, count))


class Project:
    def __init__(self, folder: Path):
        self.folder = folder.resolve()
        self.context = ExitStack()
        root = self.folder / ".gensprite"
        if root.resolve() != root or root.is_symlink():
            raise ValueError("Choose a project with a local .gensprite directory")
        try:
            self.store = AssetStore(self.context.enter_context(own_store(root)))
            self.catalog = Catalog(root)
            self.jobs = JobManager(root)
            self.recent_jobs = self.jobs.recent()
            self.exports = ExportStore(self.store)
            self.thumbnails = {}
            self.path = root / "studio.json"
            if self.path.is_symlink() or self.path.resolve() != self.path:
                raise ValueError("Unsafe workspace path")
            self.state = Workspace()
            if self.path.exists():
                with self.path.open("rb") as stream:
                    data = stream.read(1024 * 1024 + 1)
                if len(data) > 1024 * 1024:
                    raise ValueError("Workspace exceeds 1 MiB")
                self.state = Workspace.model_validate_json(data)
            self.sources = {
                key: self.store.load_sprite(key)[1]
                for key in {p.asset for p in self.state.scene.placements}
            }
            self.state.scene.render(self.sources)
            self.pack_images = {
                item.asset: self.store.load_sprite(item.asset)[1] for item in self.state.pack
            }
            self.poses = [
                (key, self.store.load_sprite(key)[1], duration)
                for key, duration in self.state.poses
            ]
        except BaseException:
            self.close()
            raise

    def close(self):
        self.context.close()

    def save(self, state: Workspace):
        raw = state.model_dump_json().encode()
        Workspace.model_validate_json(raw)
        if len(raw) > 1024 * 1024:
            raise ValueError("Workspace exceeds 1 MiB")
        replace_record(self.path, raw)

    def render_drawing(self, data: str, style: Style):
        from .drawing import PixelDrawing

        if len(data) > 256 * 1024:
            raise ValueError("Drawing exceeds 256 KiB")
        drawing = PixelDrawing.model_validate_json(data)
        image = drawing.image()
        if image.size != (style.width, style.height):
            raise ValueError("Drawing dimensions must match the brief")
        return self.store.save_image(
            image,
            style.description or style.name,
            style.palette or list(drawing.palette.values()),
            asset_type=style.family,
            metadata={"style": style.name, "operation": "pixel_drawing"},
        )["asset_id"]

    def library(self):
        result = self.catalog.list_recent_assets(limit=200)
        current = {}
        for item in result["assets"]:
            key = (item["asset_id"], item["source_sha256"])
            if key not in self.thumbnails:
                with Image.open(item["png_path"]) as source:
                    source.thumbnail((44, 44), Image.Resampling.NEAREST)
                    current[key] = source.copy()
            else:
                current[key] = self.thumbnails[key]
            item["thumb"] = current[key]
        self.thumbnails = current
        return result

    def import_file(self, raw: bytes, name: str, family: Family = "general"):
        return import_png(self.store, raw, name, family)["asset_id"]

    def revise(self, key: str, image: Image.Image):
        source, _ = self.store.load_sprite(key)
        metadata = dict(source.metadata)
        if "original_sha256" in metadata:
            metadata.setdefault("original_asset_id", key)
        metadata["operation"] = "studio_edit"
        _, colors = pixel_summary(image)
        expanded = list(dict.fromkeys([*source.palette, *colors]))
        return self.store.save_image(
            image,
            source.description,
            palette=expanded if len(expanded) <= 32 else colors,
            template=source.template,
            asset_type=source.type,
            parent_asset_id=key,
            metadata=metadata,
        )["asset_id"]
