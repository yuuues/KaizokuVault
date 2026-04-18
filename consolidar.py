import argparse
import datetime
import os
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

            dest_path = dest_dir / f"Chapter {num}.{dec}.cbz"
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
    args = parser.parse_args(argv)

    cfg = load_env(Path(args.env))

    source_root = Path(cfg["SOURCE_ROOT"])
    target_root = Path(cfg["TARGET_ROOT"])
    tolerance = cfg["MTIME_TOLERANCE"]
    scans = cfg["SCANS"]

    scan_roots = [source_root / s for s in scans]

    for sr in scan_roots:
        if not sr.is_dir():
            print(f"warning: scan folder not found: {sr}", file=sys.stderr)

    totals = run_with_logging(
        scan_roots, target_root, tolerance, args.dry_run, args.verbose, move=args.move
    )

    print("---")
    print(
        f"TOTAL: {totals['added']} added, {totals['updated']} updated, "
        f"{totals['skipped']} skipped, {totals['warnings']} warnings, "
        f"{totals['errors']} errors"
    )
    if args.dry_run:
        print("(dry-run: no files were written)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
