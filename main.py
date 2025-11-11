from typing import Optional,List
from fastapi import FastAPI, HTTPException,status,Depends,File,UploadFile,Request, Response,File, Form,Body, Cookie,Query
from fastapi.responses import PlainTextResponse,RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pathlib import Path
import shutil
import requests
import tempfile
import urllib.parse
from fastapi.responses import RedirectResponse
from decimal import Decimal
import secrets
from collections import defaultdict
import uuid
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from models.models import (BrandScoreRequest, YouTubeRequest, YouTubeURLRequest, UserSignup, UserLogin, ForgotPassword, SocialLogin, VerifyOTP, ChangePassword, UserResponse,CommentAnalysisRequest,PeakTimeInstagram,GrowthSuggestion,PeakTime,YoutubeVideoRequest,ContentInput,ContentAppeal,ModifyContent,ContentVirality,ImageAnalysisRequest, VideoViralityRequest,CompetitorAnalysisRequest,  InstagramDataRequest,CompetitorDataIn,UpdatePhoneNumber,ChangePasswordAuthRequest,YouTubeChannelCredentials)
from utils.score_calculator import calculate_brand_score,get_influencer_tier,get_growth_suggestions,get_engagement_rate,get_posting_consistency,get_follower_growth,get_content_velocity,get_weekly_progress,calculate_brand_score,get_platform_diversity,create_default_metrics
from utils.instagram import fetch_instagram_metrics, fetch_and_store_instagram_data
from utils.youtube import get_youtube_metrics, get_youtube_data, compute_video_analytics, get_channel_id_from_url,YOUTUBE_CATEGORY_MAP
from utils.users import (
    hash_password, verify_password, create_access_token, verify_token, generate_otp,
    validate_email, send_email_otp
)
from db.users_db import execute_query
from utils.websub import subscribe_to_channel
from utils.comment_analysis import analyze_channel
from utils.content_analyzer import evaluate_content,get_appealing_percentages,get_modify_content
from utils.Virality_Predictor import get_youtube_trends,get_virality_score,get_hashtag_recommendations,suggest_content,get_virality_suggestions,get_image_based_analysis,analyze_image_virality
from utils.video_analysis import analyze_video,get_vocab_suggestion
from utils.collaboration import get_collaboration_suggestions
from db.youtube_db import YouTubeDatabase
from db.comments import get_comment_summary, upsert_comment_summary
from datetime import datetime, timedelta
from utils.peak_time import get_best_posting_times,get_carousel,get_best_instagram_posting_times,get_instagram_carousel
from db.brand_score import upsert_brand_score,get_brand_score
from db.instagram_db import InstagramDatabase
from utils.youtube_videos import get_paginated_videos,get_paginated_instagram_posts
import logging
import time
import os
from utils.podcast import calculate_guest_performance,list_podcast_playlists,list_episode_video_ids,get_video_details,search_guest_episodes,fetch_video_stats,analyze_sentiment_for_episodes,extract_guest_name_from_video,add_rank_and_virality_to_episodes,suggest_guests_by_niche
from utils.instagram_virality import get_instagram_trends,get_instagram_hashtag_recommendations,get_instagram_virality_suggestions,suggest_instagram_content
from utils.podcast_questions import fetch_guest_questions,get_suggested_questions
import xml.etree.ElementTree as ET
from utils.podcast import get_guest_niche
import re
from db.competitors import upsert_competitor_data, get_competitor_data
from db.short_links import insert_short_link,get_short_link,insert_link_click,get_link_clicks
from sqlalchemy import text
from db import engine
from user_agents import parse as parse_user_agent
from urllib.parse import urlparse
import json
import base64
from db.notifications import insert_notification
from db.user_notifications import (
    get_notifications, 
    mark_user_notification_as_read, 
    mark_all_user_notifications_as_read,
    get_unread_notification_count
)



logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('app.log'),
        logging.StreamHandler()
    ]
)
log = logging.getLogger(__name__)


app = FastAPI(
    title="Brand Analytics API", 
    description="Social media brand scoring system"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://buildos-fe.perimattic.dev",
        "http://localhost:8000",
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:8000",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
        "*"
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

try:
    from routes.admin import router as admin_router
    app.include_router(admin_router)
    print("Admin routes loaded successfully")
except ImportError as e:
    print(f"Warning: Could not load admin routes: {e}")
except Exception as e:
    print(f"Error loading admin routes: {e}")

security = HTTPBearer()

CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI")
SCOPE = "https://www.googleapis.com/auth/youtube.readonly https://www.googleapis.com/auth/userinfo.email"
AUTH_BASE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
FACEBOOK_CLIENT_ID = os.getenv("FACEBOOK_CLIENT_ID")
FACEBOOK_CLIENT_SECRET = os.getenv("FACEBOOK_CLIENT_SECRET")
FACEBOOK_REDIRECT_URI = os.getenv("FACEBOOK_REDIRECT_URI")
INSTAGRAM_VERIFY_TOKEN = os.getenv("INSTAGRAM_VERIFY_TOKEN")

uploads_dir = Path("uploads")
uploads_dir.mkdir(exist_ok=True)

app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

from db.api_tracking import log_user_api_activity

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    session_token: Optional[str] = Cookie(None)
):
    token = session_token or (credentials.credentials if credentials else None)
    user_id = verify_token(token)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid token"
        )
    return user_id


async def log_api_usage(
    request: Request,
    current_user: int = Depends(get_current_user)
):
    try:
        log_user_api_activity(
            user_id=current_user,
            screen=request.url.path
        )
    except Exception as e:
        log.error(f"API usage logging failed: {e}")

@app.post("/health", response_class=PlainTextResponse)
async def health_check():
    return {
        "status":True,
        "message": "Health check passed"
    }

@app.post("/users/request-otp", response_model=UserResponse)
async def request_otp(email_data: ForgotPassword):
    try:
        if not validate_email(email_data.email):
            raise HTTPException(status_code=400, detail="Invalid email format")
        
        existing_user = execute_query(
            "SELECT * FROM users WHERE email = :email",
            {"email": email_data.email}
        )
        
        if existing_user and existing_user[0]['is_verified'] == 1:
            return {
                "message": "User already exists and is verified. Please try login instead.",
                "status": False,
                "error": "USER_ALREADY_EXISTS"
            }
        
        otp = generate_otp()
        if not otp:
            raise HTTPException(status_code=500, detail="Failed to generate OTP")
        expires_at = datetime.utcnow() + timedelta(minutes=10)

        execute_query(
            """
            INSERT INTO user_otps (email, otp, created_at, expires_at)
            VALUES (:email, :otp, NOW(), :expires_at)
            ON DUPLICATE KEY UPDATE otp=:otp, created_at=NOW(), expires_at=:expires_at
            """,
            {"email": email_data.email, "otp": otp, "expires_at": expires_at}
        )

        send_email_otp(email_data.email, otp)
        return {"message": "OTP sent successfully to your email", "status": True}
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error sending OTP: {e}")
        return {
            "message": f"Failed to send OTP: {str(e)}",
            "status": False,
            "error": "OTP_SEND_FAILED"
        }

@app.post("/users/signup", response_model=UserResponse, status_code=201)
async def signup(user_data: UserSignup):
    try:
        if not validate_email(user_data.email):
            return UserResponse(
                message="Invalid email format",
                status=False,
                error="INVALID_EMAIL_FORMAT"
            )
        
        otp_record = execute_query(
            "SELECT * FROM user_otps WHERE email = :email AND otp = :otp AND expires_at > NOW()",
            {"email": user_data.email, "otp": user_data.otp}
        )

        if not otp_record:
            return UserResponse(
                message="Invalid or expired OTP",
                status=False,
                error="INVALID_OTP"
            )

        existing_user = execute_query(
            "SELECT * FROM users WHERE email = :email",
            {"email": user_data.email}
        )

        hashed_password = hash_password(user_data.password)

        if existing_user:
            user = existing_user[0]
            if user['is_verified'] == 0:
                execute_query(
                    "UPDATE users SET name=:name, password=:password, is_verified=1 WHERE email=:email",
                    {"name": user_data.name, "password": hashed_password, "email": user_data.email}
                )
                user_id = user['id']
            else:
                if user['password']:
                    return UserResponse(
                        message="User already exists and is verified. Please try login instead.",
                        status=False,
                        error="USER_ALREADY_EXISTS"
                    )
                else:
                    execute_query(
                        "UPDATE users SET password=:password WHERE email=:email",
                        {"password": hashed_password, "email": user_data.email}
                    )
                    user_id = user['id']
        else:
            result = execute_query(
                "INSERT INTO users (name, email, password, is_verified, created_at) VALUES (:name, :email, :password, 1, NOW())",
                {"name": user_data.name, "email": user_data.email, "password": hashed_password}
            )
            user_id = result.get('insert_id')

        execute_query(
            "DELETE FROM user_otps WHERE email = :email",
            {"email": user_data.email}
        )

        token = create_access_token(data={"userId": user_id})
        
        insert_notification(
            title="New User Registration",
            description=f"User {user_data.name} ({user_data.email}) has successfully registered on the platform",
            email=user_data.email
        )
        
        return UserResponse(
            message="User created successfully",
            userId=user_id,
            status=True,
            token=token
        )

    except Exception as e:
        print(f"Error in signup: {e}")
        return UserResponse(
            message=f"Error creating user: {str(e)}",
            status=False,
            error="SIGNUP_FAILED"
        )

@app.post("/users/login", response_model=UserResponse)
async def login(user_data: UserLogin, response: Response):
    try:
        if not validate_email(user_data.email):
            return UserResponse(
                message="Invalid email format",
                status=False,
                error="INVALID_EMAIL_FORMAT"
            )
        if not user_data.password:
            return UserResponse(
                message="Password cannot be empty",
                status=False,
                error="EMPTY_PASSWORD"
            )
        
        users = execute_query(
            "SELECT * FROM users WHERE email = :email", 
            {"email": user_data.email}
        )
        if not users:
            return UserResponse(
                message="Invalid email or password",
                status=False,
                error="INVALID_CREDENTIALS"
            )
        user = users[0]
        if not user.get('is_active', 1):
            return UserResponse(
                message="Account is deactivated. Please contact support.",
                status=False,
                error="ACCOUNT_DEACTIVATED"
            )
        if not user['is_verified']:
            return UserResponse(
                message="User not verified. Please signup to verify your account.",
                status=False,
                error="USER_NOT_VERIFIED"
            )
        if not verify_password(user_data.password, user['password']):
            return UserResponse(
                message="Invalid email or password",
                status=False,
                error="INVALID_CREDENTIALS"
            )
        token = create_access_token(data={"userId": user['id']})
        
        response.set_cookie(
            key="session_token",
            value=token,
            httponly=True,
            max_age=60 * 60 * 24 * 7,
            samesite="lax"
        )
        
        return UserResponse(
            message="Login successful",
            status=True,
            userId=user['id'],
            token=token
        )
        
    except Exception as e:
        print(f"Error in login: {e}")
        return UserResponse(
            message=f"Login failed: {str(e)}",
            status=False,
            error="LOGIN_FAILED"
        )

@app.post("/users/logout", response_model=UserResponse)
async def logout(
    response: Response,
    email_data: ForgotPassword,
    current_user: int = Depends(get_current_user),
    session_token: Optional[str] = Cookie(None),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
):
    try:
        users = execute_query(
            "SELECT * FROM users WHERE email = :email",
            {"email": email_data.email}
        )
        if not users:
            raise HTTPException(status_code=404, detail="User not found")
        user = users[0]
        if user['id'] != current_user:
            raise HTTPException(status_code=403, detail="You can only logout your own session")

        response.delete_cookie("session_token")
        users = []
        return UserResponse(
            message="Logout successful",
            status=True,
            token='',
            users=users
        )
    except Exception as e:
        print(f"Error in logout: {e}")
        raise HTTPException(
            status_code=500,
            detail="Internal server error"
        )

@app.post("/users/forgotpassword", response_model=UserResponse)
async def forgot_password(email_data: ForgotPassword):
    try:
        if not validate_email(email_data.email):
            return UserResponse(
                message="Invalid email format",
                status=False,
                error="INVALID_EMAIL_FORMAT"
            )
        
        users = execute_query(
            "SELECT * FROM users WHERE email = :email", 
            {"email": email_data.email}
        )
        
        if not users:
            return UserResponse(
                message="Invalid email",
                status=False,
                error="INVALID_EMAIL"
            )

        otp = generate_otp()
        if not otp:
            return UserResponse(
                message="Failed to generate OTP",
                status=False,
                error="OTP_GENERATION_FAILED"
            )
            
        update_result = execute_query(
            "UPDATE users SET otp = :otp WHERE email = :email",
            {"otp": otp, "email": email_data.email}
        )
        
        if not update_result:
            return UserResponse(
                message="Failed to update OTP in database",
                status=False,
                error="DATABASE_ERROR"
            )
            
        try:
            email_sent = send_email_otp(email_data.email, otp)
            if not email_sent:
                return UserResponse(
                    message="Failed to send OTP on email",
                    status=False,
                    error="EMAIL_SEND_FAILED"
                )
        except Exception as email_error:
            return UserResponse(
                message=f"Email sending failed for {email_data.email}",
                status=False,
                error="EMAIL_SEND_ERROR"
            )
            
        return UserResponse(
            message="OTP sent successfully to your email",
            status=True
        )
        
    except Exception as e:
        log.error(f"Error in forgot password for {email_data.email}: {e}")
        return UserResponse(
            message="An unexpected error occurred",
            status=False,
            error="INTERNAL_SERVER_ERROR"
        )
        
@app.post("/users/oauth-login")
async def oauth_login(
    payload: dict = Body(...),
    response: Response = None
):
    try:
        email = payload.get("email", "").strip().lower()
        name = payload.get("name", "").strip()
        if not email or not validate_email(email):
            return {
                "status": False,
                "error": "Invalid or missing email"
            }
        if not name:
            return {
                "status": False,
                "error": "Name is required"
            }

        users = execute_query(
            "SELECT * FROM users WHERE email = :email",
            {"email": email}
        )
        if users:
            user = users[0]
            if not user.get('is_active', 1):
                return {
                    "status": False,
                    "error": "Account is deactivated. Please contact support."
                }
            if not user.get('is_verified', 1):
                return {
                    "status": False,
                    "error": "User not verified. Please signup to verify your account."
                }
            user_id = user['id']
        else:
            result = execute_query(
                "INSERT INTO users (name, email, is_verified, created_at) VALUES (:name, :email, 1, NOW())",
                {"name": name, "email": email}
            )
            user_id = result.get('insert_id')

        token = create_access_token(data={"userId": user_id})
        if response:
            response.set_cookie(
                key="session_token",
                value=token,
                httponly=True,
                max_age=60 * 60 * 24 * 7,
                samesite="lax"
            )

        return {
            "status": True,
            "message": "OAuth login successful",
            "userId": user_id,
            "token": token
        }
    except Exception as e:
        return {
            "status": False,
            "error": f"OAuth login failed: {str(e)}"
        }


@app.post("/users/social-login", response_model=UserResponse)
async def social_login(social_data: SocialLogin):
    try:
        if not validate_email(social_data.email):
            return UserResponse(
                message="Invalid email format",
                status=False,
                error="INVALID_EMAIL_FORMAT"
            )
        users = execute_query(
            "SELECT * FROM users WHERE email = :email",
            {"email": social_data.email}
        )

        if not users:
            return UserResponse(
                message="No account found with this email",
                status=False,
                error="ACCOUNT_NOT_FOUND"
            )

        user = users[0]
        if not user.get('is_active', 1):
            return UserResponse(
                message="Account is deactivated. Please contact support.",
                status=False,
                error="ACCOUNT_DEACTIVATED"
            )

        if not user['is_verified']:
            return UserResponse(
                message="Email not verified. Please verify your email first.",
                status=False,
                error="EMAIL_NOT_VERIFIED"
            )

        token = create_access_token(data={"userId": user['id']})
        
        log.info(f"Successful social login for user {user['id']}")
        
        return UserResponse(
            message="Social login successful",
            status=True,
            userId=user['id'],
            token=token
        )
        
    except Exception as e:
        log.error(f"Social login failed for {social_data.email}: {e}")
        return UserResponse(
            message="An unexpected error occurred during social login",
            status=False,
            error="SOCIAL_LOGIN_FAILED"
        )

@app.post("/users/verify-otp", response_model=UserResponse)
async def verify_otp(otp_data: VerifyOTP):
    try:
        if not validate_email(otp_data.email):
            return UserResponse(
                message="Invalid email format",
                status=False,
                error="INVALID_EMAIL_FORMAT"
            )
        
        if not otp_data.otp:
            return UserResponse(
                message="OTP cannot be empty",
                status=False,
                error="EMPTY_OTP"
            )
        
        users = execute_query(
            "SELECT * FROM users WHERE email = :email AND otp = :otp",
            {"email": otp_data.email, "otp": otp_data.otp}
        )
        
        if not users:
            return UserResponse(
                message="Invalid email or otp.",
                status=False,
                error="INVALID_OTP"
            )
            
        return UserResponse(
            message="OTP verified successfully",
            status=True
        )
       
    except Exception as e:
        log.error(f"OTP verification failed for {otp_data.email}: {e}")
        return UserResponse(
            message="An unexpected error occurred during OTP verification",
            status=False,
            error="OTP_VERIFICATION_FAILED"
        )

@app.post("/users/change-password", response_model=UserResponse)
async def change_password(password_data: ChangePassword):
    try:
        if not validate_email(password_data.email):
            return UserResponse(
                message="Invalid email format", 
                status=False,
                error="INVALID_EMAIL_FORMAT"
            )

        if not password_data.password:
            return UserResponse(
                message="New password cannot be empty",
                status=False,
                error="EMPTY_PASSWORD"
            )

        if len(password_data.password) < 8:
            return UserResponse(
                message="Password must be at least 8 characters long",
                status=False,
                error="PASSWORD_TOO_SHORT"
            )
        
        users = execute_query(
            "SELECT * FROM users WHERE email = :email", 
            {"email": password_data.email}
        )

        if not users:
            return UserResponse(
                message="No account found with this email",
                status=False,
                error="ACCOUNT_NOT_FOUND"
            )

        hashed_password = hash_password(password_data.password)
        
        execute_query(
            "UPDATE users SET password = :password WHERE email = :email",
            {"password": hashed_password, "email": password_data.email}
        )
        
        log.info(f"Password changed successfully for {password_data.email}")
        
        return UserResponse(
            message="Password changed successfully",
            status=True
        )
    except Exception as e:
        log.error(f"Password change failed for {password_data.email}: {e}")
        return UserResponse(
            message="An unexpected error occurred while changing password",
            status=False,
            error="PASSWORD_CHANGE_FAILED"
        )

@app.post("/users/upload")
async def upload_file(
    file: UploadFile = File(...),
    current_user: int = Depends(get_current_user),
    log: None = Depends(log_api_usage)
):
    try:
        if not file.filename:
            raise HTTPException(status_code=400, detail="No file provided")
        
        if file.size and file.size > 10 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="File too large (max 10MB)")
        
        allowed_types = ['image/jpeg', 'image/png', 'image/gif', 'application/pdf', 'text/plain']
        if file.content_type not in allowed_types:
            raise HTTPException(status_code=400, detail="File type not allowed")
        
        timestamp = int(time.time())
        filename = f"{file.filename.split('.')[0] if file.filename else 'file'}-{timestamp}-{file.filename or 'unknown'}"
        file_path = uploads_dir / filename
        
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        return {
            "message": "File uploaded successfully",
            "status": True,
            "filename": filename,
            "path": f"/uploads/{filename}"
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error uploading file: {e}"
        )

@app.get("/connect-youtube")
async def connect_youtube(user_id: int = Depends(get_current_user)):
    try:
        if not all([CLIENT_ID, CLIENT_SECRET, REDIRECT_URI]):
            log.error("Missing Google OAuth credentials")
            raise HTTPException(
                status_code=500, 
                detail="OAuth configuration error: missing CLIENT_ID, CLIENT_SECRET, or REDIRECT_URI"
            )
        
        state = secrets.token_urlsafe(32)
        
        encoded_state = f"{state}:{user_id}"
        
        query_params = {
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT_URI,
            "response_type": "code",
            "scope": SCOPE,
            "access_type": "offline",
            "prompt": "consent",
            "state": encoded_state
        }
        auth_url = f"{AUTH_BASE}?{urllib.parse.urlencode(query_params)}"
        
        log.info(f"Generating OAuth URL for user {user_id}")
        return {"auth_url": auth_url, "status": True}
        
    except Exception as e:
        return {
            "status": False,
            "error": f"Failed to generate authorization URL: {str(e)}",
            "status_code": 500
        }

