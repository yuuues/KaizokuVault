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
