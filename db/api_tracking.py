from sqlalchemy import text
from db import engine
from datetime import datetime
from typing import Optional, Dict, List
import json
from db.users_db import execute_query

ENDPOINT_SCREEN_MAP = {
    "Dashboard": ["/brand-score", "/youtube-data", "/instagram-data"],
    "Hook & Content Analyzer": ["/hook-analyze", "/hook-appeal", "/modify-hook"],
    "Virality Predictor": ["/virality-predictor", "/image-analysis", "/video-virality"],
    "Engagement Heatmap": ["/comment-analyze", "/peak-time", "/peak-time-instagram"],
    "Influence Network Map": ["/collaboration-suggestions", "/growth-suggestions"],
    "Podcast Analytics": ["/podcast-results", "/guest-performance","/youtube-video-analysis"],
    "Competitor Scorecard": ["/youtube/competitor-analysis", "/competitor-data"],
    "Link Tracker": ["/shorten-link", "/short-link/analytics", "/analytics/all"]
}

def get_screen_for_endpoint(endpoint: str) -> str:
    for screen, endpoints in ENDPOINT_SCREEN_MAP.items():
        if endpoint in endpoints:
            return screen
    return "Dashboard"

def log_api_call(
    user_id: Optional[int],
    endpoint: str,
    screen: Optional[str] = None
):
    # Only accept user_id, endpoint, screen; ignore any extra kwargs like method/status_code/response_time
    if not screen:
        screen = get_screen_for_endpoint(endpoint)
    insert_sql = """
    INSERT INTO api_usage (
        user_id, screen, created_at
    ) VALUES (
        :user_id, :screen, :created_at
    )
    """
    log_data = {
        "user_id": user_id,
        "screen": screen,
        "created_at": datetime.utcnow()
    }
    try:
        with engine.connect() as conn:
            result = conn.execute(text(insert_sql), log_data)
            conn.commit()
        return {"success": True, "message": "API call logged successfully"}
    except Exception as e:
        error_msg = f"Database error: {str(e)}"
        print(f"DEBUG: {error_msg}")
        import traceback
        print(f"DEBUG: Full traceback: {traceback.format_exc()}")
        return {"success": False, "error": error_msg}

def log_user_api_activity(
    user_id: Optional[int],
    screen: str,
):
    
    valid_screens = list(ENDPOINT_SCREEN_MAP.keys())
    if screen in valid_screens:
        screen_name = screen
    else:
        screen_name = get_screen_for_endpoint(screen)
    try:
        result = log_api_call(
            user_id=user_id,
            endpoint=screen,
            screen=screen_name
        )
        if result.get("success"):
            print(f"DEBUG: Successfully logged API activity for user {user_id}, screen: {screen_name}")
        else:
            print(f"DEBUG: Failed to log API activity: {result.get('error')}")
        return result
    except Exception as e:
        error_msg = f"Failed to log user API activity: {str(e)}"
        print(f"ERROR: {error_msg}")
        import traceback
        print(f"Full traceback: {traceback.format_exc()}")
        return {"success": False, "error": error_msg}

def get_user_api_usage(user_id, days=None, start_date=None, end_date=None, limit=None):
    sql = """
    SELECT 
        screen,
        COUNT(*) as call_count,
        MAX(created_at) as last_called
    FROM api_usage
    WHERE user_id = :user_id
    """
    params = {"user_id": user_id}
    if start_date and end_date:
        sql += " AND created_at BETWEEN :start_date AND :end_date"
        params["start_date"] = start_date
        params["end_date"] = end_date
    elif days:
        sql += " AND created_at >= DATE_SUB(NOW(), INTERVAL :days DAY)"
        params["days"] = days
    sql += " GROUP BY screen"
    sql += " ORDER BY call_count DESC"
    if limit:
        sql += " LIMIT :limit"
        params["limit"] = limit
    try:
        with engine.connect() as conn:
            result = conn.execute(text(sql), params)
            stats = result.mappings().all()
        return {"success": True, "data": [dict(row) for row in stats]}
    except Exception as e:
        return {"success": False, "error": str(e)}

