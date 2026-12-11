import json
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any

from core.config import settings

MONITOR_FILE = Path(__file__).resolve().parent.parent / "data" / "channel_monitor.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "enabled": True,
    "interval_minutes": 5,
    "notify_new_video": True,
    "notify_live": True,
    "channels": [],
    "seen_ids": [],
    "notifications": [],
}

_lock = threading.Lock()
_thread_started = False


def _load_data() -> dict[str, Any]:
    if not MONITOR_FILE.exists():
        return dict(DEFAULT_CONFIG)
    try:
        data = json.loads(MONITOR_FILE.read_text(encoding="utf-8"))
        for k, v in DEFAULT_CONFIG.items():
            data.setdefault(k, v if not isinstance(v, list) else list(v))
        return data
    except Exception:
        return dict(DEFAULT_CONFIG)


def _save_data(data: dict[str, Any]) -> None:
    MONITOR_FILE.parent.mkdir(parents=True, exist_ok=True)
    MONITOR_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _normalize_channels(raw_channels: Any) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    if isinstance(raw_channels, str):
        raw_channels = [line.strip() for line in raw_channels.splitlines() if line.strip()]
    for item in (raw_channels or []):
        if isinstance(item, str):
            ch = item.strip()
            if ch:
                result.append({
                    "id": uuid.uuid4().hex[:8],
                    "channel": ch,
                    "enabled": True,
                    "notify_new_video": True,
                    "notify_live": True,
                })
        elif isinstance(item, dict) and str(item.get("channel", "")).strip():
            result.append({
                "id": str(item.get("id") or uuid.uuid4().hex[:8]),
                "channel": str(item["channel"]).strip(),
                "enabled": bool(item.get("enabled", True)),
                "notify_new_video": bool(item.get("notify_new_video", True)),
                "notify_live": bool(item.get("notify_live", True)),
            })
    return result


def get_settings() -> dict[str, Any]:
    with _lock:
        data = _load_data()
        return {
            "enabled": bool(data.get("enabled", True)),
            "interval_minutes": int(data.get("interval_minutes", 5)),
            "notify_new_video": bool(data.get("notify_new_video", True)),
            "notify_live": bool(data.get("notify_live", True)),
            "channels": _normalize_channels(data.get("channels", [])),
        }


def save_settings(payload: dict[str, Any]) -> dict[str, Any]:
    with _lock:
        data = _load_data()
        data["enabled"] = bool(payload.get("enabled", True))
        data["interval_minutes"] = max(1, min(1440, int(payload.get("interval_minutes", 5))))
        data["notify_new_video"] = bool(payload.get("notify_new_video", True))
        data["notify_live"] = bool(payload.get("notify_live", True))
        if "channels" in payload:
            data["channels"] = _normalize_channels(payload.get("channels", []))
        _save_data(data)
        return {
            "enabled": data["enabled"],
            "interval_minutes": data["interval_minutes"],
            "notify_new_video": data["notify_new_video"],
            "notify_live": data["notify_live"],
            "channels": _normalize_channels(data.get("channels", [])),
        }


def get_notifications() -> dict[str, Any]:
    with _lock:
        data = _load_data()
        notifs = list(data.get("notifications", []))
        unread = sum(1 for n in notifs if not n.get("read"))
        return {"notifications": notifs, "unread": unread}


def mark_all_read() -> None:
    with _lock:
        data = _load_data()
        for n in data.get("notifications", []):
            n["read"] = True
        _save_data(data)


def clear_notifications() -> None:
    with _lock:
        data = _load_data()
        data["notifications"] = []
        _save_data(data)


def _normalize_channel_url(ch: str, tab: str) -> str:
    ch = ch.strip().rstrip("/")
    if ch.startswith("http://") or ch.startswith("https://"):
        base = ch
    elif ch.startswith("@"):
        base = f"https://www.youtube.com/{ch}"
    else:
        base = f"https://www.youtube.com/@{ch}"
    if base.endswith("/videos") or base.endswith("/streams"):
        base = base.rsplit("/", 1)[0]
    return f"{base}/{tab}"


def _format_entry_date(e: dict[str, Any]) -> str:
    ts = e.get("release_timestamp") or e.get("timestamp")
    if ts:
        try:
            return datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%d")
        except Exception:
            pass
    ud = str(e.get("upload_date") or "").strip()
    if len(ud) == 8 and ud.isdigit():
        return f"{ud[:4]}-{ud[4:6]}-{ud[6:8]}"
    return datetime.now().strftime("%Y-%m-%d")


