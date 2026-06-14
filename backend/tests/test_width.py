from __future__ import annotations

from app.subtitles.width import char_width, width


class TestCharWidth:
    def test_ascii_is_one(self) -> None:
        for ch in "abcdefghijklmnopqrstuvwxyz0123456789 .,!?":
            assert char_width(ch) == 1

    def test_han_is_two(self) -> None:
        for ch in "中文字幕影片":
            assert char_width(ch) == 2

    def test_hiragana_is_two(self) -> None:
        for ch in "あいうえおかきくけこ":
            assert char_width(ch) == 2

    def test_katakana_is_two(self) -> None:
        for ch in "アイウエオカキクケコ":
            assert char_width(ch) == 2

    def test_hangul_is_two(self) -> None:
        for ch in "한글":
            assert char_width(ch) == 2

    def test_fullwidth_punctuation_is_two(self) -> None:
        for ch in "，。！？「」（）":
            assert char_width(ch) == 2

    def test_halfwidth_punctuation_is_one(self) -> None:
        for ch in ",.!?()":
            assert char_width(ch) == 1


class TestWidth:
    def test_empty_is_zero(self) -> None:
        assert width("") == 0

    def test_pure_ascii(self) -> None:
        assert width("hello world") == 11

    def test_pure_cjk(self) -> None:
        assert width("中文字幕") == 8

    def test_mixed_ascii_and_cjk(self) -> None:
        # "Hello 世界" — 5 ASCII + 1 space + 2 CJK*2 = 10
        assert width("Hello 世界") == 10

    def test_chinese_with_english_term(self) -> None:
        # "用 React 開發" — "用" 2 + " " 1 + "React" 5 + " " 1 + "開" 2 + "發" 2 = 13
        assert width("用 React 開發") == 13
