"""Application configuration loaded from .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    host: str = os.getenv("HOST", "127.0.0.1")
    port: int = int(os.getenv("PORT", "8000"))
    output_dir: Path = BASE_DIR / os.getenv("OUTPUT_DIR", "outputs")
    ffmpeg_path: str = os.getenv("FFMPEG_PATH", "ffmpeg")

    llm_provider: str = os.getenv("LLM_PROVIDER", "mock").lower()
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_base_url: str = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
    llm_model: str = os.getenv("LLM_MODEL", "gpt-4o-mini")

    tts_provider: str = os.getenv("TTS_PROVIDER", "mock").lower()
    tts_api_key: str = os.getenv("TTS_API_KEY", "")
    tts_base_url: str = os.getenv("TTS_BASE_URL", "https://api.openai.com/v1")
    tts_model: str = os.getenv("TTS_MODEL", "tts-1")
    tts_voice: str = os.getenv("TTS_VOICE", "alloy")

    image_provider: str = os.getenv("IMAGE_PROVIDER", "placeholder").lower()
    image_api_key: str = os.getenv("IMAGE_API_KEY", "")
    image_base_url: str = os.getenv("IMAGE_BASE_URL", "https://api.openai.com/v1")
    image_model: str = os.getenv("IMAGE_MODEL", "dall-e-3")

    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    parallel_render: bool = os.getenv("PARALLEL_RENDER", "false").lower() == "true"
    video_encoder: str = os.getenv("VIDEO_ENCODER", "libx264")
    tiktok_client_key: str = os.getenv("TIKTOK_CLIENT_KEY", "")
    tiktok_client_secret: str = os.getenv("TIKTOK_CLIENT_SECRET", "")
    claude_api_key: str = os.getenv("CLAUDE_API_KEY", "")
    claude_model: str = os.getenv("CLAUDE_MODEL", "claude-3-5-sonnet-latest")
    watermark_text: str = os.getenv("WATERMARK_TEXT", "")


settings = Settings()
settings.output_dir.mkdir(parents=True, exist_ok=True)
CREDENTIALS_DIR = BASE_DIR / "credentials"
CREDENTIALS_DIR.mkdir(parents=True, exist_ok=True)
if Path(settings.ffmpeg_path).is_file():
    _ff_dir = str(Path(settings.ffmpeg_path).parent)
    if _ff_dir not in os.environ.get("PATH", ""):
        os.environ["PATH"] = f"{_ff_dir}{os.pathsep}{os.environ.get('PATH', '')}"
