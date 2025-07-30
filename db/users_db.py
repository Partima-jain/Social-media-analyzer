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
