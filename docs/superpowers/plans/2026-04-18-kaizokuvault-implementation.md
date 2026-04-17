# KaizokuVault Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `KaizokuVault`, a Python CLI that consolidates Kaizoku-style manga downloads (`{scan}/{manga}/*.cbz`) into a Kavita-friendly library (`/consolidado/{manga} ({lang})/Chapter N.NN.cbz`) with duplicate resolution and idempotent re-runs.

**Architecture:** Stdlib-only Python. Small focused modules: `parser` (filename → ChapterInfo), `resolver` (pick best candidate), `io_ops` (idempotent copy decisions), `config` (`.env` loader), `consolidar` (orchestrator/CLI). TDD throughout.

**Tech Stack:** Python 3.11+ (stdlib), `pytest` for tests (dev-only).

**Spec:** [`docs/superpowers/specs/2026-04-18-kaizokuvault-design.md`](../specs/2026-04-18-kaizokuvault-design.md)

**Working directory:** `F:\DevProjects\KaizokuVault\`

---

## File Structure

```
KaizokuVault/
  .env                 # local config, gitignored
  .env.example         # template committed
  .gitignore
  README.md
  consolidar.py        # CLI entry, orchestrator (~120 LOC)
  parser.py            # filename parser (~40 LOC)
  resolver.py          # duplicate winner picker (~15 LOC)
  io_ops.py            # idempotent copy decisions + action (~60 LOC)
  config.py            # .env loader + scan/lang helpers (~50 LOC)
  tests/
    __init__.py
    test_parser.py
    test_resolver.py
    test_config.py
    test_io_ops.py
    test_integration.py
```

Each module has a single responsibility and no dependencies on siblings except through clean function calls (e.g. `consolidar.py` imports from the others, but `parser.py` has zero internal imports).

---

## Task 1: Project Scaffolding

**Files:**
- Create: `F:/DevProjects/KaizokuVault/.gitignore`
- Create: `F:/DevProjects/KaizokuVault/.env.example`
- Create: `F:/DevProjects/KaizokuVault/README.md`
- Create: `F:/DevProjects/KaizokuVault/tests/__init__.py`

- [ ] **Step 1: Initialize git repo**

```bash
cd F:/DevProjects/KaizokuVault
git init -b main
```

- [ ] **Step 2: Create `.gitignore`**

```gitignore
# Python
__pycache__/
*.pyc
.pytest_cache/
.venv/
venv/

# IDE
.vscode/
.idea/

# Project
.env
_kaizokuvault.log
tests/_tmp/
```

- [ ] **Step 3: Create `.env.example`**

```env
# Root where Kaizoku downloads live
SOURCE_ROOT=D:/OneDrive/AndroidBackupa/cph2305/downloads

# Where KaizokuVault writes the consolidated library (Kavita root)
TARGET_ROOT=D:/consolidado

# Scans to process. Separator is ";" because names contain spaces/parens.
SCANS=TuMangaOnline (ES)

# Tolerance in seconds when comparing mtimes (NTFS/OneDrive roundea)
MTIME_TOLERANCE=2
```

- [ ] **Step 4: Create `README.md` stub**

```markdown
# KaizokuVault

Consolidates Kaizoku.net manga downloads into a Kavita-friendly library.

## Setup

1. `cp .env.example .env` and edit paths.
2. `pip install -r requirements-dev.txt` (pytest for tests; runtime is stdlib-only).

## Usage

```bash
python consolidar.py           # copy new/updated chapters
python consolidar.py --dry-run # preview without writing
python consolidar.py --verbose # log every action
```

See `docs/superpowers/specs/2026-04-18-kaizokuvault-design.md` for the full design.
```

- [ ] **Step 5: Create `tests/__init__.py` (empty) and `requirements-dev.txt`**

`tests/__init__.py`: empty file.

`requirements-dev.txt`:
```
pytest>=7.0
```

- [ ] **Step 6: Verify pytest is installed**

Run:
```bash
python -m pip install pytest
python -m pytest --version
```
Expected: prints pytest version (>=7.0).

- [ ] **Step 7: Commit**

```bash
git add .gitignore .env.example README.md tests/__init__.py requirements-dev.txt
git commit -m "chore: scaffold KaizokuVault project"
```

---

## Task 2: Parser — Basic Match and Decimal Normalisation

**Files:**
- Create: `F:/DevProjects/KaizokuVault/parser.py`
- Create: `F:/DevProjects/KaizokuVault/tests/test_parser.py`

- [ ] **Step 1: Write failing test for basic case**

`tests/test_parser.py`:
```python
from parser import parse_cbz_name, ChapterInfo


