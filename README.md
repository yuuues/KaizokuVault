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
