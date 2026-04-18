import os
import shutil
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
    dst.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(max_retries):
        try:
            shutil.copy2(src, dst)  # fast path; uses CopyFile2 on Windows
            return
        except OSError as e:
            if getattr(e, "winerror", None) != _CLOUD_PROVIDER_NOT_RUNNING:
                raise
            last_attempt = attempt == max_retries - 1
            if not last_attempt:
                time.sleep(backoff_seconds * (attempt + 1))
                continue
            # Fast path exhausted retries. Fall back to plain Python I/O,
            # which does not go through the Windows cloud-file API.
            _manual_copy(src, dst)
            return


def _manual_copy(src: Path, dst: Path) -> None:
    """Byte-for-byte copy using stdlib I/O, bypassing CopyFile2."""
    with open(src, "rb") as fsrc, open(dst, "wb") as fdst:
        shutil.copyfileobj(fsrc, fdst, length=1024 * 1024)
    st = os.stat(src)
    os.utime(dst, ns=(st.st_atime_ns, st.st_mtime_ns))
