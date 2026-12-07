"""Image generation client abstraction and provider implementations."""

from __future__ import annotations

import base64
from abc import ABC, abstractmethod
from pathlib import Path

import httpx

from core.config import settings
from core.ffmpeg_helper import ffmpeg_helper


class ImageClient(ABC):
    """Abstract base class for image generation providers."""

    @abstractmethod
    def generate(
        self, prompt: str, output_path: Path, size: str = "1024x1792"
    ) -> Path:
        """Generate an image from prompt and save it to output_path."""


class PlaceholderImageClient(ImageClient):
    """Offline placeholder image generator using FFmpeg."""

    def generate(
        self, prompt: str, output_path: Path, size: str = "1024x1792"
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        w, h = size.split("x")
        safe = (
            prompt[:60]
            .replace("\\", "\\\\")
            .replace(":", "\\:")
            .replace("'", "\\'")
            .replace("\n", " ")
        )
        font_opt = ""
        if Path("C:/Windows/Fonts/arial.ttf").exists():
            font_opt = "fontfile='C\\:/Windows/Fonts/arial.ttf':"

        vf = (
            f"drawtext={font_opt}text='{safe}':fontcolor=white:fontsize=36:"
            "x=(w-text_w)/2:y=(h-text_h)/2"
        )
        ffmpeg_helper.run(
            [
                "-f",
                "lavfi",
                "-i",
                f"color=c=0x1e293b:s={w}x{h}:d=1",
                "-vf",
                vf,
                "-vframes",
                "1",
                str(output_path),
            ]
        )
        return output_path


class OpenAIImageClient(ImageClient):
    """OpenAI-compatible image generation client."""

    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        if not api_key:
            raise ValueError(
                "IMAGE_API_KEY belum diisi di file .env untuk provider 'openai'."
            )
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model

    def generate(
        self, prompt: str, output_path: Path, size: str = "1024x1792"
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        resp = httpx.post(
            f"{self.base_url}/images/generations",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "prompt": prompt,
                "size": size,
                "response_format": "b64_json",
            },
            timeout=90.0,
        )
        resp.raise_for_status()
        b64 = resp.json()["data"][0]["b64_json"]
        output_path.write_bytes(base64.b64decode(b64))
        return output_path


class GeminiImageClient(ImageClient):
    """Google Gemini native image generation REST API client."""

    def __init__(
        self, api_key: str, model: str = "gemini-2.5-flash-image"
    ) -> None:
        if not api_key:
            raise ValueError(
                "IMAGE_API_KEY (Gemini API Key) belum diisi di file .env."
            )
        self.api_key = api_key
        self.model = model

    def generate(
        self, prompt: str, output_path: Path, size: str = "1024x1792"
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )
        resp = httpx.post(
            url,
            json={
                "contents": [{"parts": [{"text": f"Generate an illustration: {prompt}"}]}],
                "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
            },
            timeout=90.0,
        )
        if resp.is_error:
            raise RuntimeError(f"Gemini Image error {resp.status_code}: {resp.text}")
        parts = resp.json()["candidates"][0]["content"]["parts"]
        for p in parts:
            if "inlineData" in p:
                b64 = p["inlineData"]["data"]
                output_path.write_bytes(base64.b64decode(b64))
                return output_path
        raise RuntimeError(f"Gemini tidak mengembalikan gambar: {resp.text[:300]}")


class PollinationsImageClient(ImageClient):
    """Free Pollinations.ai image generation client (no API key required)."""

    def generate(
        self, prompt: str, output_path: Path, size: str = "1024x1792"
    ) -> Path:
        import urllib.parse

        output_path.parent.mkdir(parents=True, exist_ok=True)
        w, h = size.split("x")
        encoded = urllib.parse.quote(prompt, safe="")
        url = f"https://image.pollinations.ai/prompt/{encoded}?width={w}&height={h}&nologo=true"
        try:
            resp = httpx.get(url, follow_redirects=True, timeout=60.0)
            resp.raise_for_status()
            output_path.write_bytes(resp.content)
            return output_path
        except Exception:
            return PlaceholderImageClient().generate(prompt, output_path, size)


class HuggingFaceImageClient(ImageClient):
    """Hugging Face Inference API (FLUX.1-schnell) free image client."""

    def __init__(
        self, api_key: str, model: str = "stabilityai/stable-diffusion-xl-base-1.0"
    ) -> None:
        if not api_key:
            raise ValueError("IMAGE_API_KEY (Hugging Face token) belum diisi di .env.")
        self.api_key = api_key
        self.model = model

    def generate(
        self, prompt: str, output_path: Path, size: str = "1024x1792"
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        resp = httpx.post(
            f"https://router.huggingface.co/hf-inference/models/{self.model}",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"inputs": prompt},
            timeout=90.0,
        )
        if resp.is_error:
            raise RuntimeError(f"HuggingFace error {resp.status_code}: {resp.text}")
        output_path.write_bytes(resp.content)
        return output_path


def get_image_client(provider: str | None = None) -> ImageClient:
    """Factory returning the configured ImageClient (with optional override)."""
    prov = (provider or settings.image_provider).lower()
    if prov == "placeholder":
        return PlaceholderImageClient()
    if prov == "huggingface":
        return HuggingFaceImageClient(api_key=settings.image_api_key)
    if prov == "pollinations":
        return PollinationsImageClient()
    if prov == "gemini":
        return GeminiImageClient(api_key=settings.image_api_key)
    if prov == "openai":
        return OpenAIImageClient(
            api_key=settings.image_api_key,
            base_url=settings.image_base_url,
            model=settings.image_model,
        )
    raise ValueError(
        f"IMAGE_PROVIDER '{prov}' tidak dikenal. Gunakan 'placeholder', 'gemini', atau 'openai'."
    )
