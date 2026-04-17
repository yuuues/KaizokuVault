from resolver import pick_winner, Candidate


def test_bigger_size_wins():
    a = Candidate(path="a.cbz", size=35_000_000, mtime=100.0)
    b = Candidate(path="b.cbz", size=42_000_000, mtime=100.0)
    assert pick_winner([a, b]) is b


def test_newer_mtime_tiebreaks_when_size_equal():
    a = Candidate(path="a.cbz", size=40_000_000, mtime=100.0)
    b = Candidate(path="b.cbz", size=40_000_000, mtime=200.0)
    assert pick_winner([a, b]) is b


def test_alphabetical_path_tiebreaks_when_size_and_mtime_equal():
    a = Candidate(path="a.cbz", size=40_000_000, mtime=100.0)
    b = Candidate(path="b.cbz", size=40_000_000, mtime=100.0)
    assert pick_winner([b, a]) is a  # "a.cbz" < "b.cbz"


def test_single_candidate_passes_through():
    a = Candidate(path="a.cbz", size=10, mtime=1.0)
    assert pick_winner([a]) is a
