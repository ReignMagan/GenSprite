"""Immutable native-grid motion packages, with reproducible technical checks."""

import hashlib
import io
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from PIL import Image

from .models import (
    AnimationFrame,
    AnimationManifest,
    AnimationRequest,
    AnimationResult,
    ClipSettings,
    FrameAnimationRequest,
    FrameRect,
    Manifest,
    ValidationReport,
)
from .presets import PRESETS, render_template
from .storage import new_directory
from .validation import MAX_PNG_BYTES, pixel_summary, scan_png, validation_report

if TYPE_CHECKING:
    from .assets import AssetStore


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _visible_pixels(data: bytes) -> bytes:
    # GIF has one transparent index; invisible RGB is irrelevant to visual comparisons.
    pixels = bytearray(data)
    for index in range(0, len(pixels), 4):
        if pixels[index + 3] == 0:
            pixels[index : index + 3] = b"\x00\x00\x00"
    return bytes(pixels)


def _gif_frame(image: Image.Image, palette: list[str]) -> Image.Image:
    colors = [tuple(bytes.fromhex(color[1:])) for color in palette]
    indices = {rgb: i + 1 for i, rgb in enumerate(colors)}
    indexed = Image.new("P", image.size)
    flat = [0, 0, 0] + [component for rgb in colors for component in rgb]
    indexed.putpalette(flat + [0] * (768 - len(flat)))
    indexed.putdata([indices[(r, g, b)] if a else 0 for r, g, b, a in image.get_flattened_data()])
    indexed.info["transparency"] = 0
    return indexed


def generate_animation(store: "AssetStore", request: AnimationRequest) -> dict[str, Any]:
    source, image = store.load_sprite(request.asset_id)
    if not PRESETS.get(source.template, {}).get("motions"):
        supported = ", ".join(name for name, data in PRESETS.items() if data["motions"])
        raise ValueError(f"Use assemble_animation for custom poses. Native templates: {supported}")
    if not matches_template(source, image):
        raise ValueError("Edited source requires agent-supplied poses; redraw would lose edits")
    motion = PRESETS[source.template]["motions"][request.motion]
    return animate_template(
        store,
        source,
        request.motion,
        [request.duration_ms] * len(motion["frames"]),
        motion["loop"],
    )


def matches_template(source: Manifest, image: Image.Image) -> bool:
    preset = PRESETS.get(source.template)
    if not preset or not preset["motions"] or min(image.size) < preset["minimum"]:
        return False
    expected = render_template(source.template, *image.size, source.palette)
    return image.tobytes() == expected.tobytes()


def animate_template(
    store: "AssetStore",
    source: Manifest,
    motion: str,
    durations: list[int],
    loop: bool,
) -> dict[str, Any]:
    preset = PRESETS[source.template]
    definition = preset["motions"][motion]
    images = [
        render_template(
            source.template, source.canvas.width, source.canvas.height, source.palette, motion, i
        )
        for i in range(len(definition["frames"]))
    ]
    plan = preset["plan"] if loop == definition["loop"] else "agent_frames"
    return write_animation(store, source, images, durations, motion, loop, plan)


def assemble_animation(store: "AssetStore", request: FrameAnimationRequest) -> dict[str, Any]:
    source, _ = store.load_sprite(request.asset_id)
    images = load_frames(store, source, request.frame_asset_ids)
    return write_animation(
        store,
        source,
        images,
        request.durations_ms,
        request.name,
        request.loop,
        "agent_frames",
        request.frame_asset_ids,
        request.allow_duplicate_frames,
        request.settings,
    )


def load_frames(store: "AssetStore", source: Manifest, asset_ids: list[str]) -> list[Image.Image]:
    images = []
    for asset_id in asset_ids:
        manifest, image = store.load_sprite(asset_id)
        if manifest.canvas != source.canvas:
            raise ValueError("All animation frames must use the master canvas")
        images.append(image)
    return images


