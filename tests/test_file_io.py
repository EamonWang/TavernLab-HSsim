"""A second local server must wait for writes and reject duplicate owners."""

import multiprocessing

import pytest

from fireplace import file_io


def _contend(path, busy, acquired):
    try:
        stream = file_io.acquire(path, blocking=False)
    except BlockingIOError:
        busy.set()
    else:
        file_io.release(stream)
        raise AssertionError("second owner acquired the lock")
    with file_io.exclusive(path):
        acquired.set()


@pytest.mark.parametrize("initial", [b"", b"existing lock file"])
def test_other_process_waits_and_can_acquire_after_release(tmp_path, initial):
    path = tmp_path / "存档.lock"
    path.write_bytes(initial)
    ctx = multiprocessing.get_context("spawn")
    busy, acquired = ctx.Event(), ctx.Event()
    child = ctx.Process(target=_contend, args=(path, busy, acquired))
    try:
        with file_io.exclusive(path):
            child.start()
            assert busy.wait(15)
            assert not acquired.wait(0.1)
        assert acquired.wait(15)
        child.join(15)
        assert child.exitcode == 0
    finally:
        if child.is_alive():
            child.terminate()
            child.join(5)
    assert path.read_bytes() == initial


def test_failed_write_releases_lock(tmp_path):
    path = tmp_path / "store.lock"
    with pytest.raises(ValueError):
        with file_io.exclusive(path):
            raise ValueError("write failed")
    file_io.release(file_io.acquire(path, blocking=False))


def test_publish_new_never_overwrites_a_concurrent_save(tmp_path):
    target = tmp_path / "save.json"
    temporary = tmp_path / "save.tmp"
    temporary.write_bytes(b"first")
    file_io.publish_new(str(temporary), target)
    assert not temporary.exists()
    temporary.write_bytes(b"second")
    with pytest.raises(FileExistsError):
        file_io.publish_new(str(temporary), target)
    assert target.read_bytes() == b"first"
    assert temporary.read_bytes() == b"second"