def _fetch_channel_entries(url: str) -> list[dict[str, Any]]:
    cmd = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--flat-playlist",
        "--extractor-args",
        "youtubetab:approximate_date;youtube:lang=id",
        "--add-header",
        "Accept-Language:id-ID,id;q=0.9",
        "--dump-single-json",
        "--playlist-end",
        "3",
        "--no-warnings",
        "--quiet",
        url,
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")
        if res.returncode != 0 or not res.stdout.strip():
            return []
        info = json.loads(res.stdout)
        return list(info.get("entries") or [])
    except Exception:
        return []


def _fetch_live_info(url: str) -> dict[str, Any] | None:
    cmd = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--dump-single-json",
        "--extractor-args",
        "youtube:lang=id",
        "--add-header",
        "Accept-Language:id-ID,id;q=0.9",
        "--no-download",
        "--no-warnings",
        "--quiet",
        url,
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=25, encoding="utf-8", errors="replace")
        if res.returncode != 0 or not res.stdout.strip():
            return None
        info = json.loads(res.stdout)
        if info.get("is_live") or info.get("live_status") == "is_live":
            return info
        return None
    except Exception:
        return None


def check_channels_now() -> dict[str, Any]:
    cfg = get_settings()
    channels = cfg.get("channels", [])
    if not channels:
        return {"checked": 0, "new_notifications": 0}

    new_items: list[dict[str, Any]] = []
    with _lock:
        data = _load_data()
        seen = set(data.get("seen_ids", []))

    ended_live_channels: set[str] = set()

    def _check_one(ch_obj: dict[str, Any]) -> list[dict[str, Any]]:
        if not ch_obj.get("enabled", True):
            return []
        ch = ch_obj["channel"]
        found: list[dict[str, Any]] = []
        if ch_obj.get("notify_new_video", True):
            for tab in ("videos", "streams"):
                entries = _fetch_channel_entries(_normalize_channel_url(ch, tab))
                for e in entries:
                    vid = e.get("id")
                    if not vid or vid in seen:
                        continue
                    seen.add(vid)
                    found.append({
                        "id": uuid.uuid4().hex[:10],
                        "type": "stream" if tab == "streams" else "video",
                        "channel": ch,
                        "title": e.get("title") or "Video Baru",
                        "url": e.get("url") or f"https://www.youtube.com/watch?v={vid}",
                        "video_id": vid,
                        "created_at": _format_entry_date(e),
                        "read": False,
                    })

        if ch_obj.get("notify_live", True):
            live_info = _fetch_live_info(_normalize_channel_url(ch, "live"))
            if live_info:
                vid = live_info.get("id")
                live_key = f"live:{vid}"
                if vid:
                    is_new_live = live_key not in seen
                    seen.add(live_key)
                    found.append({
                        "id": uuid.uuid4().hex[:10],
                        "type": "live",
                        "channel": ch,
                        "title": live_info.get("title") or "Sedang Live Streaming!",
                        "url": live_info.get("webpage_url") or f"https://www.youtube.com/watch?v={vid}",
                        "video_id": vid,
                        "created_at": _format_entry_date(live_info),
                        "read": not is_new_live,
                    })
            else:
                ended_live_channels.add(ch)
        return found

    with ThreadPoolExecutor(max_workers=min(6, max(1, len(channels)))) as pool:
        for res_list in pool.map(_check_one, channels):
            new_items.extend(res_list)

    with _lock:
        data = _load_data()
        existing = [
            n for n in data.get("notifications", [])
            if not (n.get("type") == "live" and n.get("channel") in ended_live_channels)
        ]
        if new_items:
            data["notifications"] = (new_items + existing)[:100]
        else:
            data["notifications"] = existing
        data["seen_ids"] = list(seen)[-500:]
        _save_data(data)

    return {"checked": len(channels), "new_notifications": len(new_items)}


def _monitor_loop() -> None:
    while True:
        try:
            cfg = get_settings()
            interval = max(1, int(cfg.get("interval_minutes", 5))) * 60
            if cfg.get("enabled") and cfg.get("channels"):
                check_channels_now()
        except Exception:
            interval = 300
        time.sleep(interval)


def start_monitor_thread() -> None:
    global _thread_started
    if _thread_started:
        return
    _thread_started = True
    t = threading.Thread(target=_monitor_loop, daemon=True)
    t.start()