@app.get("/oauth2callback")
async def oauth2callback(code: Optional[str] = None, state: Optional[str] = None, error: Optional[str] = None):
    try:
        if error:
            return RedirectResponse(url=f"https://buildos-fe.perimattic.dev/dashboard", status_code=302)
        
        state_token, user_id = state.split(":", 1)
        user_id = int(user_id)

        token_data = {
            "code": code,
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "redirect_uri": REDIRECT_URI,
            "grant_type": "authorization_code",
        }
        
        token_response = requests.post(TOKEN_URL, data=token_data, timeout=30)
        
        if token_response.status_code != 200:
            return RedirectResponse(url=f"https://buildos-fe.perimattic.dev/dashboard", status_code=302)
        
        tokens = token_response.json()
        access_token = tokens.get("access_token")
        refresh_token = tokens.get("refresh_token")
        
        if not access_token:
            return RedirectResponse(url=f"https://buildos-fe.perimattic.dev/dashboard", status_code=302)
        
        headers = {"Authorization": f"Bearer {access_token}"}
        yt_response = requests.get(
            "https://www.googleapis.com/youtube/v3/channels?part=id,snippet&mine=true",
            headers=headers,
            timeout=30
        )
        
        if yt_response.status_code != 200:
            return RedirectResponse(url=f"https://buildos-fe.perimattic.dev/dashboard", status_code=302)

        yt_data = yt_response.json()

        if not yt_data.get("items"):
            return RedirectResponse(url=f"https://buildos-fe.perimattic.dev/dashboard", status_code=302)
        
        channel = yt_data["items"][0]
        channel_id = channel["id"]
        channel_name = channel["snippet"]["title"]
        expires_in = tokens.get("expires_in", 3600)
        token_expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
        
        YouTubeDatabase.store_oauth_tokens(
            user_id=user_id,
            channel_id=channel_id,
            channel_name=channel_name,
            access_token=access_token,
            refresh_token=refresh_token,
            token_expires_at=token_expires_at
        )
            
        subscribe_to_channel(channel_id=channel_id,callback_url="https://buildos-ai.perimattic.dev/webhook/youtube")
        return RedirectResponse(url=f"https://buildos-fe.perimattic.dev/dashboard?channel_id={channel_id}", status_code=302)
    except Exception as e:
        log.error(f"Error in OAuth callback: {e}")
        return RedirectResponse(url=f"https://buildos-fe.perimattic.dev/dashboard", status_code=302)