def validate_frames(
    source: Manifest,
    images: list[Image.Image],
    durations: list[int],
    motion: str,
    loop: bool,
    allow_duplicates: bool = False,
) -> None:
    """Preflight the whole motion before persisting poses or animation files."""
    FrameAnimationRequest(
        asset_id=source.asset_id,
        frame_asset_ids=[source.asset_id] * len(images),
        durations_ms=durations,
        name=motion,
        loop=loop,
        allow_duplicate_frames=allow_duplicates,
    )
    approved = set(source.palette)
    for image in images:
        if image.size != (source.canvas.width, source.canvas.height) or image.mode != "RGBA":
            raise ValueError("Frames must match the native RGBA master canvas")
        alpha, colors = pixel_summary(image)
        if not colors:
            raise ValueError("Frames must contain visible pixels")
        if source.transparent and 0 not in alpha:
            raise ValueError("Frames require a transparent background like the master")
        if not alpha <= {0, 255} or not approved.issuperset(colors):
            raise ValueError("Frame alpha or palette differs from the master rules")
    if not allow_duplicates and len({_visible_pixels(image.tobytes()) for image in images}) != len(
        images
    ):
        raise ValueError("Motion plan contains duplicate frames; express holds with durations")


def write_animation(
    store: "AssetStore",
    source: Manifest,
    images: list[Image.Image],
    durations: list[int],
    motion: str,
    loop: bool,
    plan: str,
    frame_sources: list[str] | None = None,
    allow_duplicates: bool = False,
    settings: ClipSettings | None = None,
) -> dict[str, Any]:
    count = len(images)
    settings = settings or ClipSettings()
    settings.check(source.canvas, count)
    width, height = source.canvas.width, source.canvas.height
    validate_frames(source, images, durations, motion, loop, allow_duplicates)
    animation_id = f"n_{uuid4().hex}"
    manifest_path = store._path("animations", animation_id, "manifest.json")
    with new_directory(manifest_path.parent):
        strip = Image.new("RGBA", (width * count, height))
        records: list[AnimationFrame] = []
        paths: list[Path] = []
        for i, image in enumerate(images):
            path = store._path("animations", animation_id, f"{i:03}.png")
            with path.open("xb") as output:
                image.save(output, format="PNG")
            strip.paste(image, (i * width, 0))
            paths.append(path)
            records.append(
                AnimationFrame(
                    file=path.name,
                    duration_ms=durations[i],
                    source_sha256=_digest(path),
                    rect=FrameRect(x=i * width, width=width, height=height),
                    source_asset_id=frame_sources[i] if frame_sources else None,
                )
            )
        strip_path = store._path("animations", animation_id, "spritesheet.png")
        with strip_path.open("xb") as output:
            strip.save(output, format="PNG")
        preview_path = store._path("animations", animation_id, "preview.gif")
        gif_frames = [_gif_frame(image, source.palette) for image in images]
        with preview_path.open("xb") as output:
            gif_frames[0].save(
                output,
                format="GIF",
                save_all=True,
                append_images=gif_frames[1:],
                duration=durations,
                loop=0,
                transparency=0,
                disposal=2,
                optimize=False,
            )
        manifest = AnimationManifest(
            animation_id=animation_id,
            source_asset_id=source.asset_id,
            source_sha256=source.source_sha256,
            motion=motion,
            loop=loop,
            motion_plan=plan,
            canvas=source.canvas,
            palette=source.palette,
            pivot=settings.pivot or source.pivot,
            settings=settings,
            frames=records,
            transparent=source.transparent,
            allow_duplicate_frames=allow_duplicates,
            spritesheet_sha256=_digest(strip_path),
            preview_sha256=_digest(preview_path),
        )
        store._write_new(manifest_path, manifest)
        report = validate_animation(store, animation_id)
        if report["technical_status"] != "passed":
            raise ValueError(f"Generated animation failed validation: {report['errors']}")
    return AnimationResult(
        animation_id=animation_id,
        source_asset_id=source.asset_id,
        motion=motion,
        frame_count=count,
        frame_paths=paths,
        manifest_path=manifest_path,
        spritesheet_path=strip_path,
        preview_path=preview_path,
        validation=ValidationReport(**report),
    ).model_dump()


def validate_animation(store: "AssetStore", animation_id: str) -> dict[str, Any]:
    path = store._path("animations", animation_id, "manifest.json")
    manifest = store._read(path, AnimationManifest)
    if manifest.animation_id != animation_id:
        raise ValueError("Invalid manifest: animation ID does not match its directory")
    errors: list[str] = []
    try:
        source = store._manifest(manifest.source_asset_id)
        report = store.validate_sprite(manifest.source_asset_id)
        errors.extend(f"Master: {error}" for error in report["errors"])
        if (
            source.source_sha256 != manifest.source_sha256
            or source.canvas != manifest.canvas
            or source.palette != manifest.palette
            or (manifest.settings.pivot or source.pivot) != manifest.pivot
            or source.transparent != manifest.transparent
            or (
                manifest.motion_plan != "agent_frames"
                and PRESETS.get(source.template, {}).get("plan") != manifest.motion_plan
            )
        ):
            errors.append("Master reference metadata changed since animation creation")
    except ValueError as exc:
        errors.append(f"Master reference unavailable: {exc}")

    pixels: list[bytes | None] = []
    for record in manifest.frames:
        frame_path = store._path("animations", animation_id, record.file)
        rules = Manifest(
            asset_id=manifest.source_asset_id,
            description="Animation frame",
            canvas=manifest.canvas,
            palette=manifest.palette,
            pivot=manifest.pivot,
            source_sha256=record.source_sha256,
            transparent=manifest.transparent,
        )
        _, frame_errors, image = scan_png(frame_path, rules)
        errors.extend(f"{record.file}: {error}" for error in frame_errors)
        pixels.append(image.tobytes() if image is not None else None)
        if record.source_asset_id:
            try:
                reference = store._manifest(record.source_asset_id)
                if (
                    store.validate_sprite(record.source_asset_id)["errors"]
                    or reference.source_sha256 != record.source_sha256
                ):
                    errors.append(f"{record.file}: frame source changed")
            except ValueError as exc:
                errors.append(f"{record.file}: frame source unavailable: {exc}")
    visual_pixels = [_visible_pixels(data) if data is not None else None for data in pixels]
    good_pixels = [data for data in visual_pixels if data is not None]
    if not manifest.allow_duplicate_frames and len(set(good_pixels)) != len(good_pixels):
        errors.append("Motion plan contains duplicate frames")

    for filename, digest, kind in [
        (manifest.spritesheet, manifest.spritesheet_sha256, "PNG"),
        (manifest.preview, manifest.preview_sha256, "GIF"),
    ]:
        output = store._path("animations", animation_id, filename)
        try:
            with output.open("rb") as stream:
                raw = stream.read(MAX_PNG_BYTES + 1)
            if len(raw) > MAX_PNG_BYTES:
                raise ValueError("exceeds the 4 MiB file limit")
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError("source digest changed")
            with Image.open(io.BytesIO(raw)) as image:
                count = len(manifest.frames)
                width, height = manifest.canvas.width, manifest.canvas.height
                expected = (width * count, height) if kind == "PNG" else (width, height)
                if image.format != kind or image.size != expected:
                    raise ValueError("format or dimensions do not match the manifest")
                if kind == "PNG":
                    if image.mode != "RGBA":
                        raise ValueError("sprite sheet must use RGBA")
                    for i, data in enumerate(pixels):
                        crop = image.crop((i * width, 0, (i + 1) * width, height))
                        if data is not None and crop.tobytes() != data:
                            raise ValueError(f"sprite sheet rectangle {i} differs from its frame")
                else:
                    _check_preview(image, manifest, visual_pixels)
        except (OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError) as exc:
            errors.append(f"{filename}: {exc}")
    return validation_report(animation_id, errors)


def _check_preview(
    image: Image.Image,
    manifest: AnimationManifest,
    pixels: list[bytes | None],
) -> None:
    """Allow GIF encoders to merge equal consecutive frames, never shift a transition."""
    if image.info.get("loop") != 0:
        raise ValueError("preview must repeat for inspection")
    remaining = 0
    cursor = 0
    for i, record in enumerate(manifest.frames):
        if remaining == 0:
            try:
                image.seek(cursor)
            except EOFError as exc:
                raise ValueError("preview is missing frames") from exc
            remaining = image.info.get("duration", 0)
            actual = _visible_pixels(image.convert("RGBA").tobytes())
            cursor += 1
        if pixels[i] is not None and actual != pixels[i]:
            raise ValueError(f"preview pixels differ at frame {i}")
        remaining -= record.duration_ms
        if remaining < 0 or (remaining and not manifest.allow_duplicate_frames):
            raise ValueError(f"preview timing differs at frame {i}")
    if remaining:
        raise ValueError("preview total timing differs from frame durations")
    try:
        image.seek(cursor)
    except EOFError:
        return
    raise ValueError("preview has extra frames")
