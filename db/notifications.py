import os
from sqlalchemy import text
from db import engine
from datetime import datetime
from typing import Optional, Dict, List
import requests
from dotenv import load_dotenv

load_dotenv()


def insert_notification(title: str, description: str, email: str) -> Dict:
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
    try:
        with engine.connect() as conn:
            result = conn.execute(text("""
                DELETE FROM notifications WHERE id = :notification_id
            """), {"notification_id": notification_id})
            conn.commit()
            return {"success": True, "affected_rows": result.rowcount}
    except Exception as e:
        return {"success": False, "error": str(e)}


def send_push_notification(device_token, title, body):
    firebase_server_key = os.getenv("FIREBASE_SERVER_KEY")
    url = "https://fcm.googleapis.com/fcm/send"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"key={firebase_server_key}"
    }
    payload = {
        "to": device_token,
        "notification": {
            "title": title,
            "body": body
        },
        "priority": "high"
    }
    if(firebase_server_key is None):
        print("Firebase server key is not set.")
        return
    response = requests.post(url, headers=headers, json=payload)
    print(response.status_code, response.json())
    
    