def get_api_usage_analytics(days: int = 30) -> Dict:
    analytics_sql = """
    SELECT 
        DATE(created_at) as date,
        screen,
        COUNT(*) as calls,
        COUNT(DISTINCT user_id) as unique_users
    FROM api_usage 
    WHERE created_at >= DATE_SUB(NOW(), INTERVAL :days DAY)
    GROUP BY DATE(created_at), screen
    ORDER BY date DESC, calls DESC
    """
    try:
        with engine.connect() as conn:
            result = conn.execute(text(analytics_sql), {"days": days})
            analytics = result.mappings().all()
        return {"success": True, "data": [dict(row) for row in analytics]}
    except Exception as e:
        return {"success": False, "error": str(e)}

def get_user_analytics_admin(days: int = 30, limit: int = 50) -> Dict:
    try:
        user_sql = """
        SELECT 
            u.user_id,
            u.total_calls,
            u.last_activity,
            u.first_activity,
            users.name,
            users.email
        FROM (
            SELECT 
                user_id,
                COUNT(*) as total_calls,
                MAX(created_at) as last_activity,
                MIN(created_at) as first_activity
            FROM api_usage 
            WHERE created_at >= DATE_SUB(NOW(), INTERVAL :days DAY)
            AND user_id IS NOT NULL
            GROUP BY user_id
            ORDER BY total_calls DESC
            LIMIT :limit
        ) u
        LEFT JOIN users ON u.user_id = users.id
        """
        with engine.connect() as conn:
            result = conn.execute(text(user_sql), {"days": days, "limit": limit})
            users = result.mappings().all()
        return {"success": True, "data": [dict(row) for row in users]}
    except Exception as e:
        return {"success": False, "error": str(e)}
    print(f"DEBUG: User ID: {user_id}, Endpoint: {endpoint}, Method: {screen}")

def update_api_usage_table():
    try:
        with engine.connect() as conn:
            check_columns_sql = """
            SELECT COLUMN_NAME 
            FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_NAME = 'api_usage' 
            AND TABLE_SCHEMA = DATABASE()
            """
            
            result = conn.execute(text(check_columns_sql))
            existing_columns = [row[0] for row in result.fetchall()]
            
            print(f"DEBUG: Existing columns in api_usage: {existing_columns}")
            
            required_columns = ['id', 'user_id', 'endpoint', 'method', 'status_code', 'screen', 'response_time']
            
            timestamp_columns = [col for col in existing_columns if 'timestamp' in col.lower() or 'created' in col.lower() or 'time' in col.lower()]
            
            if not timestamp_columns:
                print("WARNING: No timestamp column found - analytics will be limited")
            else:
                print(f"DEBUG: Found timestamp column(s): {timestamp_columns}")
            
            missing_columns = [col for col in required_columns if col not in existing_columns]
            
            if missing_columns:
                print(f"WARNING: Missing required columns: {missing_columns}")
                return {"success": False, "error": f"Missing columns: {missing_columns}"}
            
            print("DEBUG: All required columns exist")
            
        return {"success": True, "timestamp_column": timestamp_columns[0] if timestamp_columns else None}
    except Exception as e:
        print(f"Error checking api_usage table: {e}")
        return {"success": True, "timestamp_column": None}


def get_user_analytics_admin(days: int = 30, limit: int = 50) -> Dict:
    """Get user-wise API usage analytics for admin"""
    try:
        user_sql = """
        SELECT 
            u.user_id,
            u.total_calls,
            u.unique_endpoints,
            u.avg_response_time,
            u.error_count,
            u.success_rate,
            u.last_activity,
            u.first_activity,
            users.name,
            users.email
        FROM (
            SELECT 
                user_id,
                COUNT(*) as total_calls,
                COUNT(DISTINCT endpoint) as unique_endpoints,
                AVG(response_time) as avg_response_time,
                COUNT(CASE WHEN status_code >= 400 THEN 1 END) as error_count,
                (COUNT(CASE WHEN status_code = 200 THEN 1 END) * 100.0 / COUNT(*)) as success_rate,
                MAX(created_at) as last_activity,
                MIN(created_at) as first_activity
            FROM api_usage 
            WHERE created_at >= DATE_SUB(NOW(), INTERVAL :days DAY)
            AND user_id IS NOT NULL
            GROUP BY user_id
            ORDER BY total_calls DESC
            LIMIT :limit
        ) u
        LEFT JOIN users ON u.user_id = users.id
        """
        
        with engine.connect() as conn:
            result = conn.execute(text(user_sql), {"days": days, "limit": limit})
            users = result.mappings().all()
        
        return {"success": True, "data": [dict(row) for row in users]}
    except Exception as e:
        return {"success": False, "error": str(e)}

