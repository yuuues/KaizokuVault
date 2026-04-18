import argparse
import datetime
import os
import shutil
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from config import detect_language, load_env, sanitize_folder_name
from io_ops import Action, FileStat, apply_copy, apply_move, decide_action
from parser import parse_cbz_name
from resolver import Candidate, pick_winner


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


@dataclass
class ScanReport:
    added: int = 0
    updated: int = 0
    skipped: int = 0
    warnings: int = 0
    errors: int = 0


_JUNK_FILENAMES = {"thumbs.db", "desktop.ini", ".ds_store"}


def _try_cleanup(scan_root: Path, log_line) -> None:
    """Sweep OS junk, then attempt rmdir on every subfolder and scan_root itself.

    Every attempt is logged with its outcome so the user can see what happened
    instead of silently swallowing OSErrors.
    """
    def sweep_junk(folder: Path) -> None:
        for entry in folder.iterdir():
            if entry.is_file() and entry.name.lower() in _JUNK_FILENAMES:
                try:
                    entry.unlink()
                    log_line(f"[cleanup] removed junk: {entry.relative_to(scan_root)}")
                except OSError as e:
                    log_line(f"[cleanup] could not remove junk {entry.name}: {e}")

    def entries_in(folder: Path) -> list:
        try:
            return list(folder.iterdir())
        except OSError as e:
            log_line(f"[cleanup] could not list {folder.name}: {e}")
            return []

    def rmdir_with_chmod_retry(d: Path) -> None:
        """rmdir, clearing the READONLY attribute first if the first try denies access.

        Folders moved out of a OneDrive-synced tree often keep the READONLY bit
        OneDrive set on them. NTFS rmdir refuses to delete those with WinError 5
        until the bit is cleared.
        """
        try:
            d.rmdir()
            log_line(f"[cleanup] removed empty folder: {d.name}")
            return
        except PermissionError:
            try:
                os.chmod(d, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
            except OSError as chmod_err:
                log_line(f"[cleanup] chmod failed on {d.name}: {chmod_err}")
                return
            try:
                d.rmdir()
                log_line(f"[cleanup] removed empty folder (after chmod): {d.name}")
            except OSError as e2:
                log_line(f"[cleanup] rmdir failed on {d.name} after chmod: {e2}")
        except OSError as e:
            log_line(f"[cleanup] rmdir failed on {d.name}: {e}")

    def rmdir_empty_tree(root: Path) -> None:
        """Bottom-up: delete non-.cbz leftovers inside subfolders, then rmdir empties.

        Staging directories like "Chapter N._tmp" hold the individual page
        images (webp/jpg/png) from an interrupted Kaizoku download. In move
        mode the source is disposable, so those images are garbage. .cbz
        files (even unparseable ones) are preserved regardless of depth.
        """
        for current, _dirs, files in os.walk(root, topdown=False):
            p = Path(current)
            if p == root:
                continue
            for name in files:
                f = p / name
                if not f.is_file() or f.suffix.lower() == ".cbz":
                    continue
                try:
                    f.unlink()
                    log_line(f"[remove] non-cbz: {f.relative_to(scan_root)}")
                except OSError as e:
                    log_line(f"[error]  deleting non-cbz {f.name} ({e})")
            sweep_junk(p)
            if not list(p.iterdir()):
                rmdir_with_chmod_retry(p)

    # Subfolders first.
    for manga_dir in sorted(scan_root.iterdir()):
        if not manga_dir.is_dir():
            continue
        rmdir_empty_tree(manga_dir)
        sweep_junk(manga_dir)
        remaining = entries_in(manga_dir)
        if remaining:
            log_line(
                f"[cleanup] kept {manga_dir.name}: "
                f"{len(remaining)} entrie(s) remain "
                f"(e.g. {remaining[0].name})"
            )
            continue
        rmdir_with_chmod_retry(manga_dir)

    # Scan root itself.
    sweep_junk(scan_root)
    remaining = entries_in(scan_root)
    if remaining:
        log_line(
            f"[cleanup] kept scan root {scan_root.name}: "
            f"{len(remaining)} entrie(s) remain "
            f"(e.g. {remaining[0].name})"
        )
        return
    rmdir_with_chmod_retry(scan_root)


def consolidate_scan(
    scan_root: Path,
    target_root: Path,
    tolerance: float,
    dry_run: bool = False,
    move: bool = False,
    log_line=lambda s: None,
) -> dict:
    """Process one scan root, copying (or moving) winners into
    target_root/{manga} ({lang})/Chapter N.NN.cbz.

    Returns a report dict with counters.
    """
    lang = detect_language(scan_root.name)
    report = ScanReport()
    transfer = apply_move if move else apply_copy
    tag = "[move]  " if move else "[add]   "

    # Count unparseable .cbz files as warnings, and (in --move mode) delete
    # non-.cbz garbage left over from the download backup.
    for manga_dir in scan_root.iterdir() if scan_root.is_dir() else []:
        if not manga_dir.is_dir():
            continue
        for entry in manga_dir.iterdir():
            if not entry.is_file():
                continue
            if entry.suffix.lower() == ".cbz":
                if parse_cbz_name(entry.name) is None:
                    report.warnings += 1
                    log_line(f"[warn]   unknown pattern: \"{entry.name}\"")
            elif move and not dry_run:
                try:
                    entry.unlink()
                    log_line(f"[remove] non-cbz: {entry.name}")
                except OSError as e:
                    report.errors += 1
                    log_line(f"[error]  deleting non-cbz {entry.name} ({e})")

    groups = collect_manga_groups(scan_root)
    for manga_title, chapters in groups.items():
        safe_title = sanitize_folder_name(manga_title)
        dest_dir = target_root / f"{safe_title} ({lang})"

        for (num, dec), candidates in chapters.items():
            winner = pick_winner(candidates)
            src_path = Path(winner.path)
            src_stat = FileStat(size=winner.size, mtime=winner.mtime)

            # In move mode, delete losers of a duplicate group up front —
            # they are redundant copies of what the winner will become.
            if move and not dry_run and len(candidates) > 1:
                for c in candidates:
                    if c is winner:
                        continue
                    loser = Path(c.path)
                    try:
                        loser.unlink()
                        log_line(f"[remove] redundant dup: {loser.name}")
                    except OSError as e:
                        report.errors += 1
                        log_line(f"[error]  deleting {loser.name} ({e})")

            chapter_str = str(num) if dec == "00" else f"{num}.{dec}"
            dest_path = dest_dir / f"{safe_title} - Chapter {chapter_str}.cbz"

            # Migrate filenames from an older naming scheme ("Chapter N.NN.cbz"
            # without the series prefix Kavita needs to pin files to a series).
            if not dest_path.exists() and dest_dir.is_dir():
                legacy_candidates = [
                    dest_dir / f"Chapter {num}.{dec}.cbz",
                    dest_dir / f"Chapter {num}.cbz",
                ]
                for legacy in legacy_candidates:
                    if legacy.exists() and not dest_path.exists():
                        try:
                            legacy.rename(dest_path)
                            log_line(f"[migrate] {legacy.name} -> {dest_path.name}")
                        except OSError as e:
                            log_line(f"[error]  migrating {legacy.name} ({e})")

            dst_stat: Optional[FileStat] = None
            if dest_path.exists():
                s = dest_path.stat()
                dst_stat = FileStat(size=s.st_size, mtime=s.st_mtime)

            action = decide_action(src_stat, dst_stat, tolerance)
            rel = dest_path.relative_to(target_root) if target_root in dest_path.parents else dest_path

            if action is Action.COPY:
                log_line(f"{tag} {rel}")
                if not dry_run:
                    try:
                        transfer(src_path, dest_path)
                    except OSError as e:
                        report.errors += 1
                        log_line(f"[error]  {rel} ({e})")
                        continue
                report.added += 1
            elif action in (Action.UPDATE_SIZE, Action.UPDATE_MTIME):
                reason = "size" if action is Action.UPDATE_SIZE else "mtime"
                log_line(f"[update] {rel} (reason={reason})")
                if not dry_run:
                    try:
                        transfer(src_path, dest_path)
                    except OSError as e:
                        report.errors += 1
                        log_line(f"[error]  {rel} ({e})")
                        continue
                report.updated += 1
            else:
                report.skipped += 1
                log_line(f"[skip]   {rel}")
                # In move mode, a skip means the destination already holds
                # the same-or-better copy, so the source is redundant.
                if move and not dry_run:
                    try:
                        src_path.unlink()
                        log_line(f"[remove] already at dest: {src_path.name}")
                    except OSError as e:
                        report.errors += 1
                        log_line(f"[error]  deleting {src_path.name} ({e})")

    # In move mode, try to remove now-empty source manga folders (and then the
    # scan root itself). Sweep Windows OS junk files first (Thumbs.db,
    # desktop.ini, .DS_Store) because they silently block rmdir even though
    # Explorer shows the folder as empty. rmdir only succeeds on truly empty
    # directories, so real leftovers (unparseable cbz, subfolders) keep the
    # folder alive.
    if move and not dry_run and scan_root.is_dir():
        log_line(f"[cleanup] scanning {scan_root.name} for empty folders")
        _try_cleanup(scan_root, log_line)

    return {
        "added": report.added,
        "updated": report.updated,
        "skipped": report.skipped,
        "warnings": report.warnings,
        "errors": report.errors,
    }


import re as _re

_LEGACY_CHAPTER_NAME = _re.compile(
    r"^Chapter\s+(?P<num>\d+)(?:\.(?P<dec>\d+))?\.cbz$",
    _re.IGNORECASE,
)
_LANG_SUFFIX = _re.compile(r"\s*\((?:es|en|all|unk)\)\s*$", _re.IGNORECASE)
_CURRENT_CHAPTER_NAME = _re.compile(
    r" - Chapter (?P<num>\d+)(?:\.(?P<dec>\d+))?\.cbz$",
    _re.IGNORECASE,
)


def _compact_ranges(nums: List[int]) -> str:
    if not nums:
        return ""
    ranges: List[str] = []
    start = prev = nums[0]
    for n in nums[1:]:
        if n == prev + 1:
            prev = n
            continue
        ranges.append(str(start) if start == prev else f"{start}-{prev}")
        start = prev = n
    ranges.append(str(start) if start == prev else f"{start}-{prev}")
    return ", ".join(ranges)


def _rmtree_force_readonly(func, path, exc_info):
    """shutil.rmtree onerror handler: clear READONLY and retry once."""
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
        func(path)
    except OSError:
        raise


def delete_incomplete_series(
    target_root: Path,
    threshold_pct: float,
    dry_run: bool,
    log_line=lambda s: None,
) -> dict:
    """Delete series folders whose integer-chapter gap exceeds threshold_pct.

    Ratio = len(missing) / (max - min + 1). A series with min=1 max=100 and
    only 3 chapters present has 97 missing / 100 = 97% — gone at any
    threshold <= 97. A complete series has 0 missing / span = 0%, never
    touched.
    """
    results = validate_destination(target_root)
    deleted = 0
    would_delete = 0
    kept = 0
    errors = 0
    for r in results:
        span = r["max"] - r["min"] + 1
        if span <= 0:
            kept += 1
            continue
        missing_pct = len(r["missing"]) / span * 100
        series_dir = target_root / r["series"]
        if missing_pct < threshold_pct:
            kept += 1
            continue
        log_line(
            f"[{'would-delete' if dry_run else 'delete'}] {r['series']}: "
            f"{r['count']} ch present, range {r['min']}-{r['max']}, "
            f"{len(r['missing'])} missing ({missing_pct:.0f}%)"
        )
        if dry_run:
            would_delete += 1
            continue
        try:
            shutil.rmtree(series_dir, onerror=_rmtree_force_readonly)
            deleted += 1
        except OSError as e:
            log_line(f"[error]  deleting {r['series']} ({e})")
            errors += 1
    return {
        "deleted": deleted,
        "would_delete": would_delete,
        "kept": kept,
        "errors": errors,
    }


def validate_destination(target_root: Path) -> List[dict]:
    """Walk target_root and return one dict per series with chapter stats.

    Each dict: series (folder name), count (total .cbz files), min/max integer
    chapter number, missing (list of integer chapter numbers absent in the
    [min, max] range). Side-chapters like "12.5" count toward "count" but are
    not reported as gaps by themselves.
    """
    results: List[dict] = []
    if not target_root.is_dir():
        return results
    for series_dir in sorted(target_root.iterdir()):
        if not series_dir.is_dir():
            continue
        ints = set()
        count = 0
        for entry in series_dir.iterdir():
            if not entry.is_file() or entry.suffix.lower() != ".cbz":
                continue
            m = _CURRENT_CHAPTER_NAME.search(entry.name)
            if not m:
                continue
            count += 1
            ints.add(int(m.group("num")))
        if not ints:
            continue
        lo, hi = min(ints), max(ints)
        missing = [n for n in range(lo, hi + 1) if n not in ints]
        results.append({
            "series": series_dir.name,
            "count": count,
            "min": lo,
            "max": hi,
            "missing": missing,
        })
    return results


def migrate_destination(target_root: Path, dry_run: bool, log_line=lambda s: None) -> dict:
    """Walk target_root and rename legacy "Chapter N.NN.cbz" to "{series} - Chapter N.cbz".

    Series name is derived from the parent folder, stripping any (es)/(en)/(all)/(unk)
    suffix so the filename matches what the main pipeline would produce today.
    Files already in the new format are left untouched.
    """
    renamed = 0
    skipped = 0
    errors = 0
    if not target_root.is_dir():
        return {"renamed": renamed, "skipped": skipped, "errors": errors}

    for series_dir in sorted(target_root.iterdir()):
        if not series_dir.is_dir():
            continue
        series = _LANG_SUFFIX.sub("", series_dir.name).strip()
        for entry in sorted(series_dir.iterdir()):
            if not entry.is_file() or entry.suffix.lower() != ".cbz":
                continue
            m = _LEGACY_CHAPTER_NAME.match(entry.name)
            if not m:
                continue
            num = int(m.group("num"))
            dec = m.group("dec") or ""
            chapter_str = str(num) if dec in ("", "00") else f"{num}.{dec}"
            new_name = f"{series} - Chapter {chapter_str}.cbz"
            if new_name == entry.name:
                continue
            new_path = entry.with_name(new_name)
            if new_path.exists():
                log_line(f"[migrate] skip {entry.relative_to(target_root)}: target already exists")
                skipped += 1
                continue
            if dry_run:
                log_line(f"[migrate] would rename {entry.name} -> {new_name}")
                renamed += 1
                continue
            try:
                entry.rename(new_path)
                log_line(f"[migrate] {entry.relative_to(target_root)} -> {new_name}")
                renamed += 1
            except OSError as e:
                log_line(f"[error]  migrate {entry.name} ({e})")
                errors += 1

    return {"renamed": renamed, "skipped": skipped, "errors": errors}


def run_with_logging(
    scan_roots: List[Path],
    target_root: Path,
    tolerance: float,
    dry_run: bool,
    verbose: bool,
    move: bool = False,
) -> dict:
    """Orchestrate multiple scans with file + stdout logging, return aggregate report."""
    target_root.mkdir(parents=True, exist_ok=True)
    log_path = target_root / "_kaizokuvault.log"

    totals = {"added": 0, "updated": 0, "skipped": 0, "warnings": 0, "errors": 0}

    with log_path.open("a", encoding="utf-8") as log_fh:
        def write(s: str):
            ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            line = f"{ts} {s}"
            log_fh.write(line + "\n")
            if verbose:
                print(line)

        for scan_root in scan_roots:
            write(f"[scan]   {scan_root.name} -> {target_root}")
            report = consolidate_scan(
                scan_root, target_root, tolerance, dry_run, move=move, log_line=write
            )
            for k in totals:
                totals[k] += report[k]
            print(
                f"{scan_root.name}: "
                f"{report['added']} added, "
                f"{report['updated']} updated, "
                f"{report['skipped']} skipped, "
                f"{report['warnings']} warnings, "
                f"{report['errors']} errors"
            )

    return totals


def main(argv: Optional[List[str]] = None) -> int:
    # Force UTF-8 on stdout/stderr so redirecting to a file (which defaults to
    # cp1252 on Windows) doesn't crash on manga titles containing U+2015, em
    # dashes, or other non-latin1 characters.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, OSError):
                pass

    parser = argparse.ArgumentParser(
        prog="consolidar",
        description="Consolidate Kaizoku manga downloads into a Kavita-friendly library.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print actions but do not write.")
    parser.add_argument("--verbose", action="store_true", help="Print every action to stdout.")
    parser.add_argument("--env", default=".env", help="Path to .env file (default: ./.env)")
    parser.add_argument(
        "--move",
        action="store_true",
        help="Move files instead of copying. Same-volume only. Destructive: source is consumed.",
    )
    parser.add_argument(
        "--migrate-dest",
        action="store_true",
        help="Rename existing 'Chapter N.NN.cbz' files in TARGET_ROOT to the new "
             "'{Series} - Chapter N.cbz' format Kavita expects. Does not touch the source.",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="After any transfer / migrate phases, audit TARGET_ROOT and print per-series "
             "chapter counts, ranges, and missing chapter numbers (gaps).",
    )
    parser.add_argument(
        "--only-gaps",
        action="store_true",
        help="With --validate, print only series that have missing chapters.",
    )
    parser.add_argument(
        "--delete-incomplete",
        type=float,
        metavar="PCT",
        help="Delete series folders in TARGET_ROOT whose missing-chapter ratio "
             "is >= PCT (e.g. --delete-incomplete 50 removes any series with "
             "half or more of its chapter range missing). Respects --dry-run.",
    )
    parser.add_argument(
        "--source",
        help="Override SOURCE_ROOT from .env for this run.",
    )
    parser.add_argument(
        "--target",
        help="Override TARGET_ROOT from .env for this run.",
    )
    args = parser.parse_args(argv)

    cfg = load_env(Path(args.env))
    target_root = Path(args.target) if args.target else Path(cfg["TARGET_ROOT"])

    migrate_result = None
    if args.migrate_dest:
        target_root.mkdir(parents=True, exist_ok=True)
        log_path = target_root / "_kaizokuvault.log"
        with log_path.open("a", encoding="utf-8") as log_fh:
            def write(s: str):
                ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                line = f"{ts} {s}"
                log_fh.write(line + "\n")
                if args.verbose:
                    print(line)
            migrate_result = migrate_destination(target_root, args.dry_run, log_line=write)

    # The main transfer pipeline runs unless the user asked only for inspection
    # (--validate / --delete-incomplete) or only for a rename pass
    # (--migrate-dest) without --move.
    skip_main = (
        (args.validate or args.migrate_dest or args.delete_incomplete is not None)
        and not args.move
    )
    totals = None
    if not skip_main:
        source_root = Path(args.source) if args.source else Path(cfg["SOURCE_ROOT"])
        tolerance = cfg["MTIME_TOLERANCE"]
        scans = cfg["SCANS"]
        scan_roots = [source_root / s for s in scans]
        for sr in scan_roots:
            if not sr.is_dir():
                print(f"warning: scan folder not found: {sr}", file=sys.stderr)
        totals = run_with_logging(
            scan_roots, target_root, tolerance, args.dry_run, args.verbose, move=args.move
        )

    delete_result = None
    if args.delete_incomplete is not None:
        target_root.mkdir(parents=True, exist_ok=True)
        log_path = target_root / "_kaizokuvault.log"
        with log_path.open("a", encoding="utf-8") as log_fh:
            def write(s: str):
                ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                line = f"{ts} {s}"
                log_fh.write(line + "\n")
                if args.verbose:
                    print(line)
            delete_result = delete_incomplete_series(
                target_root, args.delete_incomplete, args.dry_run, log_line=write
            )

    validate_results = None
    if args.validate:
        validate_results = validate_destination(target_root)

    print("---")
    if migrate_result is not None:
        print(
            f"MIGRATE: {migrate_result['renamed']} renamed, "
            f"{migrate_result['skipped']} skipped (target existed), "
            f"{migrate_result['errors']} errors"
        )
    if totals is not None:
        print(
            f"TOTAL: {totals['added']} added, {totals['updated']} updated, "
            f"{totals['skipped']} skipped, {totals['warnings']} warnings, "
            f"{totals['errors']} errors"
        )
    if delete_result is not None:
        if args.dry_run:
            print(
                f"DELETE (dry-run): would delete {delete_result['would_delete']} series, "
                f"keep {delete_result['kept']}, {delete_result['errors']} errors"
            )
        else:
            print(
                f"DELETE: {delete_result['deleted']} series removed, "
                f"{delete_result['kept']} kept, {delete_result['errors']} errors"
            )
    if validate_results is not None:
        shown = 0
        gap_series = 0
        gap_chapters = 0
        for r in validate_results:
            has_gaps = bool(r["missing"])
            if has_gaps:
                gap_series += 1
                gap_chapters += len(r["missing"])
            if args.only_gaps and not has_gaps:
                continue
            shown += 1
            if has_gaps:
                missing = _compact_ranges(r["missing"])
                print(
                    f"[audit] {r['series']}: {r['count']} ch, "
                    f"{r['min']}-{r['max']}, missing: {missing}"
                )
            else:
                print(
                    f"[audit] {r['series']}: {r['count']} ch, "
                    f"{r['min']}-{r['max']} (complete)"
                )
        print(
            f"AUDIT: {len(validate_results)} series, "
            f"{gap_series} with gaps ({gap_chapters} total missing chapters)"
        )
    if args.dry_run:
        print("(dry-run: no files were written)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
