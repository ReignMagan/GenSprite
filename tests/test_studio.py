"""Exercise the real optional desktop widgets without opening a user project."""

import json
import os
import time

import pytest
from PIL import Image

pytest.importorskip("PySide6")


def test_desktop_round_trip(monkeypatch, tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPointF, QSettings, Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QPushButton

    from gensprite_mcp import studio

    app = QApplication.instance() or QApplication([])
    if os.name == "nt":
        from PySide6.QtGui import QFontDatabase

        QFontDatabase.addApplicationFont(os.environ["SystemRoot"] + "/Fonts/segoeui.ttf")
        QFontDatabase.addApplicationFont(os.environ["SystemRoot"] + "/Fonts/seguisb.ttf")
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr(studio, "QSettings", lambda *args: settings)
    window = studio.Studio()
    window.show()
    folder = tmp_path / "project"
    folder.mkdir()
    path = tmp_path / "input.png"
    source = Image.new("RGBA", (16, 16))
    source.putpixel((5, 5), (255, 255, 255, 255))
    source.putpixel((6, 5), (0, 255, 0, 255))
    source.save(path)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *args: str(folder))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(path), "PNG"))

    def wait():
        deadline = time.monotonic() + 10
        while window.busy:
            assert time.monotonic() < deadline
            app.processEvents()
            time.sleep(0.01)
        app.processEvents()

    def click(text):
        widget = next(w for w in window.findChildren(QPushButton) if w.text() == text)
        assert widget.isEnabled()
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton)
        wait()

    def respond(ok):
        def answer():
            dialog = app.activeModalWidget()
            if not dialog:
                QTimer.singleShot(10, answer)
            elif ok:
                dialog.accept()
            else:
                dialog.reject()

        QTimer.singleShot(10, answer)

    try:
        click("Open folder")
        assert window.project
        respond(False)
        click("Import PNG")
        assert not window.library.count()
        respond(True)
        click("Import PNG")
        assert window.image.tobytes() == source.tobytes()
        assert window.manifest.type == "general"
        original = window.key
        window.nav.setCurrentRow(2)
        click("4x")
        window.color.setText("#00ff00")
        canvas = window.canvas
        origin, z = canvas.geometry_for_image()
        QTest.mouseClick(
            canvas, Qt.MouseButton.LeftButton, pos=(origin + QPointF(3.5 * z, 4.5 * z)).toPoint()
        )
        assert window.image.getpixel((3, 4)) == (0, 255, 0, 255)
        window.activateWindow()
        canvas.setFocus()
        app.processEvents()
        QTest.keyClick(canvas, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        assert window.image.tobytes() == source.tobytes()
        click("Redo")
        assert window.dirty
        click("Apply as revision")
        assert window.key != original
        key = window.key
        assert window.manifest.parent_asset_id == original
        changed = window.image.tobytes()
        assert (
            folder / ".gensprite" / "generated" / original / "source.png"
        ).read_bytes() == path.read_bytes()
        window.nav.setCurrentRow(1)
        window.subject.setFocus()
        QTest.keyClicks(window.subject, "g1")
        assert window.subject.text() == "g1"
        window.style_name.setText("Coast")
        window.direction.setText("Cool shadows")
        click("Save style and brief")
        window.direction.clear()
        window.subject.setText("Beacon")
        click("Recall")
        assert window.direction.text() == "Cool shadows" and window.subject.text() == "Beacon"
        window.nav.setCurrentRow(8)
        for role in ("Normal", "Selected", "Disabled", "Background", "Foreground", "Effect"):
            window.role.setCurrentText(role)
            click("Add selected revision")
        window.preview_mode.setCurrentText("UI states")
        assert canvas.picture.width() == 60
        window.preview_mode.setCurrentText("Parallax")
        window.scroll.setValue(1)
        assert canvas.picture.width() == 16
        window.preview_mode.setCurrentText("Effect")
        assert canvas.picture.width() == 40
        click("Review all")
        assert "Reviewed 6" in window.status.text(), window.status.text()
        click("Approve / reset")
        click("Publish approved")
        assert window.status.text().startswith("Exported"), window.status.text()
        window.nav.setCurrentRow(3)
        click("Inspect 3 x 3 repeat")
        assert canvas.picture.width() == 48
        window.nav.setCurrentRow(5)
        click("Fit")
        origin, z = canvas.geometry_for_image()
        QTest.mouseClick(
            canvas, Qt.MouseButton.LeftButton, pos=(origin + QPointF(4 * z, 4 * z)).toPoint()
        )
        assert len(window.scene.placements) == 1
        click("Export patch")
        assert (window.destination / "scene.json").exists()
        window.nav.setCurrentRow(4)
        click("Append selected revision")
        window.pivot_x.setValue(4)
        window.ground.setValue(13)
        window.facing.setText("east")
        window.note.setFocus()
        QTest.keyClicks(window.note, "contact")
        click("Append selected revision")
        window.duration.setValue(140)
        click("Earlier")
        assert window.notes == ["", "contact"]
        click("Later")
        assert window.notes == ["contact", ""]
        window.guides.setChecked(True)
        assert canvas.anchor[0] == 4 and canvas.anchor[2] == 13
        click("Play")
        assert window.playback.isActive()
        click("Stop")
        click("Save clip")
        assert window.clip, window.status.text()
        from PySide6.QtWidgets import QInputDialog

        monkeypatch.setattr(QInputDialog, "getItem", lambda *args: (args[3][0], True))
        click("Open saved clips")
        assert window.clip and window.note.text() == "contact"
        assert window.facing.text() == "east" and window.ground.value() == 13
        window.nav.setCurrentRow(6)
        window.delivery.setCurrentIndex(1)
        from gensprite_mcp.exports import TARGETS

        assert [window.target.itemText(i) for i in range(window.target.count())] == list(TARGETS)
        for target in TARGETS:
            window.target.setCurrentText(target)
            click("Export package")
            package_dir = window.destination
            contract = json.loads((package_dir / "import.json").read_bytes())
            assert contract["target"] == target
            assert contract["primary_asset_id"] == window.clip
            clip = contract["assets"][-1]
            assert [f["duration_ms"] for f in clip["frames"]] == [120, 140]
            assert clip["pivot"]["x"] == 4
            with Image.open(package_dir / clip["frames"][0]["file"]) as frame:
                assert frame.tobytes() == changed
            if target == "generic":
                assert "any compatible engine" in window.plan.text()
                assert "Godot" not in window.plan.text()
            elif target == "godot":
                assert list(package_dir.rglob("*.tres"))
            else:
                assert list(package_dir.glob("*loader.*"))
                assert target in window.plan.text()
        window.delivery.setCurrentIndex(0)
        window.target.setCurrentText("generic")
        click("Save project")
        assert window.release()
        click("Open folder")
        assert window.key == key and window.image.tobytes() == changed
        assert window.notes == ["contact", ""] and window.pivot_x.value() == 4
        assert window.members[-1].approved and window.styles[0].name == "Coast"
        assert window.jobs.count() and not window.changed()
        assert window.frames[0][0] == key and window.scene.placements[0].asset == key
        window.nav.setCurrentRow(6)
        click("Export package")
        with Image.open(window.destination / "sources" / key / "sprite.png") as saved:
            assert saved.tobytes() == changed
        window.resize(960, 640)
        app.processEvents()
        assert not window.inspector.isVisible()
        click("Inspector")
        assert window.inspector.isVisible()
        assert window.canvas.width() > 200
    finally:
        wait()
        window.dirty = False
        monkeypatch.setattr(window, "changed", lambda: False)
        window.close()
