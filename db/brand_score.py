from db.models import BrandScore
from db.users_db import get_db_connection

def upsert_brand_score(channel_id, score_data):
    db = get_db_connection()
    try:
        brand_score = db.query(BrandScore).filter_by(channel_id=channel_id).first()
        if not brand_score:
            brand_score = BrandScore(channel_id=channel_id, **score_data)
            db.add(brand_score)
        else:
            for k, v in score_data.items():
                setattr(brand_score, k, v)
        db.commit()
    finally:
        db.close()