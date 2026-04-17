from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class Candidate:
    path: str
    size: int
    mtime: float


def pick_winner(candidates: List[Candidate]) -> Candidate:
    """Pick the best candidate: bigger size wins; ties break by newer mtime, then alphabetical path."""
    if not candidates:
        raise ValueError("pick_winner requires at least one candidate")
    return sorted(candidates, key=lambda c: (-c.size, -c.mtime, c.path))[0]
