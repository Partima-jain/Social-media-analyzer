import logging
from typing import Dict, List, Optional
from datetime import datetime, timedelta
import requests

log = logging.getLogger(__name__)

from datetime import datetime,timedelta
from collections import defaultdict
from http.client import HTTPException
from db.youtube_db import YouTubeDatabase
from utils.youtube import  get_youtube_data


def format_hour(hour: int) -> str:
    return datetime.strptime(str(hour), "%H").strftime("%I:00 %p")

def get_best_posting_times(channel_id: str):
    videos = YouTubeDatabase.get_videos_by_channel_id(channel_id)

    if not videos:
        return {"message": "No video data found", "best_slots": []}

    engagement_by_weekday_hour = defaultdict(list)

    for video in videos:
        published_at = video.get("published_at")
        if not published_at:
            continue

        dt = datetime.fromisoformat(published_at)
        hour = dt.hour
        weekday = dt.strftime("%A")

        engagement = (
            int(video.get("view_count") or 0) +
            int(video.get("like_count") or 0) +
            int(video.get("comment_count") or 0)
        )

        engagement_by_weekday_hour[(weekday, hour)].append(engagement)

    avg_engagement_per_slot = {
        (weekday, hour): sum(scores) / len(scores)
        for (weekday, hour), scores in engagement_by_weekday_hour.items()
    }

    best_slots = sorted(avg_engagement_per_slot.items(), key=lambda x: x[1], reverse=True)
    best_slots_response = [
        {
            "weekday": slot[0],
            "hour": format_hour(slot[1]),
            "avg_engagement": round(avg, 2)
        }
        for (slot, avg) in best_slots[:3]
    ]
    now = datetime.now()

    next_slots = []
    for (weekday, hour), avg in avg_engagement_per_slot.items():
        days_ahead = (["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"].index(weekday) - now.weekday()) % 7
        slot_time = now.replace(hour=hour, minute=0, second=0, microsecond=0) + timedelta(days=days_ahead)
        if slot_time < now:
            slot_time += timedelta(days=7)
        next_slots.append((slot_time, weekday, hour, avg))

    next_slots.sort(key=lambda x: x[0])

    next_best_slot = None
    for slot_time, weekday, hour, avg in next_slots:
        if slot_time > now:
            next_best_slot = {
                "weekday": weekday,
                "hour": format_hour(hour),
                "avg_engagement": round(avg, 2),
            }
            break

    return {
        "best_slots": best_slots_response,
        "next_best_slot": next_best_slot
    }

def get_carousel(channel_id: str, video_limit: int = 200):
    youtube_data = get_youtube_data(channel_id, video_limit=video_limit)
    video_data = youtube_data.get("video_data", [])
    if not video_data:
        return {"status_code": 404, "detail": "No video data found for this channel."}

    type_stats = {
        "Shorts": {"videos": 0, "total_engagement": 0, "total_views": 0},
        "Live": {"videos": 0, "total_engagement": 0, "total_views": 0},
        "Regular": {"videos": 0, "total_engagement": 0, "total_views": 0}
    }

    for video in video_data:
        duration = video.get("duration_seconds", 0)
        title = video.get("title", "").lower()
        tags = [t.lower() for t in video.get("tags", [])]
        is_short = (
            duration <= 60 or
            ("#shorts" in title or "shorts" in tags or "short" in tags)
        )
        is_live = "live" in title or video.get("description", "").lower().find("live") != -1

        if is_short:
            content_type = "Shorts"
        elif is_live:
            content_type = "Live"
        else:
            content_type = "Regular"

        engagement = video.get("like_count", 0) + video.get("comment_count", 0)
        views = video.get("view_count", 0)
        type_stats[content_type]["videos"] += 1
        type_stats[content_type]["total_engagement"] += engagement
        type_stats[content_type]["total_views"] += views

    carousel = []
    for ctype, stats in type_stats.items():
        carousel.append({
            "content_type": ctype,
            "videos": stats["videos"],
            "total_engagement": stats["total_engagement"],
            "total_views": stats["total_views"]
        })
          
    best_views = max(type_stats.items(), key=lambda x: x[1]["total_views"])[0]

    best_engagement = max(type_stats.items(), key=lambda x: x[1]["total_engagement"])[0]

    summary = f"{best_views} got highest views, {best_engagement} drove most engagement"

    return carousel,summary

