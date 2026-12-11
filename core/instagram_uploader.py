import os
import time
from typing import Any

import httpx

GRAPH_API_BASE = "https://graph.facebook.com/v21.0"


def upload_instagram_reel(
    job_id: str,
    filename: str,
    caption: str = "",
    account: str = "akun1",
) -> dict[str, Any]:
    """Publish a rendered clip as an Instagram Reel via Meta Graph API."""
    suffix = "" if account == "akun1" else f"_{account.upper()}"
    ig_user_id = (os.getenv(f"IG_USER_ID{suffix}", "") or os.getenv("IG_USER_ID", "")).strip()
    ig_token = (os.getenv(f"IG_ACCESS_TOKEN{suffix}", "") or os.getenv("IG_ACCESS_TOKEN", "")).strip()
    public_base = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")

    if not ig_user_id or not ig_token:
        raise RuntimeError(
            f"IG_USER_ID{suffix} atau IG_ACCESS_TOKEN{suffix} belum diisi di .env."
        )
    if not public_base or not public_base.startswith("https://"):
        raise RuntimeError(
            "PUBLIC_BASE_URL (HTTPS, misal URL ngrok/Cloudflare) belum diisi di .env agar Meta bisa mengambil video."
        )

    video_url = f"{public_base}/outputs/{job_id}/{filename}"

    # 1. Create media container
    create_resp = httpx.post(
        f"{GRAPH_API_BASE}/{ig_user_id}/media",
        data={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "access_token": ig_token,
        },
        timeout=60.0,
    )
    create_data = create_resp.json()
    if not create_resp.is_success or "id" not in create_data:
        err_msg = create_data.get("error", {}).get("message") or create_resp.text
        raise RuntimeError(f"Gagal membuat container Instagram: {err_msg}")

    creation_id = create_data["id"]

    # 2. Poll container status until FINISHED
    for _ in range(30):
        time.sleep(2)
        st_resp = httpx.get(
            f"{GRAPH_API_BASE}/{creation_id}",
            params={"fields": "status_code", "access_token": ig_token},
            timeout=30.0,
        )
        st_data = st_resp.json()
        status = st_data.get("status_code")
        if status == "FINISHED":
            break
        if status == "ERROR":
            raise RuntimeError(f"Instagram gagal memproses video: {st_data}")
    else:
        raise RuntimeError("Timeout menunggu Instagram memproses video.")

    # 3. Publish Reel
    pub_resp = httpx.post(
        f"{GRAPH_API_BASE}/{ig_user_id}/media_publish",
        data={"creation_id": creation_id, "access_token": ig_token},
        timeout=60.0,
    )
    pub_data = pub_resp.json()
    if not pub_resp.is_success or "id" not in pub_data:
        err_msg = pub_data.get("error", {}).get("message") or pub_resp.text
        raise RuntimeError(f"Gagal publish Reel ke Instagram: {err_msg}")

    return {"status": "published", "id": pub_data["id"]}
