import os
import requests
import urllib.parse
from datetime import datetime

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

def search_channel_id(channel_name):
    search_url = (
        f"https://www.googleapis.com/youtube/v3/search"
        f"?part=snippet&type=channel&q={urllib.parse.quote(channel_name)}"
        f"&key={YOUTUBE_API_KEY}&maxResults=1"
    )
    resp = requests.get(search_url)
    if resp.status_code == 200:
        items = resp.json().get("items", [])
        if items:
            return items[0]["snippet"]["channelId"]
    return None

def fetch_channel_data_from_youtube_api(channel_id):
    # Fetch channel statistics
    channel_url = (
        f"https://www.googleapis.com/youtube/v3/channels"
        f"?part=snippet,statistics&id={channel_id}&key={YOUTUBE_API_KEY}"
    )
    channel_resp = requests.get(channel_url)
    if channel_resp.status_code != 200:
        return None
    channel_items = channel_resp.json().get("items", [])
    if not channel_items:
        return None
    channel_info = channel_items[0]
    channel_name = channel_info["snippet"].get("title")
    stats = channel_info.get("statistics", {})
    subscriber_count = int(stats.get("subscriberCount", 0))
    video_count = int(stats.get("videoCount", 0))
    total_views = int(stats.get("viewCount", 0))

    # Fetch videos (up to 100)
    search_url = (
        f"https://www.googleapis.com/youtube/v3/search"
        f"?part=snippet&channelId={channel_id}&maxResults=50&order=date&type=video&key={YOUTUBE_API_KEY}"
    )
    videos = []
    next_page = ""
    while len(videos) < 100:
        url = search_url + (f"&pageToken={next_page}" if next_page else "")
        resp = requests.get(url)
        if resp.status_code != 200:
            break
        data = resp.json()
        items = data.get("items", [])
        for item in items:
            video_id = item["id"]["videoId"]
            title = item["snippet"]["title"]
            published_at = item["snippet"]["publishedAt"]
            videos.append({
                "video_id": video_id,
                "title": title,
                "published_at": published_at,
            })
        next_page = data.get("nextPageToken")
        if not next_page:
            break

    # Fetch video statistics in batches of 50
    video_stats = {}
    for i in range(0, len(videos), 50):
        batch_ids = ",".join([v["video_id"] for v in videos[i:i+50]])
        stats_url = (
            f"https://www.googleapis.com/youtube/v3/videos"
            f"?part=statistics,snippet&id={batch_ids}&key={YOUTUBE_API_KEY}"
        )
        stats_resp = requests.get(stats_url)
        if stats_resp.status_code != 200:
            continue
        for item in stats_resp.json().get("items", []):
            vid = item["id"]
            s = item.get("statistics", {})
            snippet = item.get("snippet", {})
            video_stats[vid] = {
                "view_count": int(s.get("viewCount", 0)),
                "like_count": int(s.get("likeCount", 0)),
                "comment_count": int(s.get("commentCount", 0)),
                "description": snippet.get("description"),
                "format": "video",
            }

    # Merge stats into videos
    for v in videos:
        stats = video_stats.get(v["video_id"], {})
        v.update(stats)

    # Engagement rate: (likes + comments) / views * 100 (average over videos)
    engagement_rates = []
    for v in videos:
        views = v.get("view_count", 0)
        likes = v.get("like_count", 0)
        comments = v.get("comment_count", 0)
        if views > 0:
            engagement_rates.append((likes + comments) / views * 100)
    engagement_rate = round(sum(engagement_rates) / len(engagement_rates), 2) if engagement_rates else 0

    # Posting frequency (posts per week)
    posting_freq = 0
    if videos:
        dates = [datetime.fromisoformat(v["published_at"].replace("Z", "+00:00")) for v in videos if v.get("published_at")]
        if dates:
            days = (max(dates) - min(dates)).days or 1
            posting_freq = round(len(dates) / (days / 7), 2) if days > 0 else len(dates)

    # Content format mix (all "video" here)
    format_counts = {"video": len(videos), "short": 0, "live": 0}
    total_formats = sum(format_counts.values()) or 1
    format_mix = {k: round(v / total_formats * 100, 2) for k, v in format_counts.items()}

    # Hook structure comparison (first 10 titles)
    hooks = [v.get("title", "") for v in videos[:10]]

    # Growth velocity (stub: not available from API, set to 0)
    growth_velocity = 0

    # Top post breakdowns (top 3 by views)
    top_posts = sorted(videos, key=lambda v: v.get("view_count", 0), reverse=True)[:3]
    top_post_breakdowns = [
        {
            "video_id": v.get("video_id"),
            "title": v.get("title"),
            "caption": v.get("description"),
            "format": v.get("format", "video"),
            "views": v.get("view_count"),
            "likes": v.get("like_count"),
            "comments": v.get("comment_count"),
            "hook": v.get("title", ""),
        }
        for v in top_posts
    ]

    # Visual leaderboard/weekly ranking (stub: use total views)
    weekly_ranking = {
        "total_views": sum(v.get("view_count", 0) for v in videos),
        "total_videos": len(videos),
    }

    recommendations = f"To beat {channel_name}, post more frequently, use more engaging hooks, and diversify content formats."

    return {
        "channel_id": channel_id,
        "channel_name": channel_name,
        "engagement_rate": engagement_rate,
        "posting_frequency_per_week": posting_freq,
        "content_format_mix_percent": format_mix,
        "hooks_sample": hooks,
        "growth_velocity_per_week": growth_velocity,
        "visual_leaderboard": weekly_ranking,
        "top_post_breakdowns": top_post_breakdowns,
        "ai_recommendations": recommendations,
    }

