from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from db.api_tracking import log_api_call
import time
import json
import asyncio
from typing import Optional

class APITrackingMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, exclude_paths: Optional[list] = None):
        super().__init__(app)
        self.exclude_paths = exclude_paths or [
            "/docs", "/redoc", "/openapi.json", "/favicon.ico",
            "/uploads", "/static", "/health", "/webhook"
        ]
        
        self.endpoint_screen_map = {
            "/brand-score": "Dashboard",
            "/youtube-data": "Dashboard", 
            "/instagram-data": "Dashboard",
            
            "/hook-analyze": "Hook & Content Analyzer",
            "/hook-appeal": "Hook & Content Analyzer",
            "/modify-hook": "Hook & Content Analyzer",
            
            "/virality-predictor": "Virality Predictor",
            "/image-analysis": "Virality Predictor",
            "/video-virality": "Virality Predictor",
            
            "/comment-analyze": "Engagement Heatmap",
            "/peak-time": "Engagement Heatmap",
            "/peak-time-instagram": "Engagement Heatmap",
            
            "/collaboration-suggestions": "Influence Network Map",
            "/growth-suggestions": "Influence Network Map",
            
            "/podcast-results": "Podcast Analytics",
            "/guest-performance": "Podcast Analytics",
            
            "/youtube/competitor-analysis": "Competitor Scorecard",
            "/competitor-data": "Competitor Scorecard",
            
            "/shorten-link": "Link Tracker",
            "/short-link/analytics": "Link Tracker",
            "/analytics/all": "Link Tracker",
            "/short-link/user-stats": "Link Tracker"
        }
        
        self.admin_paths = [
            "/admin/", "/api/usage-stats", "/users/login", "/users/", 
            "/disconnect-", "/youtube-channel-id", "/youtube-analytics/"
        ]
    
    def get_screen_from_endpoint(self, endpoint: str) -> Optional[str]:
        for admin_path in self.admin_paths:
            if endpoint.startswith(admin_path):
                return None
        
        if endpoint in self.endpoint_screen_map:
            return self.endpoint_screen_map[endpoint]
        
        if endpoint.startswith("/short-link/analytics/"):
            return "Link Tracker"
        elif endpoint.startswith("/link/"):
            return "Link Tracker"
        elif endpoint.startswith("/competitor-data/"):
            return "Competitor Scorecard"
        elif endpoint.startswith("/youtube-analytics/"):
            return "Dashboard"
        
        return None
    
    def should_track(self, path: str) -> bool:
        return not any(excluded in path for excluded in self.exclude_paths)
    
    async def extract_user_id(self, request: Request) -> Optional[int]:
        try:
            auth_header = request.headers.get("authorization")
            print(f"DEBUG: Auth header: {auth_header}")
            
            if auth_header and auth_header.startswith("Bearer "):
                token = auth_header.split(" ")[1]
                print(f"DEBUG: Extracted Bearer token: {token[:20]}...")
                from utils.users import verify_token
                user_id = verify_token(token)
                print(f"DEBUG: Bearer token verified user_id: {user_id}")
                if user_id:
                    return int(user_id)
            
            session_token = request.cookies.get("session_token")
            print(f"DEBUG: Session token from cookies: {session_token[:20] if session_token else None}...")
            
            if session_token:
                from utils.users import verify_token
                user_id = verify_token(session_token)
                print(f"DEBUG: Session token verified user_id: {user_id}")
                if user_id:
                    return int(user_id)
                    
        except Exception as e:
            print(f"DEBUG: Error extracting user_id: {e}")
        
        print("DEBUG: No valid user_id found")
        return None
    
    async def get_request_body(self, request: Request) -> Optional[str]:
        
        try:
            if request.method in ["POST", "PUT", "PATCH"]:
                body = await request.body()
                if len(body) < 10000:
                    return body.decode('utf-8', errors='ignore')[:1000]
        except Exception:
            pass
        return None
   

    async def _log_api_call_async(self, **kwargs):
        try:
            print(f"DEBUG: Async logging API call: {kwargs}")
            result = log_api_call(**kwargs)
            print(f"DEBUG: Async logging result: {result}")
        except Exception as e:
            print(f"Failed to log API call asynchronously: {e}")
            import traceback
            print(f"Full async error trace: {traceback.format_exc()}")
    
    async def dispatch(self, request, call_next):
        if request.url.path.startswith("/admin/"):
            return await call_next(request)
        if not self.should_track(request.url.path):
            return await call_next(request)

        start_time = time.time()
        response = await call_next(request)
        end_time = time.time()
        response_time = end_time - start_time

        try:
            user_id = await self.extract_user_id(request)
            endpoint = request.url.path
            method = request.method
            status_code = response.status_code
            screen = self.get_screen_from_endpoint(endpoint)
            asyncio.create_task(
                self._log_api_call_async(
                    user_id=user_id,
                    endpoint=endpoint,
                    method=method,
                    status_code=status_code,
                    response_time=response_time,
                    screen=screen
                )
            )
        except Exception as e:
            print(f"APITrackingMiddleware logging error: {e}")

        return response