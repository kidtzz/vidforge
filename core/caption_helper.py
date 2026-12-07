"""Shared ASS word-by-word animated caption generator."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def fmt_ass_time(seconds: float) -> str:
    sec = max(0.0, seconds)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def words_from_script(script_text: str, total_duration: float) -> list[dict[str, Any]]:
    """Estimate word-level timestamps evenly across total_duration."""
    tokens = [t.strip() for t in script_text.split() if t.strip()]
    if not tokens:
        return []
    step = max(0.12, total_duration / len(tokens))
    return [
        {"word": tok, "start": i * step, "end": (i + 1) * step}
        for i, tok in enumerate(tokens)
    ]


def write_word_ass_subtitles(
    words: list[dict[str, Any]],
    clip_start: float,
    clip_end: float,
    ass_path: Path,
) -> None:
    """Create ASS subtitle file with word-by-word highlight at bottom-center."""
    clip_words = [
        w for w in words if w["end"] > clip_start and w["start"] < clip_end
    ]

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1080\n"
        "PlayResY: 1920\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, "
        "Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,Arial,64,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,"
        "-1,0,0,0,100,100,0,0,1,4,2,2,60,60,220,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    events: list[str] = []
    chunk_size = 4
    for i in range(0, len(clip_words), chunk_size):
        chunk = clip_words[i : i + chunk_size]
        for idx, active_w in enumerate(chunk):
            w_start = max(0.0, active_w["start"] - clip_start)
            w_end = max(w_start + 0.04, active_w["end"] - clip_start)
            global_idx = i + idx
            if global_idx + 1 < len(clip_words):
                next_start = max(0.0, clip_words[global_idx + 1]["start"] - clip_start)
                if next_start <= w_start:
                    continue
                w_end = min(w_end, next_start)
            parts = []
            for j, w in enumerate(chunk):
                safe = w["word"].replace("{", "").replace("}", "")
                if j == idx:
                    parts.append(r"{\c&H00FFFF&}" + safe + r"{\c&HFFFFFF&}")
                else:
                    parts.append(safe)
            line = " ".join(parts)
            events.append(
                f"Dialogue: 0,{fmt_ass_time(w_start)},{fmt_ass_time(w_end)},Default,,0,0,0,,{line}"
            )

    ass_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
