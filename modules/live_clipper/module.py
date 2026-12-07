"""Live Clipper module: record rolling chunks from a live stream and clip best moments."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from core.caption_helper import write_word_ass_subtitles
from core.config import BASE_DIR, CREDENTIALS_DIR, settings
from core.ffmpeg_helper import ffmpeg_helper
from core.job_queue import Job
from core.llm_helper import get_llm_client

NAME = "Live Clipper"
DESCRIPTION = "Pantau livestream (YouTube / Twitch), rekam per segmen, lalu potong momen terbaik jadi 9:16."

INPUT_SCHEMA = [
    {
        "name": "url",
        "label": "Link Live (YouTube / Twitch)",
        "type": "text",
        "required": True,
        "default": "",
        "placeholder": "https://youtube.com/live/... atau https://twitch.tv/...",
    },
    {
        "name": "watch_minutes",
        "label": "Durasi Pantau (menit)",
        "type": "number",
        "required": True,
        "default": 5,
        "min": 1,
        "max": 60,
    },
    {
        "name": "chunk_seconds",
        "label": "Segmen Analisa (detik)",
        "type": "number",
        "required": True,
        "default": 60,
        "min": 30,
        "max": 120,
    },
    {
        "name": "max_clips",
        "label": "Maksimal Klip",
        "type": "number",
        "required": True,
        "default": 3,
        "min": 1,
        "max": 10,
    },
    {
        "name": "language",
        "label": "Bahasa",
        "type": "select",
        "required": True,
        "default": "id",
        "options": [
            {"label": "Indonesia (id)", "value": "id"},
            {"label": "English (en)", "value": "en"},
            {"label": "Auto-detect", "value": "auto"},
        ],
    },
    {
        "name": "layout",
        "label": "Layout",
        "type": "select",
        "required": True,
        "default": "blur",
        "options": [
            {"label": "Blur Background (Video Full)", "value": "blur"},
            {"label": "Hitam Atas-Bawah (Video Full)", "value": "pad"},
            {"label": "Crop Tengah", "value": "crop"},
        ],
    },
]


def _get_live_stream_info(url: str) -> tuple[str, str, str]:
    import yt_dlp

    opts: dict[str, Any] = {
        "nocheckcertificate": True,
        "quiet": True,
        "no_warnings": True,
    }
    cookie_file = CREDENTIALS_DIR / "cookies.txt"
    if cookie_file.exists():
        opts["cookiefile"] = str(cookie_file)
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    stream_url = info.get("url")
    if not stream_url and info.get("requested_formats"):
        stream_url = info["requested_formats"][0].get("url")
    if not stream_url and info.get("formats"):
        stream_url = info["formats"][-1].get("url")
    if not stream_url:
        raise RuntimeError("Gagal mengambil stream URL dari livestream.")
    title = str(info.get("title") or "Live Stream").strip()
    uploader = str(info.get("uploader") or "").strip()
    return stream_url, title, uploader


def _transcribe_chunk(
    chunk_path: Path, output_dir: Path, language: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if settings.groq_api_key:
        import httpx

        mp3 = output_dir / f"{chunk_path.stem}.mp3"
        try:
            ffmpeg_helper.run(
                ["-i", str(chunk_path), "-vn", "-ar", "16000", "-ac", "1", "-b:a", "32k", str(mp3)]
            )
            with mp3.open("rb") as f:
                form: list[tuple[str, str]] = [
                    ("model", "whisper-large-v3-turbo"),
                    ("response_format", "verbose_json"),
                    ("timestamp_granularities[]", "word"),
                    ("timestamp_granularities[]", "segment"),
                ]
                if language != "auto":
                    form.append(("language", language))
                resp = httpx.post(
                    "https://api.groq.com/openai/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                    data=form,
                    files={"file": ("audio.mp3", f, "audio/mpeg")},
                    timeout=90.0,
                )
            resp.raise_for_status()
            gd = resp.json()
            sentences = [
                {"start": float(s["start"]), "end": float(s["end"]), "text": s["text"].strip()}
                for s in gd.get("segments", [])
                if s.get("text", "").strip()
            ]
            words = [
                {"word": w["word"].strip(), "start": float(w["start"]), "end": float(w["end"])}
                for w in gd.get("words", [])
                if w.get("word", "").strip()
            ]
            return sentences, words
        finally:
            mp3.unlink(missing_ok=True)

    import wave
    import numpy as np
    from faster_whisper import WhisperModel

    wav = output_dir / f"{chunk_path.stem}.wav"
    try:
        ffmpeg_helper.run(
            ["-i", str(chunk_path), "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", str(wav)]
        )
        with wave.open(str(wav), "rb") as wf:
            frames = wf.readframes(wf.getnframes())
        arr = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        model = WhisperModel("tiny", device="cpu", compute_type="int8")
        lang_arg = None if language == "auto" else language
        segs, _ = model.transcribe(arr, language=lang_arg, word_timestamps=True, vad_filter=True)
        sentences, words = [], []
        for s in segs:
            if s.text.strip():
                sentences.append({"start": float(s.start), "end": float(s.end), "text": s.text.strip()})
            if s.words:
                for w in s.words:
                    if w.word.strip():
                        words.append({"word": w.word.strip(), "start": float(w.start), "end": float(w.end)})
        return sentences, words
    finally:
        wav.unlink(missing_ok=True)


def _pick_best_moment(sentences: list[dict[str, Any]], chunk_dur: float) -> dict[str, Any]:
    lines = [f"[{s['start']:.2f} - {s['end']:.2f}] {s['text']}" for s in sentences]
    prompt = (
        "Nilai potensi FYP potongan livestream berikut (1-10) dan pilih 1 momen terbaik (15-45 detik).\n"
        'Kembalikan HANYA JSON objek: {"hook_score": 8, "start": 0.0, "end": 30.0, "title": "...", "caption": "...", "hashtags": "#fyp #shorts #live"}\n\n'
        + "\n".join(lines)
    )
    raw = get_llm_client().generate(prompt, system="Kamu adalah editor live clipper profesional.")
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if m:
        try:
            d = json.loads(m.group(0))
            st = max(0.0, float(d.get("start", 0)))
            en = min(chunk_dur, float(d.get("end", min(chunk_dur, st + 30))))
            if en - st >= 5.0:
                return {
                    "hook_score": int(d.get("hook_score", 7)),
                    "start": st,
                    "end": en,
                    "title": str(d.get("title") or "Live Highlight"),
                    "caption": str(d.get("caption") or ""),
                    "hashtags": str(d.get("hashtags") or "#fyp #shorts #live"),
                }
        except Exception:
            pass

    full = " ".join(s["text"] for s in sentences)
    return {
        "hook_score": 7,
        "start": sentences[0]["start"],
        "end": min(chunk_dur, sentences[-1]["end"]),
        "title": full[:55] or "Live Highlight",
        "caption": full[:140],
        "hashtags": "#fyp #shorts #live",
    }


def _render_live_clip(
    chunk_path: Path,
    ass_path: Path,
    output_path: Path,
    start: float,
    end: float,
    layout: str,
    on_progress: Any = None,
) -> None:
    try:
        ass_escaped = ass_path.relative_to(BASE_DIR).as_posix()
    except ValueError:
        ass_escaped = ass_path.as_posix().replace(":", "\\:")

    dur = max(1.0, end - start)
    if layout == "blur":
        vf = (
            "[0:v]scale=270:480:force_original_aspect_ratio=increase,"
            "crop=270:480,boxblur=8:2,scale=1080:1920:flags=bilinear,setsar=1[bg];"
            "[0:v]scale=1080:1920:force_original_aspect_ratio=decrease,setsar=1[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,ass='{ass_escaped}'[vout]"
        )
        fargs = ["-filter_complex", vf, "-map", "[vout]", "-map", "0:a:0?"]
    elif layout == "pad":
        fargs = [
            "-vf",
            f"scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black,ass='{ass_escaped}'",
        ]
    else:
        fargs = ["-vf", f"crop=ih*9/16:ih,scale=1080:1920,ass='{ass_escaped}'"]

    ffmpeg_helper.run(
        [
            "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(chunk_path),
            *fargs,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart",
            str(output_path),
        ],
        on_progress=on_progress,
    )


def run(input_data: dict[str, Any], job: Job) -> dict[str, Any]:
    url = str(input_data.get("url") or "").strip()
    if not url:
        raise ValueError("Link Live YouTube wajib diisi.")

    watch_minutes = int(input_data.get("watch_minutes") or 5)
    chunk_seconds = int(input_data.get("chunk_seconds") or 60)
    max_clips = int(input_data.get("max_clips") or 3)
    language = str(input_data.get("language") or "id")
    layout = str(input_data.get("layout") or "blur")

    job.update(5, "Mengambil stream URL livestream...")
    stream_url, yt_title, yt_uploader = _get_live_stream_info(url)
    job.input_data["source_title"] = f"{yt_title} — {yt_uploader}" if yt_uploader else yt_title
    job._persist()

    total_chunks = max(1, (watch_minutes * 60) // chunk_seconds)
    videos: list[dict[str, Any]] = []

    for idx in range(total_chunks):
        if len(videos) >= max_clips:
            break
        pct = 10 + int((idx / total_chunks) * 85)
        job.update(pct, f"Merekam segmen live {idx + 1}/{total_chunks} ({chunk_seconds}s)...")

        chunk_path = job.output_dir / f"_live_chunk_{idx + 1}.mp4"
        try:
            ffmpeg_helper.run(
                ["-i", stream_url, "-t", str(chunk_seconds), "-c", "copy", str(chunk_path)]
            )
            job.update(pct + 5, f"Mentranskrip & memilih momen segmen {idx + 1}...")
            sentences, words = _transcribe_chunk(chunk_path, job.output_dir, language)
            if not sentences:
                continue

            moment = _pick_best_moment(sentences, float(chunk_seconds))
            if moment.get("hook_score", 0) < 8:
                job.log(f"Segmen {idx + 1} dilewati (skor {moment.get('hook_score', 0)}/10 < 8)")
                continue
            clip_idx = len(videos) + 1
            ass_path = job.output_dir / f"live_{clip_idx}.ass"
            write_word_ass_subtitles(words, moment["start"], moment["end"], ass_path)

            out_name = f"live_clip_{clip_idx}.mp4"
            _render_live_clip(
                chunk_path, ass_path, job.output_dir / out_name,
                moment["start"], moment["end"], layout, on_progress=job.log
            )
            ass_path.unlink(missing_ok=True)

            videos.append(
                {
                    "filename": out_name,
                    "url": f"/outputs/{job.id}/{out_name}",
                    "title": moment["title"],
                    "caption": moment["caption"],
                    "hashtags": moment["hashtags"],
                }
            )
        finally:
            chunk_path.unlink(missing_ok=True)

    job.update(98, "Selesai memantau livestream.")
    return {"videos": videos}
