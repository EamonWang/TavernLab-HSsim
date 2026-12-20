"""Cross-platform file locks and atomic publication for local saves."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, Iterator

if os.name == "nt":
    import errno
    import msvcrt
    import time

    def _lock(stream: BinaryIO, blocking: bool) -> None:
        # Byte ranges may extend beyond EOF. Always lock byte zero, even for
        # pre-existing nonempty files opened in append mode. LK_LOCK itself
        # times out after ten retries, unlike a blocking flock.
        stream.seek(0)
        while True:
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                return
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if not blocking:
                    raise BlockingIOError(errno.EAGAIN, "lock already held") from exc
                time.sleep(0.025)

    def _unlock(stream: BinaryIO) -> None:
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _lock(stream: BinaryIO, blocking: bool) -> None:
        flags = fcntl.LOCK_EX if blocking else fcntl.LOCK_EX | fcntl.LOCK_NB
        fcntl.flock(stream.fileno(), flags)

    def _unlock(stream: BinaryIO) -> None:
        fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def acquire(path: Path, *, blocking: bool = True) -> BinaryIO:
    stream = path.open("a+b")
    try:
        _lock(stream, blocking)
    except BaseException:
        stream.close()
        raise
    return stream


def release(stream: BinaryIO) -> None:
    try:
        _unlock(stream)
    finally:
        stream.close()


@contextmanager
def exclusive(path: Path) -> Iterator[None]:
    stream = acquire(path)
    try:
        yield
    finally:
        release(stream)


def publish_new(temporary: str, target: Path) -> None:
    """Publish a flushed file in the same directory without overwriting data."""
    if os.name == "nt":
        # Windows rename fails if the destination exists. It also works on
        # volumes or in sandboxes where hard links are unavailable.
        os.rename(temporary, target)
    else:
        # POSIX rename would replace an existing save.
        os.link(temporary, target)
        os.unlink(temporary)


def sync_directory(directory: Path) -> None:
    """Persist directory entries on POSIX after publishing a flushed file."""
    if os.name == "nt":
        # Windows CRT descriptors cannot open a directory for fsync.
        return
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
