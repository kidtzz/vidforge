"""TikTok Content Posting API v2 uploader (Inbox / Draft upload)."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any

import httpx

from core.config import CREDENTIALS_DIR, settings

TOKEN_FILE = CREDENTIALS_DIR / "tiktok_token.json"
REDIRECT_URI = f"http://{settings.host}:{settings.port}/api/tiktok/callback"
_PKCE_VERIFIERS: dict[str, str] = {}


def _token_path(account: str = "akun1") -> Path:
    safe_acc = "".join(c for c in account if c.isalnum() or c in ("_", "-")) or "akun1"
    p = CREDENTIALS_DIR / f"tiktok_token_{safe_acc}.json"
    if safe_acc == "akun1" and not p.exists() and TOKEN_FILE.exists():
        return TOKEN_FILE
    return p


def get_auth_url(account: str = "akun1") -> str:
    if not settings.tiktok_client_key:
        raise ValueError("TIKTOK_CLIENT_KEY belum diisi di .env.")
    safe_acc = "".join(c for c in account if c.isalnum() or c in ("_", "-")) or "akun1"
    verifier = secrets.token_urlsafe(48)
    _PKCE_VERIFIERS[safe_acc] = verifier
    challenge = hashlib.sha256(verifier.encode("ascii")).hexdigest()
    params = urllib.parse.urlencode(
        {
            "client_key": settings.tiktok_client_key,
            "scope": "video.upload",
            "response_type": "code",
            "redirect_uri": REDIRECT_URI,
            "state": f"vidforge:{safe_acc}",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    return f"https://www.tiktok.com/v2/auth/authorize/?{params}"


def exchange_code(code: str, state: str = "") -> dict[str, Any]:
    account = state.split(":", 1)[1] if ":" in state else "akun1"
    token_data: dict[str, str] = {
        "client_key": settings.tiktok_client_key,
        "client_secret": settings.tiktok_client_secret,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": REDIRECT_URI,
    }
    if account in _PKCE_VERIFIERS:
        token_data["code_verifier"] = _PKCE_VERIFIERS.pop(account)
    body = urllib.parse.urlencode(token_data)
    proc = subprocess.run(
        [
            "curl.exe", "-k", "-s", "-X", "POST",
            "https://open.tiktokapis.com/v2/oauth/token/",
            "-H", "Content-Type: application/x-www-form-urlencoded",
            "-d", body,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"TikTok token curl error: {proc.stderr}")
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"TikTok token non-JSON response: {proc.stdout[:300]}")
    if "access_token" not in data:
        raise RuntimeError(f"TikTok OAuth gagal: {data}")
    _token_path(account).write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def _get_access_token(account: str = "akun1") -> str | None:
    tf = _token_path(account)
    if not tf.exists():
        return None
    data = json.loads(tf.read_text(encoding="utf-8"))
    return data.get("access_token")


def upload_tiktok_inbox(video_path: Path, account: str = "akun1") -> dict[str, Any]:
    """Upload MP4 to TikTok Inbox/Drafts via Content Posting API v2."""
    token = _get_access_token(account)
    if not token:
        raise PermissionError("TIKTOK_AUTH_REQUIRED")
    if not video_path.exists():
        raise FileNotFoundError(f"File video tidak ditemukan: {video_path}")

    size = video_path.stat().st_size
    init_resp = httpx.post(
        "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=UTF-8",
        },
        json={
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": size,
                "chunk_size": size,
                "total_chunk_count": 1,
            }
        },
        timeout=30.0,
        verify=False,
    )
    if init_resp.status_code == 401:
        raise PermissionError("TIKTOK_AUTH_REQUIRED")
    init_resp.raise_for_status()
    init_data = init_resp.json().get("data", {})
    upload_url = init_data.get("upload_url")
    publish_id = init_data.get("publish_id")
    if not upload_url:
        raise RuntimeError(f"TikTok init gagal: {init_resp.text}")

    video_bytes = video_path.read_bytes()
    put_resp = httpx.put(
        upload_url,
        headers={
            "Content-Range": f"bytes 0-{size - 1}/{size}",
            "Content-Type": "video/mp4",
        },
        content=video_bytes,
        timeout=120.0,
        verify=False,
    )
    put_resp.raise_for_status()
    return {"status": "uploaded", "publish_id": publish_id}


def get_tiktok_analytics(account: str = "akun1") -> dict[str, Any]:
    """Fetch recent TikTok videos & stats (requires video.list scope)."""
    token = _get_access_token(account)
    if not token:
        return {"connected": False, "videos": []}

    proc = subprocess.run(
        [
            "curl.exe", "-k", "-s", "-X", "POST",
            "https://open.tiktokapis.com/v2/video/list/?fields=id,title,share_url,view_count,like_count,comment_count,share_count",
            "-H", f"Authorization: Bearer {token}",
            "-H", "Content-Type: application/json",
            "-d", '{"max_count": 15}',
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"TikTok analytics curl error: {proc.stderr}")
    data = json.loads(proc.stdout or "{}")
    if data.get("error", {}).get("code") not in (None, "ok"):
        raise RuntimeError(data["error"].get("message") or str(data["error"]))

    vids = []
    for v in data.get("data", {}).get("videos", []):
        vids.append(
            {
                "id": v.get("id", ""),
                "title": v.get("title") or "TikTok Video",
                "url": v.get("share_url") or "https://www.tiktok.com",
                "views": int(v.get("view_count") or 0),
                "likes": int(v.get("like_count") or 0),
                "comments": int(v.get("comment_count") or 0),
            }
        )
    return {"connected": True, "videos": vids}
