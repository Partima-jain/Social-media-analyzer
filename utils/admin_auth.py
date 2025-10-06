import os
from datetime import datetime, timedelta
from typing import Optional
from sqlalchemy import text
from db import engine
from utils.users import hash_password, verify_password, create_access_token

ADMIN_TOKEN_EXPIRE_MINUTES = 60 * 8

ADMIN_PASSWORD=os.getenv("ADMIN_PASSWORD")
ADMIN_CREDENTIALS = {
    "admin": {
        "username": "admin",
        "password_hash": ADMIN_PASSWORD,
        "role": "super_admin"
    }
}

def create_admin_table():
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS admin_users (
        id INT AUTO_INCREMENT PRIMARY KEY,
        username VARCHAR(50) UNIQUE NOT NULL,
        password_hash VARCHAR(255) NOT NULL,
        role VARCHAR(20) DEFAULT 'admin',
        is_active BOOLEAN DEFAULT TRUE,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        last_login DATETIME NULL,
        login_attempts INT DEFAULT 0,
        locked_until DATETIME NULL
    )
    """
    
    try:
        with engine.connect() as conn:
            conn.execute(text(create_table_sql))
            conn.commit()
            
            check_admin_sql = "SELECT COUNT(*) as count FROM admin_users WHERE username = 'admin'"
            result = conn.execute(text(check_admin_sql))
            count = result.scalar()
            
            if count == 0:
                insert_admin_sql = """
                INSERT INTO admin_users (username, password_hash, role) 
                VALUES (:username, :password_hash, :role)
                """
                conn.execute(text(insert_admin_sql), {
                    "username": "admin",
                    "password_hash": hash_password(ADMIN_PASSWORD),
                    "role": "super_admin"
                })
                conn.commit()
                print("Default admin user created: username=admin, password=admin123")
        
        return {"success": True}
    except Exception as e:
        print(f"Error creating admin table: {e}")
        return {"success": False, "error": str(e)}

def verify_admin_password(plain_password: str, hashed_password: str) -> bool:
    return verify_password(plain_password, hashed_password)

def create_admin_token(admin_data: dict, expires_delta: Optional[timedelta] = None):
    """Create JWT token for admin"""
    from jose import jwt
    
    SECRET_KEY = os.getenv("JWT_SECRET") or "fallback-secret-key"
    ALGORITHM = "HS256"
    
    # Create token data with admin type
    token_data = {
        **admin_data,
        "type": "admin_access"
    }
    
    # Set expiration
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=ADMIN_TOKEN_EXPIRE_MINUTES))
    token_data.update({"exp": expire})
    
    # Create and return JWT token
    encoded_jwt = jwt.encode(token_data, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def verify_admin_token(token: str):
    """Verify admin JWT token"""
    try:
        from utils.users import verify_token
        from jose import jwt, JWTError
        
        SECRET_KEY = os.getenv("JWT_SECRET") or "fallback-secret-key"
        ALGORITHM = "HS256"
        
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "admin_access":
            return None
        
        admin_id = payload.get("admin_id")
        username = payload.get("username")
        role = payload.get("role")
        
        if not admin_id or not username:
            return None
            
        return {
            "admin_id": admin_id,
            "username": username,
            "role": role
        }
    except Exception as e:
        print(f"JWT Error: {e}")
        return None

def authenticate_admin(username: str, password: str):
    """Authenticate admin user"""
    try:
        # Create admin table if not exists
        create_admin_table()
        
        # Check for account lockout
        check_lockout_sql = """
        SELECT id, username, password_hash, role, login_attempts, locked_until, is_active
        FROM admin_users 
        WHERE username = :username AND is_active = TRUE
        """
        
        with engine.connect() as conn:
            result = conn.execute(text(check_lockout_sql), {"username": username})
            admin = result.mappings().first()
            
            if not admin:
                return {"success": False, "error": "Invalid credentials"}
            
            admin_dict = dict(admin)
            
            # Check if account is locked
            if admin_dict["locked_until"] and admin_dict["locked_until"] > datetime.now():
                remaining_time = admin_dict["locked_until"] - datetime.now()
                return {
                    "success": False, 
                    "error": f"Account locked. Try again in {remaining_time.seconds//60} minutes"
                }
            
            # Verify password
            if not verify_admin_password(password, admin_dict["password_hash"]):
                # Increment login attempts
                new_attempts = admin_dict["login_attempts"] + 1
                locked_until = None
                
                # Lock account after 5 failed attempts for 30 minutes
                if new_attempts >= 5:
                    locked_until = datetime.now() + timedelta(minutes=30)
                
                update_attempts_sql = """
                UPDATE admin_users 
                SET login_attempts = :attempts, locked_until = :locked_until
                WHERE id = :admin_id
                """
                
                conn.execute(text(update_attempts_sql), {
                    "attempts": new_attempts,
                    "locked_until": locked_until,
                    "admin_id": admin_dict["id"]
                })
                conn.commit()
                
                if locked_until:
                    return {"success": False, "error": "Too many failed attempts. Account locked for 30 minutes"}
                
                return {"success": False, "error": "Invalid credentials"}
            
            # Reset login attempts and update last login
            update_login_sql = """
            UPDATE admin_users 
            SET login_attempts = 0, locked_until = NULL, last_login = NOW()
            WHERE id = :admin_id
            """
            
            conn.execute(text(update_login_sql), {"admin_id": admin_dict["id"]})
            conn.commit()
            
            # Create token
            token_data = {
                "admin_id": admin_dict["id"],
                "username": admin_dict["username"],
                "role": admin_dict["role"]
            }
            
            token = create_admin_token(token_data)
            
            return {
                "success": True,
                "token": token,
                "admin": {
                    "id": admin_dict["id"],
                    "username": admin_dict["username"],
                    "role": admin_dict["role"],
                    "last_login": admin_dict.get("last_login")
                }
            }
            
    except Exception as e:
        print(f"Admin authentication error: {e}")
        return {"success": False, "error": "Authentication failed"}

def get_admin_profile(admin_id: int):
    try:
        profile_sql = """
        SELECT id, username, role, created_at, last_login, is_active
        FROM admin_users 
        WHERE id = :admin_id AND is_active = TRUE
        """
        
        with engine.connect() as conn:
            result = conn.execute(text(profile_sql), {"admin_id": admin_id})
            admin = result.mappings().first()
            
            if admin:
                return {"success": True, "admin": dict(admin)}
            else:
                return {"success": False, "error": "Admin not found"}
                
    except Exception as e:
        print(f"Error fetching admin profile: {e}")
        return {"success": False, "error": "Failed to fetch profile"}

def create_admin_session_log_table():
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS admin_sessions (
        id INT AUTO_INCREMENT PRIMARY KEY,
        admin_id INT NOT NULL,
        ip_address VARCHAR(45),
        user_agent TEXT,
        login_time DATETIME DEFAULT CURRENT_TIMESTAMP,
        logout_time DATETIME NULL,
        session_duration INT NULL,
        is_active BOOLEAN DEFAULT TRUE,
        FOREIGN KEY (admin_id) REFERENCES admin_users(id)
    )
    """
    
    try:
        with engine.connect() as conn:
            conn.execute(text(create_table_sql))
            conn.commit()
        return {"success": True}
    except Exception as e:
        print(f"Error creating admin sessions table: {e}")
        return {"success": False, "error": str(e)}

def log_admin_session(admin_id: int, ip_address: Optional[str] = None, user_agent: Optional[str] = None):
    """Log admin login session"""
    try:
        create_admin_session_log_table()
        
        insert_session_sql = """
        INSERT INTO admin_sessions (admin_id, ip_address, user_agent)
        VALUES (:admin_id, :ip_address, :user_agent)
        """
        
        with engine.connect() as conn:
            result = conn.execute(text(insert_session_sql), {
                "admin_id": admin_id,
                "ip_address": ip_address,
                "user_agent": user_agent
            })
            conn.commit()
            return {"success": True, "session_id": result.lastrowid}
            
    except Exception as e:
        print(f"Error logging admin session: {e}")
        return {"success": False, "error": str(e)}