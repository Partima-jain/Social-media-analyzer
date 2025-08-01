from db.models import YoutubeSnapshot
from sqlalchemy.orm import Session, sessionmaker
from datetime import datetime, timedelta
from db.users_db import get_db_connection
from db import engine
import logging

log = logging.getLogger(__name__)

SessionLocal = sessionmaker(bind=engine)

def store_youtube_snapshot(
    youtube_channel_id: str, video_id:str):
    db = get_db_connection()
    if db is None:
        raise Exception("Could not get database connection")
    snapshot = YoutubeSnapshot(
        video_id=video_id,
        channel_id=youtube_channel_id,
        timestamp=datetime.utcnow()
    )
    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)
    return snapshot

def get_snapshot(channel_id, weeks_ago: int):
    log.info(f"Retrieving snapshot for channel: {channel_id}, {weeks_ago} weeks ago")

    if db is None:
        db = SessionLocal()
        should_close = True
    else:
        should_close = False
    
    try:
        target_date = datetime.utcnow() - timedelta(weeks=weeks_ago)
        log.debug(f"Looking for snapshot before: {target_date}")
        
        snapshot = (
            db.query(YoutubeSnapshot)
            .filter(YoutubeSnapshot.channel_id == channel_id)
            .filter(YoutubeSnapshot.timestamp <= target_date)
            .order_by(YoutubeSnapshot.timestamp.desc())
            .first()
        )
        
        if snapshot:
            log.info(f"Found historical snapshot for {channel_id} from {snapshot.timestamp}")
            return snapshot.to_dict()
        else:
            log.info(f"No historical data found for {channel_id}")
            return None
            
    except Exception as e:
        log.error(f"Error retrieving snapshot for {channel_id}: {e}")
        return None
    finally:
        if should_close:
            db.close()
            
        
        