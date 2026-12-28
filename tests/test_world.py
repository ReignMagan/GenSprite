"""Offline shared service and cross-process ownership acceptance checks."""

import asyncio
import base64
import io
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image, ImageDraw

from gensprite_mcp.art_direction import sprite_art_brief
from gensprite_mcp.models import FrameAnimationRequest
from gensprite_mcp.project import Project, Workspace, preview_png
from gensprite_mcp.storage import StoreBusy
from gensprite_mcp.world import Placement, Scene, edge_differences, export_scene, open_snapshot


def png(image):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_stdio_and_studio_mutual_exclusion_and_crash_recovery(tmp_path):
    root = tmp_path / ".gensprite"
    command = [sys.executable, "-m", "gensprite_mcp", "--output-dir", str(root)]
    first = Project(tmp_path)
    try:
        result = subprocess.run(command, input=b"", capture_output=True, timeout=30)
        assert result.returncode and b"Store busy" in result.stderr and not result.stdout
    finally:
        first.close()
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
        try:
            deadline = time.monotonic() + 20
            # Both launch paths now create jobs. Synchronize on a real stdio response.
            request = dict(
                jsonrpc="2.0",
                id=1,
                method="initialize",
                params=dict(
                    protocolVersion="2025-06-18",
                    capabilities={},
                    clientInfo=dict(name="ownership-test", version="1"),
                ),
            )
            child.stdin.write((json.dumps(request) + "\n").encode())
            child.stdin.flush()
            from threading import Timer

            watchdog = Timer(max(1, deadline - time.monotonic()), child.kill)
            watchdog.start()
            try:
                assert "result" in json.loads(child.stdout.readline())
            finally:
                watchdog.cancel()
            with pytest.raises(StoreBusy):
                Project(tmp_path)
        finally:
            child.kill()
            child.wait(timeout=15)
    # A Windows venv launcher can exit before its interpreter releases the OS lock.
    # Require a real reopen within the deadline, without touching the lock file.
    deadline = time.monotonic() + 3
    while True:
        try:
            Project(tmp_path).close()
            break
        except StoreBusy:
            if sys.platform != "win32" or time.monotonic() >= deadline:
                raise
            time.sleep(0.05)


def test_mapping_and_pins_survive_reimport(tmp_path):
    project = Project(tmp_path)
    try:
        atlas = Image.new("RGBA", (18, 9), "#31694a")
        atlas.putpixel((1, 3), (255, 0, 0, 255))
        atlas.putpixel((14, 5), (255, 255, 255, 255))
        key = project.import_file(png(atlas), "ground")
        scene = Scene(cell=8, columns=3, rows=2)
        for x in range(3):
            scene.place(
                Placement(
                    asset=key, x=x, y=0, layer=0, tile=x % 2, offset=1, spacing=1, pinned=x == 2
                )
            )
        assert edge_differences(atlas.crop((1, 1, 9, 9)))["left_right_y"] == [2]
        corrected = atlas.copy()
        corrected.putpixel((1, 3), atlas.getpixel((8, 3)))
        assert not edge_differences(corrected.crop((1, 1, 9, 9)))["left_right_y"]
        corrected.putpixel((3, 3), (26, 60, 33, 255))
        before = scene.render({key: atlas})
        new = project.revise(key, corrected)
        scene.follow(key, new, corrected)
        assert [p.tile for p in scene.placements] == [0, 1, 0]
        assert scene.placements[2].asset == key
        original = scene.render({key: atlas, new: corrected})
        assert original.crop((8, 0, 24, 8)) == before.crop((8, 0, 24, 8))
        project.save(Workspace(scene=scene, last=new))
        target = export_scene(project.store, scene)
        restored, sources = open_snapshot(target)
        assert restored.render(sources) == original
        assert project.store.load_sprite(key)[1].tobytes() == atlas.tobytes()
    finally:
        project.close()
    reopened = Project(tmp_path)
    try:
        assert reopened.state.scene.render(reopened.sources) == original
    finally:
        reopened.close()


