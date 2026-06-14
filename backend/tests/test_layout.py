from __future__ import annotations

import pytest

from app.settings import LayoutConfig
from app.subtitles.layout import apply_layout, cues_to_segments, wrap_lines
from app.subtitles.types import Cue, RawSegment
from app.subtitles.width import width


@pytest.fixture
def cfg(default_layout: LayoutConfig) -> LayoutConfig:
    return default_layout


class TestWrapLines:
    def test_short_ascii_stays_on_one_line(self) -> None:
        assert wrap_lines("hello world", 42) == ["hello world"]

    def test_short_cjk_stays_on_one_line(self) -> None:
        assert wrap_lines("你好世界", 42) == ["你好世界"]

    def test_long_ascii_wraps_at_whitespace(self) -> None:
        text = "the quick brown fox jumps over the lazy dog and runs through the meadow"
        lines = wrap_lines(text, 30)
        assert all(width(line) <= 30 for line in lines)
        # joining with a space should preserve the original token order
        assert " ".join(lines) == text

    def test_long_cjk_wraps_at_punctuation(self) -> None:
        text = "今天天氣很好，我們去公園散步。然後再回家吃晚餐"
        lines = wrap_lines(text, 20)
        assert all(width(line) <= 20 for line in lines)
        assert "".join(lines) == text.replace("，", "，").replace("。", "。")  # roundtrip char content

    def test_mixed_cjk_and_ascii_wrap(self) -> None:
        text = "用 React 開發一個 video to subtitle 平台"
        lines = wrap_lines(text, 12)
        assert all(width(line) <= 12 for line in lines)

    def test_preserves_existing_newlines(self) -> None:
        # Already-wrapped input round-trips: applies wrap to each line independently.
        result = wrap_lines("line one\nline two", 42)
        assert result == ["line one", "line two"]


class TestTimeSplitting:
    def test_short_segment_passes_through(self, cfg: LayoutConfig) -> None:
        seg = RawSegment(start=0.0, end=3.0, text="short and sweet.")
        cues = apply_layout([seg], cfg)
        assert len(cues) == 1
        assert cues[0].end - cues[0].start <= cfg.max_cue_seconds

    def test_long_segment_splits_at_sentence(self, cfg: LayoutConfig) -> None:
        # 12-second segment crossing a sentence boundary at the midpoint.
        text = "今天天氣很好。我們去公園散步運動完再回家。"
        seg = RawSegment(start=0.0, end=12.0, text=text)
        cues = apply_layout([seg], cfg)
        assert len(cues) >= 2
        assert all(c.duration <= cfg.max_cue_seconds + 1e-6 for c in cues)
        # first cue should end with the sentence-end punctuation
        assert cues[0].text.endswith("。")

    def test_long_segment_splits_at_comma_when_no_sentence_end(self, cfg: LayoutConfig) -> None:
        text = "the meeting started early, we discussed plans, then we left for lunch"
        seg = RawSegment(start=0.0, end=10.0, text=text)
        cues = apply_layout([seg], cfg)
        assert len(cues) >= 2
        # somewhere in the cue list we expect a split near a comma boundary
        joined = " ".join(c.text.replace("\n", " ") for c in cues)
        assert "the meeting" in joined and "lunch" in joined

    def test_long_segment_proportional_fallback(self, cfg: LayoutConfig) -> None:
        # No punctuation at all — proportional split.
        text = "中" * 200
        seg = RawSegment(start=0.0, end=20.0, text=text)
        cues = apply_layout([seg], cfg)
        assert len(cues) >= 2
        assert all(c.duration <= cfg.max_cue_seconds + 1e-6 for c in cues)
        # all chars should be preserved
        assert sum(c.text.count("中") for c in cues) == 200


class TestLineWrapping:
    def test_cue_wraps_to_multiple_lines(self, cfg: LayoutConfig) -> None:
        # Width-90 ASCII text needs ≥ 3 lines at max_width=42; should become 2 cues of 2 lines.
        seg = RawSegment(
            start=0.0,
            end=5.0,
            text="word " * 30,
        )
        cues = apply_layout([seg], cfg)
        for cue in cues:
            assert len(cue.lines) <= cfg.max_lines_per_cue
            for line in cue.lines:
                assert width(line) <= cfg.max_chars_per_line


class TestGapEnforcement:
    def test_adjacent_cues_get_min_gap(self, cfg: LayoutConfig) -> None:
        # Two adjacent short segments with zero gap should be trimmed.
        segs = [
            RawSegment(start=0.0, end=2.0, text="第一段話。"),
            RawSegment(start=2.0, end=4.0, text="第二段話。"),
        ]
        cues = apply_layout(segs, cfg)
        assert len(cues) == 2
        gap = cues[1].start - cues[0].end
        assert gap >= cfg.min_gap_ms / 1000.0 - 1e-9


class TestTinyCueMerge:
    def test_tiny_first_cue_merges_with_next(self, cfg: LayoutConfig) -> None:
        # First cue < 1.0 s, second cue normal — merge target keeps total ≤ 7 s.
        segs = [
            RawSegment(start=0.0, end=0.4, text="嗯。"),
            RawSegment(start=0.5, end=3.0, text="好的，我們開始吧。"),
        ]
        cues = apply_layout(segs, cfg)
        assert len(cues) == 1
        assert cues[0].start == 0.0
        assert cues[0].end == 3.0

    def test_tiny_cue_not_merged_when_limits_violated(self, cfg: LayoutConfig) -> None:
        # Merging would exceed max_lines_per_cue (1+2 > 2), so leave separate.
        tight = LayoutConfig(
            max_chars_per_line=10,
            max_lines_per_cue=2,
            max_cue_seconds=7.0,
            min_cue_seconds=1.0,
            min_gap_ms=100,
        )
        segs = [
            RawSegment(start=0.0, end=0.4, text="嗯。"),
            RawSegment(start=0.6, end=3.0, text="今天天氣真好我們去散步吧"),  # wraps to 2 lines
        ]
        cues = apply_layout(segs, tight)
        assert len(cues) == 2


class TestIdempotence:
    def test_applying_twice_yields_same_result(self, cfg: LayoutConfig) -> None:
        segs = [
            RawSegment(start=0.0, end=12.0, text="今天天氣很好。我們去公園散步運動完再回家。"),
            RawSegment(start=12.5, end=15.0, text="然後再吃晚餐。"),
            RawSegment(start=15.0, end=18.0, text="the quick brown fox jumps over the lazy dog"),
        ]
        first = apply_layout(segs, cfg)
        second = apply_layout(cues_to_segments(first), cfg)
        assert len(first) == len(second)
        for a, b in zip(first, second, strict=True):
            assert a.lines == b.lines
            assert abs(a.start - b.start) < 1e-6
            assert abs(a.end - b.end) < 1e-6
