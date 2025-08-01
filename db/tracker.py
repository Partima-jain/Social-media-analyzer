
from sqlalchemy.orm import Session, sessionmaker
from datetime import datetime, timedelta
from db.users_db import get_db_connection
from db.models import YouTubeData
from db import engine
import logging

log = logging.getLogger(__name__)

SessionLocal = sessionmaker(bind=engine)

def get_snapshot(channel_id, weeks_ago: int):
    log.info(f"Retrieving snapshot for channel: {channel_id}, {weeks_ago} weeks ago")

    db = SessionLocal()
    should_close = True

    try:
        target_date = datetime.utcnow() - timedelta(weeks=weeks_ago)
        log.debug(f"Looking for snapshot before: {target_date}")
        
        snapshot = (
            db.query(YouTubeData)
            .filter(YouTubeData.channel_id == channel_id)
            .filter(YouTubeData.timestamp <= target_date)
            .order_by(YouTubeData.timestamp.desc())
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
            
        
        