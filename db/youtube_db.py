from typing import Optional
from db.models import YouTubeData, YouTubeCredentials
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy import text, inspect, Table, Column, MetaData
from sqlalchemy.dialects.mysql import BIGINT, VARCHAR, DECIMAL, TIMESTAMP, TEXT, LONGTEXT
from datetime import datetime
from datetime import datetime, timezone
from db import engine
import logging
import json

log = logging.getLogger(__name__)
SessionLocal = sessionmaker(bind=engine)

class YouTubeDatabase:
   
    @staticmethod
    def get_video_table_name(channel_id):
        return f"videos_{channel_id.replace('-', '_').replace(' ', '_')}"
    # Create video table for a specific channel
    @staticmethod
    def create_video_table(channel_id, db_engine):
        try:
            table_name = YouTubeDatabase.get_video_table_name(channel_id)
            
            inspector = inspect(db_engine)
            existing_tables = inspector.get_table_names()
            
            if table_name not in existing_tables:
                create_table_sql = f"""
                CREATE TABLE {table_name} (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY,
                    video_id VARCHAR(255) NOT NULL,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    
                    title VARCHAR(1000),
                    description LONGTEXT,
                    published_at TIMESTAMP,
                    duration VARCHAR(50),
                    
                    view_count BIGINT DEFAULT 0,
                    like_count BIGINT DEFAULT 0,
                    comment_count BIGINT DEFAULT 0,
                    
                    thumbnail_url TEXT,
                    video_url TEXT,
                    category_id VARCHAR(50),
                    tags LONGTEXT,
                    language VARCHAR(10),
                    
                    INDEX idx_video_id (video_id),
                    INDEX idx_view_count (view_count),
                    INDEX idx_published (published_at)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
                
                with db_engine.connect() as conn:
                    conn.execute(text(create_table_sql))
                    conn.commit()
                
                log.info(f"Created video table: {table_name}")
            
            return True
            
        except Exception as e:
            log.error(f"Error creating video table for {channel_id}: {e}")
            return False
    @staticmethod
    def insert_youtube_data(data):
       
        db = SessionLocal()
        
        try:
            channel_id = data.get('channel_id')
            summary = data.get('summary', {})
            video_analytics = data.get('video_analytics', {})
            channel_data = data.get('channel_data', {})
            video_data_list = data.get('video_data', [])
            
            log.info(f"Storing complete YouTube data for channel: {channel_id}")
            
            creation_date = None
            if channel_data.get('creation_date'):
                try:
                    creation_date = datetime.fromisoformat(channel_data['creation_date'].replace('Z', '+00:00'))
                except:
                    creation_date = None

            category = None
            if "category" in channel_data and channel_data["category"]:
                category = channel_data["category"]
            elif video_data_list:
                first_video = video_data_list[0]
                category = (
                    first_video.get("category") or
                    first_video.get("category_name") or
                    first_video.get("category_id") or
                    None
                )

            existing_channel = db.query(YouTubeData).filter(YouTubeData.channel_id == channel_id).first()

            log.info(f"Creating new channel record: {channel_id}")
            channel_record = YouTubeData(channel_id=channel_id)

            channel_record.channel_name = summary.get('channel_name', channel_data.get('channel_name', ''))
            channel_record.description = channel_data.get('description', '')
            if creation_date:
                channel_record.creation_date = creation_date
            channel_record.subscriber_count = summary.get('total_subscribers', 0)
            channel_record.video_count = summary.get('total_videos', 0)
            channel_record.total_view_count = summary.get('total_views', 0)
            channel_record.country = channel_data.get('country', '')
            channel_record.profile_picture_url = channel_data.get('profile_picture_url', '')
            channel_record.banner_url = channel_data.get('banner_url', '')
            
            channel_record.videos_analyzed = summary.get('videos_analyzed', 0)
            channel_record.playlists_found = summary.get('playlists_found', 0)
            channel_record.total_views = video_analytics.get('total_views', 0)
            channel_record.total_likes = video_analytics.get('total_likes', 0)
            channel_record.total_comments = video_analytics.get('total_comments', 0)
            channel_record.average_views = video_analytics.get('avg_views_per_video', 0.0)
            channel_record.average_likes = video_analytics.get('avg_likes_per_video', 0.0)
            channel_record.average_comments = video_analytics.get('avg_comments_per_video', 0.0)
            channel_record.engagement_rate = video_analytics.get('engagement_rate', 0.0)
            channel_record.category = category
            
            db.add(channel_record)
            
            db.commit()
            db.refresh(channel_record)
            
            table_created = YouTubeDatabase.create_video_table(channel_id, engine)
            if not table_created:
                return {
                    "success": False,
                    "error": "Failed to create video table",
                    "channel_id": channel_id
                }
            
            video_table_name = YouTubeDatabase.get_video_table_name(channel_id)
            
            try:
                db.execute(text(f"DELETE FROM {video_table_name}"))
                db.commit()
            except Exception as e:
                log.warning(f"Could not clear existing videos: {e}")
            
            videos_stored = 0
            for video in video_data_list:
                try:
                    published_at = None
                    if video.get('upload_date'):
                        try:
                            published_at = datetime.fromisoformat(video['upload_date'].replace('Z', '+00:00'))
                        except:
                            published_at = None
                   
                    insert_sql = f"""
                    INSERT INTO {video_table_name} 
                    (video_id, title, description, published_at, duration, view_count, 
                     like_count, comment_count, thumbnail_url, category_id, tags, 
                     video_url, language, timestamp)
                    VALUES 
                    (:video_id, :title, :description, :published_at, :duration, :view_count,
                     :like_count, :comment_count, :thumbnail_url, :category_id, :tags,
                     :video_url, :language, :timestamp)
                    """
                    
                    db.execute(text(insert_sql), {
                        'video_id': video.get('video_id', ''),
                        'title': video.get('title', '')[:1000],
                        'description': video.get('description', ''),
                        'published_at': published_at,
                        'duration': video.get('duration_formatted', ''),
                        'view_count': video.get('view_count', 0),
                        'like_count': video.get('like_count', 0),
                        'comment_count': video.get('comment_count', 0),
                        'thumbnail_url': video.get('thumbnail_url', ''),
                        'category_id': video.get('category_id', ''),
                        'tags': json.dumps(video.get('tags', [])) if video.get('tags') else None,
                        'video_url': f"https://www.youtube.com/watch?v={video.get('video_id', '')}",
                        'language': video.get('language', ''),
                        'timestamp': datetime.utcnow()
                    })
                    
                    videos_stored += 1
                    
                except Exception as e:
                    log.warning(f"Failed to store video {video.get('video_id', 'unknown')}: {e}")
                    continue
            
            db.commit()
            
            result = {
                "success": True,
                "channel_id": channel_id,
                "channel_name": channel_record.channel_name,
                "analytics_id": channel_record.id,
                "videos_stored": videos_stored,
                "video_table": video_table_name,
                "timestamp": channel_record.timestamp.isoformat()
            }
            
            log.info(f"Successfully stored YouTube data: {channel_id} -> {videos_stored} videos in {video_table_name}")
            return result
            
        except Exception as e:
            log.error(f"Error storing YouTube data: {e}")
            db.rollback()
            return {
                "success": False,
                "error": str(e),
                "channel_id": data.get('channel_id', 'Unknown')
            }
        finally:
            db.close()
    
    @staticmethod
    def channel_data(channel_id):
       
        db = SessionLocal()
        
        try:
            channel = db.query(YouTubeData).filter(
                YouTubeData.channel_id == channel_id
            ).first()
            
            if not channel:
                return None
            
            video_table_name = YouTubeDatabase.get_video_table_name(channel_id)
            
            videos = []
            try:
                inspector = inspect(engine)
                if video_table_name in inspector.get_table_names():
                    video_query = f"""
                    SELECT id, video_id, title, published_at, duration, view_count, 
                           like_count, comment_count, thumbnail_url, category_id, 
                           tags, video_url, language, timestamp
                    FROM {video_table_name}
                    ORDER BY view_count DESC
                    """
                    
                    video_results = db.execute(text(video_query)).fetchall()
                    
                    for row in video_results:
                        videos.append({
                            "id": row[0],
                            "video_id": row[1],
                            "title": row[2],
                            "published_at": row[3].isoformat() if row[3] else None,
                            "duration": row[4],
                            "view_count": row[5],
                            "like_count": row[6],
                            "comment_count": row[7],
                            "thumbnail_url": row[8],
                            "category_id": row[9],
                            "tags": row[10],
                            "video_url": row[11],
                            "language": row[12],
                            "timestamp": row[13].isoformat() if row[13] else None
                        })
            
            except Exception as e:
                log.warning(f"Could not retrieve videos for {channel_id}: {e}")
            
            result = channel.to_dict()
            result.update({
                "videos": videos,
                "video_count": len(videos),
                "video_table": video_table_name
            })
            
            log.info(f"Retrieved complete data for {channel_id}: {len(videos)} videos")
            return result
            
        except Exception as e:
            log.error(f"Error getting channel data for {channel_id}: {e}")
            return None
        finally:
            db.close()

    @staticmethod
    def get_all_channels():
        
        db = SessionLocal()
        
        try:
            channels = db.query(YouTubeData).all()
            
            result = []
            for channel in channels:
                channel_data = channel.to_dict()
                video_table = YouTubeDatabase.get_video_table_name(channel.channel_id)
                channel_data["video_table"] = video_table
                result.append(channel_data)
            
            log.info(f"Retrieved {len(result)} channels from database")
            return result
            
        except Exception as e:
            log.error(f"Error getting all channels: {e}")
            return []
        finally:
            db.close()
            
    @staticmethod        
    def store_app_oauth_tokens(
        user_id: int,
        channel_id: str,
        channel_name: str,
        access_token: str,
        refresh_token: str = None,
        token_expires_at: datetime = None,
        profile_picture_url: str = None,
        banner_url: str = None,
        description: str = None,
        published_at: str = None,
        country: str = None,
        view_count: int = None,
        subscriber_count: int = None,
        video_count: int = None
    ) -> dict:
        try:
            with engine.connect() as conn:
                result = conn.execute(
                    text("""
                        INSERT INTO youtube_credentials (
                            user_id, channel_id, access_token, refresh_token,
                            token_expires_at, is_connected, connected_at,
                            channel_name, profile_picture_url, banner_url,
                            description, published_at, country,
                            view_count, subscriber_count, video_count,
                            created_at, updated_at
                        ) VALUES (
                            :user_id, :channel_id, :access_token, :refresh_token,
                            :token_expires_at, TRUE, NOW(),
                            :channel_name, :profile_picture_url, :banner_url,
                            :description, :published_at, :country,
                            :view_count, :subscriber_count, :video_count,
                            NOW(), NOW()
                        )
                        ON DUPLICATE KEY UPDATE
                            access_token = VALUES(access_token),
                            refresh_token = VALUES(refresh_token),
                            token_expires_at = VALUES(token_expires_at),
                            is_connected = TRUE,
                            channel_name = VALUES(channel_name),
                            profile_picture_url = VALUES(profile_picture_url),
                            banner_url = VALUES(banner_url),
                            description = VALUES(description),
                            country = VALUES(country),
                            view_count = VALUES(view_count),
                            subscriber_count = VALUES(subscriber_count),
                            video_count = VALUES(video_count),
                            updated_at = NOW()
                    """),
                    {
                        "user_id": user_id,
                        "channel_id": channel_id,
                        "access_token": access_token,
                        "refresh_token": refresh_token,
                        "token_expires_at": token_expires_at,
                        "channel_name": channel_name,
                        "profile_picture_url": profile_picture_url,
                        "banner_url": banner_url,
                        "description": description,
                        "published_at": published_at,
                        "country": country,
                        "view_count": view_count,
                        "subscriber_count": subscriber_count,
                        "video_count": video_count
                    }
                )
                conn.commit()
                
                return {
                    "success": True,
                    "message": "YouTube credentials stored successfully"
                }
                
        except Exception as e:
            log.error(f"Error storing YouTube credentials: {e}")
            return {
                "success": False,
                "error": str(e)
            }


    @staticmethod
    def store_oauth_tokens(user_id: int, channel_id: str, channel_name: str,
                        access_token: str, refresh_token: Optional[str] = None,
                        token_expires_at: Optional[datetime] = None):
        db = SessionLocal()
        try:
            channel_record = db.query(YouTubeData).filter(YouTubeData.channel_id == channel_id).first()
            if not channel_record:
                channel_record = YouTubeData(channel_id=channel_id, channel_name=channel_name)
                db.add(channel_record)
                db.flush() 
                
            credential = db.query(YouTubeCredentials).filter(
                YouTubeCredentials.user_id == user_id,
                YouTubeCredentials.channel_id == channel_id
            ).first()

            if credential:
                credential.access_token = access_token
                if refresh_token:
                    credential.refresh_token = refresh_token
                if token_expires_at:
                    credential.token_expires_at = token_expires_at
                credential.updated_at = datetime.utcnow()
                log.info(f"Updated YouTubeCredentials for user {user_id}, channel {channel_id}")
            else:
                credential = YouTubeCredentials(
                    user_id=user_id,
                    channel_id=channel_record.channel_id,
                    access_token=access_token,
                    refresh_token=refresh_token,
                    token_expires_at=token_expires_at,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                db.add(credential)
                log.info(f"Created new YouTubeCredentials for user {user_id}, channel {channel_id}")

            db.commit()
            return True

        except Exception as e:
            db.rollback()
            log.error(f"Error storing YouTube credentials: {e}")
            return False
        finally:
            db.close()
            
            
    @staticmethod
    def get_oauth_tokens(user_id: int):
        db = SessionLocal()
        try:
            query = db.query(YouTubeCredentials).join(
                YouTubeData, YouTubeData.channel_id == YouTubeCredentials.channel_id
            ).filter(
                YouTubeCredentials.user_id == user_id
            )

            credential = query.order_by(YouTubeCredentials.updated_at.desc()).first()

            if credential:
                return {
                    "channel_id": credential.channel_id,
                    "access_token": credential.access_token,
                    "refresh_token": credential.refresh_token,
                    "token_expires_at": credential.token_expires_at,
                    "connected_at": credential.updated_at
                }

            return None

        except Exception as e:
            log.error(f"Error retrieving OAuth tokens for user {user_id}: {e}")
            return None
        finally:
            db.close()



    @staticmethod
    def get_videos_by_channel_id(channel_id: str):
        db = SessionLocal()
        try:
            video_table_name = YouTubeDatabase.get_video_table_name(channel_id)
            inspector = inspect(engine)

            if video_table_name not in inspector.get_table_names():
                log.warning(f"Video table {video_table_name} does not exist.")
                return []

            video_query = f"""
            SELECT video_id, title, published_at,duration,view_count,like_count,comment_count
            FROM {video_table_name}
            ORDER BY published_at DESC
            """

            video_results = db.execute(text(video_query)).fetchall()

            videos = [
                {
                    "video_id": row[0],
                    "title": row[1],
                    "published_at": row[2].isoformat() if row[2] else None,
                    "duration": row[3],
                    "view_count": row[4],
                    "like_count": row[5],
                    "comment_count": row[6]
                }
                for row in video_results
            ]

            log.info(f"Fetched {len(videos)} videos for channel {channel_id} from table {video_table_name}")
            return videos

        except Exception as e:
            log.error(f"Error fetching videos for channel {channel_id}: {e}")
            return []
        finally:
            db.close()

    @staticmethod
    def get_channel_snapshots(channel_id: str):
       
        from db.models import YouTubeData
        from db.users_db import get_db_connection
        db = get_db_connection()
        try:
            snapshots = (
                db.query(YouTubeData)
                .filter(YouTubeData.channel_id == channel_id)
                .order_by(YouTubeData.timestamp.asc())
                .all()
            )
            result = []
            for snap in snapshots:
                result.append({
                    "subscriber_count": getattr(snap, "subscriber_count", 0),
                    "timestamp": getattr(snap, "timestamp", None)
                })
            return result
        finally:
            db.close()

    @staticmethod
    def delete_oauth_tokens(user_id):
        db = SessionLocal()
        try:
            result = db.query(YouTubeCredentials).filter(YouTubeCredentials.user_id == user_id).delete()
            db.commit()
            log.info(f"Deleted OAuth tokens for user {user_id}")
            return {"success": True}
        except Exception as e:
            db.rollback()
            log.error(f"Error deleting OAuth tokens for user {user_id}: {e}")
            return {"success": False, "error": str(e)}
        finally:
            db.close()

    @staticmethod
    def delete_channel_data(channel_id):
        db = SessionLocal()
        try:
            video_table_name = YouTubeDatabase.get_video_table_name(channel_id)
            
            # Delete from video table
            db.execute(text(f"DELETE FROM {video_table_name}"))
            
            # Delete from YouTubeData
            result = db.query(YouTubeData).filter(YouTubeData.channel_id == channel_id).delete()
            
            db.commit()
            log.info(f"Deleted channel data for channel {channel_id}")
            return {"success": True}
        except Exception as e:
            db.rollback()
            log.error(f"Error deleting channel data for channel {channel_id}: {e}")
            return {"success": False, "error": str(e)}
        finally:
            db.close()
            
   

