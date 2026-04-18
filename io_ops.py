import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Optional


# WinError 362: ERROR_CLOUD_FILE_PROVIDER_NOT_RUNNING — CopyFile2 hits the
# OneDrive cloud provider API even after the file is fully hydrated locally,
# and it can fail intermittently. The fallback below uses plain Python I/O
# (open/read/write) which bypasses CopyFile2 entirely.
_CLOUD_PROVIDER_NOT_RUNNING = 362


class Action(Enum):
    COPY = "copy"
    SKIP_IDENTICAL = "skip_identical"
    UPDATE_SIZE = "update_size"
    UPDATE_MTIME = "update_mtime"
    SKIP_KEPT = "skip_kept"


@dataclass(frozen=True)
class FileStat:
    size: int
    mtime: float


def decide_action(src: FileStat, dst: Optional[FileStat], tolerance: float) -> Action:
    if dst is None:
        return Action.COPY
    if src.size == dst.size and abs(src.mtime - dst.mtime) <= tolerance:
        return Action.SKIP_IDENTICAL
    if src.size > dst.size:
        return Action.UPDATE_SIZE
    if src.size == dst.size and src.mtime > dst.mtime + tolerance:
        return Action.UPDATE_MTIME
    return Action.SKIP_KEPT


def apply_copy(src: Path, dst: Path, max_retries: int = 3, backoff_seconds: float = 2.0) -> None:
    """Copy src to dst atomically: write to temp file, validate size, then rename.

    If every strategy fails, the temp file is deleted and dst is left untouched,
    so a partial 0-byte file never ends up at the destination path.
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".kvtmp")
    expected_size = src.stat().st_size

    try:
        _copy_with_strategies(src, tmp, max_retries, backoff_seconds)

        actual_size = tmp.stat().st_size
        if actual_size != expected_size:
            raise OSError(
                f"size mismatch after copy: got {actual_size} bytes, "
                f"expected {expected_size} bytes"
            )

        # Preserve mtime on tmp before the atomic rename.
        src_stat = src.stat()
        os.utime(tmp, ns=(src_stat.st_atime_ns, src_stat.st_mtime_ns))

        if dst.exists():
            dst.unlink()
        tmp.rename(dst)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def apply_move(src: Path, dst: Path) -> None:
    """Rename src to dst. Atomic on the same volume; never reads file content.

    Same-volume on Windows is a directory-entry rename — no CopyFile2, no
    OneDrive hydration, no byte-level I/O. Cross-volume renames raise OSError
    (errno 18); if you need cross-volume, use apply_copy instead.
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    os.replace(src, dst)


def _copy_with_strategies(src: Path, tmp: Path, max_retries: int, backoff_seconds: float) -> None:
    """Try shutil.copy2 (fast), then manual Python I/O, then cmd /c copy."""
    # Strategy 1: shutil.copy2 (fast path, uses CopyFile2 on Windows).
    last_error: Optional[OSError] = None
    for attempt in range(max_retries):
        try:
            if tmp.exists():
                tmp.unlink()
            shutil.copy2(src, tmp)
            return
        except OSError as e:
            last_error = e
            if getattr(e, "winerror", None) != _CLOUD_PROVIDER_NOT_RUNNING:
                break
            if attempt < max_retries - 1:
                time.sleep(backoff_seconds * (attempt + 1))

    # Strategy 2: plain Python open/read/write (bypasses CopyFile2).
    try:
        if tmp.exists():
            tmp.unlink()
        with open(src, "rb") as fsrc, open(tmp, "wb") as fdst:
            shutil.copyfileobj(fsrc, fdst, length=1024 * 1024)
        return
    except OSError as e:
        last_error = e

    # Strategy 3: shell copy via cmd /c (last resort for OneDrive edge cases).
    if tmp.exists():
        tmp.unlink()
    result = subprocess.run(
        ["cmd", "/c", "copy", "/Y", "/B", str(src), str(tmp)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise OSError(
            f"all copy strategies failed; last python error: {last_error}; "
            f"cmd copy exit {result.returncode}: {result.stdout.strip() or result.stderr.strip()}"
        )
