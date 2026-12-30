"""A matched secret is hidden to its end: quoted values and keys with symbols."""

from __future__ import annotations

import pytest

from app.privacy_engine.contracts import SECRET_CATEGORIES
from app.privacy_engine.detectors import detect


def _visible(text: str) -> str:
    """The text with every permanently redacted character removed."""
    covered = {
        i for f in detect(text) if f.category in SECRET_CATEGORIES for i in range(f.start, f.end)
    }
    return "".join(c for i, c in enumerate(text) if i not in covered)


@pytest.mark.parametrize(
    ("text", "hidden", "kept"),
    [
        ('password = "blue river stone 42"', "river stone", "password"),
        ("DB_PASSWORD='correct horse; battery'", "battery", "DB_PASSWORD"),
        ('{"passphrase": "seven green, tall {trees}", "user": "a"}', "trees", '"user": "a"'),
        ('tool --password "my long phrase here" --verbose', "phrase here", "--verbose"),
        ('the password is "open sesame today" for now', "sesame", "for now"),
        ("CREATE USER a IDENTIFIED BY 'two words here';", "words here", "CREATE USER"),
        ('<db password="alpha beta gamma"/>', "beta gamma", "<db"),
        ("password=abcd;efgh}ijkl", "ijkl", "password"),
        ("key sk-proj-abcdefghij0123456789~Zq9.tail now", "tail", "now"),
        ("token ghp_abcdefghijklmnopqrstuvwxyz0123456789~AbC9 ok", "AbC9", " ok"),
        ("Authorization: Bearer abcdef0123456789ABCDEF~xy.z9 end", "z9", "end"),
    ],
)
def test_whole_value_is_hidden(text: str, hidden: str, kept: str) -> None:
    visible = _visible(text)
    assert hidden not in visible, visible
    assert kept in visible, visible


def test_following_settings_are_not_swallowed() -> None:
    visible = _visible("Server=db1;Pwd=Zq9xx!;Database=sales;")
    assert "Zq9xx" not in visible
    assert "Database=sales" in visible


def test_trailing_punctuation_stays_outside() -> None:
    assert _visible("(password=Winter2026x), then stop.").endswith("), then stop.")


def test_unterminated_quote_does_not_swallow_the_next_line() -> None:
    assert "next line stays" in _visible('password="abcd1234\nnext line stays')
