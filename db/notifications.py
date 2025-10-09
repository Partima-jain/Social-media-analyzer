from sqlalchemy import text
from db import engine
from datetime import datetime
from typing import Optional, Dict, List

def insert_notification(title: str, description: str, email: str) -> Dict:
    """Insert a new notification"""
    try:
        with engine.connect() as conn:
            result = conn.execute(text("""
                INSERT INTO notifications (title, description, email, created_at)
                VALUES (:title, :description, :email, :created_at)
            """), {
                "title": title,
                "description": description,
                "email": email,
                "created_at": datetime.utcnow()
            })
            conn.commit()
            return {"success": True, "notification_id": result.lastrowid}
    except Exception as e:
        return {"success": False, "error": str(e)}

def get_notifications(limit: int = 50, offset: int = 0) -> List[Dict]:
    """Get all notifications with pagination"""
    try:
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT * FROM notifications
                ORDER BY created_at DESC
                LIMIT :limit OFFSET :offset
            """), {"limit": limit, "offset": offset})
            notifications = result.mappings().all()
            return [dict(row) for row in notifications]
    except Exception as e:
        return []

def mark_notification_as_read(notification_id: int) -> Dict:
    """Mark a notification as read"""
    try:
        with engine.connect() as conn:
            result = conn.execute(text("""
                UPDATE notifications 
                SET is_read = 1, updated_at = :updated_at
                WHERE id = :notification_id
            """), {
                "notification_id": notification_id,
                "updated_at": datetime.utcnow()
            })
            conn.commit()
            return {"success": True, "affected_rows": result.rowcount}
    except Exception as e:
        return {"success": False, "error": str(e)}

def delete_notification(notification_id: int) -> Dict:
    """Delete a notification"""
    try:
        with engine.connect() as conn:
            result = conn.execute(text("""
                DELETE FROM notifications WHERE id = :notification_id
            """), {"notification_id": notification_id})
            conn.commit()
            return {"success": True, "affected_rows": result.rowcount}
    except Exception as e:
        return {"success": False, "error": str(e)}
