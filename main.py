from typing import Optional
from fastapi import FastAPI, HTTPException,status,Depends,File,UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
import shutil
import requests
import urllib.parse
import secrets
from fastapi.responses import RedirectResponse,HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from models.models import BrandScoreRequest, YouTubeRequest, UserSignup, UserLogin, ForgotPassword, SocialLogin, VerifyOTP, ChangePassword, UserResponse
from utils.score_calculator import calculate_brand_score,create_default_metrics
from utils.instagram import fetch_instagram_metrics
from utils.youtube import get_youtube_metrics, get_youtube_data, compute_video_analytics
from db.tracker import store_snapshot, get_snapshot
from utils.users import hash_password, verify_password, create_access_token, verify_token,generate_otp, validate_email, send_email_otp, create_response
from db.users_db import execute_query, create_tables
from db.youtube_db import YouTubeDatabase
from datetime import datetime
import logging
import time
import os

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('app.log'),
        logging.StreamHandler()
    ]
)
log = logging.getLogger(__name__)

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    try:
        create_tables()  # Create user tables
        log.info("Database tables initialized successfully")
    except Exception as e:
        log.error(f"Failed to initialize database tables: {e}")
    
    yield
    
    # Shutdown (if needed)
    log.info("Application shutting down")

app = FastAPI(
    title="Brand Analytics API", 
    description="Social media brand scoring system",
    lifespan=lifespan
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

security = HTTPBearer()

CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI")
SCOPE = "https://www.googleapis.com/auth/youtube.readonly https://www.googleapis.com/auth/userinfo.email"
AUTH_BASE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"

uploads_dir = Path("uploads")
uploads_dir.mkdir(exist_ok=True)

app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    user_id = verify_token(token)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid token"
        )
    return user_id

@app.post("/users/signup", response_model=UserResponse, status_code=201)
async def signup(user_data: UserSignup):
    try:
        print('Received signup request:', {'email': user_data.email, 'name': user_data.name})
        
        existing_user = execute_query(
            "SELECT * FROM users WHERE email = :email", 
            {"email": user_data.email}
        )
        print(existing_user)
        
        if existing_user and len(existing_user) > 0:
            raise HTTPException(
                status_code=409,
                detail="Email already exists"
            )
        
        hashed_password = hash_password(user_data.password)
        result = execute_query(
            "INSERT INTO users (name, email, password) VALUES (:name, :email, :password)",
            {"name": user_data.name, "email": user_data.email, "password": hashed_password}
        )
        
        if not result or result.get('affected_rows', 0) == 0:
            raise HTTPException(
                status_code=400,
                detail="User not created"
            )
        
        token = create_access_token(data={"userId": result.get('insert_id')})
        
        return UserResponse(
            message="User created successfully",
            userId=result.get('insert_id'),
            status=True,
            token=token
        )
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in signup: {e}")
        raise HTTPException(
            status_code=500,
            detail="Error creating user"
        )

@app.post("/users/login", response_model=UserResponse)
async def login(user_data: UserLogin):
    try:
        users = execute_query(
            "SELECT * FROM users WHERE email = :email", 
            {"email": user_data.email}
        )
        
        if not users:
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )
        
        user = users[0]
        
        if not verify_password(user_data.password, user['password']):
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )
        
        token = create_access_token(data={"userId": user['id']})
        
        return UserResponse(
            message="Login successful",
            status=True,
            userId=user['id'],
            token=token
        )
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in login: {e}")
        raise HTTPException(
            status_code=500,
            detail="Internal server error"
        )

