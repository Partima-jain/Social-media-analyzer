from db.models import Snapshot
from sqlalchemy.orm import Session, sessionmaker
from datetime import datetime, timedelta
from db.users_db import get_db_connection
from db import engine
import logging

log = logging.getLogger(__name__)

SessionLocal = sessionmaker(bind=engine)

def store_snapshot(
    username: str,
    insta_data: dict,
    yt_data: dict,
    youtube_channel_id: str,
    score_input: dict,
    tier: str,
    final_score: float
):
    db = get_db_connection()
    if db is None:
        raise Exception("Could not get database connection")
    snapshot = Snapshot(
        username=username,
        followers=insta_data.get("followers", 0),
        posts=insta_data.get("posts", 0),
        avg_likes=insta_data.get("avg_likes", 0),
        avg_comments=insta_data.get("avg_comments", 0),
        videos=yt_data.get("videos", 0),
        subscribers=yt_data.get("subscribers", 0),
        avg_views=yt_data.get("avg_views", 0),
        channel_id=youtube_channel_id,
        engagement_rate=score_input.get("engagement_rate", 0),
        posting_consistency=score_input.get("posting_consistency", 0),
        follower_growth=score_input.get("follower_growth", 0),
        platform_diversity=score_input.get("platform_diversity", 0),
        content_velocity=score_input.get("content_velocity", 0),
        weekly_progress=score_input.get("weekly_progress", 0),
        tier=tier,
        brand_score=final_score,
        timestamp=datetime.utcnow()
    )
    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)
    return snapshot

def get_snapshot(username, weeks_ago: int, db: Session = None):
    log.info(f"Retrieving snapshot for user: {username}, {weeks_ago} weeks ago")
    
    if db is None:
        db = SessionLocal()
        should_close = True
    else:
        should_close = False
    
    try:
        target_date = datetime.utcnow() - timedelta(weeks=weeks_ago)
        log.debug(f"Looking for snapshot before: {target_date}")
        
        snapshot = (
            db.query(Snapshot)
            .filter(Snapshot.username == username)
            .filter(Snapshot.timestamp <= target_date)
            .order_by(Snapshot.timestamp.desc())
            .first()
        )
        
        if snapshot:
            log.info(f"Found historical snapshot for {username} from {snapshot.timestamp}")
            return snapshot.to_dict()
        else:
            log.info(f"No historical data found for {username}")
            return None
            
    except Exception as e:
        log.error(f"Error retrieving snapshot for {username}: {e}")
        return None
    finally:
        if should_close:
            db.close()
            

def get_latest_snapshots(channel_id: str):
    db = get_db_connection()
    if db is None:
        return []
    try:
        latest = (
            db.query(Snapshot)
            .filter(Snapshot.channel_id == channel_id)
            .order_by(Snapshot.timestamp.desc())
            .first()
        )
        if not latest:
            return []

        three_days_ago = latest.timestamp - timedelta(days=3)
        previous = (
            db.query(Snapshot)
            .filter(
                Snapshot.channel_id == channel_id,
                Snapshot.timestamp <= three_days_ago
            )
            .order_by(Snapshot.timestamp.desc())
            .first()
        )

        snapshots = [latest.to_dict()]
        if previous:
            snapshots.append(previous.to_dict())
        return snapshots
    finally:
        db.close()
        
        
        