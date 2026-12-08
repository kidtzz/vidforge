"""Background Auto-Schedule for fetching latest videos from target YouTube channels."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

from core.config import BASE_DIR
from core.job_queue import job_queue

SCHEDULE_FILE = BASE_DIR / "schedules.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "enabled": False,
    "interval_hours": 6,
    "channels": [
        {"handle": "@WindahBasudara", "layout": "split_game", "num_clips": 3, "duration": 40},
        {"handle": "@deanDEANKT", "layout": "split_game", "num_clips": 3, "duration": 40},
        {"handle": "@TimothyRonald", "layout": "blur", "num_clips": 3, "duration": 45},
    ],
    "processed_urls": [],
    "last_run": None,
}


class AutoScheduler:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running = False
        if not SCHEDULE_FILE.exists():
            self.save_config(DEFAULT_CONFIG)

    def load_config(self) -> dict[str, Any]:
        with self._lock:
            if not SCHEDULE_FILE.exists():
                return dict(DEFAULT_CONFIG)
            return json.loads(SCHEDULE_FILE.read_text(encoding="utf-8"))

    def save_config(self, cfg: dict[str, Any]) -> None:
        with self._lock:
            SCHEDULE_FILE.write_text(
                json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8"
            )

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        t = threading.Thread(target=self._loop, daemon=True)
        t.start()

    def _loop(self) -> None:
        while self._running:
            cfg = self.load_config()
            if cfg.get("enabled"):
                try:
                    self.run_once()
                except Exception:
                    pass
            sleep_sec = max(1, int(cfg.get("interval_hours", 6))) * 3600
            time.sleep(min(sleep_sec, 300))

    def run_once(self) -> list[str]:
        import yt_dlp
        from modules.youtube_clips.module import run as yt_run

        cfg = self.load_config()
        processed = set(cfg.get("processed_urls", []))
        started_jobs: list[str] = []

        for ch in cfg.get("channels", []):
            handle = str(ch.get("handle") or "").strip()
            if not handle:
                continue
            url = f"https://www.youtube.com/{handle}/videos"
            try:
                opts = {
                    "extract_flat": True,
                    "playlistend": 1,
                    "quiet": True,
                    "no_warnings": True,
                }
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(url, download=False)
                entries = info.get("entries") or []
                if not entries:
                    continue
                vid_id = entries[0].get("id")
                if not vid_id:
                    continue
                vid_url = f"https://www.youtube.com/watch?v={vid_id}"
                if vid_url in processed:
                    continue

                job = job_queue.submit(
                    "youtube_clips",
                    {
                        "url": vid_url,
                        "num_clips": int(ch.get("num_clips", 3)),
                        "target_duration": int(ch.get("duration", 40)),
                        "language": "id",
                        "layout": ch.get("layout", "blur"),
                    },
                    yt_run,
                )
                processed.add(vid_url)
                started_jobs.append(job.id)
            except Exception:
                continue

        cfg["processed_urls"] = list(processed)[-100:]
        cfg["last_run"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self.save_config(cfg)
        return started_jobs


auto_scheduler = AutoScheduler()
