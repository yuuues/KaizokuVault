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


def test_live_run_copies_files(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    _make_cbz(scan_root / "Akatsuki no Yona" / "Last Heaven_Capítulo 22.00.cbz", size=1000, mtime=100)
    _make_cbz(scan_root / "Akatsuki no Yona" / "Last Heaven_Capítulo 22.00(1).cbz", size=2000, mtime=200)  # winner
    target = tmp_path / "consolidado"

    report = consolidate_scan(scan_root, target, tolerance=2, dry_run=False)

    dest = target / "Akatsuki no Yona (es)" / "Akatsuki no Yona - Chapter 22.cbz"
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
    assert (target / "Inuyasha (es)" / "Inuyasha - Chapter 1.cbz").stat().st_size == 800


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


def test_move_removes_source_and_creates_dest(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    src_file = scan_root / "Inuyasha" / "scan_Capítulo 1.00.cbz"
    _make_cbz(src_file, size=500, mtime=1000)
    target = tmp_path / "consolidado"

    report = consolidate_scan(scan_root, target, tolerance=2, dry_run=False, move=True)

    dest = target / "Inuyasha (es)" / "Inuyasha - Chapter 1.cbz"
    assert dest.exists()
    assert dest.stat().st_size == 500
    assert not src_file.exists()  # source was consumed
    assert report["added"] == 1


def test_move_logs_move_tag(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    _make_cbz(scan_root / "Inuyasha" / "scan_Capítulo 1.00.cbz", size=500, mtime=1000)
    target = tmp_path / "consolidado"

    from consolidar import run_with_logging
    run_with_logging([scan_root], target, tolerance=2, dry_run=False, verbose=False, move=True)

    log = (target / "_kaizokuvault.log").read_text(encoding="utf-8")
    assert "[move]" in log
    assert "[add]" not in log


def test_move_removes_empty_source_folders(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    manga_dir = scan_root / "Inuyasha"
    _make_cbz(manga_dir / "scan_Capítulo 1.00.cbz", size=500, mtime=1000)
    target = tmp_path / "consolidado"

    consolidate_scan(scan_root, target, tolerance=2, dry_run=False, move=True)

    assert not manga_dir.exists()   # emptied and removed
    assert not scan_root.exists()   # empty scan root removed too


def test_move_keeps_folders_with_unparseable_leftovers(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    manga_dir = scan_root / "Inuyasha"
    _make_cbz(manga_dir / "scan_Capítulo 1.00.cbz", size=500, mtime=1000)
    # Unparseable file stays behind and must keep the folder alive.
    _make_cbz(manga_dir / "One Shot.cbz", size=200, mtime=900)
    target = tmp_path / "consolidado"

    consolidate_scan(scan_root, target, tolerance=2, dry_run=False, move=True)

    assert manga_dir.exists()  # still has One Shot.cbz, so folder stays
    assert (manga_dir / "One Shot.cbz").exists()
    assert not (manga_dir / "scan_Capítulo 1.00.cbz").exists()  # moved


def test_move_deletes_source_on_skip_identical(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    manga_dir = scan_root / "Inuyasha"
    src = manga_dir / "scan_Capítulo 1.00.cbz"
    _make_cbz(src, size=500, mtime=1000)
    # Destination already exists with matching size+mtime (e.g. previous --copy run).
    target = tmp_path / "consolidado"
    dest = target / "Inuyasha (es)" / "Inuyasha - Chapter 1.cbz"
    _make_cbz(dest, size=500, mtime=1000)

    report = consolidate_scan(scan_root, target, tolerance=2, dry_run=False, move=True)

    assert report["skipped"] == 1
    assert not src.exists()         # redundant source was deleted
    assert not manga_dir.exists()   # folder empty -> cleaned up
    assert dest.exists()            # dest preserved


def test_move_deletes_non_cbz_garbage(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    manga_dir = scan_root / "Beatrice"
    _make_cbz(manga_dir / "scan_Capítulo 1.00.cbz", size=500, mtime=1000)
    # Residual junk that should be wiped in move mode.
    (manga_dir / "cover.webp").write_bytes(b"webp-data")
    (manga_dir / "preview.jpg").write_bytes(b"jpg-data")
    (manga_dir / "download.part").write_bytes(b"partial")
    # A .cbz that does not match the regex must be kept as a warning.
    _make_cbz(manga_dir / "One Shot.cbz", size=200, mtime=900)
    target = tmp_path / "consolidado"

    consolidate_scan(scan_root, target, tolerance=2, dry_run=False, move=True)

    assert not (manga_dir / "cover.webp").exists()
    assert not (manga_dir / "preview.jpg").exists()
    assert not (manga_dir / "download.part").exists()
    assert (manga_dir / "One Shot.cbz").exists()  # unparseable .cbz kept
    assert not (manga_dir / "scan_Capítulo 1.00.cbz").exists()  # moved


def test_copy_mode_keeps_non_cbz_files(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    manga_dir = scan_root / "Beatrice"
    _make_cbz(manga_dir / "scan_Capítulo 1.00.cbz", size=500, mtime=1000)
    (manga_dir / "cover.webp").write_bytes(b"webp-data")
    target = tmp_path / "consolidado"

    consolidate_scan(scan_root, target, tolerance=2, dry_run=False, move=False)

    # In copy mode, source is sacred; the webp must survive.
    assert (manga_dir / "cover.webp").exists()


def test_move_deletes_non_cbz_in_nested_subfolders(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    manga_dir = scan_root / "LA DAMA BEBÉ"
    _make_cbz(manga_dir / "scan_Capítulo 1.00.cbz", size=500, mtime=1000)
    # Kaizoku _tmp staging folder with leftover page images.
    tmp_chapter = manga_dir / "Invictus_Capítulo 173.00_tmp"
    tmp_chapter.mkdir()
    (tmp_chapter / "001.webp").write_bytes(b"page-1")
    (tmp_chapter / "002.jpg").write_bytes(b"page-2")
    (tmp_chapter / "003.png").write_bytes(b"page-3")
    # A partial cbz inside the subfolder should NOT be touched — unparseable .cbz
    # files are preserved at any depth.
    (tmp_chapter / "Preserved One Shot.cbz").write_bytes(b"cbz-blob")
    target = tmp_path / "consolidado"

    consolidate_scan(scan_root, target, tolerance=2, dry_run=False, move=True)

    # Images gone.
    assert not (tmp_chapter / "001.webp").exists()
    assert not (tmp_chapter / "002.jpg").exists()
    assert not (tmp_chapter / "003.png").exists()
    # The unparseable .cbz survived, so the subfolder survives with it.
    assert (tmp_chapter / "Preserved One Shot.cbz").exists()
    # Manga folder survives because it still holds the _tmp subfolder.
    assert manga_dir.exists()


def test_move_removes_empty_subfolders_inside_manga(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    manga_dir = scan_root / "Blue Box"
    _make_cbz(manga_dir / "scan_Capítulo 1.00.cbz", size=500, mtime=1000)
    # Kaizoku-style partial download leftovers: empty directories sitting
    # alongside the .cbz files.
    empty_a = manga_dir / "Chapter 208.00 Crearon recuerdos_tmp"
    empty_a.mkdir()
    empty_b = manga_dir / "nested" / "deeper"
    empty_b.mkdir(parents=True)
    target = tmp_path / "consolidado"

    consolidate_scan(scan_root, target, tolerance=2, dry_run=False, move=True)

    assert not empty_a.exists()
    assert not empty_b.exists()
    assert not manga_dir.exists()  # entire Blue Box gone after inner cleanup


def test_move_clears_readonly_attribute_before_rmdir(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    manga_dir = scan_root / "Beatrice"
    _make_cbz(manga_dir / "scan_Capítulo 1.00.cbz", size=500, mtime=1000)
    # Simulate the OneDrive readonly inheritance that blocks rmdir.
    import stat as _stat
    # Create the winner target first (so move succeeds), then set readonly
    # on the soon-to-be-empty source folder.
    target = tmp_path / "consolidado"

    # Make the manga folder read-only BEFORE running consolidate_scan.
    import os as _os
    _os.chmod(manga_dir, _stat.S_IREAD | _stat.S_IEXEC)

    consolidate_scan(scan_root, target, tolerance=2, dry_run=False, move=True)

    assert not manga_dir.exists()  # readonly was cleared, folder removed


def test_move_sweeps_windows_junk_before_rmdir(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    manga_dir = scan_root / "Inuyasha"
    _make_cbz(manga_dir / "scan_Capítulo 1.00.cbz", size=500, mtime=1000)
    # Windows junk that would normally block rmdir.
    (manga_dir / "Thumbs.db").write_bytes(b"x")
    (manga_dir / "desktop.ini").write_bytes(b"[.ShellClassInfo]")
    target = tmp_path / "consolidado"

    consolidate_scan(scan_root, target, tolerance=2, dry_run=False, move=True)

    assert not manga_dir.exists()
    assert not scan_root.exists()


def test_move_deletes_losers_of_duplicate_group(tmp_path: Path):
    scan_root = tmp_path / "TuMangaOnline (ES)"
    manga_dir = scan_root / "Inuyasha"
    _make_cbz(manga_dir / "scan_Capítulo 1.00.cbz", size=500, mtime=1000)           # loser
    _make_cbz(manga_dir / "scan_Capítulo 1.00(1).cbz", size=2000, mtime=1000)        # winner
    target = tmp_path / "consolidado"

    consolidate_scan(scan_root, target, tolerance=2, dry_run=False, move=True)

    dest = target / "Inuyasha (es)" / "Inuyasha - Chapter 1.cbz"
    assert dest.exists()
    assert dest.stat().st_size == 2000   # the winner ended up at dest
    assert not manga_dir.exists()        # loser deleted + winner moved -> folder gone


def test_migrate_destination_renames_legacy_names(tmp_path: Path):
    from consolidar import migrate_destination

    target = tmp_path / "consolidado"
    akatsuki = target / "Akatsuki no Yona (es)"
    akatsuki.mkdir(parents=True)
    (akatsuki / "Chapter 22.00.cbz").write_bytes(b"a")
    (akatsuki / "Chapter 23.50.cbz").write_bytes(b"b")
    (akatsuki / "Chapter 1.cbz").write_bytes(b"c")  # already partial-new style

    inu = target / "Inuyasha (es)"
    inu.mkdir(parents=True)
    (inu / "Chapter 10.00.cbz").write_bytes(b"d")
    (inu / "Inuyasha - Chapter 11.cbz").write_bytes(b"e")  # already new-style, leave

    result = migrate_destination(target, dry_run=False)

    assert (akatsuki / "Akatsuki no Yona - Chapter 22.cbz").exists()
    assert (akatsuki / "Akatsuki no Yona - Chapter 23.50.cbz").exists()
    assert (akatsuki / "Akatsuki no Yona - Chapter 1.cbz").exists()
    assert (inu / "Inuyasha - Chapter 10.cbz").exists()
    assert (inu / "Inuyasha - Chapter 11.cbz").exists()
    # Legacy names gone.
    assert not (akatsuki / "Chapter 22.00.cbz").exists()
    assert not (inu / "Chapter 10.00.cbz").exists()
    assert result["renamed"] == 4
    assert result["errors"] == 0


def test_delete_incomplete_removes_sparse_series(tmp_path: Path):
    from consolidar import delete_incomplete_series
    target = tmp_path / "consolidado"

    # Sparse: 3 chapters in a 1-100 range => 97% missing.
    sparse = target / "Mx0 (es)"
    sparse.mkdir(parents=True)
    for n in [1, 50, 100]:
        (sparse / f"Mx0 - Chapter {n}.cbz").write_bytes(b"x")

    # Complete: all chapters 1-10 present.
    complete = target / "Chronicles (es)"
    complete.mkdir(parents=True)
    for n in range(1, 11):
        (complete / f"Chronicles - Chapter {n}.cbz").write_bytes(b"x")

    # Borderline: 1-10 range, 4 missing => 40%.
    borderline = target / "Blue Box (es)"
    borderline.mkdir(parents=True)
    for n in [1, 2, 3, 7, 8, 10]:
        (borderline / f"Blue Box - Chapter {n}.cbz").write_bytes(b"x")

    result = delete_incomplete_series(target, threshold_pct=50, dry_run=False)

    assert not sparse.exists()         # 97% missing -> deleted
    assert complete.exists()           # 0% missing -> kept
    assert borderline.exists()         # 40% missing, below 50% threshold -> kept
    assert result["deleted"] == 1
    assert result["kept"] == 2


def test_delete_incomplete_dry_run_keeps_everything(tmp_path: Path):
    from consolidar import delete_incomplete_series
    target = tmp_path / "consolidado"
    sparse = target / "Sparse (es)"
    sparse.mkdir(parents=True)
    (sparse / "Sparse - Chapter 1.cbz").write_bytes(b"x")
    (sparse / "Sparse - Chapter 100.cbz").write_bytes(b"x")

    result = delete_incomplete_series(target, threshold_pct=50, dry_run=True)

    assert sparse.exists()             # dry-run never deletes
    assert result["deleted"] == 0
    assert result["would_delete"] == 1


def test_validate_destination_reports_counts_and_gaps(tmp_path: Path):
    from consolidar import validate_destination
    target = tmp_path / "consolidado"

    akatsuki = target / "Akatsuki no Yona (es)"
    akatsuki.mkdir(parents=True)
    for n in [1, 2, 3, 5, 6, 10]:
        (akatsuki / f"Akatsuki no Yona - Chapter {n}.cbz").write_bytes(b"x")
    # A side-chapter that doesn't introduce a gap.
    (akatsuki / "Akatsuki no Yona - Chapter 6.50.cbz").write_bytes(b"x")

    inu = target / "Inuyasha (es)"
    inu.mkdir(parents=True)
    for n in range(1, 11):
        (inu / f"Inuyasha - Chapter {n}.cbz").write_bytes(b"x")

    results = validate_destination(target)

    by_series = {r["series"]: r for r in results}
    ay = by_series["Akatsuki no Yona (es)"]
    assert ay["count"] == 7                  # 6 ints + 1 side chapter
    assert ay["min"] == 1 and ay["max"] == 10
    assert ay["missing"] == [4, 7, 8, 9]

    iy = by_series["Inuyasha (es)"]
    assert iy["count"] == 10
    assert iy["missing"] == []


def test_compact_ranges_groups_consecutive_numbers():
    from consolidar import _compact_ranges
    assert _compact_ranges([]) == ""
    assert _compact_ranges([5]) == "5"
    assert _compact_ranges([1, 2, 3]) == "1-3"
    assert _compact_ranges([3, 12, 15, 16, 17]) == "3, 12, 15-17"
    assert _compact_ranges([1, 3, 5]) == "1, 3, 5"


def test_migrate_destination_dry_run_does_not_rename(tmp_path: Path):
    from consolidar import migrate_destination
    target = tmp_path / "consolidado"
    series = target / "Naruto (es)"
    series.mkdir(parents=True)
    legacy = series / "Chapter 1.00.cbz"
    legacy.write_bytes(b"x")

    result = migrate_destination(target, dry_run=True)

    assert legacy.exists()
    assert not (series / "Naruto - Chapter 1.cbz").exists()
    assert result["renamed"] == 1  # counts what it would rename
