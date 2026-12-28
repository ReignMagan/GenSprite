"""Build and exercise a per-user Studio installer without changing the build user's profile."""

import hashlib
import importlib.metadata as metadata
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"]


def freeze(work, name, entry, *args):
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--windowed",
            "--noupx",
            "--log-level",
            "WARN",
            "--distpath",
            str(work),
            "--specpath",
            str(work),
            "--workpath",
            str(work / "build"),
            "--name",
            name,
            "--exclude-module",
            "mcp",
            "--exclude-module",
            "pytest",
            *args,
            str(ROOT / "scripts" / entry),
        ],
        cwd=work,
        check=True,
    )


def notices(bundle):
    dest = bundle / "licenses"
    shutil.copytree(ROOT / "licenses", dest)
    shutil.copyfile(ROOT / "LICENSE", dest / "GenSprite.txt")
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", dest / "Python.txt")
    for package in (
        "Pillow",
        "PySide6_Essentials",
        "shiboken6",
        "pydantic",
        "pydantic_core",
        "typing_extensions",
        "typing_inspection",
        "annotated_types",
        "pyinstaller",
    ):
        dist = metadata.distribution(package)
        for file in dist.files or []:
            if ".dist-info/" in str(file) and "license" in str(file).lower():
                target = dest / package / file.name
                target.parent.mkdir(exist_ok=True)
                shutil.copyfile(dist.locate_file(file), target)
    version = metadata.version("PySide6_Essentials")
    (dest / "Qt.txt").write_text(
        f"Studio includes dynamically linked Qt for Python {version} (PySide6 and Shiboken) "
        "under the GNU LGPL v3. See included LGPL and GPL texts. Compatible modified libraries "
        "may replace the corresponding files in _internal.\n"
        "Sources for Qt and Qt for Python are available at https://download.qt.io/archive/qt/ "
        "and https://download.qt.io/archive/QtForPython/ .\n",
        encoding="utf-8",
    )


def main():
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        raise SystemExit("Use 64-bit Windows Python")
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dist) as temp:
        work = Path(temp)
        freeze(
            work,
            "GenSpriteStudio",
            "packaged_studio.py",
            "--onedir",
            "--paths",
            str(ROOT / "src"),
            "--collect-data",
            "gensprite_mcp",
            "--exclude-module",
            "tkinter",
        )
        bundle = work / "GenSpriteStudio"
        notices(bundle)
        report = work / "error.txt"
        result = subprocess.run(
            [bundle / "GenSpriteStudio.exe", "--self-check", report], timeout=120
        )
        if result.returncode:
            raise RuntimeError(report.read_text("utf-8") if report.exists() else result.returncode)
        archive = work / "studio.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            for path in sorted(bundle.rglob("*")):
                if path.is_file():
                    z.write(path, path.relative_to(bundle))
        with archive.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        info = work / "release.txt"
        info.write_text(f"{VERSION} {digest}", encoding="ascii")
        name = "GenSprite-Studio-Setup"
        freeze(
            work,
            name,
            "studio_setup.py",
            "--onefile",
            "--exclude-module",
            "PySide6",
            "--add-data",
            f"{archive}:payload",
            "--add-data",
            f"{info}:payload",
        )
        installer = work / (name + ".exe")
        previous = dist / installer.name
        if previous.exists() and "--test-previous" in sys.argv:
            print("Checking upgrade from existing build", flush=True)
            profile = work / "earlier" / "profile"
            profile.parent.mkdir()
            subprocess.run(
                [previous, "--verify-install", profile, "clean"], check=True, timeout=180
            )
            base = profile / "Programs" / "GenSprite Studio"
            old = (base / "current.txt").read_bytes()
            subprocess.run(
                [installer, "--verify-install", profile, "previous"], check=True, timeout=180
            )
            if old == (base / "current.txt").read_bytes() or not (base / old.decode()).is_dir():
                raise RuntimeError("Upgrade did not preserve both builds")
        for mode in ("clean", "upgrade"):
            print("Checking", mode, flush=True)
            result = subprocess.run(
                [installer, "--verify-install", work / "profile", mode], timeout=180
            )
            if result.returncode:
                raise RuntimeError(
                    report.read_text("utf-8") if report.exists() else result.returncode
                )
        with installer.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        checksum = work / (installer.name + ".sha256")
        checksum.write_text(f"{digest}  {installer.name}\n", encoding="ascii")
        installer.replace(dist / installer.name)
        checksum.replace(dist / checksum.name)
        print(dist / installer.name, digest)


if __name__ == "__main__":
    main()
