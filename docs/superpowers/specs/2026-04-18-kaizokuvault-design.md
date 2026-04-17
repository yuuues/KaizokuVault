# KaizokuVault — Design Spec

**Date:** 2026-04-18
**Status:** Approved for implementation planning

## Purpose

Consolidate manga chapters downloaded by Kaizoku.net (and, later, a personal folder) into a single Kavita-friendly library.

Kaizoku organises downloads as `{SOURCE_ROOT}/{scan}/{manga}/{scanPrefix}_{Capítulo|Chapter} N.NN[ _ Titulo][(N)].cbz`. Kavita expects one folder per series under a library root. KaizokuVault bridges the two by copying `.cbz` files into a flat per-series layout, resolving duplicates and preserving idempotency across runs.

## Non-Goals

- Modifying the original Kaizoku folders (read-only source).
- Rewriting or injecting `ComicInfo.xml` inside each `.cbz` (would break idempotent size/mtime comparison and is unnecessary — Kavita parses chapter numbers from filenames and users can filter by folder-name language suffix).
- Deduplicating manga whose folder titles differ between scans (e.g. `Akatsuki no Yona` vs `Yona of the Dawn`) — treated as distinct series by design.
- Pruning destination chapters that no longer exist in source (may be added later as `--prune`).
- Automating Kavita library creation or refresh.

## High-Level Flow

1. Load configuration from `.env` (source root, target root, list of scans, mtime tolerance).
2. For each configured scan folder:
   - Derive language from folder suffix: `(ES)→es`, `(EN)→en`, `(ALL)→all`; otherwise `unk` with a warning.
   - Walk each manga subfolder.
3. For each manga:
   - Collect every `.cbz` (ignore images, `.zip`, `.rar`, other extensions).
   - Parse filenames into `{num, dec, variant, title?}`; skip + warn on non-matching.
   - Group by `(num, dec)`; pick the winner per group.
4. For each winner:
   - Compute destination `{TARGET_ROOT}/{manga} ({lang})/Chapter {num}.{dec:02d}.cbz`.
   - Apply idempotent copy/skip/overwrite logic.
5. Write per-action log to `{TARGET_ROOT}/_kaizokuvault.log` and print summary to stdout.

## Components

### `consolidar.py` (entry point)
Argument parsing (`--dry-run`, `--verbose`), config loading, top-level orchestration, summary printing.

### `parser.py`
Single function: `parse_cbz_name(name: str) -> ChapterInfo | None`.

Regex:
```
^(?P<scan_prefix>.+?)_
 (?P<tipo>Capítulo|Capitulo|Chapter)\s+
 (?P<num>\d+)(?:\.(?P<dec>\d+))?
 (?:\s*_\s*(?P<title>.+?))?
 (?:\((?P<variant>\d+)\))?
 \.cbz$
```

Normalisation:
- `dec` → zero-padded to 2 digits (`"" → "00"`, `"5" → "50"`).
- Output filename is always `Chapter {num}.{dec}.cbz` (English, no title).

Returns `None` for files that don't match; caller logs a `[warn]`.

### `resolver.py`
Given a list of candidates `[(path, size, mtime), ...]` for the same `(manga, num, dec)`:
1. Sort by `(-size, -mtime, path)` — descending size, then descending mtime, then alphabetical for determinism.
2. First element wins.

### `io_ops.py`
Given `(source_path, dest_path, mtime_tolerance)`:
- If dest missing → `COPY` (record `[add]`).
- If dest exists and `size_equal and |mtime_diff| ≤ tolerance` → `SKIP` (record `[skip identical]`).
- Else if `source.size > dest.size` → `OVERWRITE` (record `[update +size]`).
- Else if `source.size == dest.size and source.mtime > dest.mtime + tolerance` → `OVERWRITE` (record `[update +mtime]`).
- Else → `SKIP` (record `[skip kept]`).

Copy preserves mtime via `shutil.copy2`.

### `config.py`
Minimal `.env` loader (stdlib only). Parses `KEY=VALUE` lines, strips comments, splits `SCANS` on `;`.

### `sanitize.py` (or inline helper)
Strip Windows-reserved chars `<>:"/\|?*` from manga folder names before forming destination path. Current Kaizoku output appears clean, but defensive for future scans.

## Configuration (`.env`)

```env
SOURCE_ROOT=D:/OneDrive/AndroidBackupa/cph2305/downloads
TARGET_ROOT=D:/consolidado
SCANS=TuMangaOnline (ES)
MTIME_TOLERANCE=2
```

`SCANS` separator is `;` (semicolon) because scan names contain spaces and parentheses; newline-separated values would require multi-line parsing. Example expanded:
```env
SCANS=TuMangaOnline (ES);LectorManga (ES);1st Kiss (EN);NHentai (ALL)
```

## Output Layout

```
D:/consolidado/
  Akatsuki no Yona (es)/
    Chapter 1.00.cbz
    Chapter 22.00.cbz
  Inuyasha (es)/
    Chapter 198.00.cbz
  _kaizokuvault.log
```

Kavita points at `D:/consolidado/` as a single library. The language suffix in the folder lets Kavita (and the user) distinguish series per language, even though metadata is not injected.

## Duplicate Resolution

### Intra-scan (e.g. `Capítulo 198.00.cbz` and `Capítulo 198.00(1).cbz`)

Both have the same `(num, dec)`. The resolver picks the bigger file; ties broken by newer mtime; further ties broken alphabetically. Example:
```
[dup] Inuyasha (es)/Chapter 198.00: 2 candidates
      ✓ samuraiscan_Capítulo 198.00(1).cbz (42 MB, 2024-12-03)
      ✗ samuraiscan_Capítulo 198.00.cbz    (35 MB, 2024-12-01)
```

