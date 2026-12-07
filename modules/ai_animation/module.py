"""AI Animation module: dialogue LLM + ImageClient + edge-tts + FFmpeg animation."""

from __future__ import annotations

import asyncio
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from core.caption_helper import fmt_ass_time, words_from_script
from core.config import BASE_DIR, settings
from core.ffmpeg_helper import ffmpeg_helper
from core.image_helper import get_image_client
from core.job_queue import Job
from core.llm_helper import get_llm_client
from core.tts_helper import get_tts_client

NAME = "AI Animation"
DESCRIPTION = (
    "Buat video animasi dialog pendek 9:16 dengan karakter konsisten, "
    "voiceover edge-tts berbeda per karakter, caption berwarna, dan regenerate scene."
)

CHARACTERS_FILE = Path(__file__).resolve().parent / "characters.json"


def _load_presets() -> dict[str, Any]:
    return json.loads(CHARACTERS_FILE.read_text(encoding="utf-8"))


_PRESETS = _load_presets()

INPUT_SCHEMA = [
    {
        "name": "topic",
        "label": "Ide Cerita",
        "type": "textarea",
        "required": True,
        "default": "Dua kucing ngobrol soal gaji bulanan yang cepat habis",
        "placeholder": "Tulis ide cerita...",
    },
    {
        "name": "character_preset",
        "label": "Karakter",
        "type": "select",
        "required": True,
        "default": next(iter(_PRESETS.keys()), "kucing"),
        "options": [
            {"label": v["label"], "value": k} for k, v in _PRESETS.items()
        ],
    },
    {
        "name": "visual_style",
        "label": "Gaya Visual",
        "type": "select",
        "required": True,
        "default": "cartoon 2d",
        "options": [
            {"label": "Cartoon 2D", "value": "cartoon 2d"},
            {"label": "Anime", "value": "anime"},
            {"label": "3D Pixar Style", "value": "3d pixar"},
            {"label": "Pixel Art", "value": "pixel art"},
        ],
    },
    {
        "name": "duration",
        "label": "Durasi (detik)",
        "type": "number",
        "required": True,
        "default": 30,
        "min": 5,
        "max": 180,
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
        ],
    },
    {
        "name": "llm_provider",
        "label": "Provider LLM",
        "type": "select",
        "required": False,
        "default": "",
        "options": [
            {"label": "Default (Gemini)", "value": ""},
            {"label": "Gemini", "value": "gemini"},
            {"label": "Offline (Mock)", "value": "mock"},
            {"label": "OpenAI / Groq", "value": "openai"},
        ],
    },
    {
        "name": "llm_model",
        "label": "Model LLM",
        "type": "select",
        "required": False,
        "default": "",
        "options": [
            {"label": "Default (Gemini 3.5 Flash Lite)", "value": ""},
            {"label": "Gemini 3.5 Flash Lite", "value": "gemini-3.5-flash-lite"},
            {"label": "Gemini 2.5 Pro", "value": "gemini-2.5-pro"},
        ],
    },
    {
        "name": "image_provider",
        "label": "Provider Gambar",
        "type": "select",
        "required": False,
        "default": "",
        "options": [
            {"label": "Default (Hugging Face FLUX)", "value": ""},
            {"label": "Hugging Face (FLUX Gratis)", "value": "huggingface"},
            {"label": "Pollinations (Gratis)", "value": "pollinations"},
            {"label": "Gemini Imagen", "value": "gemini"},
            {"label": "OpenAI DALL-E", "value": "openai"},
            {"label": "Placeholder (Offline)", "value": "placeholder"},
        ],
    },
]


