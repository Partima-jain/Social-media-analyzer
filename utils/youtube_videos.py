from db.models import YouTubeData
from db.users_db import get_db_connection
from db.youtube_db import YouTubeDatabase
from db.instagram_db import InstagramDatabase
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
        

def get_paginated_instagram_posts(username: str, page: int = 1, page_size: int = 10):
   
    from sqlalchemy import Table, MetaData, select
    from db import engine
    from db.models import InstagramData
    import pytz

    def parse_ts(ts):
        if not ts:
            return datetime.min.replace(tzinfo=None)
        ts_fixed = ts.replace("+0000", "+00:00") if "+0000" in ts else ts
        try:
            dt = datetime.fromisoformat(ts_fixed.replace("Z", "+00:00"))
            if dt.tzinfo is not None:
                dt = dt.astimezone(pytz.UTC).replace(tzinfo=None)
            return dt
        except Exception:
            return datetime.min.replace(tzinfo=None)

    def get_follower_snapshots(db, username):
        snapshots = db.query(InstagramData).filter(
            InstagramData.username == username
        ).order_by(InstagramData.fetched_at.asc()).all()
        points = []
        for snap in snapshots:
            followers = None
            profile_data = snap.profile_data
            if isinstance(profile_data, dict):
                followers = profile_data.get("followers_count")
            elif isinstance(profile_data, str):
                import json
                try:
                    pdict = json.loads(profile_data)
                    followers = pdict.get("followers_count")
                except Exception:
                    followers = None
            try:
                followers = int(followers)
            except (TypeError, ValueError):
                followers = None
            snap_time = snap.fetched_at
            if snap_time and getattr(snap_time, "tzinfo", None) is not None:
                snap_time = snap_time.astimezone(pytz.UTC).replace(tzinfo=None)
            if followers is not None:
                points.append((snap_time, followers))
        return points

    def find_before_after_snapshots(snapshots, ts):
        before = None
        after = None
        for snap_time, followers in snapshots:
            if snap_time <= ts:
                before = (snap_time, followers)
            elif snap_time > ts and after is None:
                after = (snap_time, followers)
        return before, after

    metadata = MetaData()
    table_name = f"instagram_{username}"
    media_table = Table(table_name, metadata, autoload_with=engine)
    conn = engine.connect()
    posts_rows = conn.execute(select(media_table.c.media_data, media_table.c.fetched_at)).fetchall()
    print(f"Fetched {len(posts_rows)} posts from DB for {username}")
    if posts_rows:
        latest_post_ts = max([row[0].get("timestamp") for row in posts_rows if row[0].get("timestamp")], default=None)
        print(f"Latest post timestamp in DB: {latest_post_ts}")
    posts = []
    seen_media_ids = set()
    for row in posts_rows:
        media = row[0]
        media_id = media.get("id")
        if media_id and media_id not in seen_media_ids:
            seen_media_ids.add(media_id)
            posts.append({
                "media_id": media_id,
                "caption": media.get("caption"),
                "media_url": media.get("media_url"),
                "thumbnail_url": media.get("thumbnail_url"),
                "timestamp": media.get("timestamp"),
                "like_count": media.get("like_count", 0),
                "comments_count": media.get("comments_count", 0),
                "view_count": media.get("view_count") or media.get("video_view_count", 0),
                "media_type": media.get("media_type", ""),
            })


    posts_sorted = sorted(posts, key=lambda p: parse_ts(p.get("timestamp")), reverse=True)

    db = get_db_connection()
    try:
        snapshot_points = get_follower_snapshots(db, username)
        result = []
        total_posts = len(posts_sorted)
        start = (page - 1) * page_size
        end = start + page_size
        paginated_posts = posts_sorted[start:end]

        for post in paginated_posts:
            post_ts = parse_ts(post.get("timestamp"))
            before, after = find_before_after_snapshots(snapshot_points, post_ts)
            follower_gain = None
            if before and after and after[1] != before[1]:
                follower_gain = after[1] - before[1]
            elif before and len(snapshot_points) > 0 and snapshot_points[-1][1] != before[1]:
                follower_gain = snapshot_points[-1][1] - before[1]
            else:
                follower_gain = 0
            result.append({
                "media_id": post.get("media_id"),
                "caption": post.get("caption"),
                "media_url": post.get("media_url"),
                "thumbnail_url": post.get("thumbnail_url"),
                "timestamp": post.get("timestamp"),
                "like_count": post.get("like_count"),
                "comments_count": post.get("comments_count"),
                "view_count": post.get("view_count", 0),
                "media_type": post.get("media_type"),
                "follower_gain": follower_gain
            })

        return {
            "videos": result,
            "total": total_posts,
            "page": page,
            "page_size": page_size
        }
    finally:
        conn.close()
        db.close()
