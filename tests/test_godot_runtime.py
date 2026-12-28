"""Optional engine round trip. Set GENSPRITE_GODOT to a Godot 4 executable."""

import os
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from gensprite_mcp.models import FrameAnimationRequest
from gensprite_mcp.project import Project

GODOT = os.getenv("GENSPRITE_GODOT")
pytestmark = pytest.mark.skipif(not GODOT, reason="GENSPRITE_GODOT is unset")


def test_engine_loads_exported_motion_and_pixels(tmp_path):
    project = Project(tmp_path)
    try:
        for motion in ("actor", "water"):
            frames = []
            for i in range(2):
                image = Image.new("RGBA", (16, 16), None if motion == "actor" else "#235478")
                draw = ImageDraw.Draw(image)
                if motion == "actor":
                    draw.rectangle((6, 4, 9, 12), fill="#ff832c")
                    draw.line((6, 7, 3, 8 - i * 3), fill="#ff832c")
                else:
                    draw.line((4 + i, 7, 8 + i, 7), fill="#8dd6ff")
                frames.append(project.store.save_image(image, motion)["asset_id"])
            clip = project.store.assemble_animation(
                FrameAnimationRequest(
                    settings={
                        "pivot": {"x": 4, "y": 13},
                        "direction": "east",
                        "ground_y": 13,
                        "notes": ["contact", "release"],
                    },
                    asset_id=frames[0],
                    frame_asset_ids=frames,
                    name=motion,
                    durations_ms=[90, 140],
                    loop=True,
                )
            )
            result = project.exports.export_asset(clip["animation_id"], "godot")
            folder = Path(result["directory"])
            (folder / "project.godot").write_text(
                'config_version=5\n[application]\nconfig/name="GenSprite verification"\n'
                '[rendering]\nrenderer/rendering_method="gl_compatibility"\n'
            )
            (folder / "check.gd").write_text(
                """
extends SceneTree

func _initialize():
    call_deferred("verify")

func verify():
    var node = load("res://loader.gd").new()
    root.add_child(node)
    var frames = node.sprite_frames
    var name = node.animation
    var ok = name == "MOTION" and frames.get_frame_count(name) == 2
    ok = ok and frames.get_animation_loop(name) and node.offset == Vector2(-4,-13)
    ok = ok and node.texture_filter == CanvasItem.TEXTURE_FILTER_NEAREST
    for i in 2:
        var texture = frames.get_frame_texture(name,i)
        var seconds = frames.get_frame_duration(name,i) / frames.get_animation_speed(name)
        ok = ok and is_equal_approx(seconds,[0.09,0.14][i])
        ok = ok and texture.region == Rect2(i*16,0,16,16)
        var pixels = texture.atlas.get_image().get_region(texture.region)
        var expected = Image.load_from_file("res://sources/CLIP/%03d.png" % i)
        pixels.convert(Image.FORMAT_RGBA8)
        expected.convert(Image.FORMAT_RGBA8)
        for y in 16:
            for x in 16:
                var a = pixels.get_pixel(x,y)
                var b = expected.get_pixel(x,y)
                ok = ok and a.a == b.a and (a.a == 0 or a == b)
    await node.animation_looped
    if ok:
        print("GENSPRITE_RUNTIME_OK")
    quit(0 if ok else 1)
""".replace("MOTION", motion).replace("CLIP", clip["animation_id"])
            )
            for args in (["--import"], ["--script", "check.gd", "--quit-after", "300"]):
                result = subprocess.run(
                    [
                        GODOT,
                        "--headless",
                        "--audio-driver",
                        "Dummy",
                        "--path",
                        str(folder),
                        "--log-file",
                        str(folder / "engine.log"),
                        *args,
                    ],
                    capture_output=True,
                    timeout=45,
                    text=True,
                    errors="replace",
                )
                log = result.stdout + result.stderr
                assert result.returncode == 0 and "ERROR:" not in log, log
                if "--script" in args:
                    assert "GENSPRITE_RUNTIME_OK" in log, log
    finally:
        project.close()
