from db.models import Snapshot
from sqlalchemy.orm import Session, sessionmaker
from datetime import datetime, timedelta
from db import engine
import logging

# Configure logging for database operations
logger = logging.getLogger(__name__)

# Create a session factory
SessionLocal = sessionmaker(bind=engine)

def store_snapshot(username, timestamp, data, db: Session = None):
    logger.info(f"Storing snapshot for user: {username}")
    
    if db is None:
        db = SessionLocal()
        should_close = True
    else:
        should_close = False
    
    try:
        snapshot = Snapshot(
            username=username,
            timestamp=timestamp,
            followers=data.get("followers"),
            posts=data.get("posts"),
            avg_likes=data.get("avg_likes"),
            avg_comments=data.get("avg_comments"),
            videos=data.get("videos"),
            subscribers=data.get("subscribers"),
            avg_views=data.get("avg_views")
        )
        
        logger.debug(f"Snapshot data for {username}: followers={snapshot.followers}, posts={snapshot.posts}, videos={snapshot.videos}, subscribers={snapshot.subscribers}")
        
        db.add(snapshot)
        db.commit()
        logger.info(f"Successfully stored snapshot for {username} at {timestamp}")
        
    except Exception as e:
        logger.error(f"Error storing snapshot for {username}: {e}")
        db.rollback()
        raise
    finally:
        if should_close:
            db.close()

def get_snapshot(username, weeks_ago: int, db: Session = None):
    logger.info(f"Retrieving snapshot for user: {username}, {weeks_ago} weeks ago")
    
    if db is None:
        db = SessionLocal()
        should_close = True
    else:
        should_close = False
    
    try:
        target_date = datetime.utcnow() - timedelta(weeks=weeks_ago)
        logger.debug(f"Looking for snapshot before: {target_date}")
        
        snapshot = (
            db.query(Snapshot)
            .filter(Snapshot.username == username)
            .filter(Snapshot.timestamp <= target_date)
            .order_by(Snapshot.timestamp.desc())
            .first()
        )
        
        if snapshot:
            logger.info(f"Found historical snapshot for {username} from {snapshot.timestamp}")
            return snapshot.to_dict()
        else:
            logger.info(f"No historical data found for {username}")
            return None
            
    except Exception as e:
        logger.error(f"Error retrieving snapshot for {username}: {e}")
        return None
    finally:
        if should_close:
            db.close()