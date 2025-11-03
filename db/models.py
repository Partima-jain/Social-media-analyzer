from sqlalchemy import Column, Integer, Float, String, DateTime, Text, ForeignKey,text,Boolean,JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.dialects.mysql import BIGINT, VARCHAR, DECIMAL, TIMESTAMP, TEXT, LONGTEXT, INTEGER
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.mysql import JSON as MYSQL_JSON
import datetime
from datetime import datetime
Base = declarative_base()

class User(Base):
    __tablename__ = 'users'

    id = Column(INTEGER, primary_key=True, autoincrement=True)
    name = Column(String(255))
    email = Column(String(255), unique=True, nullable=False)
    password = Column(String(255), nullable=False)
    otp = Column(String(6), nullable=True, default=None)
    is_verified = Column(Boolean, nullable=False, server_default=text('FALSE'))
    created_at = Column(TIMESTAMP, server_default=text('CURRENT_TIMESTAMP'))
    updated_at = Column(TIMESTAMP, server_default=text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'))

    youtube_credentials = relationship("YouTubeCredentials", back_populates="user")
    instagram_credentials = relationship("InstagramCredentials", back_populates="user")
    
class BrandScore(Base):
    __tablename__ = 'brand_scores'
    id = Column(Integer, primary_key=True, autoincrement=True)  # New primary key
    channel_id = Column(String, index=True)  # Just indexed, not primary
    engagement_rate = Column(DECIMAL(5, 2), nullable=True, default=0.0)
    posting_consistency = Column(DECIMAL(5, 2), nullable=True, default=0.0)
    follower_growth = Column(DECIMAL(5, 2), nullable=True, default=0.0)
    platform_diversity = Column(DECIMAL(5, 2), nullable=True, default=0.0)
    content_velocity = Column(DECIMAL(5, 2), nullable=True, default=0.0)
    weekly_progress = Column(DECIMAL(5, 2), nullable=True, default=0.0)
    brand_score = Column(DECIMAL(5, 2), nullable=True, default=0.0)
    tier = Column(VARCHAR(50), nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def to_dict(self):
        return {
            "id": self.id,
            "channel_id": self.channel_id,
            "engagement_rate": self.engagement_rate,
            "posting_consistency": self.posting_consistency,
            "follower_growth": self.follower_growth,
            "platform_diversity": self.platform_diversity,
            "content_velocity": self.content_velocity,
            "weekly_progress": self.weekly_progress,
            "brand_score": self.brand_score,
            "tier": self.tier,
            "updated_at": self.updated_at.isoformat()
        }

class YouTubeData(Base):
    __tablename__ = 'youtube_data'
    
    id = Column(BIGINT, primary_key=True, autoincrement=True)
    channel_id = Column(VARCHAR(255), nullable=False, index=True)
    timestamp = Column(TIMESTAMP, default=datetime.utcnow, nullable=False)
    
    channel_name = Column(VARCHAR(500), nullable=True)
    description = Column(LONGTEXT, nullable=True)
    creation_date = Column(TIMESTAMP, nullable=True)
    subscriber_count = Column(BIGINT, nullable=True, default=0)
    video_count = Column(Integer, nullable=True, default=0)
    total_view_count = Column(BIGINT, nullable=True, default=0)
    country = Column(VARCHAR(10), nullable=True)
    profile_picture_url = Column(TEXT, nullable=True)
    
    videos_analyzed = Column(Integer, nullable=True, default=0)
    playlists_found = Column(Integer, nullable=True, default=0)

    total_views = Column(BIGINT, nullable=True, default=0)
    total_likes = Column(BIGINT, nullable=True, default=0)
    total_comments = Column(BIGINT, nullable=True, default=0)
    average_views = Column(DECIMAL(15, 2), nullable=True, default=0.0)
    average_likes = Column(DECIMAL(10, 2), nullable=True, default=0.0)
    average_comments = Column(DECIMAL(10, 2), nullable=True, default=0.0)
    engagement_rate = Column(DECIMAL(5, 2), nullable=True, default=0.0)
    category = Column(VARCHAR(255), nullable=True)

   
    def to_dict(self):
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
            "engagement_rate": self.engagement_rate,
            "category": self.category
        }

class YouTubeCredentials(Base):
    __tablename__ = 'youtube_credentials'
    
    id = Column(BIGINT, primary_key=True, autoincrement=True)
    channel_id = Column(VARCHAR(255), nullable=False)
    user_id = Column(INTEGER, ForeignKey('users.id'), nullable=False)
    access_token = Column(TEXT, nullable=True)
    refresh_token = Column(TEXT, nullable=True)
    token_expires_at = Column(TIMESTAMP, nullable=True)
    is_connected = Column(Boolean, default=False)
    connected_at = Column(TIMESTAMP, nullable=True)
    banner_url = Column(TEXT, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    

    user = relationship("User", back_populates="youtube_credentials")

    def to_dict(self):
        return {
            "channel_id": self.channel_id,
            "user_id": self.user_id,
            "is_connected": self.is_connected,
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "token_expires_at": self.token_expires_at.isoformat() if self.token_expires_at else None,
            "connected_at": self.connected_at.isoformat() if self.connected_at else None,
            "banner_url": self.banner_url,
        }

class InstagramCredentials(Base):
    __tablename__ = 'instagram_credentials'
    
    id = Column(BIGINT, primary_key=True, autoincrement=True)
    user_id = Column(INTEGER, ForeignKey('users.id'), nullable=False)
    instagram_id = Column(VARCHAR(255), nullable=False)
    username = Column(VARCHAR(255), nullable=True)
    access_token = Column(TEXT, nullable=True)
    refresh_token = Column(TEXT, nullable=True)
    token_expires_at = Column(TIMESTAMP, nullable=True)
    is_connected = Column(Boolean, default=False)
    connected_at = Column(TIMESTAMP, nullable=True)
    profile_picture_url = Column(TEXT, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    is_selected = Column(Boolean, default=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="instagram_credentials")

    def to_dict(self):
        return {
            "instagram_id": self.instagram_id,
            "username": self.username,
            "user_id": self.user_id,
            "is_connected": self.is_connected,
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "is_selected": self.is_selected,
            "token_expires_at": self.token_expires_at.isoformat(),
            "connected_at": self.connected_at.isoformat(),
            "profile_picture_url": self.profile_picture_url,
        }

class InstagramData(Base):
    __tablename__ = 'instagram_data'
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False, index=True)
    instagram_id = Column(String(255), nullable=False)
    username = Column(String(255), nullable=False)
    profile_data = Column(JSON, nullable=False)
    fetched_at = Column(DateTime, default=datetime.utcnow)

def create_instagram_media_table(username, engine):
    from sqlalchemy import Table, MetaData, Column, Integer, String, DateTime, JSON, inspect
    table_name = f"instagram_{username}"
    metadata = MetaData()
    inspector = inspect(engine)
    if not inspector.has_table(table_name):
        Table(
            table_name,
            metadata,
            Column('id', Integer, primary_key=True, autoincrement=True),
            Column('media_id', String(255), nullable=False, index=True),
            Column('user_id', Integer, nullable=False),
            Column('instagram_id', String(255), nullable=False),
            Column('media_data', JSON, nullable=False),  # Only media details
            Column('fetched_at', DateTime, default=datetime.utcnow),
        )
        metadata.create_all(engine)
    return table_name

def create_channel_video_table(channel_id):
   
    from sqlalchemy import Table, MetaData
    
    table_name = f"videos_{channel_id.replace('-', '_').replace(' ', '_')}"
    
    video_table = Table(
        table_name,
        Base.metadata,
        Column('id', BIGINT, primary_key=True, autoincrement=True),
        Column('video_id', VARCHAR(255), nullable=False, index=True),
        Column('timestamp', TIMESTAMP, default=datetime.utcnow, nullable=False),
        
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
        
class CommentAnalysisSummary(Base):
    __tablename__ = 'comment_summary'

    channel_id = Column(String, primary_key=True, index=True)
    total_videos = Column(Integer)
    videos_analyzed = Column(Integer)
    total_comments_analyzed = Column(Integer)

    total_comments = Column(Integer)
    positive_comments = Column(Integer)
    positive_percentage = Column(Float)
    negative_comments = Column(Integer)
    negative_percentage = Column(Float)
    neutral_comments = Column(Integer)
    neutral_percentage = Column(Float)

    updated_at = Column(DateTime, default=datetime.utcnow)



class CompetitorData(Base):
    __tablename__ = "competitor_data"
    id = Column(Integer, primary_key=True, autoincrement=True)
    channel_id = Column(String(100), nullable=False, unique=True, index=True)
    competitors = Column(MYSQL_JSON, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

class Bug(Base):
    __tablename__ = "bugs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    bug_status = Column(String(50), default="open")
    created_at = Column(DateTime, default=datetime.utcnow)
    image_paths = Column(MYSQL_JSON, nullable=True)  # Store image paths as JSON array
