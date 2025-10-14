from db.users_db import execute_query
from datetime import datetime

def create_user_notifications_table():
    create_table_query = """
    CREATE TABLE IF NOT EXISTS user_notifications (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NOT NULL,
        title VARCHAR(255) NOT NULL,
        message TEXT NOT NULL,
        type VARCHAR(50) DEFAULT 'info',
        is_read BOOLEAN DEFAULT FALSE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    """
    execute_query(create_table_query)

def insert_user_notification(user_id: int, title: str, message: str, notification_type: str = "info"):
    try:
        create_user_notifications_table()
        query = """
        INSERT INTO user_notifications (user_id, title, message, type)
        VALUES (:user_id, :title, :message, :type)
        """
        result = execute_query(query, {
            "user_id": user_id,
            "title": title,
            "message": message,
            "type": notification_type
        })
        return {"success": True, "notification_id": result.get("insert_id")}
    except Exception as e:
        return {"success": False, "error": str(e)}

def get_notifications(user_id: int, limit: int = 50, offset: int = 0):
    try:
        query = """
        SELECT id, title, message, type, is_read, created_at
        FROM user_notifications
        WHERE user_id = :user_id
        ORDER BY created_at DESC
        LIMIT :limit OFFSET :offset
        """
        notifications = execute_query(query, {
            "user_id": user_id,
            "limit": limit,
            "offset": offset
        })
        return notifications or []
    except Exception as e:
        print(f"Error fetching user notifications: {e}")
        return []

def mark_user_notification_as_read(notification_id: int, user_id: int):
    try:
        query = """
        UPDATE user_notifications
        SET is_read = TRUE, updated_at = CURRENT_TIMESTAMP
        WHERE id = :notification_id AND user_id = :user_id
        """
        execute_query(query, {
            "notification_id": notification_id,
            "user_id": user_id
        })
        return {"success": True}
    except Exception as e:
        return {"success": False, "error": str(e)}

def mark_all_user_notifications_as_read(user_id: int):
    try:
        query = """
        UPDATE user_notifications
        SET is_read = TRUE, updated_at = CURRENT_TIMESTAMP
        WHERE user_id = :user_id AND is_read = FALSE
        """
        execute_query(query, {"user_id": user_id})
        return {"success": True}
    except Exception as e:
        return {"success": False, "error": str(e)}

def get_unread_notification_count(user_id: int):
    try:
        query = """
        SELECT COUNT(*) as count
        FROM user_notifications
        WHERE user_id = :user_id AND is_read = FALSE
        """
        result = execute_query(query, {"user_id": user_id})
        return result[0]["count"] if result else 0
    except Exception as e:
        print(f"Error getting unread notification count: {e}")
        return 0
