from fastapi import APIRouter, HTTPException, Depends, Request, Cookie, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional, Dict, Any
from datetime import datetime
from utils.admin_auth import (
    authenticate_admin, verify_admin_token, get_admin_profile, 
    log_admin_session, create_admin_table
)
from db.api_tracking import (
    get_user_analytics_admin, get_user_api_usage
)
from db.users_db import execute_query
from utils.users import hash_password
from db.notifications import insert_notification, get_notifications, mark_notification_as_read, delete_notification, send_push_notification
from db.user_notifications import insert_user_notification

class AdminLoginRequest(BaseModel):
    username: str
    password: str

class AdminLoginResponse(BaseModel):
    success: bool
    message: str
    token: Optional[str] = None
    admin: Optional[Dict[str, Any]] = None

class AnalyticsRequest(BaseModel):
    days: Optional[int] = 30
    limit: Optional[int] = 50

class ChangeUserPasswordRequest(BaseModel):
    user_id: int
    new_password: str
    confirm_password: str

class AdminChangePasswordRequest(BaseModel):
    new_password: str
    confirm_password: str

class UserStatusUpdateRequest(BaseModel):
    user_id: int
    is_active: bool

security = HTTPBearer()
router = APIRouter(prefix="/admin", tags=["Admin"])

admin_ws_connections = []

def get_current_admin(request: Request, credentials: HTTPAuthorizationCredentials = Depends(security)):

    try:
        token = credentials.credentials
        admin_data = verify_admin_token(token)
        
        if not admin_data:
            raise HTTPException(status_code=401, detail="Invalid admin token")
        
        ip_address = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent")
        
        return admin_data
    except Exception as e:
        raise HTTPException(status_code=401, detail="Authentication failed")

def get_current_admin_optional(request: Request, admin_token: Optional[str] = Cookie(None)):

    if not admin_token:
        return None
    
    admin_data = verify_admin_token(admin_token)
    return admin_data