def get_best_instagram_posting_times(username: str):
    """
    Analyze Instagram posting times and return best time slots
    """
    try:
        from utils.instagram import fetch_instagram_metrics
        
        log.info(f"Analyzing Instagram posting times for: {username}")
        
        # Fetch Instagram metrics
        instagram_data = fetch_instagram_metrics(username=username)
        
        if not instagram_data or not instagram_data.get("posts_data"):
            log.warning(f"No Instagram data found for {username}")
            return {
                "best_slots": [],
                "next_best_slot": None,
                "message": "No Instagram data available for analysis"
            }
        
        posts_data = instagram_data["posts_data"]
        
        if len(posts_data) < 5:
            log.warning(f"Insufficient posts data for {username}: {len(posts_data)} posts")
            return {
                "best_slots": [],
                "next_best_slot": None,
                "message": f"Need at least 5 posts for analysis. Found {len(posts_data)} posts."
            }
        
        # Analyze posting times and engagement
        time_engagement = {}
        
        for post in posts_data:
            try:
                # Parse timestamp
                timestamp_str = post.get("timestamp", "")
                if not timestamp_str:
                    continue
                
                # Handle different timestamp formats
                if timestamp_str.endswith("Z"):
                    post_time = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
                elif "+" in timestamp_str:
                    post_time = datetime.fromisoformat(timestamp_str)
                else:
                    post_time = datetime.strptime(timestamp_str, "%Y-%m-%dT%H:%M:%S")
                
                # Get hour and day of week
                hour = post_time.hour
                day_of_week = post_time.strftime("%A")
                
                # Calculate engagement score
                likes = post.get("like_count", 0)
                comments = post.get("comments_count", 0)
                engagement_score = likes + (comments * 5)  # Weight comments more
                
                # Store by time slot
                time_slot = f"{day_of_week} {hour:02d}:00"
                
                if time_slot not in time_engagement:
                    time_engagement[time_slot] = []
                time_engagement[time_slot].append(engagement_score)
                
            except Exception as e:
                log.warning(f"Error parsing post timestamp {post.get('timestamp')}: {e}")
                continue
        
        if not time_engagement:
            return {
                "best_slots": [],
                "next_best_slot": None,
                "message": "Could not analyze any posting times"
            }
        
        # Calculate average engagement for each time slot
        avg_engagement = {}
        for time_slot, scores in time_engagement.items():
            avg_engagement[time_slot] = {
                "avg_engagement": sum(scores) / len(scores),
                "post_count": len(scores)
            }
        
        # Sort by average engagement
        sorted_slots = sorted(
            avg_engagement.items(),
            key=lambda x: x[1]["avg_engagement"],
            reverse=True
        )
        
        # Get top 5 best slots
        best_slots = []
        for time_slot, data in sorted_slots[:5]:
            day, time = time_slot.split(" ", 1)
            best_slots.append({
                "day": day,
                "time": time,
                "avg_engagement": round(data["avg_engagement"], 2),
                "post_count": data["post_count"]
            })
        
        # Find next best time (within next 24 hours)
        next_best_slot = None
        
        if best_slots:
            # For simplicity, just return the best performing time
            next_best_slot = best_slots[0]
        
        return {
            "best_slots": best_slots,
            "next_best_slot": next_best_slot,
            "total_posts_analyzed": len(posts_data),
            "time_slots_found": len(time_engagement)
        }
        
    except Exception as e:
        log.error(f"Error analyzing Instagram posting times: {e}")
        return {
            "best_slots": [],
            "next_best_slot": None,
            "error": str(e)
        }

def get_instagram_carousel(instagram_username, post_limit=100):
    from utils.instagram import fetch_instagram_metrics

    metrics = fetch_instagram_metrics(instagram_username)
    posts = metrics.get("media_data", []) or metrics.get("posts_data", [])
    if not posts:
        return [], "No post data found for this Instagram user."

    posts = posts[:post_limit]

    type_stats = {
        "Image": {"posts": 0, "total_engagement": 0, "total_likes": 0},
        "Video": {"posts": 0, "total_engagement": 0, "total_likes": 0},
        "Carousel": {"posts": 0, "total_engagement": 0, "total_likes": 0}
    }

    for post in posts:
        media_type = post.get("media_type", "").upper()
        if media_type == "IMAGE":
            content_type = "Image"
        elif media_type == "VIDEO":
            content_type = "Video"
        elif media_type == "CAROUSEL_ALBUM":
            content_type = "Carousel"
        else:
            content_type = "Image"

        likes = int(post.get("like_count", 0))
        comments = int(post.get("comments_count", 0))
        engagement = likes + comments

        type_stats[content_type]["posts"] += 1
        type_stats[content_type]["total_engagement"] += engagement
        type_stats[content_type]["total_likes"] += likes

    carousel = []
    for ctype, stats in type_stats.items():
        carousel.append({
            "content_type": ctype,
            "posts": stats["posts"],
            "total_engagement": stats["total_engagement"],
            "total_likes": stats["total_likes"]
        })

    best_likes = max(type_stats.items(), key=lambda x: x[1]["total_likes"])[0]
    best_engagement = max(type_stats.items(), key=lambda x: x[1]["total_engagement"])[0]
    summary = f"{best_likes} got highest likes, {best_engagement} drove most engagement"

    return carousel, summary