def test_parses_basic_capitulo():
    result = parse_cbz_name("Last Heaven Fansub_Capítulo 22.00.cbz")
    assert result == ChapterInfo(num=22, dec="00", variant=None, title=None)


def test_parses_chapter_english():
    result = parse_cbz_name("SomeScan_Chapter 5.cbz")
    assert result == ChapterInfo(num=5, dec="00", variant=None, title=None)


def test_normalises_single_digit_decimal():
    result = parse_cbz_name("Scan_Capítulo 5.5.cbz")
    assert result == ChapterInfo(num=5, dec="50", variant=None, title=None)
```

- [ ] **Step 2: Run tests, verify they fail**

Run:
```bash
cd F:/DevProjects/KaizokuVault
python -m pytest tests/test_parser.py -v
```
Expected: FAIL with `ModuleNotFoundError: No module named 'parser'`.

- [ ] **Step 3: Implement minimal parser**

`parser.py`:
```python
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
    r"^(?P<scan_prefix>.+?)_"
    r"(?P<tipo>Capítulo|Capitulo|Chapter)\s+"
    r"(?P<num>\d+)(?:\.(?P<dec>\d+))?"
    r"(?:\s*_\s*(?P<title>.+?))?"
    r"(?:\((?P<variant>\d+)\))?"
    r"\.cbz$"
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
```

- [ ] **Step 4: Run tests, verify they pass**

Run:
```bash
python -m pytest tests/test_parser.py -v
```
Expected: 3 tests pass.

- [ ] **Step 5: Commit**

```bash
git add parser.py tests/test_parser.py
git commit -m "feat(parser): parse basic chapter filenames with decimal normalisation"
```

---

## Task 3: Parser — Variant, Title, and Non-matching

**Files:**
- Modify: `F:/DevProjects/KaizokuVault/tests/test_parser.py` (add tests)

- [ ] **Step 1: Add failing tests**

Append to `tests/test_parser.py`:
```python
def test_parses_variant_suffix():
    result = parse_cbz_name("samuraiscan_Capítulo 198.00(1).cbz")
    assert result == ChapterInfo(num=198, dec="00", variant=1, title=None)


def test_parses_chapter_title():
    result = parse_cbz_name("Bubacho_Capítulo 1.00 _ El Joven Maldito.cbz")
    assert result == ChapterInfo(num=1, dec="00", variant=None, title="El Joven Maldito")


def test_returns_none_for_unknown_pattern():
    assert parse_cbz_name("Not a chapter file.cbz") is None
    assert parse_cbz_name("RandomFile.txt") is None


def test_title_coexists_with_variant():
    result = parse_cbz_name("Scan_Capítulo 5.00 _ Título(2).cbz")
    assert result == ChapterInfo(num=5, dec="00", variant=2, title="Título")
```

- [ ] **Step 2: Run tests, observe results**

Run:
```bash
python -m pytest tests/test_parser.py -v
```
Expected: existing 3 pass; 4 new ones — variant and title should pass (regex already supports them), `test_returns_none_for_unknown_pattern` passes, `test_title_coexists_with_variant` should pass. Verify all 7 pass.

If any of these fail, the regex needs a small fix. The non-greedy `title` group followed by optional variant should already work; if the test fails, inspect the groups and adjust.

- [ ] **Step 3: Commit**

```bash
git add tests/test_parser.py
git commit -m "test(parser): cover variant, title, and unknown-pattern cases"
```

---

## Task 4: Resolver — Pick Winner from Duplicate Group

**Files:**
- Create: `F:/DevProjects/KaizokuVault/resolver.py`
- Create: `F:/DevProjects/KaizokuVault/tests/test_resolver.py`

- [ ] **Step 1: Write failing tests**

`tests/test_resolver.py`:
```python
from resolver import pick_winner, Candidate


def test_bigger_size_wins():
    a = Candidate(path="a.cbz", size=35_000_000, mtime=100.0)
    b = Candidate(path="b.cbz", size=42_000_000, mtime=100.0)
    assert pick_winner([a, b]) is b


def test_newer_mtime_tiebreaks_when_size_equal():
    a = Candidate(path="a.cbz", size=40_000_000, mtime=100.0)
    b = Candidate(path="b.cbz", size=40_000_000, mtime=200.0)
    assert pick_winner([a, b]) is b


