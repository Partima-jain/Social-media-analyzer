from db.models import Base
from db import engine
from sqlalchemy import text
import logging

log = logging.getLogger(__name__)

def init_mysql_database():
   
    try:
        log.info("Starting MySQL database initialization...")
        
        Base.metadata.create_all(bind=engine)
        
        with engine.connect() as connection:
            result = connection.execute(text("SELECT 1")).fetchone()
            if result:
                log.info("MySQL database connection verified successfully")
        
        log.info("MySQL database initialized successfully")
        print("MySQL database initialized successfully!")
        print(f"Engine: {engine.url}")
        print(f"Tables created: {list(Base.metadata.tables.keys())}")
        
    except Exception as e:
        log.error(f"Failed to initialize MySQL database: {e}")
        raise

if __name__ == "__main__":
    init_mysql_database()