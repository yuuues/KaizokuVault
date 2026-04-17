from io_ops import decide_action, FileStat, Action


TOLERANCE = 2


def test_missing_destination_copies():
    src = FileStat(size=1000, mtime=100.0)
    dst = None
    assert decide_action(src, dst, TOLERANCE) == Action.COPY


def test_identical_size_and_mtime_skips():
    src = FileStat(size=1000, mtime=100.0)
    dst = FileStat(size=1000, mtime=101.0)  # within tolerance
    assert decide_action(src, dst, TOLERANCE) == Action.SKIP_IDENTICAL


def test_bigger_source_updates_by_size():
    src = FileStat(size=2000, mtime=50.0)
    dst = FileStat(size=1000, mtime=100.0)
    assert decide_action(src, dst, TOLERANCE) == Action.UPDATE_SIZE


def test_equal_size_newer_source_updates_by_mtime():
    src = FileStat(size=1000, mtime=200.0)
    dst = FileStat(size=1000, mtime=100.0)
    assert decide_action(src, dst, TOLERANCE) == Action.UPDATE_MTIME


def test_smaller_or_older_source_skips_kept():
    src = FileStat(size=500, mtime=50.0)
    dst = FileStat(size=1000, mtime=100.0)
    assert decide_action(src, dst, TOLERANCE) == Action.SKIP_KEPT

    src2 = FileStat(size=1000, mtime=50.0)
    dst2 = FileStat(size=1000, mtime=100.0)
    assert decide_action(src2, dst2, TOLERANCE) == Action.SKIP_KEPT


from pathlib import Path
from io_ops import apply_copy


def test_apply_copy_creates_dest_and_preserves_mtime(tmp_path: Path):
    src = tmp_path / "src.cbz"
    src.write_bytes(b"hello")
    import os
    os.utime(src, (12345, 12345))

    dst = tmp_path / "nested" / "dst.cbz"
    apply_copy(src, dst)

    assert dst.exists()
    assert dst.read_bytes() == b"hello"
    assert abs(dst.stat().st_mtime - 12345) < 2


def test_apply_copy_overwrites_existing(tmp_path: Path):
    src = tmp_path / "src.cbz"
    src.write_bytes(b"new content")
    dst = tmp_path / "dst.cbz"
    dst.write_bytes(b"old")

    apply_copy(src, dst)

    assert dst.read_bytes() == b"new content"
