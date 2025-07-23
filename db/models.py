from sqlalchemy import Column, Integer, Float, String, DateTime, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.dialects.mysql import BIGINT, VARCHAR, DECIMAL, TIMESTAMP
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