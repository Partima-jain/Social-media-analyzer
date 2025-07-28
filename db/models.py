from sqlalchemy import Column, Integer, Float, String, DateTime, Text, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.dialects.mysql import BIGINT, VARCHAR, DECIMAL, TIMESTAMP, TEXT, LONGTEXT
from sqlalchemy.orm import relationship
import datetime

Base = declarative_base()

class Snapshot(Base):
    __tablename__ = 'snapshots'

    id = Column(BIGINT, primary_key=True, autoincrement=True)
    username = Column(VARCHAR(255), index=True, nullable=False)
    timestamp = Column(TIMESTAMP, default=datetime.datetime.utcnow, nullable=False)

    followers = Column(BIGINT, nullable=True, default=0)
    posts = Column(Integer, nullable=True, default=0)
    avg_likes = Column(DECIMAL(10, 2), nullable=True, default=0.0)
    avg_comments = Column(DECIMAL(10, 2), nullable=True, default=0.0)

    videos = Column(Integer, nullable=True, default=0)
    subscribers = Column(BIGINT, nullable=True, default=0)
    avg_views = Column(DECIMAL(15, 2), nullable=True, default=0.0)

    def to_dict(self):
        return {
            "followers": self.followers,
            "posts": self.posts,
            "avg_likes": self.avg_likes,
            "avg_comments": self.avg_comments,
            "videos": self.videos,
            "subscribers": self.subscribers,
            "avg_views": self.avg_views
        }

class YouTubeData(Base):
    __tablename__ = 'youtube_data'
    
    id = Column(BIGINT, primary_key=True, autoincrement=True)
    channel_id = Column(VARCHAR(255), nullable=False, index=True)
    timestamp = Column(TIMESTAMP, default=datetime.datetime.utcnow, nullable=False)
    
    # Channel Information
    channel_name = Column(VARCHAR(500), nullable=True)
    description = Column(LONGTEXT, nullable=True)
    creation_date = Column(TIMESTAMP, nullable=True)
    subscriber_count = Column(BIGINT, nullable=True, default=0)
    video_count = Column(Integer, nullable=True, default=0)
    total_view_count = Column(BIGINT, nullable=True, default=0)
    country = Column(VARCHAR(10), nullable=True)
    profile_picture_url = Column(TEXT, nullable=True)
    
    user_id = Column(TEXT, nullable=True, index=True)
    access_token = Column(TEXT, nullable=True)
    refresh_token = Column(TEXT, nullable=True)
    token_expires_at = Column(TIMESTAMP, nullable=True)
    is_connected = Column(Integer, default=0)
    connected_at = Column(TIMESTAMP, nullable=True)
    banner_url = Column(TEXT, nullable=True)
    
    videos_analyzed = Column(Integer, nullable=True, default=0)
    playlists_found = Column(Integer, nullable=True, default=0)
    
    total_views = Column(BIGINT, nullable=True, default=0)
    total_likes = Column(BIGINT, nullable=True, default=0)
    total_comments = Column(BIGINT, nullable=True, default=0)
    average_views = Column(DECIMAL(15, 2), nullable=True, default=0.0)
    average_likes = Column(DECIMAL(10, 2), nullable=True, default=0.0)
    average_comments = Column(DECIMAL(10, 2), nullable=True, default=0.0)
    engagement_rate = Column(DECIMAL(5, 2), nullable=True, default=0.0)
    
    def to_dict(self):
        timestamp_str = None
        if hasattr(self, 'timestamp') and self.timestamp is not None:
            timestamp_str = self.timestamp.isoformat()
            
        return {
            "id": self.id,
            "channel_id": self.channel_id,
            "timestamp": timestamp_str,
            "channel_name": self.channel_name,
            "description": self.description,
            "subscriber_count": self.subscriber_count,
            "total_video_count": self.video_count,
            "total_view_count": self.total_view_count,
            "country": self.country,
            "videos_analyzed": self.videos_analyzed,
            "playlists_found": self.playlists_found,
            "engagement_rate": self.engagement_rate
        }

def create_channel_video_table(channel_id):
   
    from sqlalchemy import Table, MetaData
    
    table_name = f"videos_{channel_id.replace('-', '_').replace(' ', '_')}"
    
    video_table = Table(
        table_name,
        Base.metadata,
        Column('id', BIGINT, primary_key=True, autoincrement=True),
        Column('video_id', VARCHAR(255), nullable=False, index=True),
        Column('timestamp', TIMESTAMP, default=datetime.datetime.utcnow, nullable=False),
        
        Column('title', VARCHAR(1000), nullable=True),
        Column('description', LONGTEXT, nullable=True),
        Column('published_at', TIMESTAMP, nullable=True),
        Column('duration', VARCHAR(50), nullable=True),
        
        Column('view_count', BIGINT, nullable=True, default=0),
        Column('like_count', BIGINT, nullable=True, default=0),
        Column('comment_count', BIGINT, nullable=True, default=0),
        
        Column('thumbnail_url', TEXT, nullable=True),
        Column('category_id', VARCHAR(50), nullable=True),
        Column('tags', LONGTEXT, nullable=True),
        
        Column('video_url', TEXT, nullable=True),
        Column('language', VARCHAR(10), nullable=True)
    )
    
    return video_table

class DynamicVideoModel:

    @staticmethod
    def get_table_name(channel_id):
        return f"videos_{channel_id.replace('-', '_').replace(' ', '_')}"
    
    @staticmethod
    def create_table_for_channel(channel_id, engine):
        try:
            table_name = DynamicVideoModel.get_table_name(channel_id)
            
            from sqlalchemy import inspect
            inspector = inspect(engine)
            existing_tables = inspector.get_table_names()
            
            if table_name not in existing_tables:
                video_table = create_channel_video_table(channel_id)
                video_table.create(engine, checkfirst=True)
                return True
            
            return True
            
        except Exception as e:
            import logging
            log = logging.getLogger(__name__)
            log.error(f"Error creating table for channel {channel_id}: {e}")
            return False
        
