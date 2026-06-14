from __future__ import annotations


def _is_double_width(codepoint: int) -> bool:
    """Return True if a Unicode codepoint occupies 2 width units in subtitle layout.

    Covers the main CJK / Japanese / Korean ranges used in real subtitles:
    - CJK Unified Ideographs (incl. Extension A) and Compatibility Ideographs
    - Hiragana, Katakana
    - Hangul Syllables and Jamo
    - CJK full-width punctuation and symbols
    - Halfwidth and Fullwidth Forms (full-width half)
    """
    # CJK Unified Ideographs
    if 0x4E00 <= codepoint <= 0x9FFF:
        return True
    # CJK Unified Ideographs Extension A
    if 0x3400 <= codepoint <= 0x4DBF:
        return True
    # CJK Compatibility Ideographs
    if 0xF900 <= codepoint <= 0xFAFF:
        return True
    # CJK Symbols and Punctuation
    if 0x3000 <= codepoint <= 0x303F:
        return True
    # Hiragana
    if 0x3040 <= codepoint <= 0x309F:
        return True
    # Katakana
    if 0x30A0 <= codepoint <= 0x30FF:
        return True
    # Hangul Syllables
    if 0xAC00 <= codepoint <= 0xD7A3:
        return True
    # Hangul Jamo
    if 0x1100 <= codepoint <= 0x11FF:
        return True
    # Fullwidth Forms (full-width digits, letters, punctuation)
    if 0xFF01 <= codepoint <= 0xFF60:
        return True
    if 0xFFE0 <= codepoint <= 0xFFE6:
        return True
    return False


def char_width(ch: str) -> int:
    return 2 if _is_double_width(ord(ch)) else 1


def width(s: str) -> int:
    return sum(char_width(c) for c in s)
