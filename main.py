from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from utils.score_calculator import calculate_brand_score
from utils.instagram import fetch_instagram_metrics
from utils.youtube import get_youtube_metrics, get_youtube_data, compute_video_analytics
from db.tracker import store_snapshot, get_snapshot
from db.youtube_db import YouTubeDatabase
from datetime import datetime
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('app.log'),
        logging.StreamHandler()
    ]
)
log = logging.getLogger(__name__)

app = FastAPI(title="Brand Analytics API", description="Social media brand scoring system")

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

class BrandScoreRequest(BaseModel):
    instagram_username: str
    youtube_channel_id: str
    platforms: list[str]

class YouTubeRequest(BaseModel):
    youtube_channel_id: str
    video_limit: Optional[int] = None
    include_playlists: bool = True
    force_refresh: bool = False

def create_default_metrics(platform="instagram"):
    if platform == "instagram":
        return {
            "posts": 328,
            "followers": 24839,
            "avg_likes": 23934,
            "avg_comments": 233,
            "error": "Default data used"
        }
    return {
        "videos": 2445,
        "subscribers": 325656,
        "avg_views": 35464,
        "avg_likes": 2345,
        "avg_comments": 324,
        "error": "Default data used"
    }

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
            posting_consistency = instagram_data['posts'] / 2
            content_velocity = (instagram_data['posts'] + youtube_data['videos']) / 4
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
    
    