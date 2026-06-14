from __future__ import annotations

import json

from app.subtitles.render import render_json, render_srt, render_txt
from app.subtitles.types import Cue


def _cues() -> list[Cue]:
    return [
        Cue(start=0.0, end=2.5, lines=["第一句字幕"]),
        Cue(start=2.6, end=5.0, lines=["The second cue", "with two lines"]),
    ]


class TestSrtRenderer:
    def test_numbers_start_at_one_and_increment(self) -> None:
        srt = render_srt(_cues())
        # blocks separated by blank line; each block has index on line 1
        blocks = [b for b in srt.split("\n\n") if b.strip()]
        assert len(blocks) == 2
        assert blocks[0].splitlines()[0] == "1"
        assert blocks[1].splitlines()[0] == "2"

    def test_timestamp_uses_comma_separator(self) -> None:
        srt = render_srt([Cue(start=83.45, end=85.0, lines=["x"])])
        assert "00:01:23,450 --> 00:01:25,000" in srt


class TestTxtRenderer:
    def test_contains_no_timestamp_markers(self) -> None:
        txt = render_txt(_cues())
        assert "-->" not in txt
        assert "00:00" not in txt

    def test_one_line_per_cue(self) -> None:
        txt = render_txt(_cues()).rstrip()
        assert len(txt.splitlines()) == 2


class TestJsonRenderer:
    def test_parses_and_matches_schema(self) -> None:
        data = json.loads(render_json(_cues(), language="zh", duration=10.0))
        assert data["language"] == "zh"
        assert data["duration"] == 10.0
        assert len(data["segments"]) == 2
        for seg in data["segments"]:
            assert isinstance(seg["start"], int | float)
            assert isinstance(seg["end"], int | float)
            assert isinstance(seg["text"], str)


class TestConsistency:
    def test_all_three_formats_reflect_same_cue_count_and_text(self) -> None:
        cues = _cues()
        srt = render_srt(cues)
        txt = render_txt(cues).rstrip()
        data = json.loads(render_json(cues, language="zh", duration=10.0))

        assert len([b for b in srt.split("\n\n") if b.strip()]) == len(cues)
        assert len(txt.splitlines()) == len(cues)
        assert len(data["segments"]) == len(cues)

        # text content matches across formats (TXT replaces internal \n with spaces)
        for cue, seg in zip(cues, data["segments"], strict=True):
            assert seg["text"] == cue.text
        for cue, line in zip(cues, txt.splitlines(), strict=True):
            assert line == cue.text.replace("\n", " ").strip()
