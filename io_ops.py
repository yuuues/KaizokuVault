import shutil
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Optional


# WinError 362: ERROR_CLOUD_FILE_PROVIDER_NOT_RUNNING — OneDrive placeholder
# can't be hydrated because the cloud provider isn't responding. Transient.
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
            shutil.copy2(src, dst)  # copy2 preserves mtime
            return
        except OSError as e:
            last_attempt = attempt == max_retries - 1
            if getattr(e, "winerror", None) == _CLOUD_PROVIDER_NOT_RUNNING and not last_attempt:
                time.sleep(backoff_seconds * (attempt + 1))
                continue
            raise
