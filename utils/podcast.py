import requests
import re
from utils.youtube import get_youtube_data
import os
import math
from dotenv import load_dotenv
from pytrends.request import TrendReq
from isodate import parse_duration
load_dotenv()

PODCAST_KEYWORDS = ["podcast", "episode", "ep.", "talk", "interview", "fo"]
MIN_DURATION_SECONDS = 20 * 60
MAX_DURATION_SECONDS = 180 * 60
YOUTUBE_API_KEY= os.getenv("YOUTUBE_API_KEY")
SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
VIDEO_URL = "https://www.googleapis.com/youtube/v3/videos"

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

    title_score = keyword_score(title, PODCAST_KEYWORDS)
    desc_score = keyword_score(description, PODCAST_KEYWORDS)
    tag_score = sum(1 for t in tags if t in PODCAST_KEYWORDS) / max(len(PODCAST_KEYWORDS), 1)
    duration_score = 1.0 if MIN_DURATION_SECONDS <= duration_sec <= MAX_DURATION_SECONDS else 0.0
    playlist_score = 1.0 if video_id in podcast_playlist_ids else 0.0

    final_score = (title_score * weight_title +
                   desc_score * weight_desc +
                   tag_score * weight_tag +
                   duration_score * weight_duration +
                   playlist_score * 0.5)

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


def search_guest_episodes(guest_name, max_results=50, min_duration_minutes=20):
   
    params = {
        "part": "snippet",
        "q": f"{guest_name} podcast",
        "type": "video",
        "maxResults": max_results,
        "key": YOUTUBE_API_KEY
    }
    response = requests.get(SEARCH_URL, params=params).json()
    video_ids = []

    for item in response.get("items", []):
        video_ids.append(item["id"]["videoId"])

    if not video_ids:
        return []

    params = {
        "part": "contentDetails",
        "id": ",".join(video_ids),
        "key": YOUTUBE_API_KEY
    }
    response = requests.get(VIDEO_URL, params=params).json()
    filtered_ids = []

    for item in response.get("items", []):
        duration = parse_duration(item["contentDetails"]["duration"])
        if duration.total_seconds() >= min_duration_minutes * 60:
            filtered_ids.append(item["id"])

    return filtered_ids


def fetch_video_stats(video_ids):
   
    if not video_ids:
        return []

    params = {
        "part": "statistics",
        "id": ",".join(video_ids),
        "key": YOUTUBE_API_KEY
    }
    response = requests.get(VIDEO_URL, params=params).json()
    stats = []

    for item in response.get("items", []):
        video_data = {
            "videoId": item["id"],
            "views": int(item["statistics"].get("viewCount", 0)),
            "likes": int(item["statistics"].get("likeCount", 0)),
            "comments": int(item["statistics"].get("commentCount", 0))
        }
        stats.append(video_data)

    return stats


def fetch_google_trends_score(guest_name: str, timeframe="today 12-m", geo="IN"):
    
    try:
        pytrends = TrendReq(hl='en-US', tz=360)
        pytrends.build_payload([f"{guest_name} podcast"], cat=0, timeframe=timeframe, geo=geo, gprop='')
        data = pytrends.interest_over_time()
        if data.empty:
            return 0
        return int(data[guest_name].mean())
    except Exception:
        return 0


def calculate_guest_performance(stats, guest_name: str):
    
    if not stats:
        return {
            "videos": [],
            "youtube_gpi": 0,
            "google_trends_score": 0,
            "overall_gpi": 0
        }

    gpi_scores = []
    for s in stats:
        gpi = (s["views"] * 0.5) + (s["likes"] * 0.3) + (s["comments"] * 0.2)
        gpi_scores.append({
            "videoId": s["videoId"],
            "views": s["views"],
            "likes": s["likes"],
            "comments": s["comments"],
            "raw_GPI": gpi
        })

    max_gpi = max([v["raw_GPI"] for v in gpi_scores])
    for v in gpi_scores:
        v["GPI_scaled"] = round((math.log1p(v["raw_GPI"]) / math.log1p(max_gpi)) * 100, 2)

    youtube_gpi = round(sum([v["GPI_scaled"] for v in gpi_scores]) / len(gpi_scores), 2)
    trends_score = fetch_google_trends_score(guest_name)

    trends_score_scaled = min(trends_score, 100)

    overall_gpi = round((youtube_gpi * 0.7) + (trends_score_scaled * 0.3), 2)

    return {
        "videos": gpi_scores,
        "youtube_gpi": youtube_gpi,
        "google_trends_score": trends_score_scaled,
        "overall_gpi": overall_gpi
    }
    
    