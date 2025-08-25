import requests
import re
from utils.youtube import get_youtube_data

PODCAST_KEYWORDS = ["podcast", "episode", "ep.", "talk", "interview", "fo"]
MIN_DURATION_SECONDS = 20 * 60
MAX_DURATION_SECONDS = 180 * 60

def duration_to_seconds(duration_str: str) -> int:
    parts = duration_str.split(":")
    try:
        if len(parts) == 3:
            h, m, s = map(int, parts)
            return h * 3600 + m * 60 + s
        elif len(parts) == 2:
            m, s = map(int, parts)
            return m * 60 + s
        else:
            return int(parts[0])
    except Exception:
        return 0

def keyword_score(text: str, keywords: list) -> float:
    """Return a score based on number of keyword matches in text."""
    text = text or ""
    text_lower = text.lower()
    score = 0
    for kw in keywords:
        if len(kw) <= 2:
            if kw.lower() in text_lower:
                score += 1
        else:
            if re.search(rf"\b{re.escape(kw)}\b", text, re.IGNORECASE):
                score += 1
    return score / max(len(keywords), 1)

def is_podcast(video: dict, podcast_playlist_ids: set, weight_title=0.4, weight_desc=0.3, weight_tag=0.2, weight_duration=0.1, threshold=0.3) -> bool:
    video_id = video.get("video_id")
    title = video.get("title", "")
    description = video.get("description", "")
    tags = [t.lower() for t in video.get("tags", [])] if video.get("tags") else []
    duration_str = video.get("duration_formatted", "") or video.get("duration", "")
    duration_sec = duration_to_seconds(duration_str)

    # Scores for each feature
    title_score = keyword_score(title, PODCAST_KEYWORDS)
    desc_score = keyword_score(description, PODCAST_KEYWORDS)
    tag_score = sum(1 for t in tags if t in PODCAST_KEYWORDS) / max(len(PODCAST_KEYWORDS), 1)
    duration_score = 1.0 if MIN_DURATION_SECONDS <= duration_sec <= MAX_DURATION_SECONDS else 0.0
    playlist_score = 1.0 if video_id in podcast_playlist_ids else 0.0

    # Weighted final score
    final_score = (title_score * weight_title +
                   desc_score * weight_desc +
                   tag_score * weight_tag +
                   duration_score * weight_duration +
                   playlist_score * 0.5)  # playlist match is strong indicator

    return final_score >= threshold


def extract_podcast_episodes(videos: list, playlist_data: list) -> list:
    podcast_playlist_ids = set()
    for playlist in playlist_data:
        if matches_keywords(playlist.get("title", ""), PODCAST_KEYWORDS):
            for vid in playlist.get("videos", []):
                vid_id = vid.get("video_id")
                if vid_id:
                    podcast_playlist_ids.add(vid_id)

    seen_ids = set()
    podcast_episodes = []
    for v in videos:
        vid_id = v.get("video_id")
        if not vid_id or vid_id in seen_ids:
            continue
        seen_ids.add(vid_id)

        if is_podcast(v, podcast_playlist_ids):
            podcast_episodes.append({
                "title": v.get("title"),
                "url": f"https://www.youtube.com/watch?v={vid_id}",
                "language": v.get("language"),
                "release_date": v.get("upload_date"),
                "description": v.get("description"),
                "thumbnails": v.get("thumbnail_url"),
                "duration": v.get("duration_formatted") or v.get("duration")
            })
    return podcast_episodes

def fetch_youtube_podcast(channel_id: str) -> dict:
    data = get_youtube_data(channel_id=channel_id)
    channel = data.get("channel_data", {})
    videos = data.get("video_data", [])
    playlists = data.get("playlist_data", [])

    podcast_episodes = extract_podcast_episodes(videos, playlists)

    return {
        "title": channel.get("channel_name"),
        "cover_image": channel.get("profile_picture_url"),
        "publisher": channel.get("channel_name"),
        "description": channel.get("description"),
        "episodes": podcast_episodes
    }

def analyze_guest_sentiment(comments: list, guest_name: str, sentiment_func):
    
    guest_comments = [c for c in comments if guest_name.lower() in c.lower()]
    if not guest_comments:
        return {"sentiment_score": None, "sample_comments": []}
    scores = [sentiment_func(c) for c in guest_comments]
    avg_score = sum(scores) / len(scores) if scores else None
    return {
        "sentiment_score": avg_score,
        "sample_comments": guest_comments[:5]
    }

def suggest_future_guests(existing_guests: list, audience_keywords: list, podcast_db: list):
    
    suggestions = []
    for entry in podcast_db:
        if entry["guest"] not in existing_guests and any(
            kw.lower() in entry.get("topic", "").lower() for kw in audience_keywords
        ):
            suggestions.append({
                "guest": entry["guest"],
                "topic": entry["topic"],
                "avg_views": entry.get("avg_views", 0)
            })
    suggestions = sorted(suggestions, key=lambda x: x["avg_views"], reverse=True)
    return suggestions[:5]

def fetch_spotify_podcast_metadata(spotify_show_id: str):
    
    base_url = f"https://api.spotify.com/v1/shows/{spotify_show_id}"
    headers = {"Accept": "application/json"}
    params = {"market": "US"}
    resp = requests.get(base_url, headers=headers, params=params)
    if resp.status_code != 200:
        return {"error": f"Spotify API error: {resp.status_code}"}
    show = resp.json()
    episodes = []
    next_url = show.get("episodes", {}).get("href")
    while next_url:
        ep_resp = requests.get(next_url, headers=headers)
        if ep_resp.status_code != 200:
            break
        ep_data = ep_resp.json()
        for ep in ep_data.get("items", []):
            episodes.append({
                "title": ep.get("name"),
                "url": ep.get("external_urls", {}).get("spotify"),
                "language": ep.get("language"),
                "release_date": ep.get("release_date")
            })
        next_url = ep_data.get("next")
    return {
        "title": show.get("name"),
        "cover_image": show.get("images", [{}])[0].get("url"),
        "publisher": show.get("publisher"),
        "description": show.get("description"),
        "episodes": episodes
    }

