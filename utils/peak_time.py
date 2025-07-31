from datetime import datetime,timedelta
from collections import defaultdict
from db.youtube_db import YouTubeDatabase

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