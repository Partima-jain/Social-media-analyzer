from db import engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy import text
import logging

log = logging.getLogger(__name__)
SessionLocal = sessionmaker(bind=engine)

def get_db_connection():
    try:
        session = SessionLocal()
        return session
    except Exception as e:
        log.error(f"Error creating database session: {e}")
        return None

def create_tables():
    session = get_db_connection()
    if not session:
        log.error("Failed to get database session")
        return False
    
    try:
        create_users_table = """
        CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            email VARCHAR(255) UNIQUE NOT NULL,
            password VARCHAR(255) NOT NULL,
            otp VARCHAR(6) DEFAULT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        )
        """
        
        session.execute(text(create_users_table))
        session.commit()
        log.info("Users table created successfully")
        
        return True
        
    except Exception as e:
        log.error(f"Error creating tables: {e}")
        session.rollback()
        return False
    finally:
        session.close()

def execute_query(query, params=None):
    session = get_db_connection()
    if not session:
        return None
    
    try:
        result = session.execute(text(query), params or {})
        
        if query.strip().upper().startswith('SELECT'):
            data = result.fetchall()
            columns = result.keys()
            return [dict(zip(columns, row)) for row in data]
        else:
            session.commit()
            return {
                'affected_rows': getattr(result, 'rowcount', 0),
                'insert_id': getattr(result, 'lastrowid', None)
            }
        
    except Exception as e:
        log.error(f"Database error: {e}")
        session.rollback()
        return None
    finally:
        session.close()

# Initialize database tables on import
if __name__ == "__main__":
    create_tables()
