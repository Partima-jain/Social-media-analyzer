from db.models import YouTubeData
from db.users_db import get_db_connection
from db.youtube_db import YouTubeDatabase
from datetime import datetime

def get_paginated_videos(channel_id: str, page: int = 1, page_size: int = 10):
    db = get_db_connection()
    try:
        first_snapshot = db.query(YouTubeData).filter(
            YouTubeData.channel_id == channel_id
        ).order_by(YouTubeData.timestamp.asc()).first()
        
        videos = YouTubeDatabase.get_videos_by_channel_id(channel_id)
        if not videos:
            return {"videos": [], "total": 0, "page": page, "page_size": page_size}

        if not first_snapshot:
            total_videos = len(videos)
            start = (page - 1) * page_size
            end = start + page_size
            paginated_videos = videos[start:end]
            result = [
                {
                    "video_id": video.get("video_id"),
                    "title": video.get("title"),
                    "url": f"https://www.youtube.com/watch?v={video.get('video_id')}",
                    "published_at": video.get("published_at"),
                    "views": video.get("view_count"),
                    "likes": video.get("like_count"),
                    "comments": video.get("comment_count"),
                    "follower_gain": None
                }
                for video in paginated_videos
            ]
            return {
                "videos": result,
                "total": total_videos,
                "page": page,
                "page_size": page_size
            }
            
        join_time = first_snapshot.timestamp
        print(join_time)
        # filtered_videos = [
        #     video for video in videos
        #     if video.get("published_at") and datetime.fromisoformat(video["published_at"]) >= join_time
        # ]

        total_videos = len(videos)

        start = (page - 1) * page_size
        end = start + page_size
        paginated_videos = videos[start:end]

        result = []
        for video in paginated_videos:
            published_at = video.get("published_at")
            if not published_at:
                continue
            published_at_dt = datetime.fromisoformat(published_at)

            before_snap = db.query(YouTubeData).filter(
                YouTubeData.channel_id == channel_id,
                YouTubeData.timestamp <= published_at_dt
            ).order_by(YouTubeData.timestamp.desc()).first()

            after_snap = db.query(YouTubeData).filter(
                YouTubeData.channel_id == channel_id,
                YouTubeData.timestamp > published_at_dt
            ).order_by(YouTubeData.timestamp.asc()).first()

            follower_gain = None
            if before_snap and after_snap:
                follower_gain = after_snap.subscriber_count - before_snap.subscriber_count
            elif before_snap:
                latest_snap = db.query(YouTubeData).filter(
                    YouTubeData.channel_id == channel_id
                ).order_by(YouTubeData.timestamp.desc()).first()
                if latest_snap:
                    follower_gain = latest_snap.subscriber_count - before_snap.subscriber_count

            result.append({
                "video_id": video.get("video_id"),
                "title": video.get("title"),
                "url": f"https://www.youtube.com/watch?v={video.get('video_id')}",
                "published_at": published_at,
                "views": video.get("view_count"),
                "likes": video.get("like_count"),
                "comments": video.get("comment_count"),
                "follower_gain": follower_gain
            })

        return {
            "videos": result,
            "total": total_videos,
            "page": page,
            "page_size": page_size
        }
    finally:
        db.close()