### Cross-scan (future, when multiple scans are configured)

If the **same manga title** is downloaded from multiple scans of the **same language** (e.g. `Akatsuki no Yona` in both `LectorManga (ES)` and `TuMangaOnline (ES)`), candidates from both are merged into the same group and resolved identically.

Different languages never conflict because they resolve to different destination folders (`Akatsuki no Yona (es)` vs `Akatsuki no Yona (en)`).

## Idempotency

Running the script repeatedly is safe and expected. The `io_ops` table above guarantees:
- No work when nothing changed.
- Updates only when the source is objectively better (larger or newer with same size).
- Orphans in destination (chapters that disappear from source) are preserved — never auto-deleted.

`mtime_tolerance` of 2 seconds absorbs filesystem rounding on NTFS/OneDrive, preventing infinite overwrite loops on "identical" files whose stored mtimes differ by a fraction of a second.

## Logging

### Stdout (always)
Per-scan summary at the end:
```
TuMangaOnline (ES) → consolidado/ (es)
  58 mangas processed
  1,247 chapters added
     23 chapters updated
     12 chapters skipped (destination already optimal)
      4 files skipped (unknown pattern, see log)
```

### File log `{TARGET_ROOT}/_kaizokuvault.log` (append-only)
One line per action:
```
2026-04-18 10:23:15 [add]    Akatsuki no Yona (es)/Chapter 22.00.cbz  (2.5 MB)
2026-04-18 10:23:16 [update] Inuyasha (es)/Chapter 198.00.cbz  (35→42 MB, reason=size)
2026-04-18 10:23:16 [skip]   Inuyasha (es)/Chapter 199.00.cbz  (identical)
2026-04-18 10:23:17 [warn]   unknown pattern: "Some_Weird_File.cbz"
```

### `--verbose`
Every action is also printed to stdout during execution.

## CLI

```
python consolidar.py [--dry-run] [--verbose]
```

- `--dry-run`: run everything except actual file copies and log writes; prints what *would* happen.
- `--verbose`: print each action to stdout (default: only summary and warnings).

Scans are read exclusively from `.env` — no CLI override. Editing `.env` is the intended way to expand scope.

## Known Constraints

### OneDrive "Files On-Demand" placeholders
Source files under the OneDrive-synced root may be cloud-only placeholders. Reading or copying them forces hydration (full download). The first run against a fresh source may therefore be slow and consume disk; subsequent runs are fast. Script behaviour is unchanged — placeholders are handled transparently by Windows. Documented in README; no code workaround planned.

### Non-matching files
Any `.cbz` whose name doesn't match the parser regex is logged as `[warn]` and skipped. The script continues. Count appears in the summary.

## Testing

### Unit tests (`tests/test_parser.py`)

| Input | Expected |
|---|---|
| `Last Heaven Fansub_Capítulo 22.00.cbz` | `{num:22, dec:"00", variant:None}` |
| `samuraiscan_Capítulo 198.00(1).cbz` | `{num:198, dec:"00", variant:1}` |
| `Scan_Chapter 5.cbz` | `{num:5, dec:"00", variant:None}` |
| `Scan_Capítulo 5.5 _ El título.cbz` | `{num:5, dec:"50", variant:None, title:"El título"}` |
| `Bubacho_Capítulo 1.00 _ El Joven Maldito.cbz` | `{num:1, dec:"00", variant:None, title:"El Joven Maldito"}` |
| `Not a chapter file.cbz` | `None` |

### Unit tests (`tests/test_resolver.py`)

| Group | Winner |
|---|---|
| `[A(35MB,2024-12-01), B(42MB,2024-12-03)]` | B (bigger) |
| `[A(40MB,2024-12-01), B(40MB,2024-12-05)]` | B (mtime tiebreak) |
| `[A(40MB,2024-12-01), B(40MB,2024-12-01)]` | First alphabetical (determinism) |

### Integration tests (`tests/test_integration.py`)
- Create `tmp_source/{scan}/{manga}/*.cbz` with trivial zip payloads.
- Run script against `tmp_target/`.
- Assert directory layout and filenames.
- Second run: assert zero writes (idempotent).
- Mutate one source `.cbz` (bigger size): assert single `[update]` on next run.

### Coverage
Target >80% on `parser.py` and `resolver.py`. `io_ops.py` covered primarily by integration tests.

## Project Layout (`F:\DevProjects\KaizokuVault\`)

```
KaizokuVault/
  .env                # gitignored
  .env.example
  .gitignore
  README.md
  consolidar.py
  parser.py
  resolver.py
  io_ops.py
  config.py
  tests/
    test_parser.py
    test_resolver.py
    test_integration.py
  docs/
    superpowers/specs/
      2026-04-18-kaizokuvault-design.md
```

## Dependencies

- Python 3.11+ (uses `pathlib`, `shutil.copy2`, `zipfile` stdlib).
- `pytest` for tests (dev-only, optional — can fall back to `unittest`).
- No runtime third-party dependencies.

## Out of Scope (Future Enhancements)

- `--prune` flag to delete orphans in destination.
- Personal-folder importer (arbitrary structure → normalised output).
- Mapping table for cross-scan manga title aliases (`Akatsuki no Yona` ≡ `Yona of the Dawn`).
- ComicInfo.xml injection for language badges.
- Detection of `FILE_ATTRIBUTE_OFFLINE` to skip/flag OneDrive placeholders.
- Incremental run log stored as state file to skip already-processed mangas entirely.
