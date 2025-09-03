from db.models import CompetitorData
def upsert_competitor_data(session, channel_id, competitors):
   
    from sqlalchemy.exc import SQLAlchemyError
    from datetime import datetime

    try:
        obj = session.query(CompetitorData).filter_by(channel_id=channel_id).first()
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
            session.add(obj)
        session.commit()
        return obj
    except SQLAlchemyError as e:
        session.rollback()
        raise e

def get_competitor_data(session, channel_id):
    return session.query(CompetitorData).filter_by(channel_id=channel_id).first()

