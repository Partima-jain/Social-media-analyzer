from datetime import datetime, timedelta
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, text
from sqlalchemy.orm import Session, sessionmaker
from .models import Base, InstagramCredentials, InstagramData, create_instagram_media_table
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
    def store_instagram_credentials(
        user_id: int,
        instagram_id: str,
        username: str,
        display_name: str = None,
        profile_picture_url: str = None,
        followers_count: int = 0,
        page_id: str = None,
        page_name: str = None,
        access_token: str = None,
        page_access_token: str = None,
        token_expires_at = None,
        is_selected: bool = False
    ):
        try:
            from db import engine
            from sqlalchemy import text
            
            with engine.connect() as conn:
                existing_accounts = conn.execute(
                    text("SELECT COUNT(*) as count FROM instagram_credentials WHERE user_id = :user_id"),
                    {"user_id": user_id}
                ).mappings().first()
                
                if existing_accounts["count"] == 0:
                    is_selected = True
                
                if is_selected:
                    conn.execute(
                        text("UPDATE instagram_credentials SET is_selected = FALSE WHERE user_id = :user_id"),
                        {"user_id": user_id}
                    )
                
                result = conn.execute(
                    text("""
                        INSERT INTO instagram_credentials (
                            user_id, instagram_id, username, access_token, token_expires_at,
                            is_connected, profile_picture_url, is_selected, created_at, updated_at
                        ) VALUES (
                            :user_id, :instagram_id, :username, :access_token, :token_expires_at,
                            TRUE, :profile_picture_url, :is_selected, NOW(), NOW()
                        )
                        ON DUPLICATE KEY UPDATE
                            access_token = VALUES(access_token),
                            token_expires_at = VALUES(token_expires_at),
                            profile_picture_url = VALUES(profile_picture_url),
                            is_selected = VALUES(is_selected),
                            is_connected = TRUE,
                            updated_at = NOW()
                    """),
                    {
                        "user_id": user_id,
                        "instagram_id": instagram_id,
                        "username": username,
                        "access_token": access_token,
                        "token_expires_at": token_expires_at,
                        "profile_picture_url": profile_picture_url,
                        "is_selected": is_selected
                    }
                )
                
                conn.commit()
                
                return {
                    "success": True,
                    "message": "Instagram credentials stored successfully"
                }
                
        except Exception as e:
            return {
                "success": False,
                "error": f"Database error: {str(e)}"
            }
    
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
        """Get credentials for the selected Instagram account"""
        try:
            from db import engine
            from sqlalchemy import text
            
            with engine.connect() as conn:
                result = conn.execute(
                    text("""
                        SELECT * FROM instagram_credentials 
                        WHERE user_id = :user_id AND is_selected = TRUE
                        LIMIT 1
                    """),
                    {"user_id": user_id}
                ).mappings().first()
                
                if result:
                    return dict(result)
                return None
                
        except Exception as e:
            return None

    @staticmethod
    def get_user_instagram_accounts(user_id: int):
        """Get all Instagram accounts for a user"""
        try:
            from db import engine
            from sqlalchemy import text
            
            with engine.connect() as conn:
                result = conn.execute(
                    text("""
                        SELECT 
                            instagram_id, username, profile_picture_url,
                            is_selected, is_connected, created_at
                        FROM instagram_credentials 
                        WHERE user_id = :user_id 
                        ORDER BY is_selected DESC, created_at ASC
                    """),
                    {"user_id": user_id}
                )
                
                accounts = []
                for row in result.mappings():
                    accounts.append({
                        "instagram_id": row["instagram_id"],
                        "username": row["username"],
                        "profile_picture_url": row["profile_picture_url"],
                        "is_selected": bool(row["is_selected"]),
                        "is_connected": bool(row["is_connected"]),
                        "created_at": row["created_at"]
                    })
                
                return accounts
                
        except Exception as e:
            return []
    
    @staticmethod
    def get_selected_instagram_account(user_id: int):
        try:
            from db import engine
            from sqlalchemy import text
            
            with engine.connect() as conn:
                result = conn.execute(
                    text("""
                        SELECT 
                            instagram_id, username, profile_picture_url, access_token
                        FROM instagram_credentials 
                        WHERE user_id = :user_id AND is_selected = TRUE
                        LIMIT 1
                    """),
                    {"user_id": user_id}
                ).mappings().first()
                
                if result:
                    return {
                        "instagram_id": result["instagram_id"],
                        "username": result["username"],
                        "profile_picture_url": result["profile_picture_url"],
                        "access_token": result["access_token"]
                    }
                
                return None
                
        except Exception as e:
            log.error(f"Error fetching selected Instagram account: {e}")
            return None
    
    @staticmethod
    def set_selected_instagram_account(user_id: int, username: str):
        try:
            from db import engine
            from sqlalchemy import text
            
            with engine.connect() as conn:
                account_check = conn.execute(
                    text("SELECT id FROM instagram_credentials WHERE user_id = :user_id AND username = :username"),
                    {"user_id": user_id, "username": username}
                ).mappings().first()
                
                if not account_check:
                    return {
                        "success": False,
                        "error": "Instagram account not found"
                    }
                
                conn.execute(
                    text("UPDATE instagram_credentials SET is_selected = FALSE WHERE user_id = :user_id"),
                    {"user_id": user_id}
                )
                
                conn.execute(
                    text("UPDATE instagram_credentials SET is_selected = TRUE WHERE user_id = :user_id AND username = :username"),
                    {"user_id": user_id, "username": username}
                )
                
                conn.commit()
                
                return {
                    "success": True,
                    "message": f"Selected Instagram account: {username}"
                }
                
        except Exception as e:
            return {
                "success": False,
                "error": f"Database error: {str(e)}"
            }
    
    @staticmethod
    def remove_instagram_account(user_id: int, username: str):
        try:
            from db import engine
            from sqlalchemy import text
            
            with engine.connect() as conn:
                account = conn.execute(
                    text("SELECT is_selected FROM instagram_credentials WHERE user_id = :user_id AND username = :username"),
                    {"user_id": user_id, "username": username}
                ).mappings().first()
                
                if not account:
                    return {
                        "success": False,
                        "error": "Instagram account not found"
                    }
                
                was_selected = account["is_selected"]
                
                conn.execute(
                    text("DELETE FROM instagram_credentials WHERE user_id = :user_id AND username = :username"),
                    {"user_id": user_id, "username": username}
                )
                
                if was_selected:
                    remaining_account = conn.execute(
                        text("SELECT username FROM instagram_credentials WHERE user_id = :user_id ORDER BY created_at ASC LIMIT 1"),
                        {"user_id": user_id}
                    ).mappings().first()
                    
                    if remaining_account:
                        conn.execute(
                            text("UPDATE instagram_credentials SET is_selected = TRUE WHERE user_id = :user_id AND username = :username"),
                            {"user_id": user_id, "username": remaining_account["username"]}
                        )
                
                conn.commit()
                
                return {
                    "success": True,
                    "message": f"Removed Instagram account: {username}"
                }
                
        except Exception as e:
            return {
                "success": False,
                "error": f"Database error: {str(e)}"
            }
    
    @staticmethod
    def insert_instagram_data(user_id: int, instagram_id: str, profile_data: dict, media_data: list, fetched_at: datetime):
       
        db = SessionLocal()
        try:
            from sqlalchemy import Table, MetaData, insert
            metadata = MetaData()
            table_name = "instagram_data"
            if not engine.dialect.has_table(engine, table_name):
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
        
        db = SessionLocal()
        try:
            from sqlalchemy import text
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
        
        db = SessionLocal()
        try:
            db.add(InstagramData(
                user_id=user_id,
                instagram_id=instagram_id,
                username=username,
                profile_data=profile_data,
                fetched_at=fetched_at
            ))
            db.commit()

            table_name = create_instagram_media_table(username, engine)
            from sqlalchemy import Table, MetaData, insert
            metadata = MetaData()
            media_table = Table(table_name, metadata, autoload_with=engine)

            if replace_media:
                db.execute(media_table.delete().where(
                    (media_table.c.user_id == user_id) &
                    (media_table.c.instagram_id == instagram_id)
                ))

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
    def get_instagram_credentials_by_ig_id(instagram_id: str):
        """Get credentials by Instagram ID for webhook handling"""
        try:
            from db import engine
            from sqlalchemy import text
            
            with engine.connect() as conn:
                result = conn.execute(
                    text("SELECT * FROM instagram_credentials WHERE instagram_id = :instagram_id"),
                    {"instagram_id": instagram_id}
                ).mappings().first()
                
                if result:
                    return dict(result)
                return None
                
        except Exception as e:
            return None
    
    @staticmethod
    def get_instagram_credentials_by_username(username: str):
        """Get Instagram credentials by username"""
        try:
            from db import engine
            from sqlalchemy import text
            
            with engine.connect() as conn:
                result = conn.execute(
                    text("""
                        SELECT instagram_id, username, access_token, token_expires_at
                        FROM instagram_credentials 
                        WHERE username = :username AND is_connected = TRUE
                        ORDER BY updated_at DESC
                        LIMIT 1
                    """),
                    {"username": username}
                ).mappings().first()
                
                if result:
                    return {
                        "instagram_id": result["instagram_id"],
                        "username": result["username"],
                        "access_token": result["access_token"],
                        "token_expires_at": result["token_expires_at"]
                    }
                
                return None
                
        except Exception as e:
            log.error(f"Error fetching Instagram credentials by username: {e}")
            return None
    
    @staticmethod
    def create_video_table_for_username(username: str):
        try:
            table_name = f"instagram_{username}"
            sanitized_name = ''.join(c if c.isalnum() or c == '_' else '_' for c in table_name)
            
            with engine.connect() as conn:
                conn.execute(text(f"""
                    CREATE TABLE IF NOT EXISTS `{sanitized_name}` (
                        id BIGINT AUTO_INCREMENT PRIMARY KEY,
                        instagram_id VARCHAR(255),
                        video_id VARCHAR(255),
                        caption TEXT,
                        media_url TEXT,
                        thumbnail_url TEXT,
                        permalink VARCHAR(512),
                        timestamp DATETIME,
                        media_type VARCHAR(50),
                        like_count INT DEFAULT 0,
                        comment_count INT DEFAULT 0,
                        view_count INT DEFAULT 0,
                        engagement_rate FLOAT DEFAULT 0,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        UNIQUE KEY unique_video (instagram_id, video_id),
                        INDEX idx_timestamp (timestamp)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """))
                conn.commit()
                return sanitized_name
        except Exception as e:
            log.error(f"Error creating video table for {username}: {e}")
            return None

    @staticmethod
    def store_videos_for_username(username: str, instagram_id: str, videos: list):
        try:
            table_name = InstagramDatabase.create_video_table_for_username(username)
            if not table_name:
                return False
            
            with engine.connect() as conn:
                for video in videos:
                    try:
                        timestamp_str = video.get("timestamp", "")
                        if timestamp_str:
                            timestamp = datetime.strptime(
                                timestamp_str.split('+')[0], 
                                '%Y-%m-%dT%H:%M:%S'
                            ).strftime('%Y-%m-%d %H:%M:%S')
                        else:
                            timestamp = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
                    except Exception as e:
                        log.warning(f"Error parsing timestamp {timestamp_str}: {e}")
                        timestamp = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')

                    video_data = {
                        "instagram_id": instagram_id,
                        "video_id": video.get("id"),
                        "caption": video.get("caption"),
                        "media_url": video.get("media_url"),
                        "thumbnail_url": video.get("thumbnail_url"),
                        "permalink": video.get("permalink"),
                        "timestamp": timestamp,
                        "media_type": video.get("media_type"),
                        "like_count": video.get("like_count", 0),
                        "comment_count": video.get("comments_count", 0),
                        "view_count": video.get("view_count", 0),
                        "engagement_rate": video.get("engagement_rate", 0)
                    }
                    
                    conn.execute(
                        text(f"""
                            INSERT INTO {table_name}
                            (instagram_id, video_id, caption, media_url, thumbnail_url,
                            permalink, timestamp, media_type, like_count, comment_count,
                            view_count, engagement_rate)
                            VALUES
                            (:instagram_id, :video_id, :caption, :media_url, :thumbnail_url,
                            :permalink, :timestamp, :media_type, :like_count, :comment_count,
                            :view_count, :engagement_rate)
                            ON DUPLICATE KEY UPDATE
                            caption = VALUES(caption),
                            like_count = VALUES(like_count),
                            comment_count = VALUES(comment_count),
                            view_count = VALUES(view_count),
                            engagement_rate = VALUES(engagement_rate),
                            updated_at = CURRENT_TIMESTAMP
                        """),
                        video_data
                    )
                conn.commit()
            return True
        except Exception as e:
            log.error(f"Error storing videos for {username}: {e}")
            return False

    @staticmethod
    def get_latest_followers_count(user_id: int) -> Optional[int]:
        db = SessionLocal()
        try:
            cred = db.query(InstagramCredentials).filter(
                InstagramCredentials.user_id == user_id,
                InstagramCredentials.is_selected == True,
                InstagramCredentials.is_connected == True
            ).first()
            print(f"Selected Instagram credential: {cred.username if cred else 'None'}")
            if not cred or not cred.username:
                log.warning(f"No selected/connected Instagram credential found for user_id={user_id}")
                return None

            data = db.query(InstagramData).filter(
                InstagramData.instagram_id == cred.instagram_id
            ).order_by(InstagramData.fetched_at.desc()).first()
            if not data or not data.profile_data:
                log.warning(f"No InstagramData found for instagram_id={cred.instagram_id}")
                return None

            profile_data = data.profile_data
            followers = None
            if isinstance(profile_data, dict):
                followers = profile_data.get("followers_count")
            elif isinstance(profile_data, str):
                import json
                try:
                    pdict = json.loads(profile_data)
                    followers = pdict.get("followers_count")
                except Exception:
                    followers = None
            if followers is not None:
                try:
                    return int(followers)
                except Exception:
                    log.error(f"Could not convert followers to int: {followers}")
                    return None
            log.warning(f"Followers count not found in profile_data for instagram_id={cred.instagram_id}")
            return None
        except Exception as e:
            log.error(f"Error getting latest followers count: {e}")
            return None
        finally:
            db.close()