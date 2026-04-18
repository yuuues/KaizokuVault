import re
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ChapterInfo:
    num: int
    dec: str  # always 2 chars, e.g. "00", "50", "05"
    variant: Optional[int]
    title: Optional[str]


_PATTERN = re.compile(
    r"^(?:(?P<scan_prefix>.*?)_)?"
    r"(?:(?P<tipo>Capítulo|Capitulo|Chapter)\s+)?"
    r"(?P<num>\d+)(?:\.(?P<dec>\d+))?"
    r"(?:[\s_]+(?P<title>.+?))?"
    r"(?:\((?P<variant>\d+)\))?"
    r"\.cbz$",
    re.IGNORECASE,
)


def _normalise_dec(raw: Optional[str]) -> str:
    if raw is None or raw == "":
        return "00"
    if len(raw) == 1:
        return raw + "0"
    return raw[:2]


def parse_cbz_name(name: str) -> Optional[ChapterInfo]:
    m = _PATTERN.match(name)
    if not m:
        return None
    return ChapterInfo(
        num=int(m.group("num")),
        dec=_normalise_dec(m.group("dec")),
        variant=int(m.group("variant")) if m.group("variant") else None,
        title=m.group("title"),
    )
