from dataclasses import dataclass
from enum import Enum
from typing import Optional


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