@router.post("/login", response_model=AdminLoginResponse)
async def admin_login(request: Request, login_data: AdminLoginRequest):

    try:

        create_admin_table()
        
        auth_result = authenticate_admin(login_data.username, login_data.password)
        
        if not auth_result["success"]:
            raise HTTPException(status_code=401, detail=auth_result["error"])
        
        ip_address = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent")
        
        log_admin_session(
            admin_id=auth_result["admin"]["id"],
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        response = JSONResponse(content={
            "success": True,
            "message": "Login successful",
            "token": auth_result["token"],
            "admin": auth_result["admin"]
        })
        
        response.set_cookie(
            key="admin_token",
            value=auth_result["token"],
            httponly=True,
            secure=True,
            samesite="strict",
            max_age=8 * 60 * 60
        )
        
        return response
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Login failed: {str(e)}")

@router.post("/logout")
async def admin_logout(admin: Dict = Depends(get_current_admin)):
    response = JSONResponse(content={"success": True, "message": "Logged out successfully"})
    response.delete_cookie("admin_token")
    return response

@router.get("/profile")
async def get_admin_profile_endpoint(admin: Dict = Depends(get_current_admin)):
    try:
        profile_result = get_admin_profile(admin["admin_id"])
        
        if not profile_result["success"]:
            raise HTTPException(status_code=404, detail=profile_result["error"])
        
        return {
            "success": True,
            "admin": profile_result["admin"]
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch profile: {str(e)}")

@router.get("/analytics/users")
async def get_users_analytics(
    days: int = 30,
    limit: int = 50,
    admin: Dict = Depends(get_current_admin)
):
    try:
        query = """
            SELECT user_id, screen, COUNT(*) as call_count
            FROM api_usage
            WHERE created_at >= DATE_SUB(NOW(), INTERVAL :days DAY)
            GROUP BY user_id, screen
            ORDER BY call_count DESC
            LIMIT :limit
        """
        params = {"days": days, "limit": limit}
        data = execute_query(query, params)
        return {
            "success": True,
            "data": data,
            "period": f"Last {days} days",
            "limit": limit
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch user analytics: {str(e)}")

@router.get("/users/all")
async def get_all_users(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
    admin: Dict = Depends(get_current_admin)
):
    try:
        query = "SELECT id, name, email, phone_number, created_at, is_verified FROM users"
        params = {}

        where_clauses = []
        if start_date:
            where_clauses.append("created_at >= :start_date")
            params["start_date"] = start_date
        if end_date:
            where_clauses.append("created_at <= :end_date")
            params["end_date"] = end_date
        if search:
            where_clauses.append("(LOWER(name) LIKE :search OR LOWER(email) LIKE :search)")
            params["search"] = f"%{search.lower()}%"

        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)

        query += " ORDER BY created_at DESC"
        query += " LIMIT :limit OFFSET :offset"
        params["limit"] = limit
        params["offset"] = offset

        users = execute_query(query, params)
        total_query = "SELECT COUNT(*) as total FROM users"
        if where_clauses:
            total_query += " WHERE " + " AND ".join(where_clauses)
        total_result = execute_query(total_query, params)
        total = total_result[0]["total"] if total_result else len(users)

        return {
            "success": True,
            "count": len(users),
            "total": total,
            "limit": limit,
            "offset": offset,
            "users": users
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch users: {str(e)}")

@router.get("/users-details/{user_id}")
async def get_user_details_and_api_usage(
    user_id: int,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    admin: Dict = Depends(get_current_admin)
):
    try:
        user_result = execute_query(
            "SELECT id, name, email, phone_number, created_at, is_verified, is_active FROM users WHERE id = :user_id",
            {"user_id": user_id}
        )
        if not user_result:
            raise HTTPException(status_code=404, detail="User not found")

        user = user_result[0]

        # Get selected Instagram account and all accounts
        selected_instagram = execute_query(
            "SELECT username, profile_picture_url FROM instagram_credentials WHERE user_id = :user_id AND is_selected = TRUE LIMIT 1",
            {"user_id": user_id}
        )
        
        all_instagram_accounts = execute_query(
            "SELECT username, profile_picture_url, is_selected FROM instagram_credentials WHERE user_id = :user_id ORDER BY is_selected DESC, created_at ASC",
            {"user_id": user_id}
        )

        youtube_account = execute_query(
            "SELECT channel_id FROM youtube_credentials WHERE user_id = :user_id LIMIT 1",
            {"user_id": user_id}
        )

        instagram_account = selected_instagram[0]["username"] if selected_instagram else None
        instagram_profile_pic = selected_instagram[0]["profile_picture_url"] if selected_instagram else None
        youtube_account = youtube_account[0]["channel_id"] if youtube_account else None

        api_usage_query = """
            SELECT screen, COUNT(*) as call_count
            FROM api_usage
            WHERE user_id = :user_id
        """
        params = {"user_id": user_id}
        if start_date:
            api_usage_query += " AND created_at >= :start_date"
            params["start_date"] = start_date
        if end_date:
            api_usage_query += " AND created_at <= :end_date"
            params["end_date"] = end_date
        api_usage_query += " GROUP BY screen"
        api_usage = execute_query(api_usage_query, params)
        all_screens = [
            "Dashboard",
            "Hook & Content Analyzer",
            "Virality Predictor",
            "Engagement Heatmap",
            "Influence Network Map",
            "Podcast Analytics",
            "Competitor Scorecard",
            "Link Tracker"
        ]
        screen_usage = {screen: 0 for screen in all_screens}
        for entry in api_usage:
            screen_usage[entry["screen"]] = entry["call_count"]

        return {
            "success": True,
            "user": user,
            "api_usage_screen_counts": screen_usage,
            "start_date": start_date,
            "end_date": end_date,
            "instagram_account": instagram_account,
            "instagram_profile_pic": instagram_profile_pic,
            "all_instagram_accounts": all_instagram_accounts,
            "youtube_account": youtube_account
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch user details or API usage: {str(e)}")

@router.get("/analytics/screens")
async def get_cumulative_screen_usage(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    admin: Dict = Depends(get_current_admin)
):
    try:
        query = "SELECT screen, COUNT(*) as call_count FROM api_usage"
        params = {}
        where_clauses = []
        if start_date:
            where_clauses.append("created_at >= :start_date")
            params["start_date"] = start_date
        if end_date:
            where_clauses.append("created_at <= :end_date")
            params["end_date"] = end_date
        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)
        query += " GROUP BY screen"
        data = execute_query(query, params)
        all_screens = [
            "Dashboard",
            "Hook & Content Analyzer",
            "Virality Predictor",
            "Engagement Heatmap",
            "Influence Network Map",
            "Podcast Analytics",
            "Competitor Scorecard",
            "Link Tracker"
        ]
        screen_usage = {screen: 0 for screen in all_screens}
        for entry in data:
            screen_usage[entry["screen"]] = entry["call_count"]
        return {
            "success": True,
            "cumulative_screen_counts": screen_usage,
            "start_date": start_date,
            "end_date": end_date
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch cumulative screen usage: {str(e)}")

@router.post("/users/change-password")
async def change_user_password(
    req: ChangeUserPasswordRequest,
    admin: Dict = Depends(get_current_admin)
):
    try:
        if len(req.new_password) < 6 or len(req.confirm_password) < 6:
            raise HTTPException(status_code=400, detail="Password must be at least 6 characters long")
        if req.new_password != req.confirm_password:
            raise HTTPException(status_code=400, detail="Passwords do not match")
        
        user_result = execute_query(
            "SELECT id FROM users WHERE id = :user_id",
            {"user_id": req.user_id}
        )
        if not user_result:
            raise HTTPException(status_code=404, detail="User not found")
        
        hashed_password = hash_password(req.new_password)
        execute_query(
            "UPDATE users SET password = :password WHERE id = :user_id",
            {"password": hashed_password, "user_id": req.user_id}
        )
        return {"success": True, "message": "Password updated successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to change password: {str(e)}")

@router.get("/bugs/all")
async def get_all_bugs(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    admin: Dict = Depends(get_current_admin)
):
    try:
        query = """
            SELECT 
                b.id,
                b.user_id,
                b.title,
                b.description,
                b.bug_status,
                b.image_paths,
                b.created_at
            FROM bugs b
            INNER JOIN users u ON b.user_id = u.id
        """
        params = {}
        where_clauses = []
        if start_date:
            where_clauses.append("DATE(b.created_at) >= DATE(:start_date)")
            params["start_date"] = start_date
        if end_date:
            where_clauses.append("DATE(b.created_at) <= DATE(:end_date)")
            params["end_date"] = end_date

        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)

        query += " ORDER BY b.id DESC"
        query += " LIMIT :limit OFFSET :offset"
        params["limit"] = limit
        params["offset"] = offset

        bugs = execute_query(query, params)
        
        total_query = """
            SELECT COUNT(*) as total 
            FROM bugs b 
            INNER JOIN users u ON b.user_id = u.id
        """
        if where_clauses:
            total_query += " WHERE " + " AND ".join(where_clauses)
        total_result = execute_query(total_query, params)
        total = total_result[0]["total"] if total_result else len(bugs)

        if bugs:
            user_ids = [bug["user_id"] for bug in bugs]
            user_query = "SELECT id, name, email FROM users WHERE id IN ({})".format(
                ",".join([":user_id_{}".format(i) for i in range(len(user_ids))])
            )
            user_params = {f"user_id_{i}": user_id for i, user_id in enumerate(user_ids)}
            users_result = execute_query(user_query, user_params)
            
            users_map = {user["id"]: user for user in users_result}
            
            for bug in bugs:
                bug["user"] = users_map.get(bug["user_id"], {
                    "name": "Unknown User",
                    "email": "user.deleted@unknown.com"
                })

        return {
            "success": True,
            "bugs": bugs,
            "count": len(bugs),
            "total": total,
            "limit": limit,
            "offset": offset
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch bugs: {str(e)}")

@router.post("/bugs/update-status/{bug_id}")
async def update_bug_status(
    bug_id: int,
    status: str,
    admin: Dict = Depends(get_current_admin)
):
    try:
        valid_statuses = ["pending", "resolved"]
        if status not in valid_statuses:
            raise HTTPException(status_code=400, detail="Invalid status value")
        
        bug_result = execute_query(
            "SELECT id, user_id, title FROM bugs WHERE id = :bug_id",
            {"bug_id": bug_id}
        )
        if not bug_result:
            raise HTTPException(status_code=404, detail="Bug not found")
        
        bug = bug_result[0]
        user_id = bug["user_id"]
        bug_title = bug["title"]
        
        execute_query(
            "UPDATE bugs SET bug_status = :status WHERE id = :bug_id",
            {"status": status, "bug_id": bug_id}
        )
        
        user_exists = execute_query(
            "SELECT id FROM users WHERE id = :user_id",
            {"user_id": user_id}
        )
        
        if user_exists:
            notification_title = f"Bug Report Status Updated"
            notification_message = f"Your bug report '{bug_title}' has been marked as {status}."
            notification_type = "success" if status == "resolved" else "info"
            
            try:
                insert_user_notification(
                    user_id=user_id,
                    title=notification_title,
                    message=notification_message,
                    notification_type=notification_type
                )
            except Exception as notification_error:
                print(f"Failed to create notification for user {user_id}: {notification_error}")

            try:
                user_result = execute_query(
                    "SELECT device_token FROM users WHERE id = :user_id AND device_token IS NOT NULL",
                    {"user_id": user_id}
                )
                
                if user_result and user_result[0]["device_token"]:
                    device_token = user_result[0]["device_token"]
                    send_push_notification(device_token, notification_title, notification_message)
                else:
                    print(f"No device token found for user {user_id}")
            except Exception as push_error:
                print(f"Failed to send push notification to user {user_id}: {push_error}")
        else:
            print(f"User {user_id} no longer exists, skipping notification")
        
        return {"success": True, "message": "Bug status updated successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update bug status: {str(e)}")

@router.delete("/bugs/delete/{bug_id}")
async def delete_bug(
    bug_id: int,
    admin: Dict = Depends(get_current_admin)
):
    try:
        bug_result = execute_query(
            "SELECT id FROM bugs WHERE id = :bug_id",
            {"bug_id": bug_id}
        )
        if not bug_result:
            raise HTTPException(status_code=404, detail="Bug not found")
        
        execute_query(
            "DELETE FROM bugs WHERE id = :bug_id",
            {"bug_id": bug_id}
        )
        
        return {"success": True, "message": "Bug deleted successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete bug: {str(e)}")
    
@router.get("/userdetails/{user_id}")
async def get_user_details(
    user_id: int,
    admin: Dict = Depends(get_current_admin)
):
    try:
        user_result = execute_query(
            "SELECT id, name, email, is_active FROM users WHERE id = :user_id LIMIT 1",
            {"user_id": user_id}
        )
        
        selected_instagram = execute_query(
            "SELECT username FROM instagram_credentials WHERE user_id = :user_id AND is_selected = TRUE LIMIT 1",
            {"user_id": user_id}
        )

        youtube_account = execute_query(
            "SELECT channel_id FROM youtube_credentials WHERE user_id = :user_id LIMIT 1",
            {"user_id": user_id}
        )

        instagram_account = selected_instagram[0]["username"] if selected_instagram else None
        youtube_account = youtube_account[0]["channel_id"] if youtube_account else None

        user_info = user_result[0] if user_result else None

        return {
            "success": True,
            "user": user_info,
            "is_active": user_info.get("is_active", 1) if user_info else None,
            "instagram_account": instagram_account,
            "youtube_account": youtube_account
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch user details: {str(e)}")

@router.post("/change-password")
async def change_admin_password(
    req: AdminChangePasswordRequest,
    admin: Dict = Depends(get_current_admin)
):
    try:
        if len(req.new_password) < 6 or len(req.confirm_password) < 6:
            raise HTTPException(status_code=400, detail="Password must be at least 6 characters long")
        if req.new_password != req.confirm_password:
            raise HTTPException(status_code=400, detail="Passwords do not match")
        
        new_hash = hash_password(req.new_password)
        execute_query(
            "UPDATE admin_users SET password_hash = :password WHERE id = :admin_id",
            {"password": new_hash, "admin_id": admin["admin_id"]}
        )
        return {"success": True, "message": "Admin password updated successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to change admin password: {str(e)}")


@router.post("/users/update-status")
async def update_user_status(
    req: UserStatusUpdateRequest,
    admin: Dict = Depends(get_current_admin)
):
    try:
        user_result = execute_query(
            "SELECT id FROM users WHERE id = :user_id",
            {"user_id": req.user_id}
        )
        if not user_result:
            raise HTTPException(status_code=404, detail="User not found")

        execute_query(
            "UPDATE users SET is_active = :is_active WHERE id = :user_id",
            {"is_active": int(req.is_active), "user_id": req.user_id}
        )
        status_str = "activated" if req.is_active else "deactivated"
        return {"success": True, "message": f"User account {status_str} successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update user status: {str(e)}")

@router.get("/notifications")
async def get_all_notifications(
    limit: int = 50,
    offset: int = 0,
    admin: Dict = Depends(get_current_admin)
):
    try:
        notifications = get_notifications(limit=limit, offset=offset)
        return {
            "success": True,
            "notifications": notifications,
            "limit": limit,
            "offset": offset
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch notifications: {str(e)}")

@router.post("/notifications")
async def create_notification(
    title: str,
    description: str,
    email: str,
    admin: Dict = Depends(get_current_admin)
):
    try:
        result = insert_notification(title, description, email)
        
        if result["success"]:
            return {"success": True, "message": "Notification created successfully", "notification_id": result["notification_id"]}
        else:
            raise HTTPException(status_code=500, detail=result["error"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create notification: {str(e)}")

@router.put("/notifications/read/{notification_id}")
async def mark_notification_read(
    notification_id: int,
    admin: Dict = Depends(get_current_admin)
):
    try:
        result = mark_notification_as_read(notification_id)
        if result["success"]:
            return {"success": True, "message": "Notification marked as read"}
        else:
            raise HTTPException(status_code=500, detail=result["error"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update notification: {str(e)}")

@router.delete("/notifications/{notification_id}")
async def delete_notification_endpoint(
    notification_id: int,
    admin: Dict = Depends(get_current_admin)
):
    try:
        result = delete_notification(notification_id)
        if result["success"]:
            return {"success": True, "message": "Notification deleted successfully"}
        else:
            raise HTTPException(status_code=500, detail=result["error"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete notification: {str(e)}")
