import json
import re

import pytest
from PIL import Image, ImageColor
from pydantic import ValidationError

from gensprite_mcp.assets import AssetStore
from gensprite_mcp.models import AnimationRequest, SpriteRequest
from gensprite_mcp.presets import PRESETS, render_template


def test_knight_master_is_native_rgba_and_automatically_ready(tmp_path):
    store = AssetStore(tmp_path)
    result = store.create_sprite(SpriteRequest(template="knight", description="Silver knight"))
    info = store.inspect_sprite(result["asset_id"])
    assert (info["width"], info["height"], info["mode"]) == (32, 32, "RGBA")
    assert info["manifest"]["type"] == "character"
    assert info["manifest"]["template"] == "knight"
    assert len(info["colors"]) >= 5
    assert result["validation"]["technical_status"] == "passed"
    assert result["status"] == "ready_for_export"


@pytest.mark.parametrize(
    "motion,count,duration,loop",
    [
        ("idle", 4, 120, True),
        ("attack", 6, 80, False),
    ],
)
def test_animation_package_contract(tmp_path, motion, count, duration, loop):
    store = AssetStore(tmp_path)
    master = store.create_sprite(SpriteRequest(template="knight"))
    before = master["png_path"].read_bytes()
    result = store.generate_animation(
        AnimationRequest(
            asset_id=master["asset_id"],
            motion=motion,
            duration_ms=duration,
        )
    )
    manifest = json.loads(result["manifest_path"].read_text())
    assert manifest["source_asset_id"] == master["asset_id"]
    assert manifest["motion"] == motion
    assert manifest["loop"] is loop
    assert manifest["pivot"] == {"x": 16, "y": 31}
    assert len(manifest["frames"]) == count
    images = []
    for i, frame in enumerate(manifest["frames"]):
        assert frame["file"] == f"{i:03}.png"
        assert frame["duration_ms"] == duration
        assert frame["rect"] == {"x": 32 * i, "y": 0, "width": 32, "height": 32}
        with Image.open(result["manifest_path"].parent / frame["file"]) as image:
            assert image.size == (32, 32)
            assert image.mode == "RGBA"
            images.append(image.tobytes())
    assert len(set(images)) == count
    with Image.open(result["spritesheet_path"]) as strip:
        assert strip.size == (32 * count, 32)
        for i, pixels in enumerate(images):
            assert strip.crop((32 * i, 0, 32 * (i + 1), 32)).tobytes() == pixels
    with Image.open(result["preview_path"]) as preview:
        assert preview.n_frames == count
        for i in range(count):
            preview.seek(i)
            assert preview.info["duration"] == duration
    assert master["png_path"].read_bytes() == before
    if motion == "idle":
        with Image.open(master["png_path"]) as image:
            assert images[0] == image.tobytes()
    assert result["status"] == "ready_for_export"
    assert store.validate_animation(result["animation_id"])["technical_status"] == "passed"
    assert AssetStore(tmp_path).validate_animation(result["animation_id"])["errors"] == []


@pytest.mark.parametrize(
    "data",
    [
        {"motion": "walk"},
        {"duration_ms": 0},
        {"duration_ms": 125},
        {"duration_ms": True},
        {"asset_id": "../secret"},
    ],
)
def test_invalid_animation_requests(data):
    values = {"asset_id": "a_" + "0" * 32, "motion": "idle", **data}
    with pytest.raises(ValidationError):
        AnimationRequest(**values)


def test_knight_rejects_small_canvas():
    with pytest.raises(ValidationError, match="32"):
        SpriteRequest(template="knight", width=16, height=16)


def test_animation_rejects_unsupported_or_modified_master(tmp_path):
    store = AssetStore(tmp_path)
    heart = store.create_sprite(SpriteRequest())
    with pytest.raises(ValueError, match="knight"):
        store.generate_animation(AnimationRequest(asset_id=heart["asset_id"], motion="idle"))
    knight = store.create_sprite(SpriteRequest(template="knight"))
    knight["png_path"].write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="validation"):
        store.generate_animation(AnimationRequest(asset_id=knight["asset_id"], motion="idle"))


