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
