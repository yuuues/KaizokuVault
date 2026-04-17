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
