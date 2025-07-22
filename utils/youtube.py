from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from dotenv import load_dotenv
import os
import logging

logger = logging.getLogger(__name__)

load_dotenv()

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

def get_youtube_metrics(channel_id, video_limit=10):
    logger.info(f"Starting YouTube data fetch for channel ID: {channel_id}")
    
    if not YOUTUBE_API_KEY:
        logger.error("YouTube API key not found or not set properly")
        return {
            "videos": 0,
            "subscribers": 0,
            "avg_views": 0,
            "avg_likes": 0,
            "avg_comments": 0,
            "error": "YouTube API key not found"
        }
    
    try:
        youtube = build('youtube', 'v3', developerKey=YOUTUBE_API_KEY)
        
        logger.debug(f"Fetching channel data for: {channel_id}")
        channel_res = youtube.channels().list(
            id=channel_id,
            part='statistics,contentDetails'
        ).execute()

        if not channel_res.get('items'):
            logger.error(f"No channel found with ID: {channel_id}")
            return {
                "videos": 0,
                "subscribers": 0,
                "avg_views": 0,
                "avg_likes": 0,
                "avg_comments": 0,
                "error": "Channel not found"
            }

        channel_info = channel_res['items'][0]
        channel_stats = channel_info['statistics']
        
        subscriber_count = int(channel_stats.get('subscriberCount', 0))
        video_count = int(channel_stats.get('videoCount', 0))
        
        logger.info(f"Channel found - Subscribers: {subscriber_count:,}, Videos: {video_count}")
        
        uploads_playlist_id = channel_info['contentDetails']['relatedPlaylists']['uploads']

        logger.debug(f"Fetching recent videos from playlist: {uploads_playlist_id}")
        playlist_items = youtube.playlistItems().list(
            playlistId=uploads_playlist_id,
            part='contentDetails',
            maxResults=video_limit
        ).execute()

        if not playlist_items.get('items'):
            logger.warning(f"No videos found in uploads playlist for channel: {channel_id}")
            return {
                "videos": video_count,
                "subscribers": subscriber_count,
                "avg_views": 0,
                "avg_likes": 0,
                "avg_comments": 0,
                "error": "No videos found"
            }

        video_ids = [item['contentDetails']['videoId'] for item in playlist_items['items']]
        logger.debug(f"Analyzing {len(video_ids)} recent videos for channel: {channel_id}")

        video_stats = youtube.videos().list(
            id=','.join(video_ids),
            part='statistics'
        ).execute()
        
        if not video_stats.get('items'):
            logger.warning(f"No video statistics found for channel: {channel_id}")
            return {
                "videos": video_count,
                "subscribers": subscriber_count,
                "avg_views": 0,
                "avg_likes": 0,
                "avg_comments": 0,
                "error": "No video statistics available"
            }
            
        total_views = total_likes = total_comments = 0
        analyzed_videos = 0
        
        for video in video_stats.get('items', []):
            stats = video.get('statistics', {})
            total_views += int(stats.get('viewCount', 0))
            total_likes += int(stats.get('likeCount', 0))
            total_comments += int(stats.get('commentCount', 0))
            analyzed_videos += 1
            
        logger.debug(f"Analyzed {analyzed_videos} videos with total views: {total_views:,}")

        avg_views = total_views // analyzed_videos if analyzed_videos else 0
        avg_likes = total_likes // analyzed_videos if analyzed_videos else 0
        avg_comments = total_comments // analyzed_videos if analyzed_videos else 0

        result = {
            "videos": video_count,
            "subscribers": subscriber_count,
            "avg_views": avg_views,
            "avg_likes": avg_likes,
            "avg_comments": avg_comments
        }
        
        logger.info(f"Successfully fetched YouTube metrics for {channel_id}: {result}")
        return result

    except HttpError as e:
        logger.error(f"YouTube API HTTP error for channel {channel_id}: {e}")
        error_reason = "API error"
        if e.resp.status == 403:
            error_reason = "API quota exceeded or invalid API key"
            logger.error("YouTube API quota exceeded or invalid API key")
        elif e.resp.status == 404:
            error_reason = "Channel not found"
            logger.error(f"Channel not found: {channel_id}")
        elif e.resp.status == 400:
            error_reason = "Invalid channel ID format"
            logger.error(f"Invalid channel ID format: {channel_id}")
            
        return {
            "videos": 0,
            "subscribers": 0,
            "avg_views": 0,
            "avg_likes": 0,
            "avg_comments": 0,
            "error": error_reason
        }
    
    except Exception as e:
        logger.error(f"Unexpected error fetching YouTube metrics for {channel_id}: {e}")
        return {
            "videos": 0,
            "subscribers": 0,
            "avg_views": 0,
            "avg_likes": 0,
            "avg_comments": 0,
            "error": f"Unexpected error: {str(e)}"
        }
        