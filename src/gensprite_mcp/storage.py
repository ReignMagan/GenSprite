"""Commit local records atomically and roll back incomplete new assets."""

import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile


def replace_record(path: Path, data: bytes) -> None:
    """Replace only a mutable record, using a temporary sibling on the same volume."""
    stream = NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(data)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def new_directory(directory: Path) -> Iterator[None]:
    """Own only the directory created by this call. Never reuse a prior asset ID."""
    directory.mkdir(parents=True, exist_ok=False)
    try:
        yield
    except BaseException:
        shutil.rmtree(directory)
        raise


class StoreBusy(RuntimeError):
    """Another local process owns this store."""


@contextmanager
def own_store(root: Path) -> Iterator[Path]:
    """Hold an OS lock for the entire writer lifetime, including worker shutdown."""
    import os

    root = root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    lock = root / ".writer.lock"
    if lock.is_symlink() or lock.resolve().parent != root:
        raise ValueError("Unsafe store lock path")
    with lock.open("a+b") as stream:
        try:
            if os.name == "nt":
                import msvcrt

                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise StoreBusy("Store busy. Close the other Studio or MCP owner and retry.") from exc
        yield root
