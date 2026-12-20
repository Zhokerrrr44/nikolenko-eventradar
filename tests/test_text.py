from jobradar.domain.parsing import extract_title
from jobradar.domain.text import is_blank, normalize_title


def test_normalize_title_squeezes_spaces_and_lowercases() -> None:
    assert normalize_title("  Python   DEVELOPER ") == "python developer"


def test_empty_and_blank_titles() -> None:
    assert normalize_title("") == ""
    assert is_blank("   ") and is_blank(None) and not is_blank("dev")
    assert extract_title({"title": "   "}) == ""
    assert extract_title({}) == ""
