from db.models import CompetitorData
from sqlalchemy.orm import sessionmaker
from db import engine
import logging

log = logging.getLogger(__name__)
SessionLocal = sessionmaker(bind=engine)

def upsert_competitor_data(channel_id, competitors):

    from sqlalchemy.exc import SQLAlchemyError
    from datetime import datetime

    db = SessionLocal()
    try:
        obj = db.query(CompetitorData).filter_by(channel_id=channel_id).first()
        if obj:
            obj.competitors = competitors
            obj.updated_at = datetime.utcnow()
        else:
            obj = CompetitorData(
                channel_id=channel_id,
                competitors=competitors,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            db.add(obj)
        db.commit()
        result = {
            "status": True,
            "channel_id": obj.channel_id,
            "competitors": obj.competitors,
            "created_at": obj.created_at.isoformat(),
            "updated_at": obj.updated_at.isoformat()
        }
        return result
    except SQLAlchemyError as e:
        db.rollback()
        raise e
    finally:
        db.close()

def get_competitor_data(channel_id):
   
    db = SessionLocal()
    try:
        obj = db.query(CompetitorData).filter_by(channel_id=channel_id).first()
        if not obj:
            return None
        result = {
            "status": True,
            "channel_id": obj.channel_id,
            "competitors": obj.competitors,
            "created_at": obj.created_at.isoformat(),
            "updated_at": obj.updated_at.isoformat()
        }
        return result
    finally:
        db.close()