@app.get("/youtube-status")
async def get_youtube_status(user_id: int = Depends(get_current_user)):
    start_time = time.perf_counter()
    timings = {}

    try:
        t0 = time.perf_counter()
        if not user_id:
            raise HTTPException(status_code=401, detail="Unauthorized")
        timings["validation"] = round(time.perf_counter() - t0, 3)

        t1 = time.perf_counter()
        token_data = YouTubeDatabase.get_oauth_tokens(user_id)
        timings["fetch_token_data"] = round(time.perf_counter() - t1, 3)

        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time

        if token_data:
            log.info(f"YouTube connected for user {user_id} in {total_time}s")
            return {
                "status": True,
                "connected": True,
                "channel_id": token_data.get("channel_id"),
                "connected_at": token_data.get("connected_at"),
                "timings": timings,
                "timestamp": datetime.utcnow().isoformat()
            }
        else:
            log.info(f"No YouTube connection for user {user_id}, checked in {total_time}s")
            return {
                "status": False,
                "connected": False,
                "channel_id": None,
                "connected_at": None,
                "timings": timings,
                "timestamp": datetime.utcnow().isoformat()
            }

    except HTTPException as e:
        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        log.error(f"HTTPException in /youtube-status for user {user_id}: {e.detail}")
        return {
            "status": False,
            "error": e.detail,
            "status_code": e.status_code,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

    except Exception as e:
        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        log.exception(f"Unexpected error in /youtube-status for user {user_id}: {e}")
        return {
            "status": False,
            "error": f"Internal server error: {str(e)}",
            "status_code": 500,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }


@app.post("/brand-score")
async def analyze_brand(
    data: BrandScoreRequest,
    current_user: int = Depends(get_current_user),
    _log: None = Depends(log_api_usage)
):
    start_time = time.time()
    timing_logs = {}
    
    try:
        if not data.instagram_username and not data.youtube_channel_id:
            return {
                "status": False,
                "error": "At least one of instagram_username or youtube_channel_id must be provided",
                "timing_logs": {"error_at": "input_validation"}
            }
        
        instagram_username = data.instagram_username
        youtube_channel_id = data.youtube_channel_id

        has_instagram = bool(instagram_username and instagram_username.strip())
        has_youtube = bool(youtube_channel_id and youtube_channel_id.strip())

        insta_data = create_default_metrics("instagram") if has_instagram else {} if has_instagram else {}
        yt_data = create_default_metrics("youtube") if has_youtube else {} if has_youtube else {}

        if has_instagram:
            insta_start = time.time()
            if instagram_username != "":
                fetched_insta = fetch_instagram_metrics(user_id=current_user)
                
                if not fetched_insta:
                    fetched_insta = fetch_instagram_metrics(username=instagram_username)
            else:
                fetched_insta = fetch_instagram_metrics(user_id=current_user)
            
            if fetched_insta:
                insta_data.update(fetched_insta)
            
            posts_data = insta_data.get("posts_data") if isinstance(insta_data.get("posts_data"), list) else []
            insta_data["posts_data"] = posts_data
            insta_data["posts"] = len(posts_data)
            timing_logs["instagram_fetch"] = f"{time.time() - insta_start:.2f}s"
            
        if has_youtube and youtube_channel_id != "":
            yt_start = time.time()
            log.info(f"Attempting to fetch real-time YouTube data for {youtube_channel_id}")
            try:
                realtime_yt_data = get_youtube_data(
                    channel_id=youtube_channel_id,
                    video_limit=50,
                    include_playlists=False
                )
                
                if realtime_yt_data and not realtime_yt_data.get('error'):
                    channel_data = realtime_yt_data.get('channel_data', {})
                    video_data = realtime_yt_data.get('video_data', [])
                    
                    realtime_metrics = {
                        "subscribers": channel_data.get('subscriber_count', 0),
                        "videos": len(video_data),
                        "total_views": channel_data.get('total_view_count', 0),
                        "avg_views": sum(v.get('view_count', 0) for v in video_data) / len(video_data) if video_data else 0,
                        "video_details": video_data,
                        "error": None
                    }
                    
                    yt_data.update(realtime_metrics)
                    yt_data["video_details"] = video_data
                    yt_data["videos"] = len(video_data)
                    
                    try:
                        storage_start = time.time()
                        storage_result = YouTubeDatabase.insert_youtube_data({
                            "success": True,
                            "channel_id": youtube_channel_id,
                            "channel_data": channel_data,
                            "video_data": video_data,
                            "metadata": {
                                "fetched_at": datetime.utcnow().isoformat(),
                                "video_limit_used": len(video_data),
                                "data_source": "realtime_api_for_brand_score"
                            }
                        })
                        if storage_result.get("success"):
                            log.info(f"Stored real-time YouTube data for {youtube_channel_id}")
                        timing_logs["youtube_storage"] = f"{time.time() - storage_start:.2f}s"
                    except Exception as storage_error:
                        log.warning(f"Failed to store real-time YouTube data: {storage_error}")
                        
                else:
                    log.warning(f"Real-time API failed for {youtube_channel_id}: {realtime_yt_data.get('error', 'Unknown error')}")
                    log.info(f"Falling back to cached data for {youtube_channel_id}")
                    
                    fetched_yt = get_youtube_metrics(youtube_channel_id)
                    if fetched_yt and fetched_yt.get("error") != "Default data used":
                        log.info(f"Using cached YouTube data: subscribers={fetched_yt.get('subscribers')}, videos={fetched_yt.get('videos')}")
                        yt_data.update(fetched_yt)
                        
                        video_details = yt_data.get("video_details") if isinstance(yt_data.get("video_details"), list) else []
                        yt_data["video_details"] = video_details
                        yt_data["videos"] = len(video_details)
                        
                        log.info(f"Using all {len(video_details)} videos for brand score calculation")
                    else:
                        log.warning(f"No cached data available for {youtube_channel_id}, using default data")
                        
            except Exception as api_error:
                log.error(f"Error fetching real-time YouTube data: {api_error}")
                log.info(f"Falling back to cached data for {youtube_channel_id}")
                
                cache_start = time.time()
                fetched_yt = get_youtube_metrics(youtube_channel_id)
                if fetched_yt and fetched_yt.get("error") != "Default data used":
                    log.info(f"Using cached YouTube data: subscribers={fetched_yt.get('subscribers')}, videos={fetched_yt.get('videos')}")
                    yt_data.update(fetched_yt)
                    
                    video_details = yt_data.get("video_details") if isinstance(yt_data.get("video_details"), list) else []
                    yt_data["video_details"] = video_details
                    yt_data["videos"] = len(video_details)
                    
                    log.info(f"Using all {len(video_details)} videos for brand score calculation")
                else:
                    log.warning(f"No cached data available for {youtube_channel_id}, using default data")

        log.info(f"Final data for brand score calculation:")
        log.info(f"Instagram: followers={insta_data.get('followers', 0)}, posts={insta_data.get('posts', 0)}")
        log.info(f"YouTube: subscribers={yt_data.get('subscribers', 0)}, videos={yt_data.get('videos', 0)}")

        metrics_start = time.time()
        
        total_followers = 0
        if has_instagram and instagram_username != "":
            total_followers += insta_data.get("followers", 0)
        if has_youtube and youtube_channel_id != "":
            total_followers += yt_data.get("subscribers", 0)
        tier = get_influencer_tier(total_followers)

        engagement_rate = get_engagement_rate(
            insta_data if has_instagram and instagram_username != "" else {},
            yt_data if has_youtube and youtube_channel_id != "" else {},
            tier
        )
        posting_consistency = get_posting_consistency(
            insta_data if has_instagram and instagram_username != "" else {},
            yt_data if has_youtube and youtube_channel_id != "" else {},
            tier
        )
        follower_growth = get_follower_growth(
            insta_data if has_instagram and instagram_username != "" else {},
            yt_data if has_youtube and youtube_channel_id != "" else {},
            tier,
            username=instagram_username if has_instagram and instagram_username != "" else None,
            channel_id=youtube_channel_id if has_youtube and youtube_channel_id != "" else None
        )
        platform_diversity = get_platform_diversity(
            insta_data if has_instagram and instagram_username != "" else {},
            yt_data if has_youtube and youtube_channel_id != "" else {}
        )
        content_velocity = get_content_velocity(
            insta_data if has_instagram and instagram_username != "" else {},
            yt_data if has_youtube and youtube_channel_id != "" else {},
            tier
        )
        weekly_progress = get_weekly_progress(
            insta_data if has_instagram and instagram_username != "" else {},
            yt_data if has_youtube and youtube_channel_id != "" else {},
            username=instagram_username if has_instagram and instagram_username != "" else None,
            channel_id=youtube_channel_id if has_youtube and youtube_channel_id != "" else None
        )
        timing_logs["metrics_calculation"] = f"{time.time() - metrics_start:.2f}s"

        score_input = {
            "engagement_rate": round(engagement_rate, 2),
            "posting_consistency": round(posting_consistency, 2),
            "follower_growth": round(follower_growth, 2),
            "platform_diversity": round(platform_diversity, 2),
            "content_velocity": round(content_velocity, 2),
            "weekly_progress": round(weekly_progress, 2),
            "tier": tier
        }

        score_start = time.time()
        previous_score = []
        if has_youtube:
            try:
                previous_score = get_brand_score(channel_id=youtube_channel_id)
            except Exception:
                previous_score = []
        previous_engagement = Decimal(previous_score[0]["engagement_rate"]) if previous_score else 0

        score_input["brand_score"] = calculate_brand_score(score_input, tier)
        upsert_brand_score(channel_id=youtube_channel_id if has_youtube else "none", score_data=score_input)
        score_input["previous_engagement"] = round(previous_engagement, 2)
        timing_logs["score_calculation"] = f"{time.time() - score_start:.2f}s"

        total_time = time.time() - start_time
        timing_logs["total_response_time"] = f"{total_time:.2f}s"
        
        log.info(f"Brand Score API Timing Breakdown: {json.dumps(timing_logs, indent=2)}")

        return {
            "status": True,
            "details": score_input,
            "score": score_input["brand_score"],
            "tier": tier,
            "instagram_metrics": insta_data,
            "youtube_metrics": yt_data,
            "timing_logs": timing_logs
        }

    except Exception as e:
        total_time = time.time() - start_time
        timing_logs["error_at"] = f"{total_time:.2f}s"
        error_msg = str(e)
        log.error(f"Brand-score error: {error_msg}\nTiming logs: {json.dumps(timing_logs)}")
        
        return {
            "status": False,
            "error": error_msg,
            "timing_logs": timing_logs
        }

@app.post("/youtube-data")
def fetch_youtube_data(
    request: YouTubeRequest,
    current_user: int = Depends(get_current_user)
):
    start_time = time.perf_counter()
    timings = {}
    try:
        t0 = time.perf_counter()
        if not request.youtube_channel_id or not request.youtube_channel_id.strip():
            raise HTTPException(status_code=400, detail="YouTube channel ID is required")
        video_limit = request.video_limit if request.video_limit else 200
        if video_limit < 1 or video_limit > 200:
            video_limit = 200
        timings["validation"] = round(time.perf_counter() - t0, 3)

        t1 = time.perf_counter()
        existing_data = YouTubeDatabase.channel_data(request.youtube_channel_id)
        timings["db_fetch"] = round(time.perf_counter() - t1, 3)

        if existing_data and existing_data.get('timestamp', ''):
            try:
                data_timestamp = datetime.fromisoformat(existing_data.get('timestamp', ''))
                time_difference = datetime.utcnow() - data_timestamp
                if time_difference.total_seconds() < 3600:
                    channel_data = {
                        'channel_name': existing_data.get('channel_name', ''),
                        'subscriber_count': existing_data.get('subscriber_count', 0),
                        'total_video_count': existing_data.get('total_video_count', 0),
                        'total_view_count': existing_data.get('total_view_count', 0),
                        'description': existing_data.get('description', ''),
                        'country': existing_data.get('country', ''),
                        'profile_picture_url': existing_data.get('profile_picture_url', ''),
                        'banner_url': existing_data.get('banner_url', ''),
                        'creation_date': existing_data.get('creation_date', '')
                    }
                    t2 = time.perf_counter()
                        
                    video_data = existing_data.get('videos', [])
                    video_analytics = compute_video_analytics(video_data)
                    timings["analytics_computation"] = round(time.perf_counter() - t2, 3)

                    total_time = round(time.perf_counter() - start_time, 3)
                    return {
                        "status": True,
                        "source": "database_cache",
                        "timings": {**timings, "total": total_time},
                        "channel_id": request.youtube_channel_id,
                        "summary": {
                            "total_subscribers": channel_data.get('subscriber_count', 0),
                            "total_videos": channel_data.get('total_video_count', 0),
                            "channel_name": existing_data.get('channel_name', 'N/A'),
                            "videos_analyzed": len(video_data),
                            "playlists_found": existing_data.get('playlists_found', 0)
                        },
                        "video_analytics": video_analytics,
                        "channel_data": channel_data,
                        "video_data": video_data[:video_limit],
                        "playlist_data": [],
                        "metadata": {
                            "fetched_at": existing_data.get('timestamp', ''),
                            "video_limit_used": len(video_data),
                            "playlists_included": request.include_playlists,
                            "data_source": "database_cache",
                            "cache_age_days": time_difference.days,
                            "api_quota_used": "data from Database"
                        },
                        "database_storage": {
                            "status": True,
                            "analytics_id": existing_data.get('id'),
                            "videos_stored": len(video_data),
                            "video_table": existing_data.get('video_table', ''),
                            "message": f"Using Data data from Database fetched : {time_difference.seconds} days ago"
                        },
                        "metadata": {"cache_age_seconds": time_difference.total_seconds()}
                    }
            except Exception:
                pass

        t3 = time.perf_counter()
        youtube_data = get_youtube_data(
            channel_id=request.youtube_channel_id,
            video_limit=video_limit,
            include_playlists=request.include_playlists
        )
        timings["youtube_api_fetch"] = round(time.perf_counter() - t3, 3)

        if youtube_data.get('error'):
            error_msg = youtube_data['error'].lower()
            raise HTTPException(status_code=404, detail=f"Error Occured: {error_msg}")
            
        channel_data = youtube_data.get('channel_data', {})
        video_data = youtube_data.get('video_data', [])
        playlist_data = youtube_data.get('playlist_data', [])
        
        safe_channel_id = channel_data.get('channel_id') or request.youtube_channel_id or "Unknown"
        
        t4 = time.perf_counter()
        video_analytics = compute_video_analytics(video_data)
        timings["analytics_computation"] = round(time.perf_counter() - t4, 3)

        db_payload = {
            "success": True,
            "channel_id": safe_channel_id,
            "channel_data": channel_data,
            "video_data": video_data,
            "playlist_data": playlist_data,
            "metadata": {
                "fetched_at": datetime.utcnow().isoformat(),
                "video_limit_used": video_limit,
                "playlists_included": request.include_playlists,
                "api_quota_used": "Comprehensive data fetch uses significant API quota"
            }
        }

        t5 = time.perf_counter()
        storage_result = YouTubeDatabase.insert_youtube_data(db_payload)
        timings["db_insert"] = round(time.perf_counter() - t5, 3)

        total_time = round(time.perf_counter() - start_time, 3)
        response = {
            "status": True,
            "channel_id": safe_channel_id,
            "summary": {
                "channel_name": channel_data.get('channel_name', 'N/A'),
                "total_subscribers": channel_data.get('subscriber_count', 0),
                "total_videos": channel_data.get('total_video_count', 0),
                "videos_analyzed": len(video_data),
                "playlists_found": len(playlist_data)
            },
            "video_analytics": video_analytics,
            "channel_data": channel_data,
            "video_data": video_data,
            "playlist_data": playlist_data,
            "metadata": db_payload["metadata"],
            "source": "live_api",
            "timings": {**timings, "total": total_time},
            "data": youtube_data,
            "storage": storage_result
        }
        
        if not storage_result.get("success"):
            response["database_storage"] = {
                "status": False,
                "error": storage_result.get("error"),
                "message": "Failed to store data in database",
                "channel_id": safe_channel_id
            }
        return response
        
    except Exception as e:
        total_time = round(time.perf_counter() - start_time, 3)
        return {
            "status": False,
            "error": str(e),
            "timings": {**timings, "total": total_time}
        }
        
@app.post("/youtube-channel-id")
def get_channel_id(
    request: YouTubeURLRequest,
    current_user: int = Depends(get_current_user)
):
    start_time = time.perf_counter()
    timings = {}

    try:
        t0 = time.perf_counter()
        if not request.youtube_url or not request.youtube_url.strip():
            raise HTTPException(status_code=400, detail="YouTube URL is required")
        youtube_url = request.youtube_url.strip()
        timings["validation"] = round(time.perf_counter() - t0, 3)

        t1 = time.perf_counter()
        channel_id = get_channel_id_from_url(youtube_url)
        timings["channel_id_extraction"] = round(time.perf_counter() - t1, 3)

        if not channel_id:
            raise HTTPException(status_code=404, detail="Unable to extract channel ID from URL")

        t2 = time.perf_counter()
        YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
        if not YOUTUBE_API_KEY:
            raise HTTPException(status_code=500, detail="Missing YOUTUBE_API_KEY")

        url = f"https://www.googleapis.com/youtube/v3/channels?part=snippet&id={channel_id}&key={YOUTUBE_API_KEY}"
        resp = requests.get(url, timeout=10)
        timings["youtube_api_call"] = round(time.perf_counter() - t2, 3)

        if resp.status_code != 200:
            raise HTTPException(status_code=resp.status_code, detail=f"YouTube API error: {resp.text[:100]}")

        t3 = time.perf_counter()
        data = resp.json()
        items = data.get("items", [])
        channel_name, profile_picture = None, None
        if items:
            snippet = items[0].get("snippet", {})
            channel_name = snippet.get("title")
            profile_picture = snippet.get("thumbnails", {}).get("high", {}).get("url")
        timings["response_parsing"] = round(time.perf_counter() - t3, 3)

        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time

        return {
            "status": True,
            "youtube_url": youtube_url,
            "channel_id": channel_id,
            "channel_name": channel_name,
            "profile_picture": profile_picture,
            "message": "Channel ID extracted successfully",
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

    except HTTPException as e:
        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        return {
            "status": False,
            "error": str(e.detail),
            "status_code": e.status_code,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

    except Exception as e:
        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        return {
            "status": False,
            "error": f"Internal server error: {str(e)}",
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

@app.get("/youtube-analytics/{channel_id}")
def get_channel_data(
    channel_id: str,
    current_user: int = Depends(get_current_user),
):
    start_time = time.perf_counter()
    timings = {}

    try:
        t0 = time.perf_counter()
        if not channel_id or not channel_id.strip():
            raise HTTPException(status_code=400, detail="Channel ID is required")
        channel_id = channel_id.strip()
        timings["validation"] = round(time.perf_counter() - t0, 3)

        t1 = time.perf_counter()
        analytics_data = YouTubeDatabase.channel_data(channel_id)
        timings["db_fetch"] = round(time.perf_counter() - t1, 3)

        t2 = time.perf_counter()
        if not analytics_data:
            raise HTTPException(status_code=404, detail=f"No analytics found for channel: {channel_id}")
        timings["data_validation"] = round(time.perf_counter() - t2, 3)

        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time

        return {
            "status": True,
            "channel_id": channel_id,
            "data": analytics_data,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

    except HTTPException as e:
        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        return {
            "status": False,
            "error": e.detail,
            "status_code": e.status_code,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

    except Exception as e:
        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        return {
            "status": False,
            "error": f"Error retrieving analytics for {channel_id}: {str(e)}",
            "status_code": 500,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

@app.get("/youtube-channels")
def get_channels():
    start_time = time.perf_counter()
    timings = {}

    try:
        t0 = time.perf_counter()
        channels = YouTubeDatabase.get_all_channels()
        timings["db_fetch"] = round(time.perf_counter() - t0, 3)

        t1 = time.perf_counter()
        if not channels:
            raise HTTPException(status_code=404, detail="No channels found in database.")
        timings["validation"] = round(time.perf_counter() - t1, 3)

        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time

        return {
            "status": True,
            "channel_count": len(channels),
            "channels": channels,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

    except HTTPException as e:
        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        return {
            "status": False,
            "error": e.detail,
            "status_code": e.status_code,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

    except Exception as e:
        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        return {
            "status": False,
            "error": f"Error retrieving all channels: {str(e)}",
            "status_code": 500,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }
    

@app.post("/comment-analyze")
def analyze_comments(
    request: CommentAnalysisRequest,
    current_user: int = Depends(get_current_user)
):
    start_time = time.perf_counter()
    timings = {}

    try:
        t0 = time.perf_counter()
        if not request.channel_id or not request.channel_id.strip():
            raise HTTPException(status_code=400, detail="Channel ID is required")
        timings["validation"] = round(time.perf_counter() - t0, 3)

        t1 = time.perf_counter()
        recent_result = get_comment_summary(request.channel_id)
        timings["fetch_recent_summary"] = round(time.perf_counter() - t1, 3)

        if recent_result:
            total_time = round(time.perf_counter() - start_time, 3)
            timings["total"] = total_time

            log.info(f"Comment analysis timings for {request.channel_id}: " +
                     ", ".join(f"{k}={v}s" for k, v in timings.items()))

            return {
                "status": True,
                "analysis": recent_result,
                "source": "cache",
                "timings": timings,
                "timestamp": datetime.utcnow().isoformat()
            }

        t2 = time.perf_counter()
        results = analyze_channel(request.channel_id)
        timings["analyze_channel"] = round(time.perf_counter() - t2, 3)

        t3 = time.perf_counter()
        upsert_comment_summary(request.channel_id, results)
        timings["db_upsert"] = round(time.perf_counter() - t3, 3)

        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time

        log.info(f"Comment analysis timings for {request.channel_id}: " +
                 ", ".join(f"{k}={v}s" for k, v in timings.items()))

        return {
            "status": True,
            "analysis": results,
            "source": "fresh",
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

    except HTTPException as e:
        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        log.error(f"HTTP error for {request.channel_id}: {e.detail} | timings={timings}")
        return {
            "status": False,
            "error": e.detail,
            "status_code": e.status_code,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

    except Exception as e:
        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        log.exception(f"Unexpected error during comment analysis for {request.channel_id}: {e}")
        return {
            "status": False,
            "error": f"Error during comment analysis: {str(e)}",
            "status_code": 500,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }
        
@app.post("/peak-time")
def peak_time(
    request: PeakTime,
    current_user: int = Depends(get_current_user)
):
    start_time = time.perf_counter()
    timings = {}

    try:
        t0 = time.perf_counter()
        if not request.channel_id or not request.channel_id.strip():
            raise HTTPException(status_code=400, detail="Channel ID is required")
        channel_id = request.channel_id.strip()
        timings["validation"] = round(time.perf_counter() - t0, 3)

        t1 = time.perf_counter()
        result = get_best_posting_times(channel_id)
        timings["compute_peak_time"] = round(time.perf_counter() - t1, 3)

        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time

        log.info(
            f"Peak-time analysis for {channel_id}: "
            + ", ".join(f"{k}={v}s" for k, v in timings.items())
        )

        return {
            "status": True,
            "analysis": result,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

    except HTTPException as e:
        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        log.warning(f"Validation/API error for {request.channel_id}: {e.detail} | timings={timings}")
        return {
            "status": False,
            "error": e.detail,
            "status_code": e.status_code,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

    except Exception as e:
        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        log.exception(f"Unexpected error during peak-time analysis for {request.channel_id}: {e}")
        return {
            "status": False,
            "error": f"Error during generation: {str(e)}",
            "status_code": 500,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }


@app.post("/growth-suggestions")
def growth_suggestion(
    request: GrowthSuggestion,
    current_user: int = Depends(get_current_user)
):
    start_time = time.perf_counter()
    timings = {}

    try:
        t0 = time.perf_counter()
        if not request.channel_id or not request.channel_id.strip():
            raise HTTPException(status_code=400, detail="Channel ID is required")
        channel_id = request.channel_id.strip()
        timings["validation"] = round(time.perf_counter() - t0, 3)

        t1 = time.perf_counter()
        result = get_growth_suggestions(channel_id)
        timings["growth_suggestions"] = round(time.perf_counter() - t1, 3)

        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time

        log.info(
            f"Growth suggestion analysis for {channel_id}: "
            + ", ".join(f"{k}={v}s" for k, v in timings.items())
        )

        return {
            "status": True,
            "analysis": result,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

    except HTTPException as e:
        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        log.warning(f"Validation/API error for {request.channel_id}: {e.detail} | timings={timings}")
        return {
            "status": False,
            "error": e.detail,
            "status_code": e.status_code,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

    except Exception as e:
        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        log.exception(f"Unexpected error during growth suggestion generation for {request.channel_id}: {e}")
        return {
            "status": False,
            "error": f"Error during growth suggestion generation: {str(e)}",
            "status_code": 500,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

@app.post("/youtube-carousel")
def youtube_content_carousel(
    request: GrowthSuggestion,
    video_limit: int = 350,
    current_user: int = Depends(get_current_user)
):
    start_time = time.perf_counter()
    timings = {}

    def log_step(step_name: str, t_start: float):
        elapsed = round(time.perf_counter() - t_start, 3)
        timings[step_name] = elapsed
        log.info(f"[YouTube Carousel] Step '{step_name}' took {elapsed}s")
        return time.perf_counter()

    try:
        t = time.perf_counter()
        if not request.channel_id or not request.channel_id.strip():
            raise HTTPException(status_code=400, detail="Channel ID is required")

        if not isinstance(video_limit, int) or video_limit <= 0:
            raise HTTPException(status_code=400, detail="video_limit must be a positive integer")

        if video_limit > 200:
            log.warning(f"Requested video_limit={video_limit} capped at 200")
            video_limit = 200

        t = log_step("validation", t)

        result = get_carousel(request.channel_id, video_limit=video_limit)
        t = log_step("get_carousel", t)

        if not result or not isinstance(result, (tuple, list)) or len(result) < 2:
            raise HTTPException(
                status_code=500,
                detail=f"Unexpected carousel response format: {result}"
            )

        carousel, summary = result

        if not carousel:
            raise HTTPException(
                status_code=404,
                detail=f"No carousel data found for channel {request.channel_id}"
            )

        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        log.info(f"[YouTube Carousel] Completed for channel {request.channel_id} in {total_time}s")

        return {
            "status": True,
            "channel_id": request.channel_id,
            "carousel": carousel,
            "summary": summary,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

    except HTTPException as e:
        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        log.warning(f"[YouTube Carousel] HTTPException: {e.detail} (took {total_time}s)")
        return {
            "status": False,
            "error": e.detail,
            "status_code": e.status_code,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

    except Exception as e:
        total_time = round(time.perf_counter() - start_time, 3)
        timings["total"] = total_time
        log.exception(f"[YouTube Carousel] Unexpected error for {request.channel_id}: {e} (took {total_time}s)")
        return {
            "status": False,
            "error": f"Error generating content carousel: {str(e)}",
            "status_code": 500,
            "timings": timings,
            "timestamp": datetime.utcnow().isoformat()
        }

@app.post("/instagram-carousel")
def instagram_content_carousel(
    request: PeakTimeInstagram,
    post_limit: int = 100,
    current_user: int = Depends(get_current_user)
):
    start_time = time.time()
    step_times = {}

    try:
        step_start = time.time()
        if not request.username or not request.username.strip():
            raise HTTPException(status_code=400, detail="Instagram username is required")
        instagram_username = request.username.strip()
        log.info(f"Instagram carousel requested for user: {instagram_username}")
        step_times["validate_username"] = round(time.time() - step_start, 3)

        step_start = time.time()
        accounts = InstagramDatabase.get_user_instagram_accounts(current_user)
        step_times["fetch_accounts"] = round(time.time() - step_start, 3)

        usernames = {acc.get("username") for acc in accounts}
        if instagram_username not in usernames:
            total_time = round(time.time() - start_time, 3)
            log.warning(f"[{instagram_username}] Username not found. Total time: {total_time}s | Steps: {step_times}")
            return {
                "status": False,
                "error": f"Username '{instagram_username}' not found in your Instagram credentials",
                "execution_time": total_time,
                "step_times": step_times
            }

        step_start = time.time()
        carousel, summary = get_instagram_carousel(instagram_username, post_limit=post_limit)
        step_times["instagram_carousel"] = round(time.time() - step_start, 3)

        total_time = round(time.time() - start_time, 3)
        log.info(f"[{instagram_username}] Carousel generated successfully in {total_time}s | Step breakdown: {step_times}")

        return {
            "status": True,
            "username": instagram_username,
            "carousel": carousel,
            "summary": summary,
            "execution_time": total_time,
            "step_times": step_times
        }

    except Exception as e:
        total_time = round(time.time() - start_time, 3)
        log.error(f"[{request.username}] Error generating Instagram carousel after {total_time}s: {e} | Steps: {step_times}")
        raise HTTPException(
            status_code=500,
            detail=f"Error generating Instagram carousel: {e}"
        )

@app.post("/youtube-videos")
def get_youtube_videos(
    request: YoutubeVideoRequest,
    current_user: int = Depends(get_current_user),
):
    start_time = time.time()
    step_times = {}

    try:
        step_start = time.time()
        if not request.channel_id or not request.channel_id.strip():
            raise HTTPException(status_code=400, detail="Channel ID is required")
        channel_id = request.channel_id.strip()
        Page_Number = request.Page_Number or 1
        Page_Size = request.Page_Size or 10
        
        step_times["validate_input"] = round(time.time() - step_start, 3)

        step_start = time.time()
        videos = get_paginated_videos(channel_id=channel_id, page=Page_Number, page_size=Page_Size)
        step_times["fetch_videos"] = round(time.time() - step_start, 3)

        step_start = time.time()
        if not videos:
            total_time = round(time.time() - start_time, 3)
            log.warning(f"[YouTube] No videos found for channel_id={channel_id} | time={total_time}s | steps={step_times}")
            raise HTTPException(status_code=404, detail="No videos found for this channel.")
        step_times["validate_result"] = round(time.time() - step_start, 3)

        total_time = round(time.time() - start_time, 3)
        log.info(
            f"[YouTube] Videos fetched successfully for channel_id={channel_id} "
            f"| total_time={total_time}s | step_breakdown={step_times}"
        )

        return {
            "status": True,
            "videos": videos,
            "execution_time": total_time,
            "step_times": step_times
        }

    except HTTPException as e:
        total_time = round(time.time() - start_time, 3)
        log.warning(
            f"[YouTube] HTTPException for channel_id={request.channel_id}: {e.detail} "
            f"| total_time={total_time}s | steps={step_times}"
        )
        raise e

    except Exception as e:
        total_time = round(time.time() - start_time, 3)
        log.error(
            f"[YouTube] Error fetching videos for channel_id={request.channel_id}: {e} "
            f"| total_time={total_time}s | steps={step_times}"
        )
        raise HTTPException(status_code=500, detail=f"Error While Fetching: {e}")

@app.get("/webhook/youtube")
async def verify_websub(request: Request):
    hub_mode = request.query_params.get("hub.mode")
    hub_challenge = request.query_params.get("hub.challenge")
    hub_topic = request.query_params.get("hub.topic")

    if hub_mode == "subscribe" and hub_challenge:
        print(f"Verification received for topic: {hub_topic}")
        return PlainTextResponse(content=hub_challenge, status_code=200)

    return JSONResponse({"error": "Invalid verification request"}, status_code=400)


@app.post("/webhook/youtube")
async def video_uploaded(request: Request):
    print("Received YouTube webhook notification")

    body = await request.body()
    body_text = body.decode(errors="replace")
    print("RAW Webhook Body:\n", body_text)

    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        print("XML Parse Error:", e)
        return Response(status_code=204)

    namespace_yt = "{http://www.youtube.com/xml/schemas/2015}"
    namespace_atom = "{http://www.w3.org/2005/Atom}"

    for entry in root.findall(f"{namespace_atom}entry"):
        channel_id_elem = entry.find(f"{namespace_yt}channelId")
        channel_id = channel_id_elem.text if channel_id_elem is not None else ""

        title_elem = entry.find(f"{namespace_atom}title")
        video_title = title_elem.text if title_elem is not None else "Untitled"

        print(f"New video detected for channel {channel_id}: {video_title}")

        if channel_id:
            youtube_data = get_youtube_data(channel_id=channel_id)

            if youtube_data.get('error'):
                error_msg = youtube_data['error'].lower()
                raise HTTPException(status_code=404, detail=f"Error Occured: {error_msg}")

            channel_data = youtube_data.get('channel_data', {})
            video_data = youtube_data.get('video_data', [])
            playlist_data = youtube_data.get('playlist_data', [])

            video_analytics = compute_video_analytics(video_data)

            response = {
                "success": True,
                "channel_id": channel_id,
                "summary": {
                    "channel_name": channel_data.get('channel_name', 'N/A'),
                    "total_subscribers": channel_data.get('subscriber_count', 0),
                    "total_videos": channel_data.get('total_video_count', 0),
                    "videos_analyzed": len(video_data),
                    "playlists_found": len(playlist_data)
                },
                "video_analytics": video_analytics,
                "channel_data": channel_data,
                "video_data": video_data,
                "playlist_data": playlist_data,
                "metadata": {
                    "fetched_at": datetime.utcnow().isoformat(),
                    "video_limit_used": None,
                    "playlists_included": True,
                    "api_quota_used": "Comprehensive data fetch uses significant API quota"
                }
            }
            YouTubeDatabase.insert_youtube_data(response)

    return Response(status_code=204)

@app.post("/hook-analyze")
async def analyze_content(
    request: Request,
    current_user: int = Depends(get_current_user),
    log: None = Depends(log_api_usage)
):
    start_time = time.time()
    timings = {}

    try:
        t1 = time.time()
        content_type = request.headers.get("content-type", "")
        if "application/json" in content_type:
            data = await request.json()
            content = data.get("content")
            platform = data.get("platform")
            thumbnail = data.get("thumbnail")
        elif "multipart/form-data" in content_type:
            form = await request.form()
            content = form.get("content")
            platform = form.get("platform")
            thumbnail = form.get("thumbnail")
        else:
            raise HTTPException(status_code=400, detail="Unsupported content type")
        timings["parse_request"] = round(time.time() - t1, 3)

        t2 = time.time()
        if not content or not platform:
            raise HTTPException(status_code=400, detail="Content and platform are required fields")
        timings["validate_inputs"] = round(time.time() - t2, 3)

        t3 = time.time()
        if platform.lower() == "thumbnail":
            from utils.content_analyzer import evaluate_thumbnail_content
            text_to_analyze = thumbnail if thumbnail else content
            evaluation = evaluate_thumbnail_content(text_to_analyze)
        else:
            from utils.content_analyzer import evaluate_content
            evaluation = evaluate_content(content, platform)
        timings["evaluate_content"] = round(time.time() - t3, 3)

        t4 = time.time()
        if not evaluation:
            raise HTTPException(status_code=404, detail="No evaluation found for the provided content")
        timings["validate_evaluation"] = round(time.time() - t4, 3)

        total_time = round(time.time() - start_time, 3)
        timings["total_response_time"] = total_time

        print({
            "event": "hook-analyze-success",
            "user_id": current_user,
            "platform": platform,
            "timings": timings,
            "status": "success",
        })

        return {
            "status": True,
            "evaluation": evaluation,
            "timings": timings
        }

    except Exception as e:
        total_time = round(time.time() - start_time, 3)
        timings["total_response_time"] = total_time

        print({
            "event": "hook-analyze-failure",
            "user_id": current_user,
            "error": str(e),
            "timings": timings,
            "status": "failure",
        })

        return {
               "status": False,
               "error": str(e)
           }

@app.post("/hook-appeal")
async def analyze_content_appeal(
    request: ContentAppeal,
    current_user: int = Depends(get_current_user),
    log: None = Depends(log_api_usage)
):
    start_time = time.time()
    timings = {}

    try:
        t1 = time.time()
        if not request.content or not request.content.strip():
            return JSONResponse(
                status_code=400,
                content={
                    "status": False,
                    "error": "Content is required for appeal analysis",
                    "timings": {"total_response_time": round(time.time() - start_time, 3)},
                }
            )
        content = request.content.strip()
        timings["validate_input"] = round(time.time() - t1, 3)

        t2 = time.time()
        appealing_percentages = get_appealing_percentages(content)
        timings["appeal_analysis"] = round(time.time() - t2, 3)

        if not appealing_percentages:
            return JSONResponse(
                status_code=404,
                content={
                    "status": False,
                    "error": "No appealing percentages found for the provided content",
                    "timings": {"total_response_time": round(time.time() - start_time, 3)},
                }
            )

        timings["total_response_time"] = round(time.time() - start_time, 3)
        print({
            "endpoint": "/hook-appeal",
            "user_id": current_user,
            "status": "success",
            "timings": timings
        })

        return JSONResponse(
            status_code=200,
            content={
                "status": True,
                "appealing_percentages": appealing_percentages,
                "timings": timings
            }
        )

    except Exception as e:
        total_time = round(time.time() - start_time, 3)
        print({
            "endpoint": "/hook-appeal",
            "user_id": current_user,
            "error": str(e),
            "status": "failed",
            "timings": {"total_response_time": total_time}
        })
        return JSONResponse(
            status_code=500,
            content={
                "status": False,
                "error": f"Error analyzing content appeal: {str(e)}",
                "timings": {"total_response_time": total_time}
            }
        )
    
@app.post("/modify-hook")
async def modify_content(
    request: ModifyContent,
    current_user: int = Depends(get_current_user),
    log: None = Depends(log_api_usage)
):
    start_time = time.time()
    try:
        t1 = time.time()
        if not request.content or not request.tone:
            total_time = round(time.time() - start_time, 3)
            print(f"[modify-hook] Validation failed | Total: {total_time}s")
            return JSONResponse(
                status_code=400,
                content={"status": False, "error": "Content and tone are required fields"}
            )
        content = request.content.strip()
        tone = request.tone.strip()
        print(f"[modify-hook] Input validation: {round(time.time() - t1, 3)}s")

        t2 = time.time()
        result = get_modify_content(content, tone)
        print(f"[modify-hook] Content modification: {round(time.time() - t2, 3)}s")

        if not result:
            total_time = round(time.time() - start_time, 3)
            print(f"[modify-hook] No modified content | Total: {total_time}s")
            return JSONResponse(
                status_code=404,
                content={"status": False, "error": "No modified content found for the provided input"}
            )

        total_time = round(time.time() - start_time, 3)
        print(f"[modify-hook] Success | Total Response Time: {total_time}s")

        return JSONResponse(
            status_code=200,
            content={"status": True, "content": result}
        )

    except Exception as e:
        total_time = round(time.time() - start_time, 3)
        print(f"[modify-hook] Exception: {str(e)} | Total: {total_time}s")
        return JSONResponse(
            status_code=500,
            content={"status": False, "error": f"Error modifying content: {str(e)}"}
        )

@app.post("/virality-predictor")
def virality_predictor(
    request: ContentVirality,
    current_user: int = Depends(get_current_user),
    log: None = Depends(log_api_usage)
):
    start_time = time.time()
    try:
        t1 = time.time()
        content = request.content
        channel_id = request.channel_id
        instagram_username = request.username
        followers = request.followers
        category_name = request.category
        hashtags = request.hashtags or []
        region_code = request.region_code or "IN"
        max_results = request.max_results or 20

        if not content or not followers:
            total_time = round(time.time() - start_time, 3)
            print(f"[virality-predictor] Validation failed | Total: {total_time}s")
            return JSONResponse(
                status_code=400,
                content={"status": False, "error": "Content and followers are required fields"}
            )
        print(f"[virality-predictor] Validation: {round(time.time() - t1, 3)}s")

        if channel_id and channel_id.strip():
            t2 = time.time()
            trending_titles, trending_tags = get_youtube_trends(region_code=region_code, category_name=category_name, max_results=max_results)
            print(f"[virality-predictor] YouTube trends fetched: {round(time.time() - t2, 3)}s")

            t3 = time.time()
            if hashtags:
                trending_tags.extend([f"#{tag.lstrip('#')}" for tag in hashtags])
            trending_tags = list(dict.fromkeys(trending_tags))
            trending_context = ", ".join(trending_titles)
            suggestions = suggest_content(followers, category_name, trending_context)
            print(f"[virality-predictor] YouTube content suggestion: {round(time.time() - t3, 3)}s")

            t4 = time.time()
            get_hashtags = get_hashtag_recommendations(channel_id, category_name, trending_titles, trending_tags)
            hashtags_final = list({tag.lower() for tag in get_hashtags.get("hashtags", []) if tag})[:20]
            print(f"[virality-predictor] YouTube hashtag generation: {round(time.time() - t4, 3)}s")

            t5 = time.time()
            combined_text = content + " " + " ".join(f"#{tag}" for tag in hashtags_final)
            scores = get_virality_score(combined_text, channel_id, trending_titles[:20])
            print(f"[virality-predictor] Virality score calculation: {round(time.time() - t5, 3)}s")

            t6 = time.time()
            virality_summary = get_virality_suggestions(content)
            print(f"[virality-predictor] Virality summary generation: {round(time.time() - t6, 3)}s")

            virality = scores["virality_score"]
            historical_match = scores["historical_match_score"]
            vocabulary_summary = virality_summary.get("score")
            virality_suggestions = virality_summary.get("suggestions", [])
            vocabulary_score = virality_summary.get("vocabulary_score", vocabulary_summary)

            t7 = time.time()
            from utils.Virality_Predictor import predict_potential_views
            view_predictions = predict_potential_views(
                virality_score=virality,
                followers=int(followers),
                platform="youtube",
                category=category_name
            )
            print(f"[virality-predictor] YouTube view prediction: {round(time.time() - t7, 3)}s")

            total_time = round(time.time() - start_time, 3)
            print(f"[virality-predictor] Success | Total Time: {total_time}s")

            return {
                "status": True,
                "platform": "youtube",
                "content": suggestions,
                "hashtags": hashtags_final,
                "virality_score": virality,
                "historical_match_score": historical_match,
                "vocabulary_summary": vocabulary_summary,
                "vocabulary_score": vocabulary_score,
                "Suggestions": virality_suggestions,
                "view_predictions": view_predictions
            }

        elif instagram_username and instagram_username.strip():
            t2 = time.time()
            trending_titles, trending_tags = get_instagram_trends(instagram_username, max_results=max_results)
            print(f"[virality-predictor] Instagram trends fetched: {round(time.time() - t2, 3)}s")

            t3 = time.time()
            if hashtags:
                trending_tags.extend([f"#{tag.lstrip('#')}" for tag in hashtags])
            trending_tags = list(dict.fromkeys(trending_tags))
            trending_context = ", ".join(trending_titles)
            suggestions = suggest_instagram_content(followers, trending_context)
            print(f"[virality-predictor] Instagram content suggestion: {round(time.time() - t3, 3)}s")

            t4 = time.time()
            get_hashtags = get_instagram_hashtag_recommendations(instagram_username, trending_titles, trending_tags)
            hashtags_final = list({tag.lower() for tag in get_hashtags.get("hashtags", []) if tag})[:20]
            print(f"[virality-predictor] Instagram hashtag generation: {round(time.time() - t4, 3)}s")

            t5 = time.time()
            combined_text = content + " " + " ".join(f"#{tag}" for tag in hashtags_final)
            scores = get_virality_score(combined_text, instagram_username, trending_titles[:20])
            print(f"[virality-predictor] Virality score calculation: {round(time.time() - t5, 3)}s")

            t6 = time.time()
            virality_summary = get_instagram_virality_suggestions(content)
            print(f"[virality-predictor] Virality summary generation: {round(time.time() - t6, 3)}s")

            virality = scores["virality_score"]
            historical_match = scores["historical_match_score"]
            vocabulary_summary = virality_summary.get("score")
            virality_suggestions = virality_summary.get("suggestions", [])
            vocabulary_score = virality_summary.get("vocabulary_score", vocabulary_summary)

            t7 = time.time()
            from utils.Virality_Predictor import predict_potential_views
            view_predictions = predict_potential_views(
                virality_score=virality,
                followers=int(followers),
                platform="instagram",
                category=category_name
            )
            print(f"[virality-predictor] Instagram view prediction: {round(time.time() - t7, 3)}s")

            total_time = round(time.time() - start_time, 3)
            print(f"[virality-predictor] Success | Total Time: {total_time}s")

            return {
                "status": True,
                "platform": "instagram",
                "content": suggestions,
                "hashtags": hashtags_final,
                "virality_score": virality,
                "historical_match_score": historical_match,
                "vocabulary_summary": vocabulary_summary,
                "vocabulary_score": vocabulary_score,
                "Suggestions": virality_suggestions,
                "trending_tags": trending_tags,
                "view_predictions": view_predictions
            }

        else:
            total_time = round(time.time() - start_time, 3)
            print(f"[virality-predictor] Missing platform identifiers | Total: {total_time}s")
            return JSONResponse(
                status_code=400,
                content={"status": False, "error": "Either channel_id (YouTube) or instagram_username (Instagram) must be provided"}
            )

    except Exception as e:
        total_time = round(time.time() - start_time, 3)
        print(f"[virality-predictor] Exception: {str(e)} | Total: {total_time}s")
        return JSONResponse(
            status_code=500,
            content={"status": False, "error": f"Internal Server Error: {str(e)}", "total_time_seconds": total_time}
        )

@app.post("/image-analysis")
async def image_analysis(
    request: ImageAnalysisRequest = Depends(ImageAnalysisRequest.as_form),
    image: UploadFile = File(...),
    current_user: int = Depends(get_current_user),
    log: None = Depends(log_api_usage)
):
    start_time = time.time()
    try:
        t1 = time.time()
        content = request.content
        channel_id = request.channel_id
        username = request.username
        followers = request.followers
        category_name = request.category
        hashtags = request.hashtags or []
        region_code = request.region_code or "IN"
        max_results = request.max_results or 2
        image_bytes = await image.read()
        print(f"[image-analysis] Request parsing: {round(time.time() - t1, 3)}s")

        if not content or not followers:
            total_time = round(time.time() - start_time, 3)
            print(f"[image-analysis] Validation failed | Total: {total_time}s")
            return JSONResponse(
                status_code=400,
                content={"status": False, "error": "Content and followers are required fields", "total_time_seconds": total_time}
            )

        if channel_id and channel_id.strip():
            t2 = time.time()
            trending_titles, trending_tags = [], []
            if category_name:
                trending_titles, trending_tags = get_youtube_trends(region_code=region_code, category_name=category_name, max_results=max_results)
            print(f"[image-analysis] YouTube trends fetched: {round(time.time() - t2, 3)}s")

            t3 = time.time()
            user_tags = []
            if hashtags:
                user_tags = [t.lstrip("#").strip().lower() for t in re.split(r"[,\s]+", hashtags) if t and t.strip()]
                if user_tags:
                    trending_tags.extend([f"#{t}" for t in user_tags])
            trending_tags = list(dict.fromkeys(trending_tags))
            print(f"[image-analysis] Hashtag preprocessing: {round(time.time() - t3, 3)}s")

            t4 = time.time()
            trending_context = ", ".join(trending_titles)
            suggestions = suggest_content(followers, category_name, trending_context)
            print(f"[image-analysis] YouTube content suggestion: {round(time.time() - t4, 3)}s")

            t5 = time.time()
            hashtag_result = get_hashtag_recommendations(channel_id, category_name, trending_titles, trending_tags)
            recommended_hashtags = list({tag.lower() for tag in hashtag_result.get("hashtags", []) if tag})[:20]
            print(f"[image-analysis] YouTube hashtag recommendation: {round(time.time() - t5, 3)}s")

            t6 = time.time()
            all_tags = sorted(list(set((user_tags or []) + recommended_hashtags)))
            combined_text = content + (" " + " ".join(f"#{t}" for t in all_tags) if all_tags else "")
            scores = get_virality_score(combined_text, channel_id, trending_titles[:20] if trending_titles else None)
            print(f"[image-analysis] Virality scoring: {round(time.time() - t6, 3)}s")

            t7 = time.time()
            image_score = analyze_image_virality(image_bytes=image_bytes)
            print(f"[image-analysis] Image analysis: {round(time.time() - t7, 3)}s")

            t8 = time.time()
            virality = scores["virality_score"]
            historical_match = scores["historical_match_score"]
            img_score = image_score["score"]
            virality_score = (virality + img_score) / 2 if virality and img_score else max(virality, img_score)
            virality_summary = get_image_based_analysis(content, image_score)
            vocabulary_summary = virality_summary["vocabulary_appeal"]
            vocabulary_score = virality_summary["vocabulary_score"]
            virality_suggestions = virality_summary["suggestions"]
            print(f"[image-analysis] Virality summary generation: {round(time.time() - t8, 3)}s")

            t9 = time.time()
            from utils.Virality_Predictor import predict_potential_views
            view_predictions = predict_potential_views(
                virality_score=virality_score,
                followers=int(followers),
                platform="youtube",
                category=category_name
            )

            return {
                "status": True,
                "platform": "youtube",
                "content": suggestions,
                "hashtags": recommended_hashtags,
                "virality_score": virality_score,
                "historical_match_score": historical_match,
                "vocabulary_summary": vocabulary_summary,
                "vocabulary_score": vocabulary_score,
                "Suggestions": virality_suggestions,
                "image_metrics": image_score,
                "view_predictions": view_predictions
            }

        elif username and username.strip():
            t2 = time.time()
            trending_titles, trending_tags = get_instagram_trends(username, max_results=max_results)
            print(f"[image-analysis] Instagram trends fetched: {round(time.time() - t2, 3)}s")

            t3 = time.time()
            user_tags = []
            if hashtags:
                user_tags = [t.lstrip("#").strip().lower() for t in re.split(r"[,\s]+", hashtags) if t and t.strip()]
                if user_tags:
                    trending_tags.extend([f"#{t}" for t in user_tags])
            trending_tags = list(dict.fromkeys(trending_tags))
            print(f"[image-analysis] Hashtag preprocessing: {round(time.time() - t3, 3)}s")

            t4 = time.time()
            trending_context = ", ".join(trending_titles)
            suggestions = suggest_instagram_content(followers, trending_context)
            print(f"[image-analysis] Instagram content suggestion: {round(time.time() - t4, 3)}s")

            t5 = time.time()
            hashtag_result = get_instagram_hashtag_recommendations(username, trending_titles, trending_tags)
            recommended_hashtags = list({tag.lower() for tag in hashtag_result.get("hashtags", []) if tag})[:20]
            print(f"[image-analysis] Instagram hashtag recommendation: {round(time.time() - t5, 3)}s")

            t6 = time.time()
            all_tags = sorted(list(set((user_tags or []) + recommended_hashtags)))
            combined_text = content + (" " + " ".join(f"#{t}" for t in all_tags) if all_tags else "")
            scores = get_virality_score(combined_text, username, trending_titles[:20] if trending_titles else None)
            print(f"[image-analysis] Virality scoring: {round(time.time() - t6, 3)}s")

            t7 = time.time()
            image_score = analyze_image_virality(image_bytes=image_bytes)
            print(f"[image-analysis] Image analysis: {round(time.time() - t7, 3)}s")

            t8 = time.time()
            virality = scores["virality_score"]
            historical_match = scores["historical_match_score"]
            img_score = image_score["score"]
            virality_score = (virality + img_score) / 2 if virality and img_score else max(virality, img_score)
            virality_summary = get_image_based_analysis(content, image_score)
            vocabulary_summary = virality_summary["vocabulary_appeal"]
            vocabulary_score = virality_summary["vocabulary_score"]
            virality_suggestions = virality_summary["suggestions"]
            print(f"[image-analysis] Virality summary generation: {round(time.time() - t8, 3)}s")

            t9 = time.time()
            from utils.Virality_Predictor import predict_potential_views
            view_predictions = predict_potential_views(
                virality_score=virality_score,
                followers=int(followers),
                platform="instagram",
                category=category_name
            )
            
            return {
                "status": True,
                "platform": "instagram",
                "content": suggestions,
                "hashtags": recommended_hashtags,
                "virality_score": virality,
                "historical_match_score": historical_match,
                "vocabulary_summary": vocabulary_summary,
                "vocabulary_score": vocabulary_score,
                "Suggestions": virality_suggestions,
                "trending_tags": trending_tags,
                "image_metrics": image_score,
                "view_predictions": view_predictions
            }
        else:
            total_time = round(time.time() - start_time, 3)
            print(f"[image-analysis] Missing platform identifiers | Total: {total_time}s")
            return JSONResponse(
                status_code=400,
                content={"status": False, "error": "Either channel_id (YouTube) or instagram_username (Instagram) must be provided", "total_time_seconds": total_time}
            )

    except Exception as e:
        total_time = round(time.time() - start_time, 3)
        print(f"[image-analysis] Exception: {str(e)} | Total: {total_time}s")
        return JSONResponse(
            status_code=500,
            content={"status": False, "error": f"Internal Server Error: {str(e)}", "total_time_seconds": total_time}
        )

@app.post("/youtube-video-analysis")
def analyze_youtube_videoid(
    payload: dict,
    current_user: int = Depends(get_current_user),
    api_log: None = Depends(log_api_usage)
):
    start_time = time.time()
    try:
        from utils.youtube_video_analysis import calculate_single_video_performance, extract_video_id_from_url
        from utils.comment_analysis import rule_based_sentiment, clean_text, analyze_sentiment_batch
        
        def print_time(label, t0):
            print(f"{label}: {round(time.time() - t0, 2)}s")

        def get_top_liked_comments(video_id, limit=50):
            YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
            if not YOUTUBE_API_KEY:
                print("YouTube API key missing")
                return []

            url = f"https://www.googleapis.com/youtube/v3/commentThreads"
            params = {
                "part": "snippet",
                "videoId": video_id,
                "maxResults": limit,
                "order": "relevance",
                "key": YOUTUBE_API_KEY
            }

            t0 = time.time()
            try:
                resp = requests.get(url, params=params, timeout=10)
                print_time("YouTube comments fetch time", t0)
                if resp.status_code != 200:
                    print(f"YouTube API error {resp.status_code}: {resp.text}")
                    return []

                data = resp.json()
                comments = []
                for item in data.get("items", []):
                    snippet = item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
                    text = snippet.get("textDisplay", "")
                    if text:
                        comments.append({
                            "text": text,
                            "likeCount": snippet.get("likeCount", 0)
                        })
                comments = sorted(comments, key=lambda x: x["likeCount"], reverse=True)
                return comments[:limit]
            except Exception as e:
                print(f"Error fetching comments: {e}")
                return []

        def analyze_comment_sentiment(comment_texts):
            if not comment_texts:
                return {"positive": 0, "negative": 0, "neutral": 0, "total": 0}

            t0 = time.time()
            total = len(comment_texts)
            sentiments = {"positive": [], "negative": [], "neutral": []}
            batch_size = 10

            to_gpt = []
            for text in comment_texts:
                cleaned = clean_text(text)
                result = rule_based_sentiment(cleaned)
                if result:
                    sentiments[result["sentiment"]].append(result)
                else:
                    to_gpt.append(cleaned)

            for i in range(0, len(to_gpt), batch_size):
                batch = to_gpt[i:i + batch_size]
                try:
                    gpt_results = analyze_sentiment_batch(batch)
                    for r in gpt_results:
                        if isinstance(r, dict) and "sentiment" in r:
                            sentiments[r["sentiment"]].append(r)
                except Exception as e:
                    print(f"Error in GPT sentiment batch: {e}")
                    for text in batch:
                        sentiments["neutral"].append({
                            "text": text, "sentiment": "neutral", "polarity": 0, "subjectivity": 0
                        })

            print_time("Sentiment analysis time", t0)
            total = len(comment_texts)
            return {
                "positive": round((len(sentiments["positive"]) / total) * 100, 2),
                "negative": round((len(sentiments["negative"]) / total) * 100, 2),
                "neutral": round((len(sentiments["neutral"]) / total) * 100, 2),
                "total": total
            }

        t1 = time.time()
        video_url = payload.get("video_url")
        if not video_url or not isinstance(video_url, str):
            raise HTTPException(status_code=400, detail="Valid video_url is required")
        video_id = extract_video_id_from_url(video_url.strip())
        if not video_id:
            raise HTTPException(status_code=400, detail="Could not extract video ID")
        print_time("Video ID extraction", t1)

        t2 = time.time()
        video_details = get_video_details([video_id])
        print_time("YouTube video details fetch", t2)
        if not video_details:
            raise HTTPException(status_code=404, detail="Video not found")

        video_data = video_details[0]
        guest_name = extract_guest_name_from_video(video_data) or video_data.get("title", "Unknown Guest")

        t3 = time.time()
        performance = calculate_single_video_performance(video_data, guest_name)
        print_time("Performance calculation", t3)

        comment_analysis = {"positive": 0, "negative": 0, "neutral": 0, "total": 0} 
        t4 = time.time()
        comments = get_top_liked_comments(video_id)
        print_time("Top comment fetch", t4)

        if comments:
            comment_texts = [c["text"] for c in comments if "text" in c]
            if comment_texts:
                comment_analysis = analyze_comment_sentiment(comment_texts)
        else:
            print("No comments found")

        performance["comment_analysis"] = comment_analysis
        performance["status"] = True

        print_time("Total API runtime", start_time)
        return performance

    except Exception as e:
        print(f"Error: {e}")
        print_time("Failed API total time", start_time)
        return {"status": False, "error": str(e)}


@app.get("/connect-instagram")
async def connect_instagram_business(user_id: int):
    
    if not FACEBOOK_CLIENT_ID or not FACEBOOK_CLIENT_ID.isdigit():
        return {
            "auth_url": None,
            "success": False,
            "error": "Invalid or missing FACEBOOK_CLIENT_ID. Please check your environment variables."
        }
    state = f"{secrets.token_urlsafe(16)}:{user_id}"
    scope = "instagram_basic,instagram_manage_insights,pages_show_list,business_management"
    auth_url = (
        "https://www.facebook.com/v19.0/dialog/oauth?"
        + urllib.parse.urlencode({
            "client_id": FACEBOOK_CLIENT_ID,
            "redirect_uri": FACEBOOK_REDIRECT_URI,
            "scope": scope,
            "response_type": "code",
            "auth_type": "rerequest",
            "state": state
        })
    )
    return {
        "auth_url": auth_url,
        "status": True
    }

@app.get("/oauth2callback/instagram")
async def instagram_oauth_callback(code: str = None, state: str = None, error: str = None):
    if error:
        log.error(f"OAuth error received: {error}")
        return RedirectResponse(url="https://buildos-fe.perimattic.dev/dashboard?error=oauth_error")

    try:
        if not all([FACEBOOK_CLIENT_ID, FACEBOOK_CLIENT_SECRET, FACEBOOK_REDIRECT_URI]):
            log.error("Missing Instagram OAuth credentials")
            return RedirectResponse(url="https://buildos-fe.perimattic.dev/dashboard?error=oauth_config_error")

        user_id = None
        if state:
            try:
                _, user_id = state.split(":", 1)
                user_id = int(user_id)
            except Exception:
                user_id = None

        token_response = requests.get(
            "https://graph.facebook.com/v19.0/oauth/access_token",
            params={
                "client_id": FACEBOOK_CLIENT_ID,
                "client_secret": FACEBOOK_CLIENT_SECRET,
                "redirect_uri": FACEBOOK_REDIRECT_URI,
                "code": code
            }
        )
        if token_response.status_code != 200:
            log.error(f"Token exchange failed: {token_response.text}")
            return RedirectResponse(url="https://buildos-fe.perimattic.dev/dashboard?error=token_error")

        short_lived_token = token_response.json().get("access_token")
        log.info(f"Short-lived token obtained: {short_lived_token[:20]}...")

        long_lived_response = requests.get(
            "https://graph.facebook.com/v19.0/oauth/access_token",
            params={
                "grant_type": "fb_exchange_token",
                "client_id": FACEBOOK_CLIENT_ID,
                "client_secret": FACEBOOK_CLIENT_SECRET,
                "fb_exchange_token": short_lived_token
            }
        )
        if long_lived_response.status_code != 200:
            log.error(f"Failed to get long-lived token: {long_lived_response.text}")
            return RedirectResponse(url="https://buildos-fe.perimattic.dev/dashboard?error=long_lived_token_error")

        long_lived_tokens = long_lived_response.json()
        access_token = long_lived_tokens.get("access_token")
        expires_in = long_lived_tokens.get("expires_in", 5184000)
        token_expires_at = datetime.utcnow() + timedelta(seconds=expires_in)

        try:
            debug_token = requests.get(
                "https://graph.facebook.com/debug_token",
                params={
                    "input_token": access_token,
                    "access_token": f"{FACEBOOK_CLIENT_ID}|{FACEBOOK_CLIENT_SECRET}"
                }
            )
            token_data = debug_token.json().get("data", {})
            scopes = token_data.get("scopes", [])
            log.info(f"Token scopes: {scopes}")
            log.info(f"Token is valid: {token_data.get('is_valid')}")
            log.info(f"Token user_id: {token_data.get('user_id')}")
            log.info(f"Token app_id: {token_data.get('app_id')}")
            
            required_scopes = {'instagram_basic', 'pages_show_list'}
            has_required = required_scopes.issubset(set(scopes))
            log.info(f"Has required scopes: {has_required}")
            
            if not has_required:
                log.error(f"Missing required scopes. Have: {scopes}, Need: {required_scopes}")
        except Exception as e:
            log.warning(f"Unable to debug token: {e}")

        instagram_accounts = []

        try:
            pages_response = requests.get(
                "https://graph.facebook.com/v19.0/me/accounts",
                params={
                    "access_token": access_token,
                    "fields": "id,name,access_token,instagram_business_account"
                }
            )
            
            log.info(f"Pages API response status: {pages_response.status_code}")
            
            if pages_response.status_code == 200:
                pages = pages_response.json().get("data", [])
                log.info(f"Found {len(pages)} Facebook pages")

                for page in pages:
                    page_id = page.get("id")
                    page_name = page.get("name", "Unknown Page")
                    page_access_token = page.get("access_token")

                    log.info(f"Processing page: {page_name} (ID: {page_id})")

                    ig_account = page.get("instagram_business_account")
                    
                    if not ig_account:
                        ig_response = requests.get(
                            f"https://graph.facebook.com/v19.0/{page_id}",
                            params={
                                "fields": "instagram_business_account",
                                "access_token": page_access_token or access_token
                            }
                        )

                        if ig_response.status_code == 200:
                            ig_account = ig_response.json().get("instagram_business_account")
                    
                    if not ig_account or not ig_account.get("id"):
                        log.info(f"No Instagram account linked to page {page_name}")
                        continue

                    instagram_id = ig_account["id"]
                    log.info(f"Found Instagram account ID: {instagram_id}")

                    ig_user_response = requests.get(
                        f"https://graph.facebook.com/v19.0/{instagram_id}",
                        params={
                            "fields": "id,username,name,profile_picture_url,followers_count,follows_count,media_count,biography,website",
                            "access_token": page_access_token or access_token
                        }
                    )

                    if ig_user_response.status_code != 200:
                        log.warning(f"Failed IG user lookup for {instagram_id}: {ig_user_response.text}")
                        continue

                    ig_user_data = ig_user_response.json()
                    log.info(f"Instagram account details: @{ig_user_data.get('username')} - {ig_user_data.get('followers_count', 0)} followers")

                    instagram_accounts.append({
                        "instagram_id": instagram_id,
                        "username": ig_user_data.get("username"),
                        "display_name": ig_user_data.get("name") or ig_user_data.get("username"),
                        "profile_picture_url": ig_user_data.get("profile_picture_url"),
                        "followers_count": ig_user_data.get("followers_count", 0),
                        "follows_count": ig_user_data.get("follows_count", 0),
                        "media_count": ig_user_data.get("media_count", 0),
                        "biography": ig_user_data.get("biography"),
                        "website": ig_user_data.get("website"),
                        "page_id": page_id,
                        "page_name": page_name,
                        "page_access_token": page_access_token,
                        "account_type": "business"
                    })
            else:
                log.error(f"Failed to fetch pages: {pages_response.text}")
        except Exception as e:
            log.error(f"Error fetching Instagram Business accounts: {e}", exc_info=True)

        if not instagram_accounts:
            try:
                log.info("Attempting to fetch personal Instagram account via Basic Display API")
                ig_basic_response = requests.get(
                    "https://graph.instagram.com/me",
                    params={
                        "fields": "id,username,account_type,media_count",
                        "access_token": access_token
                    }
                )
                
                log.info(f"Instagram Basic Display API status: {ig_basic_response.status_code}")
                
                if ig_basic_response.status_code == 200:
                    ig_basic_data = ig_basic_response.json()
                    instagram_id = ig_basic_data.get("id")
                    log.info(f"Found personal Instagram account: {ig_basic_data.get('username')}")

                    instagram_accounts.append({
                        "instagram_id": instagram_id,
                        "username": ig_basic_data.get("username"),
                        "display_name": ig_basic_data.get("username"),
                        "profile_picture_url": None,
                        "followers_count": 0,
                        "media_count": ig_basic_data.get("media_count", 0),
                        "biography": None,
                        "page_id": None,
                        "page_name": "Personal Account",
                        "page_access_token": None,
                        "account_type": "personal"
                    })
                else:
                    log.warning(f"Instagram Basic Display API failed: {ig_basic_response.text}")
            except Exception as e:
                log.error(f"Error checking Instagram Basic Display API: {e}", exc_info=True)

        instagram_accounts = list({acc["instagram_id"]: acc for acc in instagram_accounts}.values())

        if not instagram_accounts:
            log.error("No Instagram accounts found after all attempts")
            log.error("Please verify:")
            log.error("1. Instagram account is connected to a Facebook Page")
            log.error("2. OAuth flow includes correct permissions")
            log.error("3. Account is Business or Creator type")
            return RedirectResponse(url="https://buildos-fe.perimattic.dev/dashboard?error=no_instagram_account")

        log.info(f"Successfully found {len(instagram_accounts)} Instagram account(s)")

        if user_id:
            stored_accounts = []
            first_username = None

            for idx, account in enumerate(instagram_accounts):
                log.info(f"Storing account {idx + 1}/{len(instagram_accounts)}: {account['username']}")
                
                result = InstagramDatabase.store_instagram_credentials(
                    user_id=user_id,
                    instagram_id=account["instagram_id"],
                    username=account["username"],
                    display_name=account["display_name"],
                    profile_picture_url=account["profile_picture_url"],
                    followers_count=account["followers_count"],
                    page_id=account["page_id"],
                    page_name=account["page_name"],
                    access_token=access_token,
                    page_access_token=account["page_access_token"],
                    token_expires_at=token_expires_at,
                    is_selected=(idx == 0)
                )

                if result["success"]:
                    stored_accounts.append(account["username"])
                    if not first_username:
                        first_username = account["username"]

                    if account.get("page_access_token") and account.get("page_id"):
                        try:
                            subscribe_resp = subscribe_page_to_instagram(
                                account["page_id"], 
                                account["page_access_token"]
                            )
                            log.info(f"Webhook subscription for {account['username']}: {subscribe_resp}")
                        except Exception as e:
                            log.warning(f"Webhook subscription skipped for {account['username']}: {e}")
                else:
                    log.error(f"Failed storing credentials for {account['username']}: {result.get('error')}")

            if stored_accounts:
                accounts_param = ",".join(stored_accounts)
                log.info(f"Successfully stored {len(stored_accounts)} account(s)")
                return RedirectResponse(
                    url=f"https://buildos-fe.perimattic.dev/dashboard?instagram_accounts={accounts_param}&selected={first_username}"
                )
            else:
                log.error("All account storage operations failed")
                return RedirectResponse(url="https://buildos-fe.perimattic.dev/dashboard?error=storage_failed")

        log.error("Invalid state parameter - no user_id found")
        return RedirectResponse(url="https://buildos-fe.perimattic.dev/dashboard?error=invalid_state")

    except Exception as e:
        log.error(f"Unexpected error in Instagram OAuth callback: {e}", exc_info=True)
        return RedirectResponse(url="https://buildos-fe.perimattic.dev/dashboard?error=unexpected_error")
    
      
@app.delete("/disconnect-instagram")
async def disconnect_instagram(current_user: int = Depends(get_current_user)):
    start_time = time.time()
    try:
        result = InstagramDatabase.delete_instagram_credentials(user_id=current_user)
        duration = round(time.time() - start_time, 2)
        print(f"Instagram disconnect execution time: {duration}s")

        if result.get("success"):
            return {"status": True, "message": "Instagram credentials deleted", "execution_time": f"{duration}s"}
        else:
            return {
                "status": False,
                "error": result.get("error", "Unknown error"),
                "execution_time": f"{duration}s"
            }
    except Exception as e:
        duration = round(time.time() - start_time, 2)
        print(f"Error deleting Instagram credentials: {e}")
        print(f"Execution time before failure: {duration}s")
        return {"status": False, "error": str(e), "execution_time": f"{duration}s"}

@app.get("/instagram/accounts")
async def get_instagram_accounts(current_user: int = Depends(get_current_user)):
    start_time = time.time()
    try:
        t1 = time.time()
        accounts = InstagramDatabase.get_user_instagram_accounts(current_user)
        t2 = time.time()
        print(f"Fetched {len(accounts)} accounts in {round(t2 - t1, 2)}s")

        unique_accounts = {}
        for account in accounts:
            instagram_id = account.get("instagram_id")
            if instagram_id:
                if (
                    instagram_id not in unique_accounts or
                    account.get("created_at", "") > unique_accounts[instagram_id].get("created_at", "")
                ):
                    unique_accounts[instagram_id] = account
        t3 = time.time()
        print(f"Deduplication completed in {round(t3 - t2, 2)}s")

        filtered_accounts = list(unique_accounts.values())

        selected_count = sum(1 for acc in filtered_accounts if acc.get("is_selected"))
        if selected_count > 1:
            found_selected = False
            for account in filtered_accounts:
                if account.get("is_selected") and not found_selected:
                    found_selected = True
                elif account.get("is_selected") and found_selected:
                    account["is_selected"] = False
        elif selected_count == 0 and filtered_accounts:
            filtered_accounts[0]["is_selected"] = True
        t4 = time.time()
        print(f"Selection validation completed in {round(t4 - t3, 2)}s")

        total_duration = round(time.time() - start_time, 2)
        print(f"Total execution time: {total_duration}s")

        return {
            "status": True,
            "accounts": filtered_accounts,
            "total_raw": len(accounts),
            "total_unique": len(filtered_accounts),
            "execution_time": f"{total_duration}s"
        }

    except Exception as e:
        total_duration = round(time.time() - start_time, 2)
        print(f"Error fetching Instagram accounts: {e}")
        print(f"Execution failed after {total_duration}s")
        return {
            "status": False,
            "error": str(e),
            "execution_time": f"{total_duration}s"
        }

@app.post("/instagram/select-account")
async def select_instagram_account(
    username: str = Body(..., embed=True),
    current_user: int = Depends(get_current_user)
):
    start_time = time.time()
    try:
        t1 = time.time()
        result = InstagramDatabase.set_selected_instagram_account(current_user, username)
        t2 = time.time()
        print(f"Account selection DB update took {round(t2 - t1, 2)}s")

        if result["success"]:
            total_duration = round(time.time() - start_time, 2)
            print(f"Instagram account '{username}' selected in {total_duration}s")
            return {
                "status": True,
                "message": f"Selected Instagram account: {username}",
                "selected_username": username,
                "execution_time": f"{total_duration}s"
            }

        total_duration = round(time.time() - start_time, 2)
        print(f"Selection failed: {result.get('error')} (after {total_duration}s)")
        return {
            "status": False,
            "error": result.get("error", "Unknown error"),
            "execution_time": f"{total_duration}s"
        }

    except Exception as e:
        total_duration = round(time.time() - start_time, 2)
        print(f"Error selecting Instagram account: {e}")
        print(f"Execution failed after {total_duration}s")
        return {
            "status": False,
            "error": str(e),
            "execution_time": f"{total_duration}s"
        }

@app.get("/instagram/selected-account")
async def get_selected_instagram_account(current_user: int = Depends(get_current_user)):
    try:
        account = InstagramDatabase.get_selected_instagram_account(current_user)
        if account:
            return {
                "success": True,
                "account": account
            }
        else:
            return {
                "success": False,
                "message": "No Instagram account selected"
            }
    except Exception as e:
        log.error(f"Error fetching selected Instagram account: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch selected Instagram account")

@app.delete("/instagram/remove-account/{username}")
async def remove_instagram_account(
    username: str,
    current_user: int = Depends(get_current_user)
):
    try:
        result = InstagramDatabase.remove_instagram_account(current_user, username)
        if result["success"]:
            return {
                "success": True,
                "message": f"Removed Instagram account: {username}"
            }
        else:
            raise HTTPException(status_code=400, detail=result["error"])
    except HTTPException:
        raise
    except Exception as e:
        log.error(f"Error removing Instagram account: {e}")
        raise HTTPException(status_code=500, detail="Failed to remove Instagram account")

@app.post("/video-virality")
async def video_virality_analysis(
    req: VideoViralityRequest = Depends(VideoViralityRequest.as_form),
    video: UploadFile = File(...),
    current_user: int = Depends(get_current_user),
    log: None = Depends(log_api_usage)
):
    start_time = time.time()
    try:
        from utils.video_analysis import analyze_video, compress_video_if_needed,clean_hashtags
        content = req.content
        channel_id = req.channel_id
        username = req.username
        followers = req.followers or ""
        category_name = req.category
        region_code = req.region_code or "IN"
        max_results = req.max_results or 20
        hashtags_str = req.hashtags or ""

        if not content or not followers:
            return {"status": False, "error": "Content and followers are required fields"}

        t1 = time.time()
        content_bytes = await video.read()
        file_size_mb = len(content_bytes) / (1024 * 1024)
        if file_size_mb > 100:
            return {"status": False, "error": "Video file too large. Maximum size is 100MB."}
        suffix = os.path.splitext(video.filename or "")[-1] or ".mp4"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(content_bytes)
            tmp_path = tmp.name
        print(f"File handling took {round(time.time() - t1, 2)}s")

        try:
            if file_size_mb > 25:
                t2 = time.time()
                tmp_path = compress_video_if_needed(tmp_path, max_size_mb=25)
                print(f"Compression took {round(time.time() - t2, 2)}s")

            if isinstance(hashtags_str, list):
                hashtags_str = ",".join([str(h) for h in hashtags_str if h])

            if channel_id and channel_id.strip():
                t3 = time.time()
                trending_titles, trending_tags = get_youtube_trends(region_code=region_code, category_name=category_name, max_results=max_results)
                print(f"YouTube trending fetch took {round(time.time() - t3, 2)}s")

                if hashtags_str:
                    trending_tags.extend([f"#{tag.lstrip('#')}" for tag in hashtags_str.split(",") if tag.strip()])
                trending_tags = list(dict.fromkeys(trending_tags))
                trending_context = ", ".join(trending_titles)
                suggestions = suggest_content(followers, category_name, trending_context)

                t4 = time.time()
                get_hashtags = get_hashtag_recommendations(channel_id, category_name, trending_titles, trending_tags)
                print(f"Hashtag recommendation took {round(time.time() - t4, 2)}s")

                hashtags = list({tag.lower() for tag in get_hashtags.get("hashtags", []) if tag})[:20]
                hashtags = clean_hashtags(hashtags)

                t5 = time.time()
                video_result = analyze_video(tmp_path)
                print(f"Video analysis took {round(time.time() - t5, 2)}s")

                video_score = float(video_result.get("virality_score", 0.0))
                video_transcript = video_result.get("transcript", "")
                vocab = get_vocab_suggestion(content, video_result, video_transcript)
                combined_text = content + " " + " ".join(f"#{tag}" for tag in hashtags)

                t6 = time.time()
                text_scores = get_virality_score(combined_text, channel_id, trending_titles[:20])
                print(f"Virality scoring took {round(time.time() - t6, 2)}s")

                content_virality = float(text_scores.get("virality_score", 0.0))
                historical_match_score = float(text_scores.get("historical_match_score", 0.0))
                final_virality = round(0.7 * video_score + 0.3 * content_virality, 2)

                t7 = time.time()
                from utils.Virality_Predictor import predict_potential_views
                view_predictions = predict_potential_views(
                    virality_score=final_virality,
                    followers=int(followers),
                    platform="youtube",
                    category=category_name
                )
                print(f"View prediction took {round(time.time() - t7, 2)}s")

                total_time = round(time.time() - start_time, 2)
                print(f"Total execution time: {total_time}s")

                return {
                    "status": True,
                    "platform": "youtube",
                    "video_score": video_score,
                    "content_score": content_virality,
                    "historical_match_score": historical_match_score,
                    "virality_score": final_virality,
                    "content": suggestions,
                    "hashtags": hashtags,
                    "vocabulary_summary": vocab.get("vocabulary_summary"),
                    "vocabulary_score": vocab.get("vocabulary_score"),
                    "Suggestions": vocab.get("Suggestions"),
                    "enhanced_script": vocab.get("enhanced_script"),
                    "transcript": video_transcript,
                    "file_size_mb": round(file_size_mb, 2),
                    "view_predictions": view_predictions,
                    "execution_time": f"{total_time}s"
                }

            elif username and username.strip():
                t3 = time.time()
                from utils.instagram_virality import get_instagram_trends, get_instagram_hashtag_recommendations, suggest_instagram_content
                trending_titles, trending_tags = get_instagram_trends(username, max_results=max_results)
                print(f"Instagram trending fetch took {round(time.time() - t3, 2)}s")

                user_tags = []
                if hashtags_str:
                    user_tags = [t.lstrip("#").strip().lower() for t in re.split(r"[,\s]+", hashtags_str) if t and t.strip()]
                    if user_tags:
                        trending_tags.extend([f"#{t}" for t in user_tags])
                trending_tags = list(dict.fromkeys(trending_tags))
                trending_context = ", ".join(trending_titles)
                suggestions = suggest_instagram_content(followers, trending_context)
                print(f"Instagram content suggestion took {round(time.time() - t3, 2)}s")

                t4 = time.time()
                get_hashtags = get_instagram_hashtag_recommendations(username, trending_titles, trending_tags)
                print(f"Hashtag recommendation took {round(time.time() - t4, 2)}s")

                hashtags = list({tag.lower() for tag in get_hashtags.get("hashtags", []) if tag})[:20]
                hashtags = clean_hashtags(hashtags)

                t5 = time.time()
                video_result = analyze_video(tmp_path)
                print(f"Video analysis took {round(time.time() - t5, 2)}s")

                video_score = float(video_result.get("virality_score", 0.0))
                video_transcript = video_result.get("transcript", "")
                vocab = get_vocab_suggestion(content, video_result, video_transcript)
                combined_text = content + " " + " ".join(f"#{tag}" for tag in hashtags)

                t6 = time.time()
                text_scores = get_virality_score(combined_text, username, trending_titles[:20])
                print(f"Virality scoring took {round(time.time() - t6, 2)}s")

                content_virality = float(text_scores.get("virality_score", 0.0))
                historical_match_score = float(text_scores.get("historical_match_score", 0.0))
                final_virality = round(0.7 * video_score + 0.3 * content_virality, 2)

                t7 = time.time()
                from utils.Virality_Predictor import predict_potential_views
                view_predictions = predict_potential_views(
                    virality_score=final_virality,
                    followers=int(followers),
                    platform="instagram",
                    category=category_name
                )
                print(f"View prediction took {round(time.time() - t7, 2)}s")

                total_time = round(time.time() - start_time, 2)
                print(f"Total execution time: {total_time}s")

                return {
                    "status": True,
                    "platform": "instagram",
                    "video_score": video_score,
                    "content_score": content_virality,
                    "historical_match_score": historical_match_score,
                    "virality_score": final_virality,
                    "content": suggestions,
                    "hashtags": hashtags,
                    "vocabulary_summary": vocab.get("vocabulary_summary"),
                    "vocabulary_score": vocab.get("vocabulary_score"),
                    "Suggestions": vocab.get("Suggestions"),
                    "enhanced_script": vocab.get("enhanced_script"),
                    "transcript": video_transcript,
                    "file_size_mb": round(file_size_mb, 2),
                    "view_predictions": view_predictions,
                    "execution_time": f"{total_time}s"
                }

            else:
                return {"status": False, "error": "Either channel_id or username must be provided."}

        finally:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
                compressed_path = str(Path(tmp_path).with_suffix(f"_compressed{Path(tmp_path).suffix}"))
                if os.path.exists(compressed_path):
                    os.remove(compressed_path)
            except Exception:
                pass

    except Exception as e:
        total_time = round(time.time() - start_time, 2)
        print(f"Error: {e}")
        print(f"Execution failed after {total_time}s")
        return {"status": False, "error": str(e), "execution_time": f"{total_time}s"}

@app.post("/collaboration-suggestions")
def collab_api(payload: dict,
    current_user: int = Depends(get_current_user),
    log: None = Depends(log_api_usage)):
    start_time = time.time()
    try:
        t1 = time.time()
        channel_id = payload.get("channel_id")
        category_name = ""
        country = payload.get("country", "India")
        subscribers = 0
        print(f"Input extraction took {round(time.time() - t1, 2)}s")

        if channel_id:
            t2 = time.time()
            channel_data = YouTubeDatabase.channel_data(channel_id)
            print(f"Database fetch took {round(time.time() - t2, 2)}s")

            subscribers = YouTubeDatabase.get_subscriber_count(channel_id)
            category_id = None
            if channel_data and isinstance(channel_data, dict):
                category_id = channel_data.get("category")

            if not category_id:
                videos = channel_data.get("videos", []) if channel_data else []
                if videos and isinstance(videos, list):
                    first_video = videos[0]
                    category_id = (
                        first_video.get("category_id")
                        or first_video.get("category")
                        or first_video.get("category_name")
                    )

            if category_id:
                category_name = YOUTUBE_CATEGORY_MAP.get(str(category_id))

        if not category_name:
            total_time = round(time.time() - start_time, 2)
            print(f"Failed after {total_time}s - no category found")
            return {"status": False, "error": "No categories provided or inferred", "execution_time": f"{total_time}s"}

        t3 = time.time()
        collaborations = get_collaboration_suggestions(category=category_name, subscribers=subscribers,country=country)
        print(f"Collaboration fetch took {round(time.time() - t3, 2)}s")

        if not collaborations:
            total_time = round(time.time() - start_time, 2)
            print(f"Failed after {total_time}s - no collaborations found")
            return {"status": False, "error": "No collaboration suggestions found", "execution_time": f"{total_time}s"}

        total_time = round(time.time() - start_time, 2)
        print(f"Total execution time: {total_time}s")

        return {
            "status": True,
            "category": category_name,
            "collaborations": collaborations,
            "execution_time": f"{total_time}s"
        }

    except Exception as e:
        total_time = round(time.time() - start_time, 2)
        print(f"Error: {e}")
        print(f"Execution failed after {total_time}s")
        return {"status": False, "error": str(e), "execution_time": f"{total_time}s"}

@app.post("/category-collaboration-suggestions")
def collab_by_category_api(
    payload: dict,
    current_user: int = Depends(get_current_user),
    log: None = Depends(log_api_usage)
):
    start_time = time.time()
    try:
        t1 = time.time()
        category_name = payload.get("category")
        country = payload.get("country", "India")

        print(f"Input extraction took {round(time.time() - t1, 2)}s")

        if not category_name:
            total_time = round(time.time() - start_time, 2)
            print(f"Failed after {total_time}s - category missing in request")
            return {
                "status": False,
                "error": "Missing 'category' in request payload",
                "execution_time": f"{total_time}s"
            }

        category_name = category_name.strip().title()
        print(f"Using user_id: {current_user}")
        
        followers = InstagramDatabase.get_latest_followers_count(current_user)
        t2 = time.time()
        collaborations = get_collaboration_suggestions(category_name, subscribers=followers, country=country)
        print(f"Collaboration fetch took {round(time.time() - t2, 2)}s")

        if not collaborations:
            total_time = round(time.time() - start_time, 2)
            print(f"No collaborations found for category: {category_name}")
            return {
                "status": False,
                "error": f"No collaboration suggestions found for category '{category_name}'",
                "execution_time": f"{total_time}s"
            }

        total_time = round(time.time() - start_time, 2)
        print(f"Total execution time: {total_time}s")

        return {
            "status": True,
            "category": category_name,
            "collaborations": collaborations,
            "execution_time": f"{total_time}s"
        }

    except Exception as e:
        total_time = round(time.time() - start_time, 2)
        print(f"Error: {e}")
        print(f"Execution failed after {total_time}s")
        return {
            "status": False,
            "error": str(e),
            "execution_time": f"{total_time}s"
        }
        
@app.post("/collaboration-by-query")
def collab_by_query_api(
    payload: dict,
    current_user: int = Depends(get_current_user),
    log: None = Depends(log_api_usage)
):
    start_time = time.time()
    try:
        from utils.collaboration import search_collaboration_by_query
        t1 = time.time()
        query = payload.get("query")

        print(f"Input extraction took {round(time.time() - t1, 2)}s")

        if not query:
            total_time = round(time.time() - start_time, 2)
            print(f"Failed after {total_time}s - query missing in request")
            return {
                "status": False,
                "error": "Missing 'query' in request payload",
                "execution_time": f"{total_time}s"
            }

        query = query.strip().title()
        print(f"Using user_id: {current_user}")
        
        t2 = time.time()
        collaborations = search_collaboration_by_query(query)
        print(f"Collaboration fetch took {round(time.time() - t2, 2)}s")

        if not collaborations:
            total_time = round(time.time() - start_time, 2)
            print(f"No collaborations found for query: {query}")
            return {
                "status": False,
                "error": f"No collaboration suggestions found for query '{query}'",
                "execution_time": f"{total_time}s"
            }

        total_time = round(time.time() - start_time, 2)
        print(f"Total execution time: {total_time}s")

        return {
            "status": True,
            "query": query,
            "collaborations": collaborations,
            "execution_time": f"{total_time}s"
        }

    except Exception as e:
        total_time = round(time.time() - start_time, 2)
        print(f"Error: {e}")
        print(f"Execution failed after {total_time}s")
        return {
            "status": False,
            "error": str(e),
            "execution_time": f"{total_time}s"
        }


@app.post("/instagram-data")
async def get_instagram_data(request: InstagramDataRequest, current_user: int = Depends(get_current_user)):
    start_time = time.time()
    try:
        t1 = time.time()
        user_id = request.user_id or current_user
        if not user_id:
            total_time = round(time.time() - start_time, 2)
            print(f"Validation failed after {total_time}s")
            return {"status": False, "error": "user_id is required", "execution_time": f"{total_time}s"}
        print(f"User validation took {round(time.time() - t1, 2)}s")

        t2 = time.time()
        data = fetch_and_store_instagram_data(user_id)
        print(f"Data fetch/store took {round(time.time() - t2, 2)}s")

        if not data:
            total_time = round(time.time() - start_time, 2)
            print(f"No data found after {total_time}s")
            return {"status": False, "error": "Instagram data not found or failed to fetch/store", "execution_time": f"{total_time}s"}

        total_time = round(time.time() - start_time, 2)
        print(f"Total execution time: {total_time}s")

        return {
            "status": True,
            "profile_data": data.get("profile_data", {}),
            "media_data": data.get("media_data", []),
            "execution_time": f"{total_time}s"
        }

    except Exception as e:
        total_time = round(time.time() - start_time, 2)
        print(f"Error: {e}")
        print(f"Execution failed after {total_time}s")
        return {"status": False, "error": str(e), "execution_time": f"{total_time}s"}
    
    
@app.post("/podcast-results")
def get_podcast_results(payload: dict, current_user: int = Depends(get_current_user)):
    start_time = time.time()
    try:
        t1 = time.time()
        channel_id = payload.get("channel_id")
        if not channel_id:
            print(f"Validation failed after {round(time.time() - t1, 2)}s")
            raise HTTPException(status_code=400, detail="channel_id is required")

        t2 = time.time()
        YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
        if not YOUTUBE_API_KEY:
            print(f"Missing API key check took {round(time.time() - t2, 2)}s")
            raise HTTPException(status_code=500, detail="Missing YOUTUBE_API_KEY")

        t3 = time.time()
        podcast_playlists = list_podcast_playlists(channel_id)
        print(f"Fetched playlists in {round(time.time() - t3, 2)}s")

        if not podcast_playlists:
            total_time = round(time.time() - start_time, 2)
            print(f"No playlists found after {total_time}s")
            return {"success": True, "data": {"podcast_playlists": [], "episodes": []}, "execution_time": f"{total_time}s"}

        t4 = time.time()
        all_episodes = []
        for pl in podcast_playlists:
            playlist_id = pl.get("id")
            if not playlist_id:
                continue
            episodes = list_episode_video_ids(playlist_id)
            if isinstance(episodes, list):
                all_episodes.extend(episodes)
        print(f"Fetched all episodes in {round(time.time() - t4, 2)}s")

        t5 = time.time()
        all_episodes = sorted(all_episodes, key=lambda ep: ep.get("publishedAt") or "", reverse=True)[:150]
        all_video_ids = [ep["videoId"] for ep in all_episodes]
        print(f"Sorted and extracted video IDs in {round(time.time() - t5, 2)}s")

        t6 = time.time()
        detailed_episodes = get_video_details(all_video_ids) if all_video_ids else []
        detailed_episodes = add_rank_and_virality_to_episodes(detailed_episodes)
        print(f"Fetched and ranked episode details in {round(time.time() - t6, 2)}s")

        t7 = time.time()
        sentiment_scores, previous_sentiment_scores = analyze_sentiment_for_episodes(detailed_episodes)
        print(f"Sentiment analysis completed in {round(time.time() - t7, 2)}s")

        t8 = time.time()
        top_guests = []
        top_guests_info = []
        for ep in detailed_episodes:
            try:
                if ep.get("rank", 100) <= 10:
                    guest = extract_guest_name_from_video(ep)
                    if guest:
                        ep["guest"] = guest
                        top_guests.append(guest)
                        top_guests_info.append({
                            "guest_name": guest,
                            "videoId": ep.get("videoId"),
                            "title": ep.get("title"),
                            "caption": ep.get("caption")
                        })
            except Exception:
                continue
        print(f"Guest extraction completed in {round(time.time() - t8, 2)}s")

        t9 = time.time()
        suggested_guests = suggest_guests_by_niche(top_guests_info) if top_guests_info else []
        print(f"Guest suggestion generation took {round(time.time() - t9, 2)}s")

        total_time = round(time.time() - start_time, 2)
        print(f"Total execution time: {total_time}s")

        return {
            "status": True,
            "data": {
                "podcast_playlists": podcast_playlists,
                "episodes": detailed_episodes,
                "sentiment_scores": sentiment_scores,
                "previous_sentiment_scores": previous_sentiment_scores,
                "top_guests": top_guests,
                "suggested_guests": suggested_guests
            },
            "execution_time": f"{total_time}s"
        }
    except Exception as e:
        total_time = round(time.time() - start_time, 2)
        print(f"Error: {e}")
        print(f"Execution failed after {total_time}s")
        return {
            "status": False,
            "error": str(e),
            "execution_time": f"{total_time}s"
        }

@app.post("/guest-performance")
def guest_performance(payload: dict,
    current_user: int = Depends(get_current_user),
    log: None = Depends(log_api_usage)):
    try:
        guest_name = payload.get("guest_name")
        niche = payload.get("niche", None)
        if not guest_name:
            raise HTTPException(status_code=400, detail="guest_name is required")

        def get_top_comments(video_id, limit=50):
            YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
            if not YOUTUBE_API_KEY:
                log.warning("No YouTube API key found")
                return []
            
            url = (
                f"https://www.googleapis.com/youtube/v3/commentThreads"
                f"?part=snippet&videoId={video_id}&maxResults={limit}&order=relevance&key={YOUTUBE_API_KEY}"
            )
            
            try:
                resp = requests.get(url, timeout=10)
                if resp.status_code != 200:
                    log.error(f"YouTube API error: {resp.status_code} - {resp.text}")
                    return []
                    
                data = resp.json()
                comments = []
                
                for item in data.get("items", []):
                    snippet = item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
                    comment_text = snippet.get("textDisplay", "")
                    if comment_text:
                        comments.append({
                            "text": comment_text,
                            "likeCount": snippet.get("likeCount", 0)
                        })
                
                comments = sorted(comments, key=lambda x: x["likeCount"], reverse=True)
                return comments[:limit]
                
            except Exception as e:
                log.error(f"Error fetching comments: {e}")
                return []

        def analyze_comments_sentiment(comments):
            from utils.comment_analysis import rule_based_sentiment, clean_text
            
            if not comments:
                return {
                    "positive": 0,
                    "negative": 0,
                    "neutral": 0,
                    "total": 0
                }
            
            total = len(comments)
            sentiment_results = {'positive': 0, 'negative': 0, 'neutral': 0}
            
            for comment in comments:
                cleaned = clean_text(comment["text"])
                result = rule_based_sentiment(cleaned)
                if result:
                    sentiment_results[result['sentiment']] += 1
                else:
                    sentiment_results['neutral'] += 1
             
            return {
                "positive":  round((sentiment_results['positive'] / total) * 100, 2) if total > 0 else 0,
                "negative": round((sentiment_results['negative'] / total) * 100, 2) if total > 0 else 0,
                "neutral": round((sentiment_results['neutral'] / total) * 100, 2) if total > 0 else 0,
                "total": total
            }

        video_ids = search_guest_episodes(guest_name, max_results=10)
        stats = fetch_video_stats(video_ids)
        performance = calculate_guest_performance(stats, guest_name)

        all_video_comments = []
        video_sentiments = {}
        
        for video in performance.get("videos", []):
            video_id = video.get("videoId")
            if video_id:
                comments = get_top_comments(video_id)
                if comments:
                    video_sentiments[video_id] = analyze_comments_sentiment(comments)
                    all_video_comments.extend(comments)
                    video["comments_sentiment"] = video_sentiments[video_id]

        overall_sentiment = analyze_comments_sentiment(all_video_comments)
        performance["overall_comments_sentiment"] = overall_sentiment

        video_details = get_video_details(video_ids) if video_ids else []
        desc_map = {v.get("videoId"): v.get("description", "") for v in video_details}
        all_questions = []
        trending_topics = []
        for v in performance.get("videos", []):
            video_id = v.get("videoId")
            description = desc_map.get(video_id, "")
            questions = []
            if description:
                questions += fetch_guest_questions(description)
            v["questions"] = questions
            all_questions.extend(questions)
            if description:
                from utils.podcast_questions import YouTubeTopicsExtractor
                extractor = YouTubeTopicsExtractor()
                topics = extractor.extract_topics(description)
                trending_topics.extend(topics)

        if not niche:
            niche = get_guest_niche(guest_name=guest_name)

        suggested_questions = get_suggested_questions(guest_name, niche)

        return {
            "status": True,
            "guest": guest_name,
            "performance": performance,
            "suggested_questions": suggested_questions,
            "niche": niche
        }

    except Exception as e:
        return {
            "status": False,
            "error": str(e)
        }
@app.post("/peak-time-instagram")
def peak_time_instagram(request: PeakTimeInstagram,
    current_user: int = Depends(get_current_user),
    ):
    try:
        if not request.username or not request.username.strip():
            raise HTTPException(status_code=400, detail="Instagram username is required")
        instagram_username = request.username
        result = get_best_instagram_posting_times(instagram_username)
        
        return {
            "status": True,
            "analysis": result
        }
    
    except Exception as e:
        return {
            "status": False,
            "error": str(e)
        }

@app.post("/instagram-videos")
def instagram_videos_with_follower_gain(request: PeakTimeInstagram,
    page: int = Query(1, ge=1, ),
    page_size: int = Query(10, ge=1, le=50),
    current_user: int = Depends(get_current_user),
    ):
    try:
        if not request.username or not request.username.strip():
            raise HTTPException(status_code=400, detail="Instagram username is required")
        username = request.username
        result = get_paginated_instagram_posts(username=username, page=page, page_size=page_size)
        if not result or not result.get("videos"):
            raise HTTPException(status_code=404, detail="No posts found for this Instagram user.")
        return {
            "status": True,
            "Videos": result
        }
    except Exception as e:
        return {
            "status": False,
            "error": str(e)
        }

@app.get("/webhook/instagram")
async def verify_webhook(request: Request):
    params = request.query_params
    log.info(f"Webhook verification request: {params}")
   
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")
    
    if mode == "subscribe" and token == INSTAGRAM_VERIFY_TOKEN:
        log.info("Webhook verified successfully!")
        return Response(content=challenge, media_type="text/plain")

    log.warning(f"Webhook verification failed. Mode: {mode}, Token match: {token == INSTAGRAM_VERIFY_TOKEN}")
    return Response(status_code=403)


@app.post("/webhook/instagram")
async def instagram_webhook(request: Request):
    try:
        body = await request.json()
        log.info(f"Instagram Webhook Payload: {body}")

        object_type = body.get("object")
        log.info(f"Webhook object type: {object_type}")

        for entry in body.get("entry", []):
            ig_user_id = entry.get("id")
            time = entry.get("time")
            changes = entry.get("changes", [])
            
            log.info(f"Processing entry for ig_user_id={ig_user_id}, changes count={len(changes)}")

            for change in changes:
                field = change.get("field")
                value = change.get("value")
                
                log.info(f"Change detected - Field: {field}, Value: {value}")
                
                if field in ["feed", "media"]:
                    try:
                        creds = InstagramDatabase.get_instagram_credentials_by_ig_id(ig_user_id)
                        if creds:
                            user_id = creds.get("user_id")
                            log.info(f"Found credentials for user_id={user_id}")
                            
                            fetch_and_store_instagram_data(user_id)
                            log.info(f"Successfully synced Instagram data for user_id={user_id}, ig_id={ig_user_id}")
                        else:
                            log.warning(f"No credentials found for ig_user_id={ig_user_id}")
                            
                    except Exception as e:
                        log.error(f"Error handling Instagram webhook for ig_user_id={ig_user_id}: {e}", exc_info=True)
                else:
                    log.info(f"Ignoring field: {field}")

        return {"status": "received"}

    except Exception as e:
        log.error(f"Webhook error: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}


def subscribe_instagram_to_webhooks(instagram_business_account_id: str, page_access_token: str):
  
    url = f"https://graph.facebook.com/v19.0/{instagram_business_account_id}/subscribed_apps"
    
    params = {
        "subscribed_fields": "feed,comments,mentions,media",
        "access_token": page_access_token
    }
    
    log.info(f"Subscribing Instagram account {instagram_business_account_id} to webhooks...")
    resp = requests.post(url, data=params)
    
    try:
        result = resp.json()
        log.info(f"Subscription response: {result}")
        return result
    except Exception as e:
        log.error(f"Error parsing subscription response: {e}")
        return {"error": "invalid_response", "text": resp.text, "status_code": resp.status_code}


def get_instagram_business_account_id(page_id: str, page_access_token: str):
   
    url = f"https://graph.facebook.com/v19.0/{page_id}"
    params = {
        "fields": "instagram_business_account",
        "access_token": page_access_token
    }
    
    resp = requests.get(url, params=params)
    data = resp.json()
    
    if "instagram_business_account" in data:
        ig_account_id = data["instagram_business_account"]["id"]
        log.info(f"Found Instagram Business Account ID: {ig_account_id}")
        return ig_account_id
    else:
        log.error(f"No Instagram Business Account linked to page {page_id}")
        return None

@app.post("/youtube/competitor-analysis")
async def youtube_competitor_analysis(request: CompetitorAnalysisRequest,
    current_user: int = Depends(get_current_user),
    log: None = Depends(log_api_usage)):
    try:
        from utils.competitor_analysis import YouTubeCompetitorAnalyzer
        analyzer = YouTubeCompetitorAnalyzer()
        result = await analyzer.analyze_competitors(request)
        
        if not result.get('status'):
            raise HTTPException(status_code=400, detail=result.get('error', 'Analysis failed'))
        
        return result
        
    except Exception as e:
        print(f"API error: {str(e)}")
        return {"status": False, "error": str(e)}


@app.post("/competitor-data")
def upsert_competitor_data_endpoint(data: CompetitorDataIn,
    current_user: int = Depends(get_current_user),
    ):
    try:
        result = upsert_competitor_data(data.channel_id, data.competitors)
        return result
    except Exception as e:
        return {"status": False, "message": str(e)}

@app.get("/competitor-data/{channel_id}")
def get_competitor_data_endpoint(channel_id: str,
    current_user: int = Depends(get_current_user),
    ):
    try:
        result = get_competitor_data(channel_id)
        if not result:
            raise HTTPException(status_code=404, detail="Competitor data not found")
        return result
    except HTTPException:
        return {"status": False, "message": "Competitor data not found"}

@app.delete("/disconnect-youtube")
async def disconnect_youtube(current_user: int = Depends(get_current_user)):
    try:
        token_data = YouTubeDatabase.get_oauth_tokens(current_user)
        channel_id = token_data.get("channel_id") if token_data else None
        cred_result = YouTubeDatabase.delete_oauth_tokens(current_user)
        if channel_id:
            data_result = YouTubeDatabase.delete_channel_data(channel_id)
        else:
            data_result = {"success": False, "error": "No channel_id found for user"}
        return {
            "status": cred_result.get("success", False) and data_result.get("success", False),
            "message": "YouTube credentials and channel data deleted" if cred_result.get("success", False) and data_result.get("success", False) else f"Error: {cred_result.get('error', '')} {data_result.get('error', '')}",
            "channel_id": channel_id
        }
    except Exception as e:
        log.error(f"Error deleting YouTube credentials/data: {e}")
        return{
            "status": False,
            "message": f"Error deleting YouTube credentials/data: {e}"
        }


@app.post("/shorten-link")
async def shorten_link_api(payload: dict, current_user: int = Depends(get_current_user),
    log: None = Depends(log_api_usage)):
    try:
        url = payload.get("url")
        if not url or not isinstance(url, str) or not url.startswith(("http://", "https://")):
            raise HTTPException(status_code=400, detail="Invalid URL")
        link_id = uuid.uuid4().hex[:8]
        short_url = f"{os.getenv('SHORT_BASE_URL', 'http://localhost:8000')}/link/{link_id}"
        insert_short_link(current_user, url, link_id)
        return {"status": True, "short_url": short_url, "link_id": link_id}
    except:
        return {"status": False, "error": "Failed to shorten link"}

@app.get("/link/{link_id}")
async def redirect_short_link(link_id: str, request: Request):
    try:
        from utils.app_opener import get_city_country
        link = get_short_link(link_id)
        if not link:
            raise HTTPException(status_code=404, detail="Short link not found")
        user_agent_str = request.headers.get("user-agent", "")
        x_forwarded_for = request.headers.get("x-forwarded-for")
        if x_forwarded_for:
            ip = x_forwarded_for.split(",")[0].strip()
        else:
            ip = request.client.host if request.client else ""
        ua = parse_user_agent(user_agent_str)
        if ua.is_bot:
            return RedirectResponse(url=link["original_url"])
        if ua.is_mobile:
            device_type = "mobile"
        elif ua.is_tablet:
            device_type = "tablet"
        elif ua.is_pc:
            device_type = "desktop"
        else:
            ua_str = user_agent_str.lower()
            if any(tv_kw in ua_str for tv_kw in ["smart-tv", "smarttv", "smart tv", "whaletv", "appletv", "googletv", "hbbtv", "netcast", "viera", "aquos", "dtv", "roku", "firetv", "androidtv", "tizen", "webos", "tv", "television"]):
                device_type = "tv"
            else:
                device_type = "unknown"

        if device_type in ["mobile", "tablet"]:
            location = get_city_country(ip)
        else:
            location = "Unknown"

        referer = request.headers.get("referer", None)
        ref_host = None
        if referer:
            try:
                ref_host = urlparse(referer).netloc
            except Exception:
                ref_host = referer
        print(ref_host)
        insert_link_click(
            link_id,
            ip,
            user_agent_str,
            device_type,
            location,
            ref_host
        )
        return RedirectResponse(url=link["original_url"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {e}")

@app.get("/short-link/analytics/{link_id}")
async def short_link_analytics(
    link_id: str,
    current_user: int = Depends(get_current_user),
    date: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    log: None = Depends(log_api_usage)
):
    try:
        from datetime import datetime, timedelta, timezone
        import pytz

        IST = pytz.timezone("Asia/Kolkata")

        link = get_short_link(link_id)
        if not link:
            raise HTTPException(status_code=404, detail="Short link not found")
        if link.get("user_id") != current_user:
            raise HTTPException(status_code=403, detail="Not authorized to view this link's analytics")
        
        clicks = get_link_clicks(link_id)
        
        filter_start_date = None
        filter_end_date = None
        
        if start_date and end_date:
            try:
                filter_start_date = datetime.strptime(start_date, "%Y-%m-%d").date()
                filter_end_date = datetime.strptime(end_date, "%Y-%m-%d").date()
                if filter_start_date > filter_end_date:
                    raise HTTPException(status_code=400, detail="Start date must be before end date")
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")
        elif date:
            try:
                filter_start_date = filter_end_date = datetime.strptime(date, "%Y-%m-%d").date()
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")

        now_ist = datetime.now(IST)
        
        if filter_end_date:
            if filter_start_date == filter_end_date:
                day_start = IST.localize(datetime.combine(filter_end_date, datetime.min.time()))
                hour_labels = [(day_start + timedelta(hours=i)).strftime("%Y-%m-%d %H:00") for i in range(24)]
            else:
                day_start = IST.localize(datetime.combine(filter_end_date, datetime.min.time()))
                hour_labels = [(day_start + timedelta(hours=i)).strftime("%Y-%m-%d %H:00") for i in range(24)]
        else:
            hour_buckets = [(now_ist - timedelta(hours=i)).replace(minute=0, second=0, microsecond=0) for i in range(23, -1, -1)]
            hour_labels = [dt.strftime("%Y-%m-%d %H:00") for dt in hour_buckets]
        
        hour_clicks = {label: 0 for label in hour_labels}

        if filter_start_date and filter_end_date:
            days_diff = (filter_end_date - filter_start_date).days + 1
            day_buckets = [filter_start_date + timedelta(days=i) for i in range(days_diff)]
            day_labels = [dt.strftime("%Y-%m-%d") for dt in day_buckets]
            day_clicks = {label: 0 for label in day_labels}
        else:
            day_buckets = [(now_ist - timedelta(days=i)).replace(hour=0, minute=0, second=0, microsecond=0) for i in range(9, -1, -1)]
            day_labels = [dt.strftime("%Y-%m-%d") for dt in day_buckets]
        
        day_clicks = {label: 0 for label in day_labels}

        device_counts = defaultdict(int)
        locations = defaultdict(int)
        referrers = defaultdict(int)
        city_counts = defaultdict(int)
        state_counts = defaultdict(int)
        country_counts = defaultdict(int)

        total_clicks = 0
        
        for click in clicks:
            ts = click.get("timestamp")
            click_time_ist = None
            if ts:
                try:
                    if isinstance(ts, str):
                        if "T" in ts:
                            click_time_utc = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)
                        else:
                            click_time_utc = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
                    else:
                        click_time_utc = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
                    click_time_ist = click_time_utc.astimezone(IST)
                except Exception:
                    continue

            include_click = True
            if filter_start_date and filter_end_date and click_time_ist:
                click_date = click_time_ist.date()
                if not (filter_start_date <= click_date <= filter_end_date):
                    include_click = False
            
            if not include_click:
                continue
                
            total_clicks += 1

            if click_time_ist:
                day_label = click_time_ist.strftime("%Y-%m-%d")
                if day_label in day_clicks:
                    day_clicks[day_label] += 1

            if click_time_ist:
                hour_label = click_time_ist.replace(minute=0, second=0, microsecond=0).strftime("%Y-%m-%d %H:00")
                if hour_label in hour_clicks:
                    hour_clicks[hour_label] += 1

            device_type = click.get("device_type", "unknown")
            device_type_norm = device_type.lower()
            if device_type_norm in ["desktop", "pc"]:
                device_counts["Desktop"] += 1
            elif device_type_norm in ["mobile", "phone"]:
                device_counts["Mobile"] += 1
            elif device_type_norm in ["tablet"]:
                device_counts["Tablet"] += 1
            elif device_type_norm in ["tv", "whaletv", "smart tv", "smart-tv", "smarttv", "appletv", "googletv", "hbbtv", "netcast", "viera", "aquos", "dtv", "roku", "firetv", "androidtv", "tizen", "webos", "tv", "television"]:
                device_counts["TV"] += 1
            else:
                device_counts["Unknown"] += 1

            location_full = click.get("location", "unknown")
            city = state = country = None
            if location_full and location_full != "unknown":
                parts = [p.strip() for p in location_full.split(",") if p.strip()]
                if len(parts) == 3:
                    city, state, country = parts
                elif len(parts) == 2:
                    city, country = parts
                elif len(parts) == 1:
                    country = parts[0]
            if city:
                city_counts[city] += 1
            if state:
                state_counts[state] += 1
            if country:
                country_counts[country] += 1

            user_agent = click.get("user_agent", "")
            app_name = None
            if user_agent:
                ua_lower = user_agent.lower()
                if "instagram" in ua_lower:
                    app_name = "Instagram"
                elif "linkedin" in ua_lower:
                    app_name = "LinkedIn"
                elif "facebook" in ua_lower:
                    app_name = "Facebook"
                elif "twitter" in ua_lower:
                    app_name = "Twitter"
                elif "reddit" in ua_lower:
                    app_name = "Reddit"
                elif "telegram" in ua_lower:
                    app_name = "Telegram"
                elif "mail" in ua_lower:
                    app_name = "Email"
                elif "safari" in ua_lower or "chrome" in ua_lower or "firefox" in ua_lower or "edge" in ua_lower:
                    app_name = "Direct"
                else:
                    app_name = "Other"
            else:
                app_name = "Other"

            referrers[app_name] += 1

        all_device_types = ["Desktop", "TV", "Tablet", "Mobile", "Unknown"]
        device_type_counts = {dt: device_counts.get(dt, 0) for dt in all_device_types}

        daily_clicks_response = [{"date": label, "clicks": day_clicks[label]} for label in day_labels]

        standard_referrers = [
            "Direct", "Instagram", "LinkedIn", "Facebook", "Twitter",
            "Reddit", "Telegram", "Email", "Other"
        ]
        referrers_out = {k: referrers.get(k, 0) for k in standard_referrers}

        response_data = {
            "status": True,
            "link_id": link_id,
            "original_url": link["original_url"],
            "total_clicks": total_clicks,
            "device_type_counts": device_type_counts,
            "city_counts": dict(city_counts),
            "state_counts": dict(state_counts),
            "country_counts": dict(country_counts),
            "referrers": referrers_out,
            "hourly_clicks": hour_clicks,
            "daily_clicks_ten_days": daily_clicks_response
        }

        if filter_start_date and filter_end_date:
            if filter_start_date == filter_end_date:
                response_data["date"] = filter_start_date.strftime("%Y-%m-%d")
            else:
                response_data["start_date"] = filter_start_date.strftime("%Y-%m-%d")
                response_data["end_date"] = filter_end_date.strftime("%Y-%m-%d")
        else:
            response_data["date"] = None

        return response_data
    except:
        return {"status": False, "error": "Failed to retrieve analytics"}


@app.get("/analytics/all")
async def short_link_analytics_all(
    current_user: int = Depends(get_current_user),
    log: None = Depends(log_api_usage),
    date: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
):
    try:
        from datetime import datetime, timedelta, timezone
        import pytz

        IST = pytz.timezone("Asia/Kolkata")
        
        with engine.connect() as conn:
            links_result = conn.execute(
                text("SELECT id, original_url, short_code, created_at FROM short_links WHERE user_id = :user_id"),
                {"user_id": current_user}
            )
            links = links_result.mappings().all()

        if not links:
            return {"links": [], "summary": {}}

        device_types = ["Desktop", "TV", "Tablet", "Mobile", "Unknown"]
        ref_keys = [
            "Direct", "Instagram", "LinkedIn", "Facebook", "Twitter",
            "Reddit", "Telegram", "Email", "Other"
        ]
        device_type_counts = {dt: 0 for dt in device_types}
        locations = defaultdict(int)
        referrers = {k: 0 for k in ref_keys}
        city_counts = defaultdict(int)
        state_counts = defaultdict(int)
        country_counts = defaultdict(int)
        hour_clicks = {}

        total_clicks = 0

        filter_start_date = None
        filter_end_date = None
        
        if start_date and end_date:
            try:
                filter_start_date = datetime.strptime(start_date, "%Y-%m-%d").date()
                filter_end_date = datetime.strptime(end_date, "%Y-%m-%d").date()
                if filter_start_date > filter_end_date:
                    raise HTTPException(status_code=400, detail="Start date must be before end date")
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")
        elif date:
            try:
                filter_start_date = filter_end_date = datetime.strptime(date, "%Y-%m-%d").date()
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")

        now_ist = datetime.now(IST)
        
        if filter_end_date:
            if filter_start_date == filter_end_date:
                day_start = IST.localize(datetime.combine(filter_end_date, datetime.min.time()))
                hour_labels = [(day_start + timedelta(hours=i)).strftime("%Y-%m-%d %H:00") for i in range(24)]
            else:
                day_start = IST.localize(datetime.combine(filter_end_date, datetime.min.time()))
                hour_labels = [(day_start + timedelta(hours=i)).strftime("%Y-%m-%d %H:00") for i in range(24)]
        else:
            hour_buckets = [(now_ist - timedelta(hours=i)).replace(minute=0, second=0, microsecond=0) for i in range(23, -1, -1)]
            hour_labels = [dt.strftime("%Y-%m-%d %H:00") for dt in hour_buckets]
        
        hour_clicks = {label: 0 for label in hour_labels}

        if filter_start_date and filter_end_date:
            days_diff = (filter_end_date - filter_start_date).days + 1
            day_buckets = [filter_start_date + timedelta(days=i) for i in range(days_diff)]
            day_labels = [dt.strftime("%Y-%m-%d") for dt in day_buckets]
            day_clicks = {label: 0 for label in day_labels}
        else:
            day_buckets = [(now_ist - timedelta(days=i)).replace(hour=0, minute=0, second=0, microsecond=0) for i in range(9, -1, -1)]
            day_labels = [dt.strftime("%Y-%m-%d") for dt in day_buckets]
        
        day_clicks = {label: 0 for label in day_labels}

        analytics_list = []
        for link in links:
            link_id = link["short_code"]
            original_url = link["original_url"]
            clicks = get_link_clicks(link_id)
            
            link_total_clicks = 0
            link_device_counts = defaultdict(int)
            link_locations = defaultdict(int)
            link_referrers = defaultdict(int)
            link_hour_clicks = {label: 0 for label in hour_labels}
            link_day_clicks = {label: 0 for label in day_labels}

            for click in clicks:
                ts = click.get("timestamp")
                click_time_ist = None
                if ts:
                    try:
                        if isinstance(ts, str):
                            if "T" in ts:
                                click_time_utc = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)
                            else:
                                click_time_utc = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
                        else:
                            click_time_utc = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
                        click_time_ist = click_time_utc.astimezone(IST)
                    except Exception:
                        continue

                include_click = True
                if filter_start_date and filter_end_date and click_time_ist:
                    click_date = click_time_ist.date()
                    if not (filter_start_date <= click_date <= filter_end_date):
                        include_click = False
                
                if not include_click:
                    continue

                link_total_clicks += 1
                total_clicks += 1

                if click_time_ist:
                    day_label = click_time_ist.strftime("%Y-%m-%d")
                    if day_label in day_clicks:
                        day_clicks[day_label] += 1
                        link_day_clicks[day_label] += 1

                if click_time_ist:
                    hour_label = click_time_ist.replace(minute=0, second=0, microsecond=0).strftime("%Y-%m-%d %H:00")
                    if hour_label in hour_clicks:
                        hour_clicks[hour_label] += 1
                        link_hour_clicks[hour_label] += 1

                device_type = click.get("device_type", "unknown")
                device_type_norm = device_type.lower()
                if device_type_norm in ["desktop", "pc"]:
                    link_device_counts["Desktop"] += 1
                    device_type_counts["Desktop"] += 1
                elif device_type_norm in ["mobile", "phone"]:
                    link_device_counts["Mobile"] += 1
                    device_type_counts["Mobile"] += 1
                elif device_type_norm in ["tablet"]:
                    link_device_counts["Tablet"] += 1
                    device_type_counts["Tablet"] += 1
                elif device_type_norm in ["tv", "whaletv", "smart tv", "smart-tv", "smarttv", "appletv", "googletv", "hbbtv", "netcast", "viera", "aquos", "dtv", "roku", "firetv", "androidtv", "tizen", "webos", "television"]:
                    link_device_counts["TV"] += 1
                    device_type_counts["TV"] += 1
                else:
                    link_device_counts["Unknown"] += 1
                    device_type_counts["Unknown"] += 1

                location_full = click.get("location", "unknown")
                city = state = country = None
                if location_full and location_full != "unknown":
                    parts = [p.strip() for p in location_full.split(",") if p.strip()]
                    if len(parts) == 3:
                        city, state, country = parts
                    elif len(parts) == 2:
                        city, country = parts
                    elif len(parts) == 1:
                        country = parts[0]
                if city:
                    city_counts[city] += 1
                if state:
                    state_counts[state] += 1
                if country:
                    country_counts[country] += 1

                user_agent = click.get("user_agent", "")
                app_name = None
                if user_agent:
                    ua_lower = user_agent.lower()
                    if "instagram" in ua_lower:
                        app_name = "Instagram"
                    elif "linkedin" in ua_lower:
                        app_name = "LinkedIn"
                    elif "facebook" in ua_lower:
                        app_name = "Facebook"
                    elif "twitter" in ua_lower:
                        app_name = "Twitter"
                    elif "reddit" in ua_lower:
                        app_name = "Reddit"
                    elif "telegram" in ua_lower:
                        app_name = "Telegram"
                    elif "mail" in ua_lower:
                        app_name = "Email"
                    elif "safari" in ua_lower or "chrome" in ua_lower or "firefox" in ua_lower or "edge" in ua_lower:
                        app_name = "Direct"
                    else:
                        app_name = "Other"
                else:
                    app_name = "Other"
                
                link_referrers[app_name] += 1
                if app_name in referrers:
                    referrers[app_name] += 1
                else:
                    referrers["Other"] += 1

            link_device_type_counts = {dt: link_device_counts.get(dt, 0) for dt in device_types}
            link_referrers_out = {k: link_referrers.get(k, 0) for k in ref_keys}

            analytics_list.append({
                "link_id": link_id,
                "original_url": original_url,
                "total_clicks": link_total_clicks,
                "device_type_counts": link_device_type_counts,
                "locations": dict(link_locations),
                "referrers": link_referrers_out,
                "hourly_clicks": link_hour_clicks,
                "daily_clicks_ten_days": link_day_clicks
            })

        daily_clicks_last_10d = [{"date": label, "clicks": day_clicks[label]} for label in day_labels]

        summary = {
            "total_clicks": total_clicks,
            "device_type_counts": device_type_counts,
            "city_counts": dict(city_counts),
            "state_counts": dict(state_counts),
            "country_counts": dict(country_counts),
            "referrers": referrers,
            "hourly_clicks": hour_clicks,
            "daily_clicks_ten_days": daily_clicks_last_10d
        }

        if filter_start_date and filter_end_date:
            if filter_start_date == filter_end_date:
                summary["date"] = filter_start_date.strftime("%Y-%m-%d")
            else:
                summary["start_date"] = filter_start_date.strftime("%Y-%m-%d")
                summary["end_date"] = filter_end_date.strftime("%Y-%m-%d")
        else:
            summary["date"] = None

        return {"status": True, "summary": summary}
    except:
        return {"status": False, "error": "Failed to retrieve analytics"}

@app.get("/short-link/user-stats")
async def short_link_user_stats(
    current_user: int = Depends(get_current_user),
    sort: Optional[str] = "recent"
):
    try:
        from datetime import datetime, timedelta
        import calendar
        
        with engine.connect() as conn:
            links_result = conn.execute(
                text("SELECT id, original_url, short_code, created_at FROM short_links WHERE user_id = :user_id"),
                {"user_id": current_user}
            )
            links = links_result.mappings().all()

            now = datetime.now()
            current_month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            
            if current_month_start.month == 1:
                prev_month_start = current_month_start.replace(year=current_month_start.year - 1, month=12)
            else:
                prev_month_start = current_month_start.replace(month=current_month_start.month - 1)
            
            prev_month_days = calendar.monthrange(prev_month_start.year, prev_month_start.month)[1]
            prev_month_end = prev_month_start.replace(day=prev_month_days, hour=23, minute=59, second=59)

            current_month_result = conn.execute(
                text("""
                    SELECT COUNT(*) as click_count 
                    FROM short_link_clicks slc 
                    JOIN short_links sl ON slc.short_code = sl.short_code 
                    WHERE sl.user_id = :user_id AND slc.timestamp >= :start_date
                """),
                {"user_id": current_user, "start_date": current_month_start}
            ).mappings().first()
            current_month_clicks = current_month_result["click_count"] or 0
            
            prev_month_result = conn.execute(
                text("""
                    SELECT COUNT(*) as click_count 
                    FROM short_link_clicks slc 
                    JOIN short_links sl ON slc.short_code = sl.short_code 
                    WHERE sl.user_id = :user_id AND slc.timestamp >= :start_date AND slc.timestamp <= :end_date
                """),
                {"user_id": current_user, "start_date": prev_month_start, "end_date": prev_month_end}
            ).mappings().first()
            prev_month_clicks = prev_month_result["click_count"] or 0

            current_month_links = conn.execute(
                text("SELECT COUNT(*) as link_count FROM short_links WHERE user_id = :user_id AND created_at >= :start_date"),
                {"user_id": current_user, "start_date": current_month_start}
            ).mappings().first()["link_count"] or 0

            prev_month_links = conn.execute(
                text("SELECT COUNT(*) as link_count FROM short_links WHERE user_id = :user_id AND created_at >= :start_date AND created_at <= :end_date"),
                {"user_id": current_user, "start_date": prev_month_start, "end_date": prev_month_end}
            ).mappings().first()["link_count"] or 0

            link_stats = []
            total_clicks = 0
            
            for link in links:
                clicks_result = conn.execute(
                    text("SELECT COUNT(*) as click_count, MAX(timestamp) as last_click FROM short_link_clicks WHERE short_code = :short_code"),
                    {"short_code": link["short_code"]}
                ).mappings().first()
                click_count = clicks_result["click_count"] or 0
                last_click = clicks_result["last_click"]
                total_clicks += click_count
                
                link_stats.append({
                    "short_link": f"{os.getenv('SHORT_BASE_URL', 'http://localhost:8000')}/link/{link['short_code']}",
                    "original_link": link["original_url"],
                    "clicks": click_count,
                    "created_at": link["created_at"],
                    "last_click": last_click
                })

            clicks_increment = current_month_clicks - prev_month_clicks
            links_increment = current_month_links - prev_month_links

            if sort == "recent":
                link_stats.sort(key=lambda x: x["created_at"], reverse=True)
            elif sort == "oldest":
                link_stats.sort(key=lambda x: x["created_at"])
            elif sort == "most_clicked":
                link_stats.sort(key=lambda x: x["clicks"], reverse=True)

            return {
                "status": True,
                "total_links": len(links),
                "total_clicks": total_clicks,
                "clicks_increment": clicks_increment,
                "links_increment": links_increment,
                "comparison_period": {
                    "current_month": current_month_start.strftime("%Y-%m"),
                    "previous_month": prev_month_start.strftime("%Y-%m")
                },
                "links": link_stats
            }
    except:
        return {"status": False, "error": "Failed to retrieve user stats"}

    
@app.delete("/delete-link/{link_id}")
async def delete_short_link(
    link_id: str,
    current_user: int = Depends(get_current_user)
):
    try:
        with engine.connect() as conn:
            link_result = conn.execute(
                text("SELECT user_id, original_url FROM short_links WHERE short_code = :short_code"),
                {"short_code": link_id}
            ).mappings().first()
            
            if not link_result:
                raise HTTPException(status_code=404, detail="Short link not found")
            
            if link_result["user_id"] != current_user:
                raise HTTPException(status_code=403, detail="Not authorized to delete this link")
            
            conn.execute(
                text("DELETE FROM short_link_clicks WHERE short_code = :short_code"),
                {"short_code": link_id}
            )
            
            result = conn.execute(
                text("DELETE FROM short_links WHERE short_code = :short_code"),
                {"short_code": link_id}
            )
            
            conn.commit()
            
            return {
                "status": True,
                "message": "Short link deleted successfully",
                "deleted_link": {
                    "link_id": link_id,
                    "original_url": link_result["original_url"]
                }
            }
            
    except HTTPException:
        raise
    except Exception as e:
        raise {"status": False, "error": f"Failed to delete link: {e}"}


@app.put("/users/phone-number")
async def update_phone_number(
    phone_data: UpdatePhoneNumber,
    current_user: int = Depends(get_current_user),
    
):
    try:
        phone_number = phone_data.phone_number.strip()
        
        if not phone_number:
            raise HTTPException(status_code=400, detail="Phone number cannot be empty")
        
        import re
        if not re.match(r'^[\+]?[0-9\s\-\(\)]{7,14}$', phone_number):
            raise HTTPException(status_code=400, detail="Invalid phone number format")
        
        users = execute_query(
            "SELECT id, name, email FROM users WHERE id = :user_id",
            {"user_id": current_user}
        )
        
        if not users:
            raise HTTPException(status_code=404, detail="User not found")
        
        execute_query(
            "UPDATE users SET phone_number = :phone_number WHERE id = :user_id",
            {"phone_number": phone_number, "user_id": current_user}
        )
        
        return {
            "status": True,
            "message": "Phone number updated successfully",
            "phone_number": phone_number
        }
        
    except Exception as e:
        return {"status": False, "error": f"Internal server error: {e}"}

@app.get("/users/phone-number")
async def get_phone_number(current_user: int = Depends(get_current_user)):
    try:
        users = execute_query(
            "SELECT phone_number FROM users WHERE id = :user_id",
            {"user_id": current_user}
        )
        
        if not users:
            raise HTTPException(status_code=404, detail="User not found")
        
        user = users[0]
        phone_number = user.get('phone_number')
        
        return {
            "status": True,
            "phone_number": phone_number,
            "has_phone": phone_number is not None and phone_number.strip() != ""
        }
        
    except Exception as e:
        return {
            "status": False,
            "error": f"Failed to retrieve user phone number: {e}"
        }

@app.delete("/users/phone-number")
async def remove_phone_number(current_user: int = Depends(get_current_user)):
    try:
        users = execute_query(
            "SELECT id FROM users WHERE id = :user_id",
            {"user_id": current_user}
        )
        
        if not users:
            raise HTTPException(status_code=404, detail="User not found")
        
        execute_query(
            "UPDATE users SET phone_number = NULL WHERE id = :user_id",
            {"user_id": current_user}
        )
        
        return {
            "status": True,
            "message": "Phone number removed successfully"
        }
        
    except Exception as e:
        return {
            "status": False,
            "error": f"Failed to remove phone number: {e}"
        }

@app.post("/bugs/report")
async def report_bug(
    title: str = Form(...),
    description: str = Form(...),
    images: List[UploadFile] = File([]),
    current_user: int = Depends(get_current_user),
    log: None = Depends(log_api_usage)
):
    try:
        if not title or not description:
            raise HTTPException(status_code=400, detail="Title and description are required")
        
        image_data_list = []
        for image in images:
            if image.filename:
                image_bytes = await image.read()
                encoded_str = base64.b64encode(image_bytes).decode("utf-8")
                image_data_list.append({
                    "filename": image.filename,
                    "content_type": image.content_type,
                    "data": encoded_str
                })

        execute_query(
            "INSERT INTO bugs (user_id, title, description, created_at, image_paths) VALUES (:user_id, :title, :description, NOW(), :image_paths)",
            {
                "user_id": current_user,
                "title": title,
                "description": description,
                "image_paths": json.dumps(image_data_list)
            }
        )
        return {
            "status": True,
            "message": "Bug report submitted",
            "images": image_data_list
        }
    except Exception as e:
        return {
            "status": False,
            "error": f"Failed to submit bug report: {e}"
        }

@app.get("/bugs/list")
async def list_user_bugs(
    current_user: int = Depends(get_current_user),
    
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
):
    try:
        query = "SELECT id, title, description, bug_status, image_paths, created_at FROM bugs WHERE user_id = :user_id"
        params = {"user_id": current_user}
        if start_date and end_date:
            try:
                start_dt = datetime.strptime(start_date, "%Y-%m-%d")
                end_dt = datetime.strptime(end_date, "%Y-%m-%d")
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")
            
            query += " AND created_at >= :start_date AND created_at <= :end_date"
            params["start_date"] = start_date
            params["end_date"] = end_date + " 23:59:59"
        query += " LIMIT 100"
        bugs = execute_query(query, params)
        return {
            "status": True,
            "bugs": bugs
        }
    except Exception as e:
        return {
            "status": False,
            "error": f"Failed to fetch bugs: {e}"
        }


@app.post("/users/change-password-auth")
async def change_password_auth(
    payload: ChangePasswordAuthRequest,

    current_user: int = Depends(get_current_user)
):
    try:
        new_password = getattr(payload, "new_password", None)
        confirm_password = getattr(payload, "confirm_password", None)
        if not new_password or not confirm_password:
            raise HTTPException(status_code=400, detail="Both new_password and confirm_password are required")
        if new_password != confirm_password:
            raise HTTPException(status_code=400, detail="Passwords do not match")
        users = execute_query(
            "SELECT id FROM users WHERE id = :user_id",
            {"user_id": current_user}
        )
        if not users:
            raise HTTPException(status_code=404, detail="User not found")
        hashed_new_password = hash_password(new_password)
        execute_query(
            "UPDATE users SET password = :password WHERE id = :user_id",
            {"password": hashed_new_password, "user_id": current_user}
        )
        return {
            "status": True,
            "message": "Password changed successfully"
        }
    except Exception as e:
        return {
            "status": False,
            "error": f"Failed to change password: {e}"
        }

@app.post("/log-screen")
async def log_screen_opened(
    body: dict = Body(...),
    current_user: int = Depends(get_current_user)
):
   
    from db.api_tracking import log_user_api_activity
    screen = body.get("screen")
    if not screen:
        return {"status": False, "error": "Missing 'screen' in request body"}
    try:
        result = log_user_api_activity(
            user_id=current_user,
            screen=screen
        )
        return {
            "status": result.get("success", False),
            "message": result.get("message", "Logged" if result.get("success") else result.get("error", "Failed"))
        }
    except Exception as e:
        return {
            "status": False,
            "error": str(e)
        }

@app.get("/user/notifications/{user_id}")
async def get_user_notifications(
    current_user: int = Depends(get_current_user),
    limit : int = 20,
    offset: int = 0
):
    try:
        notifications = get_notifications(current_user, limit=limit, offset=offset)
        return {
            "status": True,
            "notifications": notifications
        }
    except Exception as e:
        return {
            "status": False,
            "error": f"Failed to fetch notifications: {e}"
        }

@app.post("/user/notifications/mark-read")
async def mark_notifications_read(
    notification_id: int,
    current_user: int = Depends(get_current_user)
):
    try:
        status = mark_user_notification_as_read(notification_id, current_user)
            
        return {
            "status": status,
            "message": "Notification marked as read"
        }
    except Exception as e:
        return {
            "status": False,
            "error": f"Failed to mark notification as read: {e}"
        }

@app.put("/user/notifications/mark-all-read")
async def mark_all_notifications_read(
    current_user: int = Depends(get_current_user)
):
    try:
        status = mark_all_user_notifications_as_read(current_user)
        return {
            "status": status,
            "message": "All notifications marked as read"
        }
    except Exception as e:
        return {
            "status": False,
            "error": f"Failed to mark all notifications as read: {e}"
        }

@app.post("/youtube/store-credentials")
async def store_youtube_credentials(credentials: YouTubeChannelCredentials):
    try:
        
        headers = {"Authorization": f"Bearer {credentials.access_token}"}
        
        channel_response = requests.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={
                "part": "id,snippet,brandingSettings",
                "mine": "true"
            },
            headers=headers,
            timeout=30
        )
        
        if channel_response.status_code != 200:
            raise HTTPException(
                status_code=400, 
                detail="Invalid access token or failed to fetch channel details"
            )
            
        channel_data = channel_response.json()
        if not channel_data.get("items"):
            raise HTTPException(
                status_code=404,
                detail="No YouTube channel found for this access token"
            )
            
        channel = channel_data["items"][0]
        channel_id = channel["id"]
        snippet = channel["snippet"]
        branding = channel.get("brandingSettings", {})
        
        token_info = requests.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"access_token": credentials.access_token}
        ).json()
        
        expires_in = int(token_info.get("expires_in", 3600))
        token_expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
        
        result = YouTubeDatabase.store_app_oauth_tokens(
            user_id=credentials.user_id,
            channel_id=channel_id,
            access_token=credentials.access_token,
            refresh_token=credentials.refresh_token,
            token_expires_at=token_expires_at,
            banner_url=branding.get("image", {}).get("bannerExternalUrl")
        )
        
        if not result.get("success"):
            raise HTTPException(
                status_code=500,
                detail=result.get("error", "Failed to store credentials")
            )
            
        return {
            "status": True,
            "channel_id": channel_id,
            "channel_name": snippet.get("title"),
            "profile_picture": snippet.get("thumbnails", {}).get("high", {}).get("url"),
            "banner_url": branding.get("image", {}).get("bannerExternalUrl"),
            "token_expires_at": token_expires_at.isoformat()
        }
        
    except Exception as e:
        log.error(f"Error storing YouTube credentials: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/instagram/store-credentials")
async def store_instagram_credentials(payload: dict):
    try:
        access_token = payload.get("access_token")
        user_id = payload.get("user_id")

        if not access_token or not user_id:
            raise HTTPException(status_code=400, detail="access_token and user_id are required")

        FACEBOOK_CLIENT_ID = os.getenv("FACEBOOK_CLIENT_ID")
        FACEBOOK_CLIENT_SECRET = os.getenv("FACEBOOK_CLIENT_SECRET")

        long_lived_token = access_token
        token_expires_at = datetime.utcnow() + timedelta(days=60)

        long_lived_resp = requests.get(
            "https://graph.facebook.com/v19.0/oauth/access_token",
            params={
                "grant_type": "fb_exchange_token",
                "client_id": FACEBOOK_CLIENT_ID,
                "client_secret": FACEBOOK_CLIENT_SECRET,
                "fb_exchange_token": access_token
            }
        )

        if long_lived_resp.status_code == 200:
            data = long_lived_resp.json()
            long_lived_token = data.get("access_token", access_token)
            expires_in = data.get("expires_in", 5184000)
            token_expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
        else:
            log.warning(f"Token exchange skipped, using provided token: {long_lived_resp.text}")

        stored_accounts = []

        pages_resp = requests.get(
            "https://graph.facebook.com/v19.0/me/accounts",
            params={
                "access_token": long_lived_token,
                "fields": "id,name,access_token,instagram_business_account"
            }
        )

        if pages_resp.status_code != 200:
            raise HTTPException(status_code=400, detail=f"Failed to fetch pages: {pages_resp.text}")

        pages = pages_resp.json().get("data", [])
        if not pages:
            raise HTTPException(status_code=400, detail="No connected Facebook Pages found")

        for page in pages:
            try:
                page_id = page.get("id")
                page_name = page.get("name")
                page_access_token = page.get("access_token")
                ig_account = page.get("instagram_business_account")

                if not ig_account:
                    ig_resp = requests.get(
                        f"https://graph.facebook.com/v19.0/{page_id}",
                        params={
                            "fields": "instagram_business_account",
                            "access_token": page_access_token or long_lived_token
                        }
                    )
                    if ig_resp.status_code == 200:
                        ig_account = ig_resp.json().get("instagram_business_account")

                if not ig_account or not ig_account.get("id"):
                    log.info(f"No IG account linked to page {page_name}")
                    continue

                instagram_id = ig_account["id"]

                ig_details_resp = requests.get(
                    f"https://graph.facebook.com/v19.0/{instagram_id}",
                    params={
                        "fields": "id,username,name,profile_picture_url,followers_count,media_count,biography,website",
                        "access_token": page_access_token or long_lived_token
                    }
                )

                if ig_details_resp.status_code != 200:
                    log.warning(f"Failed IG details fetch for {page_name}: {ig_details_resp.text}")
                    continue

                ig_data = ig_details_resp.json()

                result = InstagramDatabase.store_instagram_credentials(
                    user_id=user_id,
                    instagram_id=ig_data.get("id"),
                    username=ig_data.get("username"),
                    display_name=ig_data.get("name") or ig_data.get("username"),
                    profile_picture_url=ig_data.get("profile_picture_url"),
                    followers_count=ig_data.get("followers_count", 0),
                    page_id=page_id,
                    page_name=page_name,
                    access_token=long_lived_token,
                    page_access_token=page_access_token,
                    token_expires_at=token_expires_at,
                    is_selected=(len(stored_accounts) == 0)
                )

                if result.get("success"):
                    stored_accounts.append({
                        "instagram_id": ig_data.get("id"),
                        "username": ig_data.get("username"),
                        "display_name": ig_data.get("name") or ig_data.get("username"),
                        "page_name": page_name,
                        "followers_count": ig_data.get("followers_count", 0),
                        "profile_picture_url": ig_data.get("profile_picture_url")
                    })

            except Exception as sub_e:
                log.error(f"Error processing page {page.get('name')}: {sub_e}", exc_info=True)

        if not stored_accounts:
            log.info("Trying fallback Basic Display API for personal account")
            basic_resp = requests.get(
                "https://graph.instagram.com/me",
                params={
                    "fields": "id,username,account_type,media_count",
                    "access_token": long_lived_token
                }
            )
            if basic_resp.status_code == 200:
                ig_data = basic_resp.json()
                InstagramDatabase.store_instagram_credentials(
                    user_id=user_id,
                    instagram_id=ig_data.get("id"),
                    username=ig_data.get("username"),
                    display_name=ig_data.get("username"),
                    profile_picture_url=None,
                    followers_count=0,
                    page_id=None,
                    page_name="Personal Account",
                    access_token=long_lived_token,
                    page_access_token=None,
                    token_expires_at=token_expires_at,
                    is_selected=True
                )
                stored_accounts.append({
                    "instagram_id": ig_data.get("id"),
                    "username": ig_data.get("username"),
                    "page_name": "Personal Account"
                })

        if not stored_accounts:
            raise HTTPException(status_code=400, detail="No Instagram accounts found or stored")

        return {
            "status": True,
            "message": f"{len(stored_accounts)} Instagram account(s) stored successfully",
            "accounts": stored_accounts
        }

    except Exception as e:
        log.error(f"Error storing Instagram credentials: {e}", exc_info=True)
        return {"status": False, "error": f"Failed to store Instagram credentials: {e}"}


@app.put("/users/device-token")
async def set_device_token(
    device_token: str = Body(..., embed=True),
    current_user: int = Depends(get_current_user)
):
    try:
        if not device_token or not device_token.strip():
            raise HTTPException(status_code=400, detail="Device token is required")
        execute_query(
            "UPDATE users SET device_token = :device_token WHERE id = :user_id",
            {"device_token": device_token.strip(), "user_id": current_user}
        )
        return {"status": True, "message": "Device token updated successfully"}
    except Exception as e:
        return {"status": False, "error": f"Failed to update device token: {e}"}

@app.get("/users/device-token")
async def get_device_token(current_user: int = Depends(get_current_user)):
    try:
        users = execute_query(
            "SELECT device_token FROM users WHERE id = :user_id",
            {"user_id": current_user}
        )
        if not users:
            raise HTTPException(status_code=404, detail="User not found")
        device_token = users[0].get("device_token")
        return {"status": True, "device_token": device_token}
    except Exception as e:
        return {"status": False, "error": f"Failed to fetch device token: {e}"}
   

@app.delete("/delete-account", status_code=status.HTTP_200_OK)
async def delete_user_account(
    current_user = Depends(get_current_user)
):
    try:
        from db.users_db import delete_user
        
        result = delete_user(user_id=current_user)

        if result:
            return {
                "message": "Account deleted successfully",
                "status": True
            }
        else:
            raise HTTPException(status_code=404, detail="User not found")
        

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail="Failed to delete account"
        )