def test_interrupted_workspace_save_keeps_previous_state(tmp_path, monkeypatch):
    project = Project(tmp_path)
    try:
        project.save(Workspace())
        old = project.path.read_bytes()

        def fail(*args):
            raise OSError("disk full")

        monkeypatch.setattr(Path, "replace", fail)
        with pytest.raises(OSError, match="disk full"):
            project.save(Workspace(target="godot"))
        assert project.path.read_bytes() == old
        assert not list(project.store.root.glob("*.tmp"))
        with pytest.raises(ValueError):
            project.import_file(b"bad", "invalid")
        assert not project.library()["assets"]
    finally:
        project.close()


@pytest.mark.parametrize(
    "subject,family",
    [
        ("working harbor", "terrain"),
        ("stone quarry", "terrain"),
        ("cautious courier", "character"),
        ("impatient courier", "character"),
        ("inventory", "icon"),
        ("water", "effect"),
    ],
)
def test_briefs_preserve_distinguishing_details(subject, family):
    result = sprite_art_brief(subject, 16, 16, palette=["#123456", "#abcdef"], family=family)
    assert subject in result["image_prompt"]
    if family == "character":
        assert "posture" in result["image_prompt"]
    if family == "terrain":
        assert "3x3" in result["image_prompt"]
        assert "feet" not in result["animation_guidance"]


def test_shared_mcp_round_trip(tmp_path):
    async def run():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "gensprite_mcp", "--output-dir", str(tmp_path / "mcp")],
        )
        project = Project(tmp_path / "studio")
        try:
            async with stdio_client(params) as streams, ClientSession(*streams) as client:
                await client.initialize()

                async def call(name, **arguments):
                    result = await client.call_tool(name, arguments)
                    assert not result.isError, result.content
                    return result.structuredContent

                for actor in [False, True]:
                    ids = []
                    remote = []
                    for x in (3, 5):
                        im = Image.new("RGBA", (16, 16), None if actor else "#116699")
                        draw = ImageDraw.Draw(im)
                        draw.rectangle((x, 4, x + 3, 9), fill="#aaffee")
                        if actor:
                            draw.line([(6, 10), (6, 13)], fill="#aaffee")
                        data = png(im)
                        ids.append(project.import_file(data, "pose"))
                        encoded = base64.b64encode(data).decode()
                        other = await call("import_asset", image=encoded)
                        remote.append(other["asset_id"])
                        manifest, local = project.store.load_sprite(ids[-1])
                        with Image.open(other["png_path"]) as image:
                            assert image.tobytes() == local.tobytes()
                        info = await call("review_asset", asset_id=remote[-1])
                        assert info["pivot"] == manifest.pivot.model_dump()
                        if not actor:
                            tile = await call("inspect_tile", asset_id=remote[-1], tile=0, cell=16)
                            assert tile["differences"] == edge_differences(local)
                        prepared = await call(
                            "prepare_sprite",
                            image=encoded,
                            width=16,
                            height=16,
                            padding=0,
                            max_colors=4,
                        )
                        with Image.open(prepared["png_path"]) as image:
                            assert (
                                image.tobytes()
                                == preview_png(data, 16, 16, 0, 128, 4, None).tobytes()
                            )
                    settings = dict(
                        pivot=dict(x=5, y=12),
                        ground_y=13,
                        direction="east",
                        notes=["contact", "release"],
                    )
                    timing = dict(
                        name="cycle", durations_ms=[90, 140], loop=True, settings=settings
                    )
                    local = project.store.assemble_animation(
                        FrameAnimationRequest(asset_id=ids[0], frame_asset_ids=ids, **timing)
                    )
                    other = await call(
                        "assemble_animation",
                        request=dict(asset_id=remote[0], frame_asset_ids=remote, **timing),
                    )
                    for field in ("spritesheet_path", "preview_path"):
                        with Image.open(local[field]) as a, Image.open(other[field]) as b:
                            assert a.n_frames == b.n_frames
                            for i in range(a.n_frames):
                                a.seek(i)
                                b.seek(i)
                                assert a.convert("RGBA") == b.convert("RGBA")
                                assert a.info.get("duration") == b.info.get("duration")
                    for target in ("generic", "godot"):
                        delivered = project.exports.export_asset(local["animation_id"], target)
                        contract = json.loads(
                            (Path(delivered["directory"]) / "import.json").read_bytes()
                        )
                        assert contract["assets"][-1]["settings"] == settings
                        assert contract["assets"][-1]["pivot"] == settings["pivot"]
                        assert [f["duration_ms"] for f in contract["assets"][-1]["frames"]] == [
                            90,
                            140,
                        ]
        finally:
            project.close()

    asyncio.run(run())


