from db.models import BrandScore
from db.users_db import get_db_connection
from datetime import timedelta

def upsert_brand_score(channel_id, score_data):
    db = get_db_connection()
    try:
        brand_score = BrandScore(channel_id=channel_id, **score_data)
        db.add(brand_score)
        db.commit()
    finally:
        db.close()

def get_brand_score(channel_id: str):
    db = get_db_connection()
    if db is None:
        return []
    try:
        latest = (
            db.query(BrandScore)
            .filter(BrandScore.channel_id == channel_id)
            .order_by(BrandScore.updated_at.desc())
            .first()
        )
        if not latest:
            return []

        three_days_ago = latest.updated_at - timedelta(days=7)
        previous = (
            db.query(BrandScore)
            .filter(
                BrandScore.channel_id == channel_id,
                BrandScore.updated_at <= three_days_ago
            )
            .order_by(BrandScore.updated_at.desc())
            .first()
        )

        snapshots = [latest.to_dict()]
        if previous:
            snapshots.append(previous.to_dict())
        return snapshots
    finally:
        db.close()
        
        
        