def _generate_dialogue(
    topic: str,
    chars: list[dict[str, Any]],
    duration: int,
    language: str,
) -> list[dict[str, Any]]:
    """Ask LLM for funny dialogue scenes, with safe mock fallback."""
    names = [c["name"] for c in chars]
    num_scenes = max(4, min(8, duration // 7))
    prompt = (
        f"Buatkan dialog lucu berdurasi sekitar {duration} detik tentang: '{topic}'.\n"
        f"Karakter: {', '.join(names)}.\n"
        f"Bahasa: {language}.\n"
        f"Pecah menjadi {num_scenes} scene dengan dialog yang cukup panjang agar total durasi mendekati {duration} detik. Kembalikan HANYA JSON array:\n"
        '[{"speaker": "Nama", "line": "kalimat", "expression": "ekspresi", "background": "latar singkat"}]'
    )
    llm = get_llm_client()
    raw = llm.generate(prompt, system="Kamu adalah penulis skrip animasi komedi pendek.")
    match = re.search(r"\[.*\]", raw, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, list) and data:
                return data
        except json.JSONDecodeError:
            pass

    c0, c1 = chars[0]["name"], chars[1]["name"]
    return [
        {
            "speaker": c0,
            "line": f"Eh {c1}, baru tanggal muda kok dompet udah tipis aja ya?",
            "expression": "kaget melihat dompet kosong",
            "background": "ruang tamu cozy dengan sofa",
        },
        {
            "speaker": c1,
            "line": "Lah sama! Gaji tuh cuma numpang lewat doang di rekening.",
            "expression": "ketawa pasrah sambil ngopi",
            "background": "meja makan dengan cangkir kopi",
        },
        {
            "speaker": c0,
            "line": "Katanya mau nabung, ujung-ujungnya checkout keranjang kuning terus.",
            "expression": "nyengir malu",
            "background": "ruang tamu dengan layar HP",
        },
        {
            "speaker": c1,
            "line": "Yang penting tetap semangat kerja lagi besok!",
            "expression": "semangat mengacungkan jempol",
            "background": "ruang tamu cerah",
        },
    ]


def _synthesize_tts(
    text: str, voice: str, output_mp3: Path, pitch: str = "+0Hz", rate: str = "+0%"
) -> float:
    if settings.tts_provider in ("elevenlabs", "openai"):
        get_tts_client().synthesize(text, output_mp3)
    else:
        import edge_tts

        async def _run() -> None:
            comm = edge_tts.Communicate(text, voice, pitch=pitch, rate=rate)
            await comm.save(str(output_mp3))

        asyncio.run(_run())
    exe = ffmpeg_helper.check_available()
    proc = subprocess.run(
        [exe, "-i", str(output_mp3)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", proc.stderr)
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    return 4.0


def _write_colored_ass(
    scenes_meta: list[dict[str, Any]], ass_path: Path
) -> None:
    """Write ASS subtitles with different highlight color per character."""
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1080\n"
        "PlayResY: 1920\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, "
        "Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,Arial,60,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,"
        "-1,0,0,0,100,100,0,0,1,4,2,2,60,60,220,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    events: list[str] = []
    offset = 0.0
    for sc in scenes_meta:
        dur = sc["duration"]
        color = sc["color"]
        words = words_from_script(sc["line"], dur)
        for i in range(0, len(words), 4):
            chunk = words[i : i + 4]
            for idx, aw in enumerate(chunk):
                ws = offset + aw["start"]
                we = offset + max(aw["start"] + 0.12, aw["end"])
                parts = []
                for j, w in enumerate(chunk):
                    safe = w["word"].replace("{", "").replace("}", "")
                    if j == idx:
                        parts.append(r"{\c" + color + r"}" + safe + r"{\c&HFFFFFF&}")
                    else:
                        parts.append(safe)
                events.append(
                    f"Dialogue: 0,{fmt_ass_time(ws)},{fmt_ass_time(we)},Default,,0,0,0,,{' '.join(parts)}"
                )
        offset += dur

    ass_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def _pick_bg_music() -> Path | None:
    music_dir = BASE_DIR / "assets" / "music"
    if not music_dir.exists():
        return None
    for ext in ("*.mp3", "*.wav", "*.m4a"):
        files = list(music_dir.glob(ext))
        if files:
            return files[0]
    return None


def _compose_final_video(
    scenes_meta: list[dict[str, Any]],
    output_dir: Path,
    output_path: Path,
    on_progress: Any = None,
    target_duration: int | None = None,
) -> None:
    """Animate each scene (zoom + talking bounce), burn colored ASS, mix bg music."""
    n = len(scenes_meta)
    inputs: list[str] = []
    filter_parts: list[str] = []

    for idx, sc in enumerate(scenes_meta):
        dur = sc["duration"]
        inputs.extend(["-loop", "1", "-framerate", "24", "-t", f"{dur:.2f}", "-i", sc["image_path"]])
        filter_parts.append(
            f"[{idx}:v]scale=1140:2026:force_original_aspect_ratio=increase,"
            f"crop=1080:1920:'30+20*sin(t*2)':'53+25*cos(t*3)',setsar=1,format=yuv420p[v{idx}]"
        )

    ass_path = output_dir / "dialogue.ass"
    _write_colored_ass(scenes_meta, ass_path)
    ass_escaped = ass_path.as_posix().replace(":", "\\:")

    v_concat = "".join(f"[v{i}]" for i in range(n))
    filter_parts.append(
        f"{v_concat}concat=n={n}:v=1:a=0,ass='{ass_escaped}'[vout]"
    )

    audio_start_idx = n
    a_concat = ""
    for idx, sc in enumerate(scenes_meta):
        inputs.extend(["-i", sc["audio_path"]])
        a_concat += f"[{audio_start_idx + idx}:a]"
    filter_parts.append(f"{a_concat}concat=n={n}:v=0:a=1[vo]")

    bg_music = _pick_bg_music()
    if bg_music:
        bg_idx = audio_start_idx + n
        inputs.extend(["-stream_loop", "-1", "-i", str(bg_music)])
        filter_parts.append(
            f"[{bg_idx}:a]volume=0.15[bgm];[vo][bgm]amix=inputs=2:duration=first[aout]"
        )
        a_map = "[aout]"
    else:
        a_map = "[vo]"

    t_args = ["-t", str(target_duration)] if target_duration else []
    ffmpeg_helper.run(
        [
            *inputs,
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[vout]",
            "-map",
            a_map,
            *t_args,
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(output_path),
        ],
        on_progress=on_progress,
    )


def regenerate_scene(job_dir: Path, scene_index: int) -> dict[str, Any]:
    """Regenerate a single scene's image and re-compose the final video."""
    meta_file = job_dir / "scenes.json"
    if not meta_file.exists():
        raise FileNotFoundError("scenes.json tidak ditemukan untuk job ini.")
    data = json.loads(meta_file.read_text(encoding="utf-8"))
    scenes_meta = data["scenes"]
    if scene_index < 0 or scene_index >= len(scenes_meta):
        raise ValueError(f"Index scene {scene_index} tidak valid.")

    sc = scenes_meta[scene_index]
    img_client = get_image_client(str(input_data.get("image_provider") or "").strip() or None)
    img_client.generate(sc["image_prompt"], Path(sc["image_path"]))

    out_path = job_dir / "animation.mp4"
    _compose_final_video(scenes_meta, job_dir, out_path)
    return {"status": "ok", "regenerated_scene": scene_index + 1}


def run(input_data: dict[str, Any], job: Job) -> dict[str, Any]:
    topic = str(input_data.get("topic") or "").strip()
    if not topic:
        raise ValueError("Ide cerita / topik wajib diisi.")

    preset_key = str(input_data.get("character_preset") or "kucing")
    preset = _PRESETS.get(preset_key) or next(iter(_PRESETS.values()))
    chars = preset["characters"]
    visual_style = str(input_data.get("visual_style") or "cartoon 2d")
    duration = int(input_data.get("duration") or 40)
    language = str(input_data.get("language") or "id")

    job.update(15, "Menulis dialog lucu dengan LLM...")
    scenes = _generate_dialogue(topic, chars, duration, language)

    img_client = get_image_client(str(input_data.get("image_provider") or "").strip() or None)
    scenes_meta: list[dict[str, Any]] = []
    total = len(scenes)

    for idx, sc in enumerate(scenes):
        pct = 25 + int((idx / max(1, total)) * 55)
        job.update(pct, f"Membuat gambar & suara scene {idx + 1}/{total}...")

        speaker_name = str(sc.get("speaker") or chars[idx % len(chars)]["name"])
        char_cfg = next(
            (c for c in chars if c["name"].lower() == speaker_name.lower()),
            chars[idx % len(chars)],
        )
        voice = char_cfg["voice_en"] if language == "en" else char_cfg["voice_id"]

        img_prompt = (
            f"{visual_style}, {char_cfg['prompt']}, {sc.get('expression', '')}, "
            f"background: {sc.get('background', 'cozy room')}, vertical 9:16"
        )
        img_path = job.output_dir / f"scene_{idx + 1}.png"
        img_client.generate(img_prompt, img_path)

        audio_path = job.output_dir / f"scene_{idx + 1}.mp3"
        sc_dur = _synthesize_tts(
            str(sc.get("line", "")),
            voice,
            audio_path,
            pitch=char_cfg.get("pitch", "+0Hz"),
            rate=char_cfg.get("rate", "+0%"),
        )

        scenes_meta.append(
            {
                "index": idx,
                "speaker": char_cfg["name"],
                "line": str(sc.get("line", "")),
                "color": char_cfg["color"],
                "image_prompt": img_prompt,
                "image_path": str(img_path),
                "audio_path": str(audio_path),
                "duration": sc_dur,
            }
        )

    (job.output_dir / "scenes.json").write_text(
        json.dumps({"scenes": scenes_meta}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    job.update(85, "Merender animasi & caption berwarna...")
    out_name = "animation.mp4"
    out_path = job.output_dir / out_name
    _compose_final_video(
        scenes_meta, job.output_dir, out_path, on_progress=job.log, target_duration=duration
    )

    job.update(98, "Menyelesaikan animasi...")
    return {
        "videos": [
            {
                "filename": out_name,
                "url": f"/outputs/{job.id}/{out_name}",
                "title": topic[:60],
                "caption": f"Animasi AI ({preset['label']}): {topic}",
                "hashtags": "#aianimation #animasilucu #shorts #vidforge",
                "scenes_count": len(scenes_meta),
            }
        ]
    }
