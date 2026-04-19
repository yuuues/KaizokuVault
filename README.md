# KaizokuVault

Migrate a **Tachiyomi / Mihon** backup (or a Kaizoku.net download tree) into a
**Kavita**-friendly library.

## What it does

Reader apps like Tachiyomi and Mihon save chapters as per-source folders full
of `.cbz` files with all sorts of filename conventions (`Chapter 10.cbz`,
`Capítulo 1.00.cbz`, `_Capítulo 13.00.cbz`, bare `1.cbz`, scan-prefixed names
from Kaizoku, etc.). Kavita wants one folder per series and filenames that
include the series name so its scanner can pin chapters unambiguously.

KaizokuVault walks each configured source folder, parses every chapter
filename variant, picks the best copy when duplicates exist (bigger file wins;
newer mtime breaks ties), and writes or moves the winner to
`{TARGET_ROOT}/{Series} ({lang})/{Series} - Chapter N.cbz`. Safe to re-run.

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
python consolidar.py --move           # move instead of copy (consumes source)
python consolidar.py --migrate-dest   # rename old "Chapter N.NN.cbz" files
python consolidar.py --validate       # audit: per-series counts, range, gaps
python consolidar.py --validate --only-gaps   # same but only print series with gaps
python consolidar.py --target D:/other_lib --validate   # one-off override of TARGET_ROOT
python consolidar.py --delete-incomplete 50 --dry-run   # preview: series >=50% missing
python consolidar.py --delete-incomplete 70             # actually remove: >=70% missing
```

`--source` and `--target` override the matching `.env` values for that run only;
the `.env` file is not modified.

Output filenames follow the pattern Kavita expects:
`{Series} - Chapter N.cbz` (or `Chapter N.DD` if the chapter has a decimal).
Pair with a folder named `{Series} ({lang})` so Kavita can anchor each series
unambiguously even when multiple folders contain a "Chapter 1".

A log of every action is appended to `{TARGET_ROOT}/_kaizokuvault.log`.

### `--move`

Uses `os.replace` instead of `shutil.copy2`. On the same NTFS volume it is a
directory-entry rename — instant, no byte I/O, no extra disk. Trade-offs:

- **Destructive:** source files are gone after a successful move. Use only when the
  source folder is a disposable staging area.
- **Same volume only:** moving across drives raises `OSError` (errno 18).
- **Idempotent:** if the run is interrupted, the next pass picks up where it left off.

## Configuration

See `.env.example`. `SCANS` lists the per-source folders inside `SOURCE_ROOT`
(one per line, semicolon-separated — the separator matters because names
contain spaces and parentheses).

```env
SOURCE_ROOT=D:/preconsolidado
TARGET_ROOT=D:/consolidado
SCANS=TuMangaOnline (ES);LectorManga (ES);MangaDex (EN);1st Kiss (EN)
```

For a Tachiyomi/Mihon backup, a "scan" is just what Mihon calls a **source**
(one folder per source inside the Tachiyomi downloads directory). For
Kaizoku, it is the scanlator folder.

Language is auto-detected from the `(ES)`, `(EN)`, `(ALL)` suffix on the
source folder and appended to the series folder name (`Akatsuki no Yona
(es)`), which Kavita treats as separate series.

## Tests

```bash
python -m pytest -v
```

## Design

Full design: [`docs/superpowers/specs/2026-04-18-kaizokuvault-design.md`](docs/superpowers/specs/2026-04-18-kaizokuvault-design.md).

## Caveats

- First run against an OneDrive-synced source may be slow, as placeholders
  need to hydrate (download). Subsequent runs are fast. See the related
  Windows / OneDrive notes for `WinError 362` fallbacks.
- The script never deletes from the destination **unless** you pass
  `--delete-incomplete PCT`, which prunes series whose integer-chapter gap
  ratio is at or above PCT.
- Chapter files shaped like "One Shot.cbz" (or any `.cbz` whose filename has
  no recognisable chapter number) are never deleted or moved — they're
  reported as `[warn]` so you can decide manually.