def test_studio_journal_and_offline_drawing(tmp_path, monkeypatch):
    from concurrent.futures import CancelledError
    from threading import Event

    from gensprite_mcp.project import Style

    project = Project(tmp_path)
    try:
        cancel = Event()
        cancel.set()
        with pytest.raises(CancelledError):
            project.jobs.local("Reviewing pack", lambda: pytest.fail("should not run"), cancel)
        assert project.jobs.recent()[0]["status"] == "cancelled"
        cancel.clear()
        style = Style(width=8, height=8, name="Harbor")
        with pytest.raises(ValueError):
            project.jobs.local(
                "Rendering pixels", lambda: project.render_drawing("{}", style), cancel
            )
        assert project.jobs.recent()[0]["status"] == "failed"
        assert not project.library()["assets"]
        raw = json.dumps(dict(rows=[".AAAAAA."] * 8, palette={"A": "#334455"}))
        key = project.jobs.local(
            "Rendering pixels", lambda: project.render_drawing(raw, style), cancel
        )
        assert project.store.load_sprite(key)[1].getpixel((1, 1)) == (51, 68, 85, 255)
        record = project.jobs.recent()[0]
        assert record["status"] == "completed"
        record.update(status="running", output=None)
        project.jobs._save(record)
    finally:
        project.close()
    project = Project(tmp_path)
    try:
        assert "interrupted" in project.recent_jobs[0]["error"]
        assert len(project.library()["assets"]) == 1

        def full(*args):
            raise OSError(28, "No space left")

        monkeypatch.setattr("gensprite_mcp.jobs.replace_record", full)
        with pytest.raises(OSError, match="No space"):
            project.jobs.local("Saving", lambda: pytest.fail("write started"), cancel)
    finally:
        project.close()


def test_mixed_pack_preserves_neighbors_and_rebuilds_scene(tmp_path):
    from gensprite_mcp.packs import Member, composite, contact_sheet, effect_compare

    project = Project(tmp_path)
    try:
        members = []
        images = {}
        for role in ("Background", "Foreground", "Normal", "Selected", "Disabled", "Effect"):
            i = len(members)
            image = Image.new("RGBA", (16, 16), "#26415b" if i == 0 else None)
            draw = ImageDraw.Draw(image)
            draw.rectangle((2 + i, 3, 9 + i, 9), fill="#ffcc88" if i == 3 else "#478887")
            key = project.import_file(png(image), role)
            images[key] = image
            members.append(Member(asset=key, role=role, approved=True, wrap=i == 0, speed=i * 40))
        assert composite(members[:2], images, 10).getpixel((15, 15))[3] == 255
        assert composite(members[:2], images, 10) != composite(members[:2], images, 0)
        assert contact_sheet(list(images.values())[2:5]).size == (60, 20)
        assert effect_compare(images[members[-1].asset]).size == (40, 20)
        scene = Scene(cell=16, columns=5, rows=4)
        for y in range(4):
            for x in range(5):
                scene.place(Placement(asset=members[0].asset, x=x, y=y, layer=0))
                if x in (0, 4) or y == 0 or (y == 3 and x != 2):
                    scene.place(Placement(asset=members[1].asset, x=x, y=y, layer=1))
        for i, layer in enumerate((2, 3, 5, 6)):
            scene.place(Placement(asset=members[i + 2].asset, x=i + 1, y=2, layer=layer))
        after = images[members[3].asset].copy()
        after.putpixel((4, 4), (255, 120, 50, 255))
        revised = project.revise(members[3].asset, after)
        members[3] = Member(asset=revised, role="Selected")
        state = Workspace(pack=members, scene=scene)
        project.save(state)
        snapshot = export_scene(project.store, scene)
        restored, sources = open_snapshot(snapshot)
        assert restored.render(sources) == scene.render(images)
    finally:
        project.close()
    project = Project(tmp_path)
    try:
        assert project.state.pack == members
        for i, item in enumerate(members):
            assert item.approved == (i != 3)
            actual = project.pack_images[item.asset]
            expected = after if i == 3 else images[item.asset]
            assert actual.size == expected.size and actual.mode == expected.mode
            assert actual.tobytes() == expected.tobytes()
    finally:
        project.close()
