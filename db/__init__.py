# Database package for BuildOS-AI
from sqlalchemy import create_engine

engine = create_engine("sqlite:///brand_score.db")
