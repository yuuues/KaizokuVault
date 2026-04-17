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
