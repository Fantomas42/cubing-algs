"""
Where the files of every output go, and how they are written.

Drawing takes seconds, a poster minutes: a file that cannot be written is
refused before, and one that could not be finished is not left behind.

Pure Python, no external dependency.
"""
import errno
import os
from pathlib import Path


def check_destination(path: str | Path | None) -> None:
    """
    Refuse a file that could not be written, before computing it.

    Args:
        path: Where it is to be written, nothing being checked when it
            goes nowhere.

    Raises:
        FileNotFoundError: When its folder does not exist.
        IsADirectoryError: When there is a folder of that name.
        PermissionError: When nobody lets it be written.

    """
    if path is None:
        return

    target = Path(path)
    folder = target.parent

    if not folder.is_dir():
        raise FileNotFoundError(errno.ENOENT, 'No such folder', str(folder))

    if target.is_dir():
        raise IsADirectoryError(
            errno.EISDIR, 'It is a folder, not a file', str(target),
        )

    if not os.access(target if target.exists() else folder, os.W_OK):
        raise PermissionError(
            errno.EACCES, 'Not allowed to write it', str(target),
        )


def write_file(path: str | Path, data: bytes) -> Path:
    """
    Write a file whole, or not at all.

    Args:
        path: Where it is written.
        data: What it holds.

    Returns:
        The path written to.

    """
    target = Path(path)
    # One that cannot be opened is left as it is
    opened = target.open('wb')

    try:
        with opened as file:
            file.write(data)
    except BaseException:
        # Not what is no file, as the standard output
        if target.is_file():
            target.unlink()

        raise

    return target
