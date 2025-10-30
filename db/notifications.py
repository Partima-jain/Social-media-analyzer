from sqlalchemy import text
from db import engine
from datetime import datetime
from typing import Optional, Dict, List
import os
import requests
from google.oauth2 import service_account
import google.auth.transport.requests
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

def get_access_token():
    credentials = service_account.Credentials.from_service_account_file(
        os.getenv("GOOGLE_APPLICATION_CREDENTIALS"),
        scopes=["https://www.googleapis.com/auth/firebase.messaging"]
    )
    request = google.auth.transport.requests.Request()
    credentials.refresh(request)
    return credentials.token

def send_push_notification(device_token, title, body):
    if isinstance(device_token, list):
        if device_token and isinstance(device_token[0], dict) and "device_token" in device_token[0]:
            device_token = device_token[0]["device_token"]

    project_id = os.getenv("FIREBASE_PROJECT_ID")
    if not project_id:
        print("FIREBASE_PROJECT_ID is not set.")
        return

    access_token = get_access_token()
    url = f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json; UTF-8"
    }
    payload = {
        "message": {
            "token": device_token,
            "notification": {
                "title": title,
                "body": body
            }
        }
    }
    try:
        response = requests.post(url, headers=headers, json=payload)
        print("FCM Response Status:", response.status_code)
        print("FCM Response Body:", response.text)
        response.raise_for_status()
    except Exception as e:
        print("Error sending push notification:", str(e))
            
        