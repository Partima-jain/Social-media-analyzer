from datetime import datetime, timedelta
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey
from sqlalchemy.orm import Session, sessionmaker
from .models import Base, InstagramCredentials
from typing import Optional, Dict, Any
import logging
import requests
import os
from db import engine

log = logging.getLogger(__name__)

SessionLocal = sessionmaker(bind=engine)

class InstagramDatabase:
    
    @staticmethod
    def get_instagram_status(user_id: int) -> Dict[str, Any]:
        
        db = SessionLocal()
        try:
            cred = db.query(InstagramCredentials).filter(
                InstagramCredentials.user_id == user_id
            ).first()
            
            if not cred:
                return {
                    "connected": False,
                    "instagram_id": None,
                    "username": None,
                    "connected_at": None
                }
            
            return {
                "connected": cred.is_connected,
                "instagram_id": cred.instagram_id,
                "username": cred.username,
                "connected_at": cred.connected_at.isoformat(),
                "profile_picture_url": cred.profile_picture_url
            }
        except Exception as e:
            log.error(f"Error getting Instagram status: {e}")
            return {"success": False, "error": "database_error"}
        finally:
            db.close()
            
    @staticmethod
    def store_instagram_credentials(user_id: int, instagram_id: str, username: str, access_token: str, token_expires_at: datetime):
        db = SessionLocal()
        try:
            existing_cred = db.query(InstagramCredentials).filter(
                InstagramCredentials.user_id == user_id
            ).first()
            if existing_cred:
                existing_cred.instagram_id = instagram_id
                existing_cred.username = username
                existing_cred.access_token = access_token
                existing_cred.token_expires_at = token_expires_at
                existing_cred.is_connected = True
                existing_cred.connected_at = datetime.utcnow()
            else:
                instagram_cred = InstagramCredentials(
                    user_id=user_id,
                    instagram_id=instagram_id,
                    username=username,
                    access_token=access_token,
                    token_expires_at=token_expires_at,
                    is_connected=True,
                    connected_at=datetime.utcnow()
                )
                db.add(instagram_cred)
            db.commit()
            return {"success": True}
        except Exception as e:
            log.error(f"Database error storing Instagram credentials: {e}")
            db.rollback()
            return {"success": False, "error": "database_error"}
        finally:
            db.close()
    
    @staticmethod
    def delete_instagram_credentials(user_id: int) -> dict:
        db = SessionLocal()
        try:
            cred = db.query(InstagramCredentials).filter(
                InstagramCredentials.user_id == user_id
            ).first()
            if cred:
                db.delete(cred)
                db.commit()
                return {"success": True}
            else:
                return {"success": False, "error": "No credentials found"}
        except Exception as e:
            log.error(f"Database error deleting Instagram credentials: {e}")
            db.rollback()
            return {"success": False, "error": "database_error"}
        finally:
            db.close()