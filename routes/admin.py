from fastapi import APIRouter, HTTPException, Depends, Request, Cookie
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
    get_user_analytics_admin, get_screen_usage_stats
)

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

security = HTTPBearer()
router = APIRouter(prefix="/admin", tags=["Admin"])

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
        
    except HTTPException:
        raise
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
        user_data = get_user_analytics_admin(days=days, limit=limit)
        
        if not user_data["success"]:
            raise HTTPException(status_code=500, detail=user_data["error"])
        
        return {
            "success": True,
            "data": user_data["data"],
            "period": f"Last {days} days",
            "limit": limit
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch user analytics: {str(e)}")


@router.get("/analytics/screens")
async def get_screen_usage(
    days: int = 30,
    admin: Dict = Depends(get_current_admin)
):
    try:
        screen_data = get_screen_usage_stats(days=days)
        
        if not screen_data["success"]:
            raise HTTPException(status_code=500, detail=screen_data["error"])
        
        return {
            "success": True,
            "message": f"Screen analytics for last {days} days",
            "data": screen_data["data"]
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get screen analytics: {str(e)}")
