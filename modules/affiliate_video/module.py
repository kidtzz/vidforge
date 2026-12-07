"""Affiliate Video module: product photos + edge-tts + Ken Burns zoom/pan + 3 hook variants."""

from __future__ import annotations

import asyncio
import json
import re
import subprocess
from pathlib import Path
from typing import Any

import httpx
from bs4 import BeautifulSoup

from core.caption_helper import words_from_script, write_word_ass_subtitles
from core.config import BASE_DIR
from core.ffmpeg_helper import ffmpeg_helper
from core.job_queue import Job
from core.llm_helper import get_llm_client

NAME = "Affiliate Video"
DESCRIPTION = (
    "Buat 3 variasi video affiliate 9:16 dari foto produk, voiceover edge-tts, "
    "efek zoom/pan, caption animasi, dan musik latar."
)

INPUT_SCHEMA = [
    {
        "name": "product_url",
        "label": "Link Produk",
        "type": "text",
        "required": False,
        "default": "",
        "placeholder": "https://shopee.co.id/...",
    },
    {
        "name": "product_name",
        "label": "Nama Produk",
        "type": "text",
        "required": True,
        "default": "",
        "placeholder": "TWS Earbuds Pro",
    },
    {
        "name": "photos",
        "label": "Foto Produk",
        "type": "file",
        "multiple": True,
        "accept": "image/*",
        "required": True,
    },
    {
        "name": "selling_points",
        "label": "Keunggulan",
        "type": "textarea",
        "required": True,
        "default": "",
        "placeholder": "Tulis keunggulan produk...",
    },
    {
        "name": "price",
        "label": "Harga",
        "type": "text",
        "required": False,
        "default": "",
        "placeholder": "Rp 149.000",
    },
    {
        "name": "style",
        "label": "Gaya",
        "type": "select",
        "required": True,
        "default": "soft selling",
        "options": [
            {"label": "Soft Selling", "value": "soft selling"},
            {"label": "Hard Selling", "value": "hard selling"},
            {"label": "Review Jujur", "value": "review jujur"},
        ],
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
        "name": "voice",
        "label": "Suara",
        "type": "select",
        "required": True,
        "default": "id-ID-GadisNeural",
        "options": [
            {"label": "Indonesia - Gadis (Wanita)", "value": "id-ID-GadisNeural"},
            {"label": "Indonesia - Ardi (Pria)", "value": "id-ID-ArdiNeural"},
            {"label": "English - Jenny (Female)", "value": "en-US-JennyNeural"},
            {"label": "English - Guy (Male)", "value": "en-US-GuyNeural"},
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
]


def _try_scrape_product(url: str) -> tuple[str | None, str | None]:
    """Try fetching product title and og:image. Never raises on failure."""
    try:
        resp = httpx.get(
            url,
            headers={"User-Agent": "Mozilla/5.0"},
            follow_redirects=True,
            timeout=10.0,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        title_tag = soup.find("meta", property="og:title") or soup.find("title")
        title = (
            title_tag.get("content") if title_tag and title_tag.has_attr("content") else (title_tag.text if title_tag else None)
        )
        img_tag = soup.find("meta", property="og:image")
        img = img_tag.get("content") if img_tag and img_tag.has_attr("content") else None
        return (title.strip() if title else None), img
    except Exception:
        return None, None


def _generate_scripts(
    product_name: str,
    selling_points: str,
    price: str,
    style: str,
    language: str,
) -> list[dict[str, Any]]:
    """Generate 3 script variations with different hooks via LLM (with mock fallback)."""
    prompt = (
        f"Buatkan 3 variasi script video pendek (20-40 detik) untuk produk '{product_name}'.\n"
        f"Keunggulan: {selling_points}\n"
        f"Harga: {price or 'tidak disebutkan'}\n"
        f"Gaya: {style}\n"
        f"Bahasa: {language}\n"
        "Setiap variasi harus punya hook 3 detik pertama yang berbeda, 2-3 manfaat, "
        "dan ajakan beli ('link di bio/keranjang kuning').\n"
        "Kembalikan HANYA JSON array 3 objek:\n"
        '[{"hook": "...", "voiceover": "...", "title": "...", "caption": "...", "hashtags": "..."}]'
    )
    llm = get_llm_client()
    raw = llm.generate(prompt, system="Kamu adalah copywriter video affiliate profesional.")

    match = re.search(r"\[.*\]", raw, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, list) and len(data) >= 1:
                return data[:3]
        except json.JSONDecodeError:
            pass

    price_str = f" Cuma {price}!" if price else ""
    hooks = [
        f"Jangan beli {product_name} sebelum tahu ini!",
        f"Ini alasan {product_name} lagi viral banget!",
        f"Nyesel baru tahu {product_name} sekarang!",
    ]
    return [
        {
            "hook": h,
            "voiceover": (
                f"{h} {product_name} ini punya keunggulan: {selling_points}.{price_str} "
                "Buruan cek link di bio atau keranjang kuning sekarang!"
            ),
            "title": h,
            "caption": f"{h} {product_name} — {selling_points[:80]}",
            "hashtags": "#affiliate #racunshopee #tiktokshop #vidforge",
        }
        for h in hooks
    ]


def _synthesize_edge_tts(text: str, voice: str, output_mp3: Path) -> float:
    """Synthesize speech with edge-tts and return audio duration in seconds."""
    import edge_tts

    async def _run() -> None:
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(str(output_mp3))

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
    return 15.0


def _pick_bg_music() -> Path | None:
    music_dir = BASE_DIR / "assets" / "music"
    if not music_dir.exists():
        return None
    for ext in ("*.mp3", "*.wav", "*.m4a"):
        files = list(music_dir.glob(ext))
        if files:
            return files[0]
    return None


def _render_variant(
    photos: list[Path],
    audio_path: Path,
    audio_duration: float,
    ass_path: Path,
    output_path: Path,
    cta_text: str,
    bg_music: Path | None,
    on_progress: Any = None,
) -> None:
    """Render 9:16 video from photos (Ken Burns zoom/pan), voiceover, ASS, CTA, and music."""
    n = len(photos)
    scene_dur = max(2.0, audio_duration / n)
    frames_per_scene = int(scene_dur * 30)

    inputs: list[str] = []
    filter_parts: list[str] = []
    for idx, p in enumerate(photos):
        inputs.extend(["-loop", "1", "-t", f"{scene_dur:.2f}", "-i", str(p)])
        filter_parts.append(
            f"[{idx}:v]scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,zoompan=z='min(zoom+0.0015,1.15)':d={frames_per_scene}:"
            f"s=1080x1920:fps=30[v{idx}]"
        )

    concat_inputs = "".join(f"[v{i}]" for i in range(n))
    ass_escaped = ass_path.as_posix().replace(":", "\\:")

    cta_filter = ""
    if cta_text:
        safe_cta = (
            cta_text[:50]
            .replace("\\", "\\\\")
            .replace(":", "\\:")
            .replace("'", "\\'")
        )
        font_opt = ""
        if Path("C:/Windows/Fonts/arialbd.ttf").exists():
            font_opt = "fontfile='C\\:/Windows/Fonts/arialbd.ttf':"
        cta_start = max(0.0, audio_duration - 4.0)
        cta_filter = (
            f",drawtext={font_opt}text='{safe_cta}':fontcolor=yellow:fontsize=48:"
            "box=1:boxcolor=black@0.8:boxborderw=18:"
            f"x=(w-text_w)/2:y=240:enable='gte(t,{cta_start:.2f})'"
        )

    filter_parts.append(
        f"{concat_inputs}concat=n={n}:v=1:a=0,ass='{ass_escaped}'{cta_filter}[vout]"
    )

    vo_idx = n
    inputs.extend(["-i", str(audio_path)])

    if bg_music and bg_music.exists():
        bg_idx = n + 1
        inputs.extend(["-stream_loop", "-1", "-i", str(bg_music)])
        filter_parts.append(
            f"[{bg_idx}:a]volume=0.15[bgm];[{vo_idx}:a][bgm]amix=inputs=2:duration=first[aout]"
        )
        audio_map = "[aout]"
    else:
        audio_map = f"{vo_idx}:a"

    args = [
        *inputs,
        "-filter_complex",
        ";".join(filter_parts),
        "-map",
        "[vout]",
        "-map",
        audio_map,
        "-t",
        f"{audio_duration:.2f}",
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
    ]
    ffmpeg_helper.run(args, on_progress=on_progress)


def run(input_data: dict[str, Any], job: Job) -> dict[str, Any]:
    product_url = str(input_data.get("product_url") or "").strip()
    product_name = str(input_data.get("product_name") or "").strip()
    selling_points = str(input_data.get("selling_points") or "").strip()
    price = str(input_data.get("price") or "").strip()
    style = str(input_data.get("style") or "soft selling")
    language = str(input_data.get("language") or "id")
    voice = str(input_data.get("voice") or "id-ID-GadisNeural")
    photo_paths = [Path(p) for p in (input_data.get("photos") or []) if Path(p).exists()]

    if len(photo_paths) < 3:
        raise ValueError("Minimal upload 3 foto produk.")
    photo_paths = photo_paths[:8]

    if product_url:
        job.update(10, "Mencoba mengambil info produk dari link...")
        scraped_title, _ = _try_scrape_product(product_url)
        if scraped_title and not product_name:
            product_name = scraped_title
        elif not scraped_title:
            job.update(15, "Info: gagal ambil dari link, lanjut dengan input manual...")

    if not product_name:
        raise ValueError("Nama produk wajib diisi.")

    job.update(25, "Menulis 3 variasi script dengan LLM...")
    variants = _generate_scripts(product_name, selling_points, price, style, language)
    bg_music = _pick_bg_music()
    cta_text = f"{price} - Cek Keranjang Kuning!" if price else "Cek Link di Bio / Keranjang Kuning!"

    videos: list[dict[str, Any]] = []
    for idx, var in enumerate(variants, start=1):
        base_pct = 35 + (idx - 1) * 20
        job.update(base_pct, f"Membuat voiceover variasi {idx}/3 (edge-tts)...")
        vo_path = job.output_dir / f"vo_{idx}.mp3"
        dur = _synthesize_edge_tts(var["voiceover"], voice, vo_path)

        words = words_from_script(var["voiceover"], dur)
        ass_path = job.output_dir / f"var_{idx}.ass"
        write_word_ass_subtitles(words, 0.0, dur, ass_path)

        job.update(base_pct + 10, f"Merender video variasi {idx}/3...")
        out_name = f"affiliate_var_{idx}.mp4"
        out_path = job.output_dir / out_name
        _render_variant(
            photos=photo_paths,
            audio_path=vo_path,
            audio_duration=dur,
            ass_path=ass_path,
            output_path=out_path,
            cta_text=cta_text,
            bg_music=bg_music,
            on_progress=job.log,
        )
        vo_path.unlink(missing_ok=True)
        ass_path.unlink(missing_ok=True)

        videos.append(
            {
                "filename": out_name,
                "url": f"/outputs/{job.id}/{out_name}",
                "title": var.get("title") or f"Variasi {idx}: {product_name}",
                "caption": var.get("caption") or var["voiceover"],
                "hashtags": var.get("hashtags") or "#affiliate #vidforge",
            }
        )

    job.update(98, "Menyelesaikan 3 variasi video...")
    return {"videos": videos}