def test_alphabetical_path_tiebreaks_when_size_and_mtime_equal():
    a = Candidate(path="a.cbz", size=40_000_000, mtime=100.0)
    b = Candidate(path="b.cbz", size=40_000_000, mtime=100.0)
    assert pick_winner([b, a]) is a  # "a.cbz" < "b.cbz"


def test_single_candidate_passes_through():
    a = Candidate(path="a.cbz", size=10, mtime=1.0)
    assert pick_winner([a]) is a
```

- [ ] **Step 2: Run tests, verify they fail**

Run:
```bash
python -m pytest tests/test_resolver.py -v
```
Expected: FAIL (`ModuleNotFoundError: No module named 'resolver'`).

- [ ] **Step 3: Implement resolver**

`resolver.py`:
```python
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
```

- [ ] **Step 4: Run tests, verify they pass**

Run:
```bash
python -m pytest tests/test_resolver.py -v
```
Expected: 4 tests pass.

- [ ] **Step 5: Commit**

```bash
git add resolver.py tests/test_resolver.py
git commit -m "feat(resolver): pick winner by size, mtime, then alphabetical"
```

---

## Task 5: Config — `.env` Loader, Language Detection, Sanitisation

**Files:**
- Create: `F:/DevProjects/KaizokuVault/config.py`
- Create: `F:/DevProjects/KaizokuVault/tests/test_config.py`

- [ ] **Step 1: Write failing tests**

`tests/test_config.py`:
```python
from pathlib import Path
from config import load_env, detect_language, sanitize_folder_name


def test_loads_basic_env(tmp_path: Path):
    env = tmp_path / ".env"
    env.write_text(
        "SOURCE_ROOT=D:/src\n"
        "TARGET_ROOT=D:/dst\n"
        "SCANS=TuMangaOnline (ES);LectorManga (ES)\n"
        "MTIME_TOLERANCE=2\n",
        encoding="utf-8",
    )
    cfg = load_env(env)
    assert cfg["SOURCE_ROOT"] == "D:/src"
    assert cfg["TARGET_ROOT"] == "D:/dst"
    assert cfg["SCANS"] == ["TuMangaOnline (ES)", "LectorManga (ES)"]
    assert cfg["MTIME_TOLERANCE"] == 2


def test_ignores_comments_and_blank_lines(tmp_path: Path):
    env = tmp_path / ".env"
    env.write_text(
        "# comment\n"
        "\n"
        "SOURCE_ROOT=D:/src\n"
        "# another comment\n"
        "TARGET_ROOT=D:/dst\n"
        "SCANS=A\n"
        "MTIME_TOLERANCE=2\n",
        encoding="utf-8",
    )
    cfg = load_env(env)
    assert cfg["SOURCE_ROOT"] == "D:/src"


def test_detects_language_from_scan_name():
    assert detect_language("TuMangaOnline (ES)") == "es"
    assert detect_language("1st Kiss (EN)") == "en"
    assert detect_language("NHentai (ALL)") == "all"
    assert detect_language("RandomScan") == "unk"
    assert detect_language("Weird (XX)") == "unk"


def test_sanitizes_windows_reserved_chars():
    assert sanitize_folder_name('Manga:Name<>"|?*') == "MangaName"
    assert sanitize_folder_name("Normal Title") == "Normal Title"
    assert sanitize_folder_name("Has/Slash\\Back") == "HasSlashBack"
```

- [ ] **Step 2: Run tests, verify they fail**

Run:
```bash
python -m pytest tests/test_config.py -v
```
Expected: FAIL (`ModuleNotFoundError: No module named 'config'`).

- [ ] **Step 3: Implement `config.py`**

`config.py`:
```python
import re
from pathlib import Path
from typing import Dict, Any


_LANG_PATTERN = re.compile(r"\((ES|EN|ALL)\)\s*$", re.IGNORECASE)
_FORBIDDEN = re.compile(r'[<>:"/\\|?*]')


def load_env(env_path: Path) -> Dict[str, Any]:
    raw: Dict[str, str] = {}
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        raw[key.strip()] = value.strip()

    scans = [s.strip() for s in raw.get("SCANS", "").split(";") if s.strip()]
    tolerance = int(raw.get("MTIME_TOLERANCE", "2"))

    return {
        "SOURCE_ROOT": raw["SOURCE_ROOT"],
        "TARGET_ROOT": raw["TARGET_ROOT"],
        "SCANS": scans,
        "MTIME_TOLERANCE": tolerance,
    }


def detect_language(scan_folder_name: str) -> str:
    m = _LANG_PATTERN.search(scan_folder_name)
    if not m:
        return "unk"
    return m.group(1).lower()


