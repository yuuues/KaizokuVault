from parser import parse_cbz_name, ChapterInfo


def test_parses_basic_capitulo():
    result = parse_cbz_name("Last Heaven Fansub_Capítulo 22.00.cbz")
    assert result == ChapterInfo(num=22, dec="00", variant=None, title=None)


def test_parses_chapter_english():
    result = parse_cbz_name("SomeScan_Chapter 5.cbz")
    assert result == ChapterInfo(num=5, dec="00", variant=None, title=None)


def test_normalises_single_digit_decimal():
    result = parse_cbz_name("Scan_Capítulo 5.5.cbz")
    assert result == ChapterInfo(num=5, dec="50", variant=None, title=None)


def test_parses_variant_suffix():
    result = parse_cbz_name("samuraiscan_Capítulo 198.00(1).cbz")
    assert result == ChapterInfo(num=198, dec="00", variant=1, title=None)


def test_parses_chapter_title():
    result = parse_cbz_name("Bubacho_Capítulo 1.00 _ El Joven Maldito.cbz")
    assert result == ChapterInfo(num=1, dec="00", variant=None, title="El Joven Maldito")


def test_returns_none_for_unknown_pattern():
    assert parse_cbz_name("Not a chapter file.cbz") is None
    assert parse_cbz_name("RandomFile.txt") is None


def test_title_coexists_with_variant():
    result = parse_cbz_name("Scan_Capítulo 5.00 _ Título(2).cbz")
    assert result == ChapterInfo(num=5, dec="00", variant=2, title="Título")


def test_parses_uppercase_cbz_extension():
    result = parse_cbz_name("Scan_Capítulo 5.00.CBZ")
    assert result == ChapterInfo(num=5, dec="00", variant=None, title=None)


def test_parses_title_with_space_only_separator():
    result = parse_cbz_name("CERBERUS SERIES_Capítulo 10.10 Cita con marl parte 2.cbz")
    assert result == ChapterInfo(num=10, dec="10", variant=None, title="Cita con marl parte 2")


def test_parses_title_space_separator_with_variant():
    result = parse_cbz_name("Scan_Capítulo 5.5 Algo Cool(3).cbz")
    assert result == ChapterInfo(num=5, dec="50", variant=3, title="Algo Cool")


def test_parses_title_underscore_space_no_leading_space():
    result = parse_cbz_name("Monomario_Capítulo 58.00_ Los Dagons.cbz")
    assert result == ChapterInfo(num=58, dec="00", variant=None, title="Los Dagons")


def test_parses_title_with_internal_underscores():
    result = parse_cbz_name("NeoProject_Capítulo 2.00_ Vol.1. Cap.2_ Clases.cbz")
    assert result == ChapterInfo(num=2, dec="00", variant=None, title="Vol.1. Cap.2_ Clases")


def test_parses_file_with_empty_scan_prefix():
    # Some manga have no scan name before the leading underscore.
    result = parse_cbz_name("_Capítulo 13.00.cbz")
    assert result == ChapterInfo(num=13, dec="00", variant=None, title=None)


def test_parses_empty_prefix_with_title():
    result = parse_cbz_name("_Capítulo 15.00 Viajando a Tsilge.cbz")
    assert result == ChapterInfo(num=15, dec="00", variant=None, title="Viajando a Tsilge")


def test_parses_bare_chapter_without_any_prefix():
    # Some scans name their files just "Chapter N.cbz" without any underscore
    # or scan name in front.
    result = parse_cbz_name("Chapter 10.cbz")
    assert result == ChapterInfo(num=10, dec="00", variant=None, title=None)


def test_parses_bare_chapter_with_decimal_and_title():
    result = parse_cbz_name("Capítulo 23.50 Algún Título.cbz")
    assert result == ChapterInfo(num=23, dec="50", variant=None, title="Algún Título")


def test_parses_bare_number_only_filename():
    # Hades no Fansub style: just "1.cbz", "2.cbz".
    assert parse_cbz_name("1.cbz") == ChapterInfo(num=1, dec="00", variant=None, title=None)
    assert parse_cbz_name("2.cbz") == ChapterInfo(num=2, dec="00", variant=None, title=None)
    assert parse_cbz_name("120.cbz") == ChapterInfo(num=120, dec="00", variant=None, title=None)


def test_parses_bare_number_with_decimal():
    assert parse_cbz_name("10.5.cbz") == ChapterInfo(num=10, dec="50", variant=None, title=None)


def test_bare_number_still_rejects_non_chapters():
    # "cover.cbz" must still fail; it's not a chapter number.
    assert parse_cbz_name("cover.cbz") is None
    assert parse_cbz_name("info.cbz") is None
