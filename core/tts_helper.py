"""TTS client abstraction and provider implementations."""

from __future__ import annotations

import wave
from abc import ABC, abstractmethod
from pathlib import Path

import httpx

from core.config import settings


class TTSClient(ABC):
    """Abstract base class for Text-to-Speech providers."""

    @abstractmethod
    def synthesize(self, text: str, output_path: Path) -> Path:
        """Synthesize speech from text and save to output_path."""


class MockTTSClient(TTSClient):
    """Offline mock TTS client that writes a silent WAV file."""

    def synthesize(self, text: str, output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        sample_rate = 22050
        duration_sec = max(2, min(10, len(text.split()) // 2 + 2))
        num_frames = sample_rate * duration_sec

        with wave.open(str(output_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(b"\x00\x00" * num_frames)
        return output_path


class OpenAITTSClient(TTSClient):
    """OpenAI-compatible TTS client."""

    def __init__(
        self, api_key: str, base_url: str, model: str, voice: str
    ) -> None:
        if not api_key:
            raise ValueError(
                "TTS_API_KEY belum diisi di file .env untuk provider 'openai'."
            )
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.voice = voice

    def synthesize(self, text: str, output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        resp = httpx.post(
            f"{self.base_url}/audio/speech",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "input": text,
                "voice": self.voice,
            },
            timeout=60.0,
        )
        if resp.is_error:
            raise RuntimeError(
                f"ElevenLabs error {resp.status_code}: {resp.text}"
            )
        output_path.write_bytes(resp.content)
        return output_path


class ElevenLabsTTSClient(TTSClient):
    """ElevenLabs ultra-realistic multilingual TTS client."""

    def __init__(
        self,
        api_key: str,
        voice_id: str = "21m00Tcm4TlvDq8ikWAM",
        model_id: str = "eleven_multilingual_v2",
    ) -> None:
        if not api_key:
            raise ValueError(
                "TTS_API_KEY (ElevenLabs API Key) belum diisi di file .env."
            )
        self.api_key = api_key
        self.voice_id = voice_id
        self.model_id = model_id

    def synthesize(self, text: str, output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        resp = httpx.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{self.voice_id}",
            headers={"xi-api-key": self.api_key, "Accept": "audio/mpeg"},
            json={
                "text": text,
                "model_id": self.model_id,
                "voice_settings": {"stability": 0.45, "similarity_boost": 0.8},
            },
            timeout=60.0,
        )
        if resp.is_error:
            raise RuntimeError(
                f"ElevenLabs error {resp.status_code}: {resp.text}"
            )
        output_path.write_bytes(resp.content)
        return output_path


def get_tts_client() -> TTSClient:
    """Factory returning the configured TTSClient."""
    provider = settings.tts_provider
    if provider == "mock":
        return MockTTSClient()
    if provider == "elevenlabs":
        vid = settings.tts_voice
        if not vid or len(vid) < 15:
            vid = "JBFqnCBsd6RMkjVDRZzb"
        return ElevenLabsTTSClient(
            api_key=settings.tts_api_key,
            voice_id=vid,
        )
    if provider == "openai":
        return OpenAITTSClient(
            api_key=settings.tts_api_key,
            base_url=settings.tts_base_url,
            model=settings.tts_model,
            voice=settings.tts_voice,
        )
    raise ValueError(
        f"TTS_PROVIDER '{provider}' tidak dikenal. Gunakan 'mock', 'elevenlabs', atau 'openai'."
    )