def sanitize_folder_name(name: str) -> str:
    return _FORBIDDEN.sub("", name)
```

- [ ] **Step 4: Run tests, verify they pass**

Run:
```bash
python -m pytest tests/test_config.py -v
```
Expected: 4 tests pass.

- [ ] **Step 5: Commit**

```bash
git add config.py tests/test_config.py
git commit -m "feat(config): .env loader, language detection, folder sanitisation"
```

---

## Task 6: io_ops — Decision Logic (Pure)

**Files:**
- Create: `F:/DevProjects/KaizokuVault/io_ops.py`
- Create: `F:/DevProjects/KaizokuVault/tests/test_io_ops.py`

- [ ] **Step 1: Write failing tests**

`tests/test_io_ops.py`:
```python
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
```

- [ ] **Step 2: Run tests, verify they fail**

Run:
```bash
python -m pytest tests/test_io_ops.py -v
```
Expected: FAIL (`ModuleNotFoundError: No module named 'io_ops'`).

- [ ] **Step 3: Implement `io_ops.py` (decision part only)**

`io_ops.py`:
```python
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
```

- [ ] **Step 4: Run tests, verify they pass**

Run:
```bash
python -m pytest tests/test_io_ops.py -v
```
Expected: 5 tests pass.

- [ ] **Step 5: Commit**

```bash
git add io_ops.py tests/test_io_ops.py
git commit -m "feat(io_ops): pure action decision logic with mtime tolerance"
```

---

## Task 7: io_ops — Apply Action (File I/O)

**Files:**
- Modify: `F:/DevProjects/KaizokuVault/io_ops.py`
- Modify: `F:/DevProjects/KaizokuVault/tests/test_io_ops.py`

- [ ] **Step 1: Add failing integration test**

Append to `tests/test_io_ops.py`:
```python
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
```

- [ ] **Step 2: Run tests, verify the new ones fail**

Run:
```bash
python -m pytest tests/test_io_ops.py -v
```
Expected: the 5 earlier tests pass; new 2 fail (`ImportError: cannot import name 'apply_copy'`).

- [ ] **Step 3: Implement `apply_copy`**

Append to `io_ops.py`:
```python
import shutil
from pathlib import Path


def apply_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)  # copy2 preserves mtime
```

- [ ] **Step 4: Run tests, verify all pass**

Run:
```bash
python -m pytest tests/test_io_ops.py -v
```
Expected: 7 tests pass.

- [ ] **Step 5: Commit**

```bash
git add io_ops.py tests/test_io_ops.py
git commit -m "feat(io_ops): apply_copy with parent creation and mtime preservation"
```

---

## Task 8: Orchestrator — Collect and Group Candidates

**Files:**
- Create: `F:/DevProjects/KaizokuVault/consolidar.py`
- Create: `F:/DevProjects/KaizokuVault/tests/test_integration.py`

- [ ] **Step 1: Write failing integration test**

`tests/test_integration.py`:
```python
from pathlib import Path
from consolidar import collect_manga_groups


def _make_cbz(path: Path, size: int = 100, mtime: float = 1000.0):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x00" * size)
    import os
    os.utime(path, (mtime, mtime))


