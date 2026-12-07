"""FFmpeg helper utilities for 9:16 short video generation."""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path
from typing import Callable

from core.config import settings


class FFmpegNotFoundError(RuntimeError):
    """Raised when FFmpeg binary cannot be found."""


class FFmpegExecutionError(RuntimeError):
    """Raised when an FFmpeg command fails."""


class FFmpegHelper:
    """Wrapper around FFmpeg CLI for common 9:16 video operations."""

    def __init__(self, ffmpeg_path: str | None = None) -> None:
        self.ffmpeg_path = ffmpeg_path or settings.ffmpeg_path

    def check_available(self) -> str:
        """Verify FFmpeg is installed and return the resolved executable path."""
        resolved = shutil.which(self.ffmpeg_path)
        if not resolved:
            raise FFmpegNotFoundError(
                f"FFmpeg tidak ditemukan ('{self.ffmpeg_path}'). "
                "Install FFmpeg terlebih dahulu atau set FFMPEG_PATH di file .env. "
                "Lihat README.md untuk panduan instalasi."
            )
        return resolved

    def run(
        self,
        args: list[str],
        on_progress: Callable[[str], None] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Run an FFmpeg command and optionally stream throttled progress lines."""
        exe = self.check_available()
        cmd = [exe, "-y", *args]
        if on_progress is None:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if proc.returncode != 0:
                raise FFmpegExecutionError(
                    f"FFmpeg gagal (exit code {proc.returncode}): {proc.stderr[-500:]}"
                )
            return proc

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        tail: list[str] = []
        last_emit = 0.0
        assert proc.stderr is not None
        for line in proc.stderr:
            clean = line.strip()
            if not clean:
                continue
            tail.append(clean)
            if len(tail) > 20:
                tail = tail[-20:]
            now = time.monotonic()
            if ("frame=" in clean or "time=" in clean) and (now - last_emit >= 2.0):
                on_progress(clean)
                last_emit = now

        rc = proc.wait()
        if rc != 0:
            raise FFmpegExecutionError(
                f"FFmpeg gagal (exit code {rc}): {' '.join(tail)[-500:]}"
            )
        return subprocess.CompletedProcess(cmd, rc, "", "\n".join(tail))

    def create_vertical_video(
        self,
        output_path: Path,
        duration: float = 5.0,
        bg_color: str = "0x1a1a2e",
        text: str = "VidForge",
        audio_path: Path | None = None,
    ) -> Path:
        """Create a 9:16 (1080x1920) MP4 video with optional text overlay and audio."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        safe_text = (
            text.replace("\\", "\\\\")
            .replace(":", "\\:")
            .replace("'", "\\'")
            .replace("\n", " ")
        )

        font_opt = ""
        win_font = Path("C:/Windows/Fonts/arial.ttf")
        if win_font.exists():
            font_opt = "fontfile='C\\:/Windows/Fonts/arial.ttf':"

        vf = (
            f"drawtext={font_opt}text='{safe_text}':fontcolor=white:fontsize=56:"
            "x=(w-text_w)/2:y=(h-text_h)/2"
        )

        args = [
            "-f",
            "lavfi",
            "-i",
            f"color=c={bg_color}:s=1080x1920:d={duration}:r=30",
        ]

        if audio_path and audio_path.exists():
            args.extend(["-i", str(audio_path), "-shortest"])

        args.extend(
            [
                "-vf",
                vf,
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(output_path),
            ]
        )

        self.run(args)
        return output_path


ffmpeg_helper = FFmpegHelper()
