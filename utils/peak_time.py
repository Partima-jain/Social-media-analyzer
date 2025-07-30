from datetime import datetime
from collections import defaultdict
from db.youtube_db import YouTubeDatabase

def format_hour(hour: int) -> str:
    return datetime.strptime(str(hour), "%H").strftime("%I:00 %p")

def get_best_posting_times(channel_id: str):
    videos = YouTubeDatabase.get_videos_by_channel_id(channel_id)

    if not videos:
        return {"message": "No video data found", "best_slots": []}

    hourly_engagement = defaultdict(list)

    for video in videos:
        published_at = video.get("published_at")
        if not published_at:
            continue

        dt = datetime.fromisoformat(published_at)
        hour = dt.hour

        engagement = (
            int(video.get("view_count") or 0) +
            int(video.get("like_count") or 0) +
            int(video.get("comment_count") or 0)
        )

        hourly_engagement[hour].append(engagement)

    avg_engagement_per_hour = {
        hour: sum(scores) / len(scores)
        for hour, scores in hourly_engagement.items()
    }

    best_hours = sorted(avg_engagement_per_hour.items(), key=lambda x: x[1], reverse=True)

    return {
        "best_slots": [
            {"time": format_hour(hour), "avg_engagement": round(avg, 2)}
            for hour, avg in best_hours[:3]
        ]
    }
    
    