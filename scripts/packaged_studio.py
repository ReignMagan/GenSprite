"""Windows GUI entry and offline installation probe."""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def check(folder):
    from PIL import Image
    from PySide6.QtWidgets import QApplication

    from gensprite_mcp.project import Project, Workspace
    from gensprite_mcp.studio import Studio

    app = QApplication([])
    window = Studio()
    window.show()
    app.processEvents()
    if window.grab().isNull():
        raise RuntimeError("Cannot render Studio")
    window.close()
    path = folder / "input.png"
    image = Image.new("RGBA", (16, 16), "#247d87")
    image.save(path)
    project = Project(folder)
    try:
        key = project.import_file(path.read_bytes(), "probe")
        image.putpixel((2, 3), (1, 2, 3, 255))
        revision = project.revise(key, image)
        project.save(Workspace(last=revision))
    finally:
        project.close()
    project = Project(folder)
    try:
        export = project.exports.export_asset(project.state.last)
        with Image.open(Path(export["directory"]) / "sources" / revision / "sprite.png") as saved:
            if saved.tobytes() != image.tobytes():
                raise ValueError("Export mismatch")
    finally:
        project.close()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--self-check"]:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        try:
            with TemporaryDirectory() as temp:
                check(Path(temp))
        except Exception:
            if len(sys.argv) > 2:
                import traceback

                Path(sys.argv[2]).write_text(traceback.format_exc(), encoding="utf-8")
            sys.exit(1)
    else:
        from gensprite_mcp.studio import main

        main()