def test_collect_groups_by_manga_and_chapter(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    manga_a = scan_root / "Akatsuki no Yona"
    _make_cbz(manga_a / "Last Heaven_Capítulo 22.00.cbz", size=1000, mtime=100)
    _make_cbz(manga_a / "Last Heaven_Capítulo 22.00(1).cbz", size=2000, mtime=200)
    _make_cbz(manga_a / "Last Heaven_Capítulo 23.00.cbz", size=1500, mtime=300)
    _make_cbz(manga_a / "random_image.jpg", size=50, mtime=100)  # must be ignored

    manga_b = scan_root / "Inuyasha"
    _make_cbz(manga_b / "scan_Capítulo 198.00.cbz", size=500, mtime=100)
    _make_cbz(manga_b / "Not a chapter.cbz", size=50, mtime=100)  # unparseable

    groups = collect_manga_groups(scan_root)

    # Expect: {"Akatsuki no Yona": {(22,"00"): [2 candidates], (23,"00"): [1]},
    #         "Inuyasha": {(198,"00"): [1]}}
    assert set(groups.keys()) == {"Akatsuki no Yona", "Inuyasha"}
    assert set(groups["Akatsuki no Yona"].keys()) == {(22, "00"), (23, "00")}
    assert len(groups["Akatsuki no Yona"][(22, "00")]) == 2
    assert len(groups["Inuyasha"][(198, "00")]) == 1
```

- [ ] **Step 2: Run test, verify it fails**

Run:
```bash
python -m pytest tests/test_integration.py -v
```
Expected: FAIL (`ModuleNotFoundError: No module named 'consolidar'`).

- [ ] **Step 3: Implement `collect_manga_groups`**

`consolidar.py`:
```python
from pathlib import Path
from typing import Dict, List, Tuple

from parser import parse_cbz_name
from resolver import Candidate


def collect_manga_groups(scan_root: Path) -> Dict[str, Dict[Tuple[int, str], List[Candidate]]]:
    """Walk scan_root/{manga}/*.cbz, parse names, group by (num, dec).

    Unparseable .cbz files are silently skipped here; the caller can log them via
    a separate walker if detailed warnings are needed.
    """
    groups: Dict[str, Dict[Tuple[int, str], List[Candidate]]] = {}
    if not scan_root.is_dir():
        return groups

    for manga_dir in sorted(scan_root.iterdir()):
        if not manga_dir.is_dir():
            continue
        manga_groups: Dict[Tuple[int, str], List[Candidate]] = {}
        for entry in sorted(manga_dir.iterdir()):
            if not entry.is_file() or entry.suffix.lower() != ".cbz":
                continue
            info = parse_cbz_name(entry.name)
            if info is None:
                continue
            stat = entry.stat()
            key = (info.num, info.dec)
            manga_groups.setdefault(key, []).append(
                Candidate(path=str(entry), size=stat.st_size, mtime=stat.st_mtime)
            )
        if manga_groups:
            groups[manga_dir.name] = manga_groups
    return groups
```

- [ ] **Step 4: Run test, verify it passes**

Run:
```bash
python -m pytest tests/test_integration.py -v
```
Expected: 1 test passes.

- [ ] **Step 5: Commit**

```bash
git add consolidar.py tests/test_integration.py
git commit -m "feat(consolidar): collect and group .cbz candidates per manga"
```

---

## Task 9: Orchestrator — Consolidate a Scan (dry-run)

**Files:**
- Modify: `F:/DevProjects/KaizokuVault/consolidar.py`
- Modify: `F:/DevProjects/KaizokuVault/tests/test_integration.py`

- [ ] **Step 1: Add failing test**

Append to `tests/test_integration.py`:
```python
from consolidar import consolidate_scan


def test_dry_run_does_not_write(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    _make_cbz(scan_root / "Manga A" / "scan_Capítulo 1.00.cbz", size=1000, mtime=100)
    target = tmp_path / "consolidado"

    report = consolidate_scan(scan_root, target, tolerance=2, dry_run=True)

    assert not target.exists()  # dry-run writes nothing
    assert report["added"] == 1
    assert report["updated"] == 0
    assert report["skipped"] == 0
    assert report["warnings"] == 0
```

- [ ] **Step 2: Run test, verify it fails**

Run:
```bash
python -m pytest tests/test_integration.py::test_dry_run_does_not_write -v
```
Expected: FAIL (`ImportError: cannot import name 'consolidate_scan'`).

- [ ] **Step 3: Implement `consolidate_scan`**

Append to `consolidar.py`:
```python
from typing import Optional
from dataclasses import dataclass

from config import detect_language, sanitize_folder_name
from io_ops import FileStat, Action, decide_action, apply_copy
from resolver import pick_winner


@dataclass
class ScanReport:
    added: int = 0
    updated: int = 0
    skipped: int = 0
    warnings: int = 0


def consolidate_scan(
    scan_root: Path,
    target_root: Path,
    tolerance: float,
    dry_run: bool = False,
    log_line=lambda s: None,
) -> dict:
    """Process one scan root, copying winners into target_root/{manga} ({lang})/Chapter N.NN.cbz.

    Returns a report dict with counters.
    """
    lang = detect_language(scan_root.name)
    report = ScanReport()

    # Count unparseable files as warnings by re-walking (cheap).
    for manga_dir in scan_root.iterdir() if scan_root.is_dir() else []:
        if not manga_dir.is_dir():
            continue
        for entry in manga_dir.iterdir():
            if entry.is_file() and entry.suffix.lower() == ".cbz":
                if parse_cbz_name(entry.name) is None:
                    report.warnings += 1
                    log_line(f"[warn]   unknown pattern: \"{entry.name}\"")

    groups = collect_manga_groups(scan_root)
    for manga_title, chapters in groups.items():
        safe_title = sanitize_folder_name(manga_title)
        dest_dir = target_root / f"{safe_title} ({lang})"

        for (num, dec), candidates in chapters.items():
            winner = pick_winner(candidates)
            src_path = Path(winner.path)
            src_stat = FileStat(size=winner.size, mtime=winner.mtime)

            dest_path = dest_dir / f"Chapter {num}.{dec}.cbz"
            dst_stat: Optional[FileStat] = None
            if dest_path.exists():
                s = dest_path.stat()
                dst_stat = FileStat(size=s.st_size, mtime=s.st_mtime)

            action = decide_action(src_stat, dst_stat, tolerance)
            rel = dest_path.relative_to(target_root) if target_root in dest_path.parents else dest_path

            if action is Action.COPY:
                report.added += 1
                log_line(f"[add]    {rel}")
                if not dry_run:
                    apply_copy(src_path, dest_path)
            elif action in (Action.UPDATE_SIZE, Action.UPDATE_MTIME):
                report.updated += 1
                reason = "size" if action is Action.UPDATE_SIZE else "mtime"
                log_line(f"[update] {rel} (reason={reason})")
                if not dry_run:
                    apply_copy(src_path, dest_path)
            else:
                report.skipped += 1
                log_line(f"[skip]   {rel}")

    return {
        "added": report.added,
        "updated": report.updated,
        "skipped": report.skipped,
        "warnings": report.warnings,
    }
```

- [ ] **Step 4: Run tests, verify they pass**

Run:
```bash
python -m pytest tests/test_integration.py -v
```
Expected: 2 tests pass.

- [ ] **Step 5: Commit**

```bash
git add consolidar.py tests/test_integration.py
git commit -m "feat(consolidar): consolidate_scan with dry-run support"
```

---

## Task 10: Orchestrator — Live Run and Idempotency

**Files:**
- Modify: `F:/DevProjects/KaizokuVault/tests/test_integration.py`

- [ ] **Step 1: Add failing tests**

Append to `tests/test_integration.py`:
```python
def test_live_run_copies_files(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    _make_cbz(scan_root / "Akatsuki no Yona" / "Last Heaven_Capítulo 22.00.cbz", size=1000, mtime=100)
    _make_cbz(scan_root / "Akatsuki no Yona" / "Last Heaven_Capítulo 22.00(1).cbz", size=2000, mtime=200)  # winner
    target = tmp_path / "consolidado"

    report = consolidate_scan(scan_root, target, tolerance=2, dry_run=False)

    dest = target / "Akatsuki no Yona (es)" / "Chapter 22.00.cbz"
    assert dest.exists()
    assert dest.stat().st_size == 2000  # winner is the bigger one
    assert report["added"] == 1


def test_second_run_is_idempotent(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    _make_cbz(scan_root / "Inuyasha" / "scan_Capítulo 1.00.cbz", size=500, mtime=1000)
    target = tmp_path / "consolidado"

    first = consolidate_scan(scan_root, target, tolerance=2, dry_run=False)
    assert first["added"] == 1

    second = consolidate_scan(scan_root, target, tolerance=2, dry_run=False)
    assert second["added"] == 0
    assert second["updated"] == 0
    assert second["skipped"] == 1


def test_source_grows_triggers_update(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    src_file = scan_root / "Inuyasha" / "scan_Capítulo 1.00.cbz"
    _make_cbz(src_file, size=500, mtime=1000)
    target = tmp_path / "consolidado"

    consolidate_scan(scan_root, target, tolerance=2, dry_run=False)

    # Source grows (bigger = better rip)
    _make_cbz(src_file, size=800, mtime=2000)

    report = consolidate_scan(scan_root, target, tolerance=2, dry_run=False)
    assert report["updated"] == 1
    assert (target / "Inuyasha (es)" / "Chapter 1.00.cbz").stat().st_size == 800
```

- [ ] **Step 2: Run tests, verify they pass**

Run:
```bash
python -m pytest tests/test_integration.py -v
```
Expected: all 5 integration tests pass. `apply_copy` already preserves mtime, so idempotency should work.

If idempotency fails, debug: print `src_stat` and `dst_stat` and confirm mtime is preserved within tolerance.

- [ ] **Step 3: Commit**

```bash
git add tests/test_integration.py
git commit -m "test(consolidar): live copy, idempotency, and source-grows update"
```

---

## Task 11: File Logging

**Files:**
- Modify: `F:/DevProjects/KaizokuVault/consolidar.py`
- Modify: `F:/DevProjects/KaizokuVault/tests/test_integration.py`

- [ ] **Step 1: Add failing test**

Append to `tests/test_integration.py`:
```python
def test_log_file_contains_actions(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    _make_cbz(scan_root / "Inuyasha" / "scan_Capítulo 1.00.cbz", size=500, mtime=1000)
    target = tmp_path / "consolidado"

    from consolidar import run_with_logging
    run_with_logging([scan_root], target, tolerance=2, dry_run=False, verbose=False)

    log_file = target / "_kaizokuvault.log"
    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "[add]" in content
    assert "Inuyasha (es)" in content
```

- [ ] **Step 2: Run test, verify it fails**

Run:
```bash
python -m pytest tests/test_integration.py::test_log_file_contains_actions -v
```
Expected: FAIL (`ImportError: cannot import name 'run_with_logging'`).

- [ ] **Step 3: Implement `run_with_logging`**

Append to `consolidar.py`:
```python
import datetime
import sys
from typing import List


def run_with_logging(
    scan_roots: List[Path],
    target_root: Path,
    tolerance: float,
    dry_run: bool,
    verbose: bool,
) -> dict:
    """Orchestrate multiple scans with file + stdout logging, return aggregate report."""
    target_root.mkdir(parents=True, exist_ok=True)
    log_path = target_root / "_kaizokuvault.log"

    totals = {"added": 0, "updated": 0, "skipped": 0, "warnings": 0}

    with log_path.open("a", encoding="utf-8") as log_fh:
        def write(s: str):
            ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            line = f"{ts} {s}"
            log_fh.write(line + "\n")
            if verbose:
                print(line)

        for scan_root in scan_roots:
            write(f"[scan]   {scan_root.name} → {target_root}")
            report = consolidate_scan(scan_root, target_root, tolerance, dry_run, log_line=write)
            for k in totals:
                totals[k] += report[k]
            print(
                f"{scan_root.name}: "
                f"{report['added']} added, "
                f"{report['updated']} updated, "
                f"{report['skipped']} skipped, "
                f"{report['warnings']} warnings"
            )

    return totals
```

- [ ] **Step 4: Run tests, verify they pass**

Run:
```bash
python -m pytest tests/test_integration.py -v
```
Expected: all 6 integration tests pass.

- [ ] **Step 5: Commit**

```bash
git add consolidar.py tests/test_integration.py
git commit -m "feat(consolidar): file logging with timestamps and aggregate summary"
```

---

## Task 12: CLI Entry Point

**Files:**
- Modify: `F:/DevProjects/KaizokuVault/consolidar.py`

- [ ] **Step 1: Add `main()` with argparse**

Append to `consolidar.py`:
```python
import argparse


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="consolidar",
        description="Consolidate Kaizoku manga downloads into a Kavita-friendly library.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print actions but do not write.")
    parser.add_argument("--verbose", action="store_true", help="Print every action to stdout.")
    parser.add_argument("--env", default=".env", help="Path to .env file (default: ./.env)")
    args = parser.parse_args(argv)

    from config import load_env
    cfg = load_env(Path(args.env))

    source_root = Path(cfg["SOURCE_ROOT"])
    target_root = Path(cfg["TARGET_ROOT"])
    tolerance = cfg["MTIME_TOLERANCE"]
    scans = cfg["SCANS"]

    scan_roots = [source_root / s for s in scans]

    for sr in scan_roots:
        if not sr.is_dir():
            print(f"warning: scan folder not found: {sr}", file=sys.stderr)

    totals = run_with_logging(scan_roots, target_root, tolerance, args.dry_run, args.verbose)

    print("---")
    print(
        f"TOTAL: {totals['added']} added, {totals['updated']} updated, "
        f"{totals['skipped']} skipped, {totals['warnings']} warnings"
    )
    if args.dry_run:
        print("(dry-run: no files were written)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: Smoke-test the CLI**

Create a tiny fake environment on disk:
```bash
mkdir -p /tmp/kv_smoke/src/"Fake (ES)"/Manga
python -c "open('/tmp/kv_smoke/src/Fake (ES)/Manga/scan_Capítulo 1.00.cbz','wb').write(b'\x00'*100)"
```

Create `/tmp/kv_smoke/.env`:
```env
SOURCE_ROOT=/tmp/kv_smoke/src
TARGET_ROOT=/tmp/kv_smoke/dst
SCANS=Fake (ES)
MTIME_TOLERANCE=2
```

Run:
```bash
cd F:/DevProjects/KaizokuVault
python consolidar.py --env /tmp/kv_smoke/.env --dry-run --verbose
```
Expected: prints `[add]` line for `Manga (es)/Chapter 1.00.cbz` and `TOTAL: 1 added, ...`.

Then without `--dry-run`:
```bash
python consolidar.py --env /tmp/kv_smoke/.env --verbose
ls /tmp/kv_smoke/dst/"Manga (es)"/
```
Expected: file `Chapter 1.00.cbz` exists.

- [ ] **Step 3: Clean up smoke test**

```bash
rm -rf /tmp/kv_smoke
```

- [ ] **Step 4: Run full test suite**

Run:
```bash
python -m pytest -v
```
Expected: all tests pass (parser: 7, resolver: 4, config: 4, io_ops: 7, integration: 6 → 28 total).

- [ ] **Step 5: Commit**

```bash
git add consolidar.py
git commit -m "feat(cli): argparse entry point with --dry-run and --verbose"
```

---

## Task 13: Finalise README and `.env.example`

**Files:**
- Modify: `F:/DevProjects/KaizokuVault/README.md`
- Verify: `F:/DevProjects/KaizokuVault/.env.example`

- [ ] **Step 1: Expand README**

Replace `README.md` with:
````markdown
# KaizokuVault

Consolidates Kaizoku.net manga downloads into a Kavita-friendly library.

## What it does

Walks each configured scan folder (e.g. `TuMangaOnline (ES)/`), picks the best copy of each chapter (bigger file wins; ties broken by newer mtime), and copies the winners into `{TARGET_ROOT}/{Manga} ({lang})/Chapter N.NN.cbz`. Safe to re-run.

## Setup

```bash
git clone <repo> KaizokuVault && cd KaizokuVault
cp .env.example .env
# edit .env to point at your paths
python -m pip install -r requirements-dev.txt  # pytest only; runtime is stdlib
```

## Usage

```bash
python consolidar.py                  # copy new/updated chapters
python consolidar.py --dry-run        # preview without writing
python consolidar.py --verbose        # log every action to stdout
python consolidar.py --env other.env  # use a different config
```

A log of every action is appended to `{TARGET_ROOT}/_kaizokuvault.log`.

## Configuration

See `.env.example`. Key: `SCANS` is `;`-separated because names contain spaces and parentheses.

```env
SCANS=TuMangaOnline (ES);LectorManga (ES);1st Kiss (EN)
```

Language is auto-detected from the `(ES)`, `(EN)`, `(ALL)` suffix on the scan folder and appended to the series folder name (`Akatsuki no Yona (es)`), which Kavita treats as separate series.

## Tests

```bash
python -m pytest -v
```

## Design

Full design: [`docs/superpowers/specs/2026-04-18-kaizokuvault-design.md`](docs/superpowers/specs/2026-04-18-kaizokuvault-design.md).

## Caveats

- First run against an OneDrive-synced source may be slow, as placeholders need to hydrate (download). Subsequent runs are fast.
- The script never deletes from the destination. If a chapter disappears from the source, the consolidated copy stays. A `--prune` flag may be added later.
````

- [ ] **Step 2: Verify `.env.example` matches current expectations**

Open `.env.example` and confirm it has the four keys (`SOURCE_ROOT`, `TARGET_ROOT`, `SCANS`, `MTIME_TOLERANCE`) and clear comments. Already created in Task 1 — no change needed unless a key drifted.

- [ ] **Step 3: Final test run**

Run:
```bash
python -m pytest -v
```
Expected: all 28 tests pass.

- [ ] **Step 4: Commit**

```bash
git add README.md
git commit -m "docs: expand README with usage, configuration, and caveats"
```

---

## Post-Implementation Check

After all tasks are complete, verify:

- [ ] `python -m pytest -v` → all tests pass.
- [ ] `python consolidar.py --dry-run` against the real `.env` → no files written, plausible summary.
- [ ] Real run `python consolidar.py` → files appear under `D:/consolidado/*.es/`, log file populated.
- [ ] Second `python consolidar.py` → zero `added`/`updated`, everything `skipped`.
- [ ] Point Kavita at `D:/consolidado/` and verify series appear correctly (manual).

---

## Self-Review Checklist

- Spec coverage: each section of the design spec has a corresponding task. ✓
- No placeholders: every code step shows complete code. ✓
- Type consistency: `ChapterInfo`, `Candidate`, `FileStat`, `Action` names match across tasks. ✓
- Windows paths: forward-slash style used throughout; `shutil.copy2` handles native Windows paths. ✓
- Idempotency verified by explicit test (Task 10). ✓
- OneDrive placeholder caveat documented in README (Task 13). ✓
