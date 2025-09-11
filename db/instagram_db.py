from datetime import datetime, timedelta
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey
from sqlalchemy.orm import Session, sessionmaker
from .models import Base, InstagramCredentials, InstagramData, create_instagram_media_table
from typing import Optional, Dict, Any
import logging
import requests
import os
from db import engine
from cryptography.fernet import Fernet
import base64

log = logging.getLogger(__name__)

SessionLocal = sessionmaker(bind=engine)

def get_encryption_key():
    secret = os.getenv("INSTAGRAM_TOKEN_SECRET", "default_secret_32_bytes")
    key = base64.urlsafe_b64encode(secret.encode("utf-8"))
    return key[:32]

def encrypt_token(token: str) -> str:
    key = get_encryption_key()
    f = Fernet(key)
    return f.encrypt(token.encode("utf-8")).decode("utf-8")

def decrypt_token(encrypted_token: str) -> str:
    key = get_encryption_key()
    f = Fernet(key)
    return f.decrypt(encrypted_token.encode("utf-8")).decode("utf-8")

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
            encrypted_token = encrypt_token(access_token)
            existing_cred = db.query(InstagramCredentials).filter(
                InstagramCredentials.user_id == user_id
            ).first()
            if existing_cred:
                existing_cred.instagram_id = instagram_id
                existing_cred.username = username
                existing_cred.access_token = encrypted_token
                existing_cred.token_expires_at = token_expires_at
                existing_cred.is_connected = True
                existing_cred.connected_at = datetime.utcnow()
            else:
                instagram_cred = InstagramCredentials(
                    user_id=user_id,
                    instagram_id=instagram_id,
                    username=username,
                    access_token=encrypted_token,
                    token_expires_at=token_expires_at,
                    is_connected=True,
                    connected_at=datetime.utcnow(),
                    profile_picture_url=None
                )
                db.add(instagram_cred)
            db.commit()
            return {"success": True}
        except Exception as e:
            log.error(f"Database error storing Instagram credentials: {e}")
            db.rollback()
            return {"success": False, "error": str(e)}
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
    
    @staticmethod
    def get_instagram_credentials(user_id: int) -> dict:
        """
        Fetch Instagram credentials for a user.
        Returns a dict with instagram_id, access_token, username, etc.
        """
        db = SessionLocal()
        try:
            cred = db.query(InstagramCredentials).filter(
                InstagramCredentials.user_id == user_id
            ).first()
            if not cred:
                return None
            decrypted_token = None
            if cred.access_token:
                try:
                    decrypted_token = decrypt_token(cred.access_token)
                except Exception as e:
                    log.error(f"Error decrypting Instagram access token: {e}")
                    decrypted_token = None
            return {
                "instagram_id": cred.instagram_id,
                "access_token": decrypted_token,
                "username": cred.username,
                "token_expires_at": cred.token_expires_at,
                "profile_picture_url": cred.profile_picture_url,
            }
        except Exception as e:
            log.error(f"Error fetching Instagram credentials: {e}")
            return None
        finally:
            db.close()

    @staticmethod
    def get_instagram_credentials_by_username(username: str) -> dict:
        """
        Fetch Instagram credentials for a user by username.
        Returns a dict with user_id, instagram_id, access_token, etc.
        """
        db = SessionLocal()
        try:
            cred = db.query(InstagramCredentials).filter(
                InstagramCredentials.username == username
            ).first()
            if not cred:
                return None
            decrypted_token = None
            if cred.access_token:
                try:
                    decrypted_token = decrypt_token(cred.access_token)
                except Exception as e:
                    log.error(f"Error decrypting Instagram access token: {e}")
                    decrypted_token = None
            return {
                "user_id": cred.user_id,
                "instagram_id": cred.instagram_id,
                "access_token": decrypted_token,
                "username": cred.username,
                "token_expires_at": cred.token_expires_at,
                "profile_picture_url": cred.profile_picture_url,
            }
        except Exception as e:
            log.error(f"Error fetching Instagram credentials by username: {e}")
            return None
        finally:
            db.close()

    @staticmethod
    def insert_instagram_data(user_id: int, instagram_id: str, profile_data: dict, media_data: list, fetched_at: datetime):
        """
        Store Instagram profile and media data for a user.
        You should create a table (e.g. instagram_data) for storing this if not already present.
        """
        db = SessionLocal()
        try:
            from sqlalchemy import Table, MetaData, insert
            metadata = MetaData()
            table_name = "instagram_data"
            if not engine.dialect.has_table(engine, table_name):
                # You should define a SQLAlchemy model for this table in models.py for production use.
                from sqlalchemy import Column, Integer, String, DateTime, JSON, Text
                from sqlalchemy import create_engine
                from sqlalchemy.ext.declarative import declarative_base
                Base = declarative_base()
                from sqlalchemy import Table
                Table(
                    table_name,
                    metadata,
                    Column('id', Integer, primary_key=True, autoincrement=True),
                    Column('user_id', Integer),
                    Column('instagram_id', String(255)),
                    Column('profile_data', Text),
                    Column('media_data', Text),
                    Column('fetched_at', DateTime),
                )
                metadata.create_all(engine)
            instagram_data_table = Table(table_name, metadata, autoload_with=engine)
            db.execute(
                insert(instagram_data_table).values(
                    user_id=user_id,
                    instagram_id=instagram_id,
                    profile_data=str(profile_data),
                    media_data=str(media_data),
                    fetched_at=fetched_at
                )
            )
            db.commit()
            return {"success": True}
        except Exception as e:
            log.error(f"Error inserting Instagram data: {e}")
            db.rollback()
            return {"success": False, "error": str(e)}
        finally:
            db.close()

    @staticmethod
    def get_instagram_data(user_id: int, instagram_id: str) -> dict:
        """
        Fetch the latest stored Instagram profile and media data for a user/instagram_id.
        Returns a dict with profile_data and media_data, or None if not found.
        """
        db = SessionLocal()
        try:
            from sqlalchemy import text
            # Assuming table name is 'instagram_data'
            result = db.execute(
                text(
                    "SELECT profile_data, media_data, fetched_at FROM instagram_data "
                    "WHERE user_id = :user_id AND instagram_id = :instagram_id "
                    "ORDER BY fetched_at DESC LIMIT 1"
                ),
                {"user_id": user_id, "instagram_id": instagram_id}
            ).fetchone()
            if not result:
                return None
            import ast
            profile_data = ast.literal_eval(result[0]) if result[0] else {}
            media_data = ast.literal_eval(result[1]) if result[1] else []
            return {
                "profile_data": profile_data,
                "media_data": media_data,
                "fetched_at": result[2].isoformat() if result[2] else None
            }
        except Exception as e:
            log.error(f"Error fetching Instagram data: {e}")
            return None
        finally:
            db.close()

    @staticmethod
    def upsert_instagram_profile_and_media(user_id: int, instagram_id: str, username: str, profile_data: dict, media_data: list, fetched_at: datetime, replace_media: bool = False):
        """
        Append a new row to instagram_data (history), and replace all media in instagram_{username} table if replace_media=True.
        """
        db = SessionLocal()
        try:
            # Always insert a new InstagramData row (history)
            db.add(InstagramData(
                user_id=user_id,
                instagram_id=instagram_id,
                username=username,
                profile_data=profile_data,
                fetched_at=fetched_at
            ))
            db.commit()

            # Store media details in per-user table
            table_name = create_instagram_media_table(username, engine)
            from sqlalchemy import Table, MetaData, insert
            metadata = MetaData()
            media_table = Table(table_name, metadata, autoload_with=engine)

            if replace_media:
                # Remove all old media for this user/instagram_id
                db.execute(media_table.delete().where(
                    (media_table.c.user_id == user_id) &
                    (media_table.c.instagram_id == instagram_id)
                ))

            # Insert all new media (replace or append)
            for media in media_data:
                db.execute(insert(media_table).values(
                    media_id=media.get("id"),
                    user_id=user_id,
                    instagram_id=instagram_id,
                    media_data=media,
                    fetched_at=fetched_at
                ))
            db.commit()
            return {"success": True}
        except Exception as e:
            log.error(f"Error upserting Instagram profile/media: {e}")
            db.rollback()
            return {"success": False, "error": str(e)}
        finally:
            db.close()

    @staticmethod
    def get_instagram_profile_and_media(user_id: int):
        """
        Fetch Instagram profile and media data for a user.
        """
        db = SessionLocal()
        try:
            profile = db.query(InstagramData).filter(
                InstagramData.user_id == user_id
            ).order_by(InstagramData.fetched_at.desc()).first()
            if not profile:
                return None
            username = profile.username
            table_name = f"instagram_{username}"
            from sqlalchemy import Table, MetaData, select, inspect
            metadata = MetaData()
            inspector = inspect(engine)
            if not inspector.has_table(table_name):
                return {
                    "profile_data": profile.profile_data,
                    "media_data": [],
                    "fetched_at": profile.fetched_at.isoformat()
                }
            media_table = Table(table_name, metadata, autoload_with=engine)
            media_rows = db.execute(
                select(media_table.c.media_data).where(media_table.c.user_id == user_id)
            ).fetchall()
            media_data = [row[0] for row in media_rows]
            return {
                "profile_data": profile.profile_data,
                "media_data": media_data,
                "fetched_at": profile.fetched_at.isoformat()
            }
        except Exception as e:
            log.error(f"Error fetching Instagram profile/media: {e}")
            return None
        finally:
            db.close()

    @staticmethod
    def get_posts_by_username(username: str):
        """
        Returns a list of dicts with keys: post_id, caption, url, published_at, like_count, comment_count
        """
        db = SessionLocal()
        try:
            posts = []
            table_name = create_instagram_media_table(username, engine)
            from sqlalchemy import Table, MetaData, select, inspect
            metadata = MetaData()
            inspector = inspect(engine)
            if not inspector.has_table(table_name):
                return []
            media_table = Table(table_name, metadata, autoload_with=engine)
            rows = db.execute(
                select(media_table.c.media_data, media_table.c.fetched_at)
            ).fetchall()
            for row in rows:
                media = row[0]
                posts.append({
                    "post_id": media.get("id"),
                    "caption": media.get("caption"),
                    "url": media.get("permalink"),
                    "media_url": media.get("media_url"),
                    "published_at": media.get("timestamp"),
                    "like_count": media.get("like_count"),
                    "comment_count": media.get("comments_count")
                })
            posts.sort(key=lambda x: x.get("published_at") or "", reverse=True)
            return posts
        except Exception as e:
            log.error(f"Error fetching Instagram posts by username: {e}")
            return []
        finally:
            db.close()

    @staticmethod
    def get_instagram_credentials_by_ig_id(ig_user_id: str):
        from db.users_db import execute_query
        result = execute_query(
            "SELECT user_id, access_token FROM instagram_credentials WHERE instagram_id = :ig_user_id",
            {"ig_user_id": ig_user_id}
        )
        if result and len(result) > 0:
            # Decrypt token before returning
            decrypted_token = None
            try:
                decrypted_token = decrypt_token(result[0]["access_token"])
            except Exception as e:
                log.error(f"Error decrypting Instagram access token: {e}")
            result[0]["access_token"] = decrypted_token
            return result[0]
        return None