@app.post("/users/logout", response_model=UserResponse)
async def logout():
    try:
        token = ''
        users = []
        return UserResponse(
            message="Logout successful",
            status=True,
            token=token,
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
        users = execute_query(
            "SELECT * FROM users WHERE email = :email", 
            {"email": email_data.email}
        )
        
        if not users:
            raise HTTPException(
                status_code=401,
                detail="Invalid email"
            )
        
        otp = generate_otp()
        
        update_result = execute_query(
            "UPDATE users SET otp = :otp WHERE email = :email",
            {"otp": otp, "email": email_data.email}
        )
        
        try:
            email_sent = send_email_otp(email_data.email, otp)
            if not email_sent:
                log.warning(f"Failed to send email to {email_data.email}, but OTP generated")
        except Exception as email_error:
            log.error(f"Email sending failed for {email_data.email}: {email_error}")
        
        return UserResponse(
            message="OTP sent successfully you can check your email",
            status=True,
            otp=otp
        )
        
    except HTTPException:
        raise
    except Exception as e:
        log.error(f"Error in forgot password for {email_data.email}: {e}")
        raise HTTPException(
            status_code=500,
            detail="Internal server error"
        )

@app.post("/users/social-login", response_model=UserResponse)
async def social_login(social_data: SocialLogin):
    try:
        users = execute_query(
            "SELECT * FROM users WHERE email = :email", 
            {"email": social_data.email}
        )
        
        if not users:
            raise HTTPException(
                status_code=401,
                detail="Invalid email"
            )
        
        user = users[0]
        
        token = create_access_token(data={"userId": user['id']})
        
        return UserResponse(
            message="Social login successful",
            status=True,
            userId=user['id'],
            token=token
        )
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in social login: {e}")
        raise HTTPException(
            status_code=500,
            detail="Internal server error"
        )


@app.post("/users/verify-otp", response_model=UserResponse)
async def verify_otp(otp_data: VerifyOTP):
    try:
        users = execute_query(
            "SELECT * FROM users WHERE email = :email AND otp = :otp",
            {"email": otp_data.email, "otp": otp_data.otp}
        )
        
        if not users:
            raise HTTPException(
                status_code=401,
                detail="Invalid email or otp"
            )
        
        return UserResponse(
            message="OTP verified successfully",
            status=True
        )
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in verify OTP: {e}")
        raise HTTPException(
            status_code=500,
            detail="Internal server error"
        )

@app.post("/api/users/change-password", response_model=UserResponse)
async def change_password(password_data: ChangePassword):
    try:
        users = execute_query(
            "SELECT * FROM users WHERE email = :email", 
            {"email": password_data.email}
        )
        
        if not users:
            raise HTTPException(
                status_code=401,
                detail="Invalid email"
            )
        
        hashed_password = hash_password(password_data.password)
        
        execute_query(
            "UPDATE users SET password = :password WHERE email = :email",
            {"password": hashed_password, "email": password_data.email}
        )
        
        return UserResponse(
            message="Password changed successfully",
            status=True
        )
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in change password: {e}")
        raise HTTPException(
            status_code=500,
            detail="Internal server error"
        )

@app.post("/api/users/upload")
async def upload_file(
    file: UploadFile = File(...),
    current_user: int = Depends(get_current_user)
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
        print(f"Error uploading file: {e}")
        raise HTTPException(
            status_code=500,
            detail="Error uploading file"
        )

@app.get("/connect-youtube")
async def connect_youtube(user_id: int = Depends(get_current_user)):
    try:
        # Validate environment variables
        if not all([CLIENT_ID, CLIENT_SECRET, REDIRECT_URI]):
            log.error("Missing Google OAuth credentials")
            raise HTTPException(
                status_code=500, 
                detail="OAuth configuration error"
            )
        
        # Generate state parameter for CSRF protection
        state = secrets.token_urlsafe(32)
        
        # Store state in session/database associated with user_id
        # For now, we'll include user_id in state (in production, use proper session management)
        encoded_state = f"{state}:{user_id}"
        
        query_params = {
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT_URI,
            "response_type": "code",
            "scope": SCOPE,
            "access_type": "offline",
            "prompt": "consent",
            "state": encoded_state  # CSRF protection
        }
        auth_url = f"{AUTH_BASE}?{urllib.parse.urlencode(query_params)}"
        
        log.info(f"Generating OAuth URL for user {user_id}")
        return {"auth_url": auth_url, "success": True}
        
    except HTTPException:
        raise
    except Exception as e:
        log.error(f"Error in connect_youtube: {e}")
        raise HTTPException(
            status_code=500,
            detail="Failed to generate authorization URL"
        )

@app.get("/oauth2callback")
async def oauth2callback(code: Optional[str] = None, state: Optional[str] = None, error: Optional[str] = None):
    try:
        if error:
            log.error(f"OAuth error: {error}")
            return HTMLResponse(
                f"<h1>Authorization Error</h1><p>Error: {error}</p>"
                f"<p><a href='/connect-youtube'>Try again</a></p>",
                status_code=400
            )
        
        if not code:
            log.error("No authorization code received")
            return HTMLResponse(
                "<h1>Authorization Error</h1><p>No authorization code received</p>"
                "<p><a href='/connect-youtube'>Try again</a></p>",
                status_code=400
            )
            
        if not state:
            log.error("No state parameter received - possible CSRF attack")
            return HTMLResponse(
                "<h1>Security Error</h1><p>Invalid request</p>",
                status_code=400
            )
        
        try:
            state_token, user_id = state.split(":", 1)
            user_id = int(user_id)
        except ValueError:
            log.error(f"Invalid state parameter: {state}")
            return HTMLResponse(
                "<h1>Security Error</h1><p>Invalid request state</p>",
                status_code=400
            )
        
        token_data = {
            "code": code,
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "redirect_uri": REDIRECT_URI,
            "grant_type": "authorization_code",
        }
        
        token_response = requests.post(TOKEN_URL, data=token_data, timeout=30)
        
        if token_response.status_code != 200:
            log.error(f"Token exchange failed: {token_response.status_code} - {token_response.text}")
            return HTMLResponse(
                "<h1>Authentication Error</h1><p>Failed to exchange authorization code</p>"
                "<p><a href='/connect-youtube'>Try again</a></p>",
                status_code=400
            )
            
        tokens = token_response.json()
        access_token = tokens.get("access_token")
        refresh_token = tokens.get("refresh_token")
        
        if not access_token:
            log.error("No access token received from Google")
            return HTMLResponse(
                "<h1>Authentication Error</h1><p>Invalid token response</p>",
                status_code=400
            )
        headers = {"Authorization": f"Bearer {access_token}"}
        yt_response = requests.get(
            "https://www.googleapis.com/youtube/v3/channels?part=id,snippet&mine=true",
            headers=headers,
            timeout=30
        )
        
        if yt_response.status_code != 200:
            log.error(f"YouTube API error: {yt_response.status_code} - {yt_response.text}")
            return HTMLResponse(
                "<h1>YouTube API Error</h1><p>Failed to fetch channel information</p>"
                f"<p>Status: {yt_response.status_code}</p>",
                status_code=400
            )
        
        yt_data = yt_response.json()
        log.info(f"YouTube API response for user {user_id}: {yt_data}")

        if not yt_data.get("items"):
            return HTMLResponse(
                "<h1>No YouTube Channel Found</h1>"
                "<p>No YouTube channel associated with this Google account</p>"
                "<p>Please make sure you have a YouTube channel and try again</p>"
                "<p><a href='/connect-youtube'>Try again</a></p>",
                status_code=404
            )

        channel = yt_data["items"][0]
        channel_id = channel["id"]
        channel_name = channel["snippet"]["title"]
        
        try:
            storage_success = YouTubeDatabase.store_oauth_tokens(
                user_id=user_id,
                channel_id=channel_id,
                channel_name=channel_name,
                access_token=access_token,
                refresh_token=refresh_token
            )
            
            if storage_success:
                log.info(f"Successfully connected YouTube channel {channel_id} for user {user_id}")
            else:
                log.error(f"Failed to store tokens for user {user_id}")
                
        except Exception as db_error:
            log.error(f"Failed to store tokens for user {user_id}: {db_error}")

        return HTMLResponse(f"""
        <html>
            <head><title>YouTube Connected Successfully</title></head>
            <body>
                <h1>YouTube Channel Connected!</h1>
                <p><strong>Channel Name:</strong> {channel_name}</p>
                <p><strong>Channel ID:</strong> {channel_id}</p>
                <p><strong>User ID:</strong> {user_id}</p>
                <p>You can now close this window and return to the application.</p>
                <script>
                    // Auto-close window after 3 seconds
                    setTimeout(() => window.close(), 3000);
                </script>
            </body>
        </html>
        """)

    except requests.exceptions.Timeout:
        log.error("Request timeout during OAuth callback")
        return HTMLResponse(
            "<h1>Timeout Error</h1><p>Request timed out. Please try again.</p>",
            status_code=408
        )
    except requests.exceptions.RequestException as e:
        log.error(f"Network error during OAuth callback: {e}")
        return HTMLResponse(
            "<h1>Network Error</h1><p>Network error occurred. Please try again.</p>",
            status_code=500
        )
    except Exception as e:
        log.error(f"Unexpected error in oauth2callback: {e}")
        return HTMLResponse(
            "<h1>Server Error</h1><p>An unexpected error occurred. Please try again.</p>",
            status_code=500
        )


@app.get("/youtube-status")
async def get_youtube_status(user_id: int = Depends(get_current_user)):
    try:
        token_data = YouTubeDatabase.get_oauth_tokens(user_id)
        
        if token_data:
            return {
                "connected": True,
                "channel_id": token_data.get("channel_id"),
                "channel_name": token_data.get("channel_name"),
                "connected_at": token_data.get("connected_at")
            }
        else:
            return {
                "connected": False,
                "channel_id": None,
                "channel_name": None,
                "connected_at": None
            }
            
    except Exception as e:
        log.error(f"Error getting YouTube status for user {user_id}: {e}")
        raise HTTPException(
            status_code=500,
            detail="Internal server error"
        )

@app.post("/brand-score")
def calculate_brand_metrics(request: BrandScoreRequest):
    log.info(f"Processing brand score for Instagram: {request.instagram_username}, YouTube: {request.youtube_channel_id}")
    
    try:
        log.info(f"Fetching Instagram data for: {request.instagram_username}")
        instagram_data = fetch_instagram_metrics(request.instagram_username)

        if isinstance(instagram_data, str) or (isinstance(instagram_data, dict) and instagram_data.get('error')):
            log.warning(f"Instagram API error for {request.instagram_username}: {instagram_data}")
            instagram_data = create_default_metrics("instagram")
            log.info(f"Using default Instagram data for {request.instagram_username}")
        
        log.info(f"Fetching YouTube data for: {request.youtube_channel_id}")
        youtube_data = get_youtube_metrics(request.youtube_channel_id)
        
        if isinstance(youtube_data, str) or (isinstance(youtube_data, dict) and youtube_data.get('error')):
            log.warning(f"YouTube API error for {request.youtube_channel_id}: {youtube_data}")
            youtube_data = create_default_metrics("youtube")
            log.info(f"Using default YouTube data for {request.youtube_channel_id}")

        required_instagram_fields = ['followers', 'posts', 'avg_likes', 'avg_comments']
        required_youtube_fields = ['subscribers', 'videos', 'avg_views']
        
        for field in required_instagram_fields:
            if field not in instagram_data or instagram_data[field] is None:
                log.warning(f"Missing Instagram field: {field}, using defaults")
                instagram_data = create_default_metrics("instagram")
                break
                
        for field in required_youtube_fields:
            if field not in youtube_data or youtube_data[field] is None:
                log.warning(f"Missing YouTube field: {field}, using defaults")
                youtube_data = create_default_metrics("youtube")
                break

        try:
            engagement_rate = (
                (instagram_data['avg_likes'] + instagram_data['avg_comments']) / max(instagram_data['followers'], 1)
            ) * 100
        except (KeyError, TypeError, ZeroDivisionError) as e:
            log.error(f"Error calculating engagement rate: {e}")
            engagement_rate = 2.0
            
        try:
            posting_consistency = min(instagram_data['posts'] / 30, 100)  # Normalize to max 100
            content_velocity = min((instagram_data['posts'] + youtube_data['videos']) / 50, 100)  # Normalize to max 100
        except (KeyError, TypeError, ZeroDivisionError) as e:
            log.error(f"Error calculating consistency/velocity: {e}")
            posting_consistency = 30.0
            content_velocity = 25.0
            
        platform_diversity = len(set(request.platforms))

        combined_data = {
            **instagram_data,
            **youtube_data
        }
        
        try:
            now = datetime.utcnow()
            store_snapshot(request.instagram_username, now, combined_data)
            log.info(f"Successfully stored snapshot for {request.instagram_username}")
        except Exception as e:
            log.error(f"Failed to store snapshot for {request.instagram_username}: {e}")

        try:
            progress = get_snapshot(request.instagram_username, weeks_ago=1)
            if progress and 'followers' in progress:
                follower_growth = (instagram_data['followers'] - progress['followers']) / max(progress['followers'], 1)
                weekly_progress = follower_growth * 100
                log.info(f"Calculated weekly progress: {weekly_progress}% for {request.instagram_username}")
            else:
                weekly_progress = 0.0
                log.info(f"No historical data for {request.instagram_username}, setting progress to 0")
        except Exception as e:
            log.error(f"Error calculating progress for {request.instagram_username}: {e}")
            weekly_progress = 0.0

        score_data = {
            'engagement_rate': round(engagement_rate, 2),
            'posting_consistency': round(posting_consistency, 2),
            'follower_growth': round(weekly_progress, 2),
            'platform_diversity': platform_diversity,
            'content_velocity': round(content_velocity, 2),
            'weekly_progress': round(weekly_progress, 2)
        }

        try:
            final_score = calculate_brand_score(score_data)
            log.info(f"Successfully calculated brand score: {final_score} for {request.instagram_username}")
        except Exception as e:
            log.error(f"Error calculating brand score: {e}")
            final_score = 50.0
            
        warnings = []
        if instagram_data.get('error'):
            warnings.append(f"Instagram: {instagram_data['error']}")
        if youtube_data.get('error'):
            warnings.append(f"YouTube: {youtube_data['error']}")

        response = {
            "score": final_score,
            "details": score_data,
            "instagram_data": {
                "followers": instagram_data['followers'],
                "posts": instagram_data['posts'],
                "avg_likes": instagram_data['avg_likes'],
                "avg_comments": instagram_data['avg_comments']
            },
            "youtube_data": {
                "subscribers": youtube_data.get('subscribers', 0),
                "videos": youtube_data.get('videos', 0),
                "avg_views": youtube_data.get('avg_views', 0)
            }
        }
        
        # if warnings:
        #     response["warnings"] = warnings
            
        log.info(f"Successfully processed request for {request.instagram_username}")
        return response

    except Exception as e:
        log.error(f"Unexpected error processing request for {request.instagram_username}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@app.post("/youtube-data")
def fetch_youtube_data(request: YouTubeRequest):
    try:
        if not request.youtube_channel_id or not request.youtube_channel_id.strip():
            raise HTTPException(status_code=400, detail="YouTube channel ID is required")
        
        video_limit = request.video_limit if request.video_limit is not None else 1000
        
        if video_limit < 1:
            video_limit = 50
        
        existing_data = YouTubeDatabase.channel_data(request.youtube_channel_id)
        
        if not request.force_refresh and existing_data:
            try:
                data_timestamp = datetime.fromisoformat(existing_data.get('timestamp', ''))
                time_difference = datetime.utcnow() - data_timestamp
                
                if time_difference.days < 7:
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
                    
                    video_data = existing_data.get('videos', [])

                    video_analytics = compute_video_analytics(video_data)
            
                    
                    return {
                        "success": True,
                        "channel_id": request.youtube_channel_id,
                        "summary": {
                            "channel_name": channel_data.get('channel_name', 'N/A'),
                            "total_subscribers": channel_data.get('subscriber_count', 0),
                            "total_videos": channel_data.get('total_video_count', 0),
                            "total_views": channel_data.get('total_view_count', 0),
                            "videos_analyzed": len(video_data),
                            "playlists_found": existing_data.get('playlists_found', 0)
                        },
                        "video_analytics": video_analytics,
                        "channel_data": channel_data,
                        "video_data": video_data[:video_limit],
                        "playlist_data": [],
                        "metadata": {
                            "fetched_at": existing_data.get('timestamp', ''),
                            "video_limit_used": min(len(video_data), video_limit),
                            "playlists_included": request.include_playlists,
                            "data_source": "database_cache",
                            "cache_age_days": time_difference.days,
                            "api_quota_used": "data from Database"
                        },
                        "database_storage": {
                            "success": True,
                            "analytics_id": existing_data.get('id'),
                            "videos_stored": len(video_data),
                            "video_table": existing_data.get('video_table', ''),
                            "message": f"Using Data data from Database fetched : {time_difference.days} days ago"
                        }
                    }
            except Exception:
                pass
            
        youtube_data = get_youtube_data(
            channel_id=request.youtube_channel_id,
            video_limit=video_limit,
            include_playlists=request.include_playlists
        )
        
        if youtube_data.get('error'):
            error_msg = youtube_data['error'].lower()
            raise HTTPException(status_code=404, detail=f"Error Occured: {error_msg}")
            
        channel_data = youtube_data.get('channel_data', {})
        video_data = youtube_data.get('video_data', [])
        playlist_data = youtube_data.get('playlist_data', [])
        
        video_analytics = compute_video_analytics(video_data)
        
        response = {
            "success": True,
            "channel_id": request.youtube_channel_id,
            "summary": {
                "channel_name": channel_data.get('channel_name', 'N/A'),
                "total_subscribers": channel_data.get('subscriber_count', 0),
                "total_videos": channel_data.get('total_video_count', 0),
                "total_views": channel_data.get('total_view_count', 0),
                "videos_analyzed": len(video_data),
                "playlists_found": len(playlist_data)
            },
            "video_analytics": video_analytics,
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
        
        try:
            storage_result = YouTubeDatabase.insert_youtube_data(response)
            if storage_result["success"]:
                response["database_storage"] = {
                    "success": True,
                    "analytics_id": storage_result["analytics_id"],
                    "videos_stored": storage_result["videos_stored"],
                    "video_table": storage_result["video_table"],
                    "message": f"Stored channel analytics and {storage_result['videos_stored']} videos"
                }
            else:
                response["database_storage"] = {
                    "success": False,
                    "error": storage_result["error"],
                    "message": "Failed to store data in database"
                }
        except Exception as db_error:
            response["database_storage"] = {
                "success": False,
                "error": str(db_error),
                "message": "Database storage failed"
            }
        
        return response
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@app.get("/youtube-analytics/{channel_id}")
def get_channel_data(channel_id: str):
    try:
        analytics_data = YouTubeDatabase.channel_data(channel_id)
        
        if not analytics_data:
            raise HTTPException(status_code=404, detail=f"No analytics found for channel: {channel_id}")
        
        return {
            "success": True,
            "channel_id": channel_id,
            "data": analytics_data
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving analytics for {channel_id}: {e}")


@app.get("/youtube-channels")
def get_channels():
    try:
        channels = YouTubeDatabase.get_all_channels()
        return {
            "success": True,
            "channel_count": len(channels),
            "channels": channels
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving all channels: {e}")
    
    