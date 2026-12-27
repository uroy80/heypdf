"""Small linear-time scanners for untrusted markup."""
from __future__ import annotations


def skip_markup_comments(text: str | bytes, pos: int = 0) -> int:
    """Index of the first character after whitespace and ``<!-- … -->`` comments; -1 for an unclosed comment.

    A plain scan: linear in the input, unlike a repeated comment pattern in a regular expression.
    """
    start, end = ("<!--", "-->") if isinstance(text, str) else (b"<!--", b"-->")
    while True:
        while pos < len(text) and text[pos:pos + 1].isspace():
            pos += 1
        if not text.startswith(start, pos):
            return pos
        close = text.find(end, pos + 4)
        if close < 0:
            return -1
        pos = close + 3
