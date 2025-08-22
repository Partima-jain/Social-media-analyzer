import requests
from utils.youtube import get_youtube_data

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

def fetch_youtube_podcast(channel_id: str):

    yt_data = get_youtube_data(channel_id=channel_id)
    if not yt_data or yt_data.get("error"):
        return {"error": yt_data.get("error", "No data")}
    channel = yt_data.get("channel_data", {})
    videos = yt_data.get("video_data", [])
    episodes = []
    for v in videos:
        episodes.append({
            "title": v.get("title"),
            "url": f"https://www.youtube.com/watch?v={v.get('video_id')}",
            "language": v.get("language"),
            "release_date": v.get("upload_date"),
        })
    return {
        "title": channel.get("channel_name"),
        "cover_image": channel.get("profile_picture_url"),
        "publisher": channel.get("channel_name"),
        "description": channel.get("description"),
        "episodes": episodes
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