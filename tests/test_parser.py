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
