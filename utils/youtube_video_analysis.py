import re
from utils.podcast import get_video_details, fetch_video_stats, extract_guest_name_from_video, get_guest_niche
from utils.podcast_questions import fetch_guest_questions, get_suggested_questions

def extract_video_id_from_url(youtube_url: str):
    patterns = [
        r'(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/|youtube\.com\/v\/)([a-zA-Z0-9_-]{11})',
        r'youtube\.com\/watch\?.*v=([a-zA-Z0-9_-]{11})',
        r'youtu\.be\/([a-zA-Z0-9_-]{11})',
        r'youtube\.com\/embed\/([a-zA-Z0-9_-]{11})',
        r'youtube\.com\/v\/([a-zA-Z0-9_-]{11})'
    ]
    for pattern in patterns:
        match = re.search(pattern, youtube_url)
        if match:
            return match.group(1)
    if len(youtube_url) == 11 and re.match(r'^[a-zA-Z0-9_-]+$', youtube_url):
        return youtube_url
    return None

def calculate_single_video_performance(video_data, guest_name):
    views = int(video_data.get("viewCount", 0) or 0)
    likes = int(video_data.get("likeCount", 0) or 0)
    comments = int(video_data.get("commentCount", 0) or 0)

    engagement_rate = ((likes + comments) / views * 100) if views > 0 else 0
    raw_GPI = calculate_video_performance_score(views, engagement_rate)

    description = video_data.get("description", "")
    questions = fetch_guest_questions(description) or []
    niche = None
    if not questions:
        niche = get_guest_niche(guest_name=guest_name) if guest_name else "General"

    return {
        "videoId": video_data.get("videoId", ""),
        "title": video_data.get("title", ""),
        "views": views,
        "likes": likes,
        "comments": comments,
        "engagement_rate": round(engagement_rate, 2),
        "raw_GPI": raw_GPI,
        "GPI_scaled": raw_GPI,
        "questions": questions,
        "niche": niche or "General",
        "thumbnail": video_data.get("thumbnails", {}).get("high", {}).get("url", ""),
        "publishedAt": video_data.get("publishedAt", ""),
        "duration": video_data.get("duration", ""),
        "description": video_data.get("description", "")
    }


def calculate_video_performance_score(views, engagement_rate):
    view_score = min(100, (views / 1000) ** 0.5 * 10) if views > 0 else 0
    engagement_score = min(100, engagement_rate * 10)
    performance_score = (view_score * 0.6) + (engagement_score * 0.4)
    return round(performance_score, 2)

def get_top_liked_comments(video_id, limit=50):
    import os
    import requests
    YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
    if not YOUTUBE_API_KEY:
        return []
    url = (
        f"https://www.googleapis.com/youtube/v3/commentThreads"
        f"?part=snippet&videoId={video_id}&maxResults={limit}&order=relevance&key={YOUTUBE_API_KEY}"
    )
    resp = requests.get(url, timeout=10)
    if resp.status_code != 200:
        return []
    data = resp.json()
    comments = []
    for item in data.get("items", []):
        snippet = item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
        comment_text = snippet.get("textDisplay", "")
        if comment_text:
            comments.append({
                "text": comment_text,
                "likeCount": snippet.get("likeCount", 0)
            })
    comments = sorted(comments, key=lambda x: x["likeCount"], reverse=True)
    return [comment["text"] for comment in comments[:limit]]