@pytest.mark.parametrize("filename", ["000.png", "spritesheet.png", "preview.gif"])
def test_animation_validation_detects_modified_outputs(tmp_path, filename):
    store = AssetStore(tmp_path)
    master = store.create_sprite(SpriteRequest(template="knight"))
    result = store.generate_animation(AnimationRequest(asset_id=master["asset_id"], motion="idle"))
    (result["manifest_path"].parent / filename).write_bytes(b"corrupt")
    report = store.validate_animation(result["animation_id"])
    assert report["technical_status"] == "failed"
    assert report["status"] == "failed"
    assert any(filename in error for error in report["errors"])


def test_animation_validation_checks_master_and_manifest_paths(tmp_path):
    store = AssetStore(tmp_path)
    master = store.create_sprite(SpriteRequest(template="knight"))
    result = store.generate_animation(AnimationRequest(asset_id=master["asset_id"], motion="idle"))
    master["png_path"].write_bytes(b"corrupt")
    assert store.validate_animation(result["animation_id"])["technical_status"] == "failed"
    manifest = json.loads(result["manifest_path"].read_text())
    manifest["frames"][0]["file"] = "../../outside.png"
    result["manifest_path"].write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="manifest"):
        store.validate_animation(result["animation_id"])


def test_source_is_deterministic_transparent_native_pixel_art():
    image = render_template("knight", 32, 32, PRESETS["knight"]["palette"])
    assert image.mode == "RGBA"
    assert image.size == (32, 32)
    assert (
        image.tobytes() == render_template("knight", 32, 32, PRESETS["knight"]["palette"]).tobytes()
    )
    assert 1 <= len(PRESETS["knight"]["palette"]) <= 16
    assert all(re.fullmatch(r"#[0-9A-F]{6}", color) for color in PRESETS["knight"]["palette"])
    assert set(image.getchannel("A").get_flattened_data()) == {0, 255}
    assert image.getbbox()[3] == 30
    colors = {pixel[:3] for pixel in image.get_flattened_data() if pixel[3]}
    assert colors <= {ImageColor.getrgb(color) for color in PRESETS["knight"]["palette"]}
    assert len(colors) >= 10  # The default knight retains armor, heraldry, and plume shading.


@pytest.mark.parametrize("motion,count", [("idle", 4), ("attack", 6)])
@pytest.mark.parametrize("width,height", [(32, 32), (47, 65), (256, 256)])
def test_animation_has_unique_bounded_poses_with_planted_feet(motion, count, width, height):
    frames = [
        render_template("knight", width, height, PRESETS["knight"]["palette"], motion, i)
        for i in range(count)
    ]
    assert len({image.tobytes() for image in frames}) == count
    feet = frames[0].crop((0, height * 27 // 32, width, height))
    for image in frames:
        left, top, right, bottom = image.getbbox()
        assert 1 <= left < right <= width - 1
        assert 1 <= top < bottom <= height - 1
        assert image.crop((0, height * 27 // 32, width, height)).tobytes() == feet.tobytes()
        assert set(image.getchannel("A").get_flattened_data()) == {0, 255}
    assert (
        frames[0].tobytes()
        == render_template(
            "knight", width, height, PRESETS["knight"]["palette"], motion, count
        ).tobytes()
    )


@pytest.mark.parametrize(
    "palette", [["#00FF00"], ["#111111", "#EEEEEE"], [f"#{i:06X}" for i in range(32)]]
)
def test_custom_palettes_are_locked_even_when_short(palette):
    allowed = {ImageColor.getrgb(color) for color in palette}
    for motion, count in [("idle", 4), ("attack", 6)]:
        for frame in range(count):
            image = render_template("knight", 32, 32, palette, motion, frame)
            assert image.getbbox() is not None
            assert {p[:3] for p in image.get_flattened_data() if p[3]} <= allowed


def test_failed_animation_write_cleans_only_new_package(tmp_path, monkeypatch):
    from pathlib import Path

    store = AssetStore(tmp_path)
    master = store.create_sprite(SpriteRequest(template="knight"))
    request = AnimationRequest(asset_id=master["asset_id"], motion="idle")
    previous = store.generate_animation(request)
    original = Path.open

    def fail_preview(path, mode="r", *args, **kwargs):
        if path.name == "preview.gif" and mode == "xb":
            raise OSError("preview failure")
        return original(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_preview)
    with pytest.raises(OSError, match="preview failure"):
        store.generate_animation(request)
    assert list((tmp_path / "animations").iterdir()) == [previous["manifest_path"].parent]
    assert store.validate_animation(previous["animation_id"])["errors"] == []
