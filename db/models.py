from sqlalchemy import Column, Integer, Float, String, DateTime
from sqlalchemy.ext.declarative import declarative_base
import datetime

Base = declarative_base()

class Snapshot(Base):
    __tablename__ = 'snapshots'

    id = Column(Integer, primary_key=True)
    username = Column(String, index=True)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)

    followers = Column(Integer)
    posts = Column(Integer)
    avg_likes = Column(Float)
    avg_comments = Column(Float)

    videos = Column(Integer, nullable=True)
    subscribers = Column(Integer, nullable=True)
    avg_views = Column(Float, nullable=True)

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