from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from score_calculator import calculate_brand_score
from utils.instagram import get_instagram_metrics
from utils.youtube import get_youtube_metrics, get_comprehensive_youtube_data
from db.tracker import store_snapshot, get_snapshot
from datetime import datetime
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('brand_score.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

app = FastAPI()

class UserRequest(BaseModel):
    instagram_username: str
    youtube_channel_id: str
    platforms: list[str]       # ["instagram", "youtube"]

class YouTubeDataRequest(BaseModel):
    youtube_channel_id: str
    video_limit: int = 50
    include_playlists: bool = True

def get_fallback_data(platform="instagram"):
    if platform == "instagram":
        return {
            "posts": 0,
            "followers": 0,
            "avg_likes": 0,
            "avg_comments": 0,
            "error": "Using fallback data"
        }
    else:  # youtube
        return {
            "videos": 0,
            "subscribers": 0,
            "avg_views": 0,
            "avg_likes": 0,
            "avg_comments": 0,
            "error": "Using fallback data"
        }

@app.post("/brand-score")
def brand_score(user: UserRequest):
    logger.info(f"Processing brand score request for Instagram: {user.instagram_username}, YouTube: {user.youtube_channel_id}")
    
    try:
        logger.info(f"Fetching Instagram data for: {user.instagram_username}")
        instagram_data = get_instagram_metrics(user.instagram_username)
        
        if isinstance(instagram_data, str) or (isinstance(instagram_data, dict) and instagram_data.get('error')):
            logger.warning(f"Instagram API error for {user.instagram_username}: {instagram_data}")
            instagram_data = get_fallback_data("instagram")
            logger.info(f"Using Instagram fallback data for {user.instagram_username}")
        
        logger.info(f"Fetching YouTube data for: {user.youtube_channel_id}")
        youtube_data = get_youtube_metrics(user.youtube_channel_id)
        
        if isinstance(youtube_data, str) or (isinstance(youtube_data, dict) and youtube_data.get('error')):
            logger.warning(f"YouTube API error for {user.youtube_channel_id}: {youtube_data}")
            youtube_data = get_fallback_data("youtube")
            logger.info(f"Using YouTube fallback data for {user.youtube_channel_id}")

        required_instagram_fields = ['followers', 'posts', 'avg_likes', 'avg_comments']
        required_youtube_fields = ['subscribers', 'videos', 'avg_views']
        
        for field in required_instagram_fields:
            if field not in instagram_data or instagram_data[field] is None:
                logger.warning(f"Missing Instagram field: {field}, using fallback")
                instagram_data = get_fallback_data("instagram")
                break
                
        for field in required_youtube_fields:
            if field not in youtube_data or youtube_data[field] is None:
                logger.warning(f"Missing YouTube field: {field}, using fallback")
                youtube_data = get_fallback_data("youtube")
                break

        try:
            engagement_rate = (
                (instagram_data['avg_likes'] + instagram_data['avg_comments']) / max(instagram_data['followers'], 1)
            ) * 100
        except (KeyError, TypeError, ZeroDivisionError) as e:
            logger.error(f"Error calculating engagement rate: {e}")
            engagement_rate = 2.0
            
        try:
            posting_consistency = instagram_data['posts'] / 2  # 2 weeks
            content_velocity = (instagram_data['posts'] + youtube_data['videos']) / 4
        except (KeyError, TypeError, ZeroDivisionError) as e:
            logger.error(f"Error calculating consistency/velocity: {e}")
            posting_consistency = 30.0
            content_velocity = 25.0
            
        platform_diversity = len(set(user.platforms))

        combined_data = {
            **instagram_data,
            **youtube_data
        }
        
        try:
            now = datetime.utcnow()
            store_snapshot(user.instagram_username, now, combined_data)
            logger.info(f"Successfully stored snapshot for {user.instagram_username}")
        except Exception as e:
            logger.error(f"Failed to store snapshot for {user.instagram_username}: {e}")

        try:
            progress = get_snapshot(user.instagram_username, weeks_ago=1)
            if progress and 'followers' in progress:
                follower_growth = (instagram_data['followers'] - progress['followers']) / max(progress['followers'], 1)
                weekly_progress = follower_growth * 100
                logger.info(f"Calculated weekly progress: {weekly_progress}% for {user.instagram_username}")
            else:
                weekly_progress = 0.0
                logger.info(f"No historical data for {user.instagram_username}, setting progress to 0")
        except Exception as e:
            logger.error(f"Error calculating progress for {user.instagram_username}: {e}")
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
            logger.info(f"Successfully calculated brand score: {final_score} for {user.instagram_username}")
        except Exception as e:
            logger.error(f"Error calculating brand score: {e}")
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
        
        if warnings:
            response["warnings"] = warnings
            
        logger.info(f"Successfully processed request for {user.instagram_username}")
        return response

    except Exception as e:
        logger.error(f"Unexpected error processing request for {user.instagram_username}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@app.post("/youtube-data")
def get_youtube_comprehensive_data_endpoint(request: YouTubeDataRequest):
 
    logger.info(f"Processing comprehensive YouTube data request for channel: {request.youtube_channel_id}")
    
    try:
        if not request.youtube_channel_id or not request.youtube_channel_id.strip():
            logger.error("Empty YouTube channel ID provided")
            raise HTTPException(status_code=400, detail="YouTube channel ID is required")
        
        if request.video_limit < 1 or request.video_limit > 200:
            logger.warning(f"Invalid video limit: {request.video_limit}, using default 50")
            request.video_limit = 50
        
        logger.info(f"Fetching comprehensive YouTube data for channel: {request.youtube_channel_id}")
        logger.info(f"Parameters - Video limit: {request.video_limit}, Include playlists: {request.include_playlists}")
        
        youtube_data = get_comprehensive_youtube_data(
            channel_id=request.youtube_channel_id,
            video_limit=request.video_limit,
            include_playlists=request.include_playlists
        )
        
        if youtube_data.get('error'):
            logger.error(f"YouTube API error for channel {request.youtube_channel_id}: {youtube_data['error']}")
            
            if "not found" in youtube_data['error'].lower():
                raise HTTPException(status_code=404, detail=f"YouTube channel not found: {request.youtube_channel_id}")
            elif "quota exceeded" in youtube_data['error'].lower():
                raise HTTPException(status_code=429, detail="YouTube API quota exceeded. Please try again later.")
            elif "invalid" in youtube_data['error'].lower():
                raise HTTPException(status_code=400, detail=f"Invalid YouTube channel ID format: {request.youtube_channel_id}")
            else:
                raise HTTPException(status_code=500, detail=f"YouTube API error: {youtube_data['error']}")
        
        channel_data = youtube_data.get('channel_data', {})
        video_data = youtube_data.get('video_data', [])
        playlist_data = youtube_data.get('playlist_data', [])
        
        summary = {
            "channel_name": channel_data.get('channel_name', 'N/A'),
            "total_subscribers": channel_data.get('subscriber_count', 0),
            "total_videos": channel_data.get('total_video_count', 0),
            "total_views": channel_data.get('total_view_count', 0),
            "videos_analyzed": len(video_data),
            "playlists_found": len(playlist_data)
        }
        
        video_analytics = {}
        if video_data:
            total_video_views = sum(v.get('view_count', 0) for v in video_data)
            total_video_likes = sum(v.get('like_count', 0) for v in video_data)
            total_video_comments = sum(v.get('comment_count', 0) for v in video_data)
            
            video_analytics = {
                "total_views_analyzed": total_video_views,
                "total_likes_analyzed": total_video_likes,
                "total_comments_analyzed": total_video_comments,
                "average_views_per_video": total_video_views // len(video_data) if video_data else 0,
                "average_likes_per_video": total_video_likes // len(video_data) if video_data else 0,
                "average_comments_per_video": total_video_comments // len(video_data) if video_data else 0,
                "engagement_rate": round((total_video_likes + total_video_comments) / max(total_video_views, 1) * 100, 2)
            }
        
        response = {
            "success": True,
            "channel_id": request.youtube_channel_id,
            "summary": summary,
            "video_analytics": video_analytics,
            "channel_data": channel_data,
            "video_data": video_data,
            "playlist_data": playlist_data,
            "metadata": {
                "fetched_at": datetime.utcnow().isoformat(),
                "video_limit_used": request.video_limit,
                "playlists_included": request.include_playlists,
                "api_quota_used": "Comprehensive data fetch uses significant API quota"
            }
        }
        
        logger.info(f"Successfully processed comprehensive YouTube data for {request.youtube_channel_id}")
        logger.info(f"Data summary - Channel: {summary['channel_name']}, Videos analyzed: {summary['videos_analyzed']}, Playlists: {summary['playlists_found']}")
        
        return response
    except HTTPException as ex:
        logger.error(f"HTTP error processing YouTube comprehensive data for {request.youtube_channel_id}: {ex.detail}")
        raise ex
    except Exception as e:
        logger.error(f"Unexpected error processing YouTube comprehensive data for {request.youtube_channel_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")
    
    