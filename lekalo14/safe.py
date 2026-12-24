"""One place that writes files: never through a link in any part of the path."""
from __future__ import annotations

import errno
import os
from pathlib import Path


class WriteRefused(OSError):
    """A write that would pass through a link or leave the project."""


def write_file(root, rel, data, replace: bool = False) -> None:
    """Write one file under root, refusing a link in any path part; False keeps existing."""
    parent_fd, name = _open_parent(root, rel, create=True)
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
        flags |= os.O_TRUNC if replace else os.O_EXCL
        try:
            file_fd = os.open(name, flags, 0o666, dir_fd=parent_fd)
        except OSError as exc:
            if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                raise WriteRefused(f"a link in the path of {rel}") from exc
            raise
        with os.fdopen(file_fd, "wb") as stream:
            stream.write(data.encode("utf-8") if isinstance(data, str) else data)
    finally:
        os.close(parent_fd)


def remove_file(root, rel) -> bool:
    """Remove one file under root without following its last name; False when absent."""
    try:
        parent_fd, name = _open_parent(root, rel, create=False)
    except FileNotFoundError:
        return False
    try:
        try:
            os.unlink(name, dir_fd=parent_fd)
        except FileNotFoundError:
            return False
        return True
    finally:
        os.close(parent_fd)


def _open_parent(root, rel, create: bool):
    """Open the real parent directory of rel and return its fd with the last name."""
    root = Path(root).resolve()
    parts = Path(rel).parts
    if Path(rel).is_absolute() or not parts or any(part in ("", ".", "..") for part in parts):
        raise WriteRefused(f"a path inside the project, not {rel!r}")
    flags = os.O_RDONLY | os.O_DIRECTORY
    fd = os.open(root, flags)
    try:
        for part in parts[:-1]:
            try:
                next_fd = os.open(part, flags | os.O_NOFOLLOW, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                os.mkdir(part, 0o777, dir_fd=fd)
                next_fd = os.open(part, flags | os.O_NOFOLLOW, dir_fd=fd)
            except OSError as exc:
                if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                    raise WriteRefused(f"a link in the path of {rel}") from exc
                raise
            os.close(fd)
            fd = next_fd
        return fd, parts[-1]
    except BaseException:
        os.close(fd)
        raise
