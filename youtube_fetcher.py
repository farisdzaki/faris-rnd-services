import re
from typing import Dict, List, Optional, Tuple
import requests

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"


def extract_video_id(url_or_id: str) -> Optional[str]:
    """Ekstrak 11 karakter Video ID dari berbagai format URL YouTube."""
    text = url_or_id.strip()
    if not text:
        return None

    # Jika pengguna langsung memasukkan 11 karakter video ID
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", text):
        return text

    patterns = [
        r"(?:v=)([A-Za-z0-9_-]{11})",
        r"(?:youtu\.be/)([A-Za-z0-9_-]{11})",
        r"(?:youtube\.com/shorts/)([A-Za-z0-9_-]{11})",
        r"(?:youtube\.com/embed/)([A-Za-z0-9_-]{11})",
        r"(?:youtube\.com/live/)([A-Za-z0-9_-]{11})",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1)
    return None


def fetch_video_metadata(api_key: str, video_id: str) -> Dict:
    """Ambil judul video, nama kanal, jumlah tayangan, dan total komentar."""
    url = f"{YOUTUBE_API_BASE}/videos"
    params = {
        "part": "snippet,statistics",
        "id": video_id,
        "key": api_key,
    }
    resp = requests.get(url, params=params, timeout=20)
    data = resp.json()

    if resp.status_code != 200:
        err_msg = data.get("error", {}).get("message", "Gagal mengakses YouTube API.")
        raise RuntimeError(f"Error API ({resp.status_code}): {err_msg}")

    items = data.get("items", [])
    if not items:
        raise ValueError(f"Video dengan ID '{video_id}' tidak ditemukan atau bersifat privat.")

    item = items[0]
    snippet = item.get("snippet", {})
    stats = item.get("statistics", {})

    return {
        "video_id": video_id,
        "video_title": snippet.get("title", "Tanpa Judul"),
        "channel_title": snippet.get("channelTitle", "Tanpa Kanal"),
        "published_at": snippet.get("publishedAt", ""),
        "view_count": int(stats.get("viewCount", 0)),
        "comment_count": int(stats.get("commentCount", 0)),
    }


def fetch_youtube_comments(
    api_key: str,
    video_id: str,
    max_comments: int = 200,
    order: str = "relevance",
) -> Tuple[Dict, List[Dict]]:
    """
    Tarik komentar top-level dari satu video YouTube menggunakan YouTube Data API v3.
    order: 'relevance' (paling relevan/populer) atau 'time' (terbaru).
    """
    metadata = fetch_video_metadata(api_key, video_id)
    comments: List[Dict] = []
    next_page_token: Optional[str] = None
    url = f"{YOUTUBE_API_BASE}/commentThreads"

    while len(comments) < max_comments:
        batch_size = min(100, max_comments - len(comments))
        params = {
            "part": "snippet",
            "videoId": video_id,
            "maxResults": batch_size,
            "order": order,
            "textFormat": "plainText",
            "key": api_key,
        }
        if next_page_token:
            params["pageToken"] = next_page_token

        resp = requests.get(url, params=params, timeout=20)
        data = resp.json()

        if resp.status_code != 200:
            err = data.get("error", {})
            reason = ""
            if err.get("errors"):
                reason = err["errors"][0].get("reason", "")
            if reason == "commentsDisabled":
                raise RuntimeError(f"Kolom komentar dinonaktifkan pada video '{metadata['video_title']}'.")
            raise RuntimeError(f"Error menarik komentar ({resp.status_code}): {err.get('message', 'Unknown error')}")

        items = data.get("items", [])
        if not items:
            break

        for item in items:
            top = item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
            comments.append(
                {
                    "video_id": video_id,
                    "video_title": metadata["video_title"],
                    "channel_title": metadata["channel_title"],
                    "author": top.get("authorDisplayName", "Anonim"),
                    "comment_text": (top.get("textDisplay") or "").strip(),
                    "like_count": int(top.get("likeCount", 0)),
                    "reply_count": int(item.get("snippet", {}).get("totalReplyCount", 0)),
                    "published_at": top.get("publishedAt", ""),
                }
            )

        next_page_token = data.get("nextPageToken")
        if not next_page_token:
            break

    return metadata, comments
