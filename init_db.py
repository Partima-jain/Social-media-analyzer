from db.models import Base
from sqlalchemy import create_engine

engine = create_engine("sqlite:///brand_score.db")
Base.metadata.create_all(bind=engine)
print("Database initialized.")