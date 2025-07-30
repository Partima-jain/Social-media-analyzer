from datetime import datetime, timedelta
from db.models import CommentAnalysisSummary
from db import engine
from sqlalchemy.orm import sessionmaker
import logging

log = logging.getLogger(__name__)
SessionLocal = sessionmaker(bind=engine)

def get_comment_summary(channel_id: str):
    
    try:
        db = SessionLocal()
        result = db.query(CommentAnalysisSummary).filter_by(channel_id=channel_id).first()
            
        if result and result.updated_at >= datetime.utcnow() - timedelta(hours=12):
            return {
            "channel_id": result.channel_id,
            "summary": {
                "total_videos": result.total_videos,
                "videos_analyzed": result.videos_analyzed,
                "total_comments_analyzed": result.total_comments_analyzed,
            },
            "comments_analysis": {
                "total_comments": result.total_comments,
                "positive_comments": result.positive_comments,
                "positive_percentage": result.positive_percentage,
                "negative_comments": result.negative_comments,
                "negative_percentage": result.negative_percentage,
                "neutral_comments": result.neutral_comments,
                "neutral_percentage": result.neutral_percentage,
            },
            "updated_at": result.updated_at.isoformat() if result.updated_at else None
        }            
        return None

    except Exception as e:
        log.error(f"[Fetch Error] Failed fetching comment summary for {channel_id}: {e}")
        return None

    finally:
        db.close()
        
def upsert_comment_summary(channel_id: str, response_data: dict) -> bool:
    try:
        db = SessionLocal()
        existing = db.query(CommentAnalysisSummary).filter_by(channel_id=channel_id).first()

        summary = response_data.get("summary", {})
        comments = response_data.get("comments_analysis", {})
        updated_at_str = response_data.get("updated_at")

        if not summary or not comments:
            log.error(f"[Upsert Error] Incomplete analysis data for {channel_id}")
            return False

        try:
            updated_at = datetime.fromisoformat(updated_at_str) if updated_at_str else datetime.utcnow()
        except Exception as e:
            log.warning(f"[Upsert Warning] Invalid updated_at for {channel_id}: {updated_at_str}, using utcnow")
            updated_at = datetime.utcnow()

        data = {
            "channel_id": channel_id,
            "total_videos": summary.get("total_videos", 0),
            "videos_analyzed": summary.get("videos_analyzed", 0),
            "total_comments_analyzed": summary.get("total_comments_analyzed", 0),
            "total_comments": comments.get("total_comments", 0),
            "positive_comments": comments.get("positive_comments", 0),
            "positive_percentage": comments.get("positive_percentage", 0),
            "negative_comments": comments.get("negative_comments", 0),
            "negative_percentage": comments.get("negative_percentage", 0),
            "neutral_comments": comments.get("neutral_comments", 0),
            "neutral_percentage": comments.get("neutral_percentage", 0),
            "updated_at": updated_at,
        }

        if existing:
            for key, value in data.items():
                setattr(existing, key, value)
            log.info(f"[Update] Comment summary updated for {channel_id}")
        else:
            db.add(CommentAnalysisSummary(**data))
            log.info(f"[Insert] Comment summary inserted for {channel_id}")

        db.commit()
        return True

    except Exception as e:
        db.rollback()
        log.error(f"[Upsert Error] Failed to upsert summary for {channel_id}: {e}")
        return False

    finally:
        db.close()
