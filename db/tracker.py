from db.models import Snapshot
from sqlalchemy.orm import Session, sessionmaker
from datetime import datetime, timedelta
from db import engine

# Create a session factory
SessionLocal = sessionmaker(bind=engine)

def store_snapshot(username, timestamp, data, db: Session = None):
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
        db.add(snapshot)
        db.commit()
    finally:
        if should_close:
            db.close()

def get_snapshot(username, weeks_ago: int, db: Session = None):
    if db is None:
        db = SessionLocal()
        should_close = True
    else:
        should_close = False
    
    try:
        target_date = datetime.utcnow() - timedelta(weeks=weeks_ago)
        snapshot = (
            db.query(Snapshot)
            .filter(Snapshot.username == username)
            .filter(Snapshot.timestamp <= target_date)
            .order_by(Snapshot.timestamp.desc())
            .first()
        )
        if snapshot:
            return snapshot.to_dict()
        return None
    finally:
        if should_close:
            db.close()