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

def delete_user(user_id=None, email=None):
   
    if not user_id and not email:
        log.error("Either user_id or email must be provided to delete user")
        return None
    
    try:
        if email and not user_id:
            user_query = "SELECT id FROM users WHERE email = :email"
            user_result = execute_query(user_query, {"email": email})
            if not user_result:
                log.warning(f"No user found with email: {email}")
                return {"affected_rows": 0}
            user_id = user_result[0]['id']
        
        youtube_delete = execute_query(
            "DELETE FROM youtube_credentials WHERE user_id = :user_id", 
            {"user_id": user_id}
        )
        
        instagram_delete = execute_query(
            "DELETE FROM instagram_credentials WHERE user_id = :user_id", 
            {"user_id": user_id}
        )
        
        user_delete = execute_query(
            "DELETE FROM users WHERE id = :user_id", 
            {"user_id": user_id}
        )
        
        if user_delete and user_delete.get('affected_rows', 0) > 0:
            log.info(f"Successfully deleted user and credentials (ID: {user_id}, Email: {email})")
            return {
                'affected_rows': user_delete.get('affected_rows', 0),
                'youtube_credentials_deleted': youtube_delete.get('affected_rows', 0) if youtube_delete else 0,
                'instagram_credentials_deleted': instagram_delete.get('affected_rows', 0) if instagram_delete else 0
            }
        else:
            log.warning(f"No user found to delete (ID: {user_id}, Email: {email})")
            return {"affected_rows": 0}
            
    except Exception as e:
        log.error(f"Error deleting user: {e}")
        return None
