"""Per-user versioned Windows installer. No client configuration or project migration."""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

APP = "GenSpriteStudio.exe"
TITLE = "GenSprite Studio"
PAYLOAD = Path(__file__).resolve().parent / "payload"


def shortcut(link, exe, previous):
    # Pass paths as data only. Never replace another application's shortcut.
    script = r"""
$ErrorActionPreference='Stop'
$ws=New-Object -ComObject WScript.Shell
if(Test-Path -LiteralPath $env:GS_LINK){
    $old=$ws.CreateShortcut($env:GS_LINK)
    if($old.TargetPath -ne $env:GS_PREVIOUS -and $old.TargetPath -ne $env:GS_APP){
        throw 'Unexpected existing shortcut'
    }
}
$new=$ws.CreateShortcut($env:GS_NEW)
$new.TargetPath=$env:GS_APP
$new.WorkingDirectory=Split-Path -LiteralPath $env:GS_APP
$new.Save()
if($ws.CreateShortcut($env:GS_NEW).TargetPath -ne $env:GS_APP){throw 'Shortcut check failed'}
"""
    link.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=link.parent) as temp:
        new = Path(temp) / link.name
        ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        subprocess.run(
            [ps, "-NoProfile", "-NonInteractive", "-Command", script],
            env=dict(
                os.environ,
                GS_LINK=str(link),
                GS_NEW=str(new),
                GS_APP=str(exe),
                GS_PREVIOUS=str(previous),
            ),
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=30,
        )
        new.replace(link)


def install(base, menu):
    version, digest = (PAYLOAD / "release.txt").read_text("ascii").split()
    archive = PAYLOAD / "studio.zip"
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError("Installer payload damaged")
    if not re.fullmatch(r"[0-9.]+", version):
        raise ValueError("Invalid release version")
    base.mkdir(parents=True, exist_ok=True)
    if base.resolve() != base:
        raise ValueError("Unexpected install location")
    active = base / "current.txt"
    previous = None
    if active.exists():
        name = active.read_text("ascii")
        if not re.fullmatch(r"[0-9.]+-[0-9a-f]{16}", name):
            raise ValueError("Unrecognized installation")
        previous = base / name / APP
    folder = base / f"{version}-{digest[:16]}"
    with tempfile.TemporaryDirectory(dir=base) as temp, zipfile.ZipFile(archive) as z:
        stage = Path(temp) / "app"
        if not folder.exists():
            if shutil.disk_usage(base).free < sum(i.file_size for i in z.infolist()) + 16777216:
                raise OSError("Insufficient free disk space for Studio")
            z.extractall(stage)
        else:
            stage = folder
        for entry in z.infolist():
            path = stage / entry.filename
            if path.resolve() != path or not path.is_file():
                raise ValueError("Unsafe or incomplete application directory")
            with path.open("rb") as saved, z.open(entry) as source:
                if (
                    hashlib.file_digest(saved, "sha256").digest()
                    != hashlib.file_digest(source, "sha256").digest()
                ):
                    raise ValueError(f"Modified file {path.name}. Existing installation kept.")
        report = Path(temp) / "error.txt"
        probe = subprocess.run([stage / APP, "--self-check", report], timeout=120)
        if probe.returncode:
            raise RuntimeError(report.read_text("utf-8") if report.exists() else "Startup failed")
        if stage != folder:
            stage.rename(folder)
        record = Path(temp) / "current.txt"
        record.write_text(folder.name, encoding="ascii")
        shortcut(menu / (TITLE + ".lnk"), folder / APP, previous)
        record.replace(active)
    return folder / APP


def verify(profile, mode):
    if profile.name != "profile" or profile.resolve() != profile:
        raise ValueError("Expected isolated verification profile")
    base = profile / "Programs" / TITLE
    menu = profile / "Menu"
    link = menu / (TITLE + ".lnk")
    sentinel = profile / "client.json"
    if mode == "clean":
        profile.mkdir()
        sentinel.write_bytes(b'{"keep":true}')
    elif mode == "previous":
        if not (base / "current.txt").is_file():
            raise ValueError("Missing earlier build")
    elif mode == "upgrade":
        current = base / "current.txt"
        name = current.read_text("ascii")
        if not re.fullmatch(r"[0-9.]+-[0-9a-f]{16}", name):
            raise ValueError("Invalid test release")
        old = base / name
        prior = base / "0.0.0-0000000000000000"
        shutil.copytree(old, prior)
        shortcut(link, prior / APP, old / APP)
        current.write_text(prior.name, encoding="ascii")
        old.rename(profile / "first-build")
    else:
        raise ValueError("Unknown verification mode")
    exe = install(base, menu)
    if not exe.exists() or not link.exists() or sentinel.read_bytes() != b'{"keep":true}':
        raise RuntimeError("Install verification failed")
    if mode == "upgrade" and not (prior / APP).exists():
        raise RuntimeError("Previous installation lost")


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--verify-install":
        try:
            from tkinter import Tk

            probe = Tk()
            probe.withdraw()
            probe.update_idletasks()
            probe.destroy()
            verify(Path(sys.argv[2]), sys.argv[3])
        except Exception:
            import traceback

            (Path(sys.argv[2]).parent / "error.txt").write_text(traceback.format_exc(), "utf-8")
            sys.exit(1)
        return
    from tkinter import Tk, messagebox

    root = Tk()
    root.withdraw()
    base = Path(os.environ["LOCALAPPDATA"]) / "Programs" / TITLE
    menu = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs"
    if not messagebox.askokcancel(
        TITLE,
        f"Install Studio in {base} and add a Start menu shortcut? "
        "Existing versions, projects and MCP settings will be kept.",
    ):
        return
    from concurrent.futures import ThreadPoolExecutor
    from tkinter import ttk

    root.title(TITLE)
    root.resizable(False, False)
    root.protocol("WM_DELETE_WINDOW", lambda: None)
    ttk.Label(root, text="Installing and verifying GenSprite Studio…", padding=20).pack()
    bar = ttk.Progressbar(root, mode="indeterminate", length=270)
    bar.pack(pady=16)
    bar.start()
    root.deiconify()
    with ThreadPoolExecutor(1) as pool:
        task = pool.submit(install, base, menu)

        def poll():
            if not task.done():
                root.after(150, poll)
                return
            root.withdraw()
            try:
                exe = task.result()
                if messagebox.askyesno(TITLE, "Installation verified. Open GenSprite Studio?"):
                    subprocess.Popen([exe], cwd=exe.parent)
            except Exception as exc:
                messagebox.showerror(TITLE, str(exc))
            root.destroy()

        root.after(150, poll)
        root.mainloop()


if __name__ == "__main__":
    main()
