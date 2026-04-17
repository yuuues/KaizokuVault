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
