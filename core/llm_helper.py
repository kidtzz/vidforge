"""LLM client abstraction and provider implementations."""

from __future__ import annotations

from abc import ABC, abstractmethod

import httpx

from core.config import settings


class LLMClient(ABC):
    """Abstract base class for LLM providers."""

    @abstractmethod
    def generate(self, prompt: str, system: str = "") -> str:
        """Generate text completion from a prompt."""


class MockLLMClient(LLMClient):
    """Offline mock LLM client for testing and local development."""

    def generate(self, prompt: str, system: str = "") -> str:
        snippet = prompt.strip().splitlines()[0][:60] if prompt.strip() else "VidForge"
        return (
            f"Judul: {snippet}\n"
            f"Caption: Video pendek dibuat otomatis oleh VidForge untuk '{snippet}'.\n"
            "Hashtag: #vidforge #shorts #reels #tiktok"
        )


class OpenAICompatibleLLMClient(LLMClient):
    """Client for OpenAI and OpenAI-compatible chat completion APIs."""

    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        if not api_key:
            raise ValueError(
                "LLM_API_KEY belum diisi di file .env untuk provider 'openai'."
            )
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model

    def generate(self, prompt: str, system: str = "") -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        resp = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model, "messages": messages},
            timeout=180.0,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()


class GeminiLLMClient(LLMClient):
    """Native Google Gemini REST API client."""

    def __init__(self, api_key: str, model: str) -> None:
        if not api_key:
            raise ValueError("LLM_API_KEY belum diisi di file .env untuk provider 'gemini'.")
        self.api_key = api_key
        self.model = model

    def generate(self, prompt: str, system: str = "") -> str:
        import time

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )
        body: dict = {"contents": [{"parts": [{"text": prompt}]}]}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}

        last_err = ""
        for attempt in range(3):
            resp = httpx.post(url, json=body, timeout=180.0)
            if not resp.is_error:
                return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            last_err = f"Gemini error {resp.status_code}: {resp.text}"
            if resp.status_code in (429, 503) and attempt < 2:
                time.sleep(3)
                continue
            break

        if settings.groq_api_key:
            return OpenAICompatibleLLMClient(
                api_key=settings.groq_api_key,
                base_url="https://api.groq.com/openai/v1",
                model="llama-3.3-70b-versatile",
            ).generate(prompt, system)
        raise RuntimeError(last_err)


class ClaudeLLMClient(LLMClient):
    """Anthropic Claude Messages API client."""

    def __init__(self, api_key: str, model: str) -> None:
        if not api_key:
            raise ValueError("CLAUDE_API_KEY belum diisi di file .env.")
        self.api_key = api_key
        self.model = model

    def generate(self, prompt: str, system: str = "") -> str:
        body: dict = {
            "model": self.model,
            "max_tokens": 2048,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            body["system"] = system
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json=body,
            timeout=180.0,
        )
        if resp.is_error:
            raise RuntimeError(f"Claude error {resp.status_code}: {resp.text}")
        return resp.json()["content"][0]["text"].strip()


def get_llm_client(
    provider: str | None = None, model: str | None = None
) -> LLMClient:
    """Factory returning the configured LLMClient (with optional per-module override)."""
    prov = (provider or settings.llm_provider).lower()
    mdl = model or settings.llm_model
    if prov == "mock":
        return MockLLMClient()
    if prov == "gemini":
        return GeminiLLMClient(api_key=settings.llm_api_key, model=mdl)
    if prov == "claude":
        return ClaudeLLMClient(
            api_key=settings.claude_api_key,
            model=model or settings.claude_model,
        )
    if prov == "openai":
        return OpenAICompatibleLLMClient(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            model=mdl,
        )
    raise ValueError(
        f"LLM_PROVIDER '{prov}' tidak dikenal. Gunakan 'mock' atau 'openai'."
    )
