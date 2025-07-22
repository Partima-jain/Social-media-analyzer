from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from dotenv import load_dotenv
import os
import logging
import isodate
from datetime import datetime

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


def get_comprehensive_youtube_data(channel_id, video_limit=50, include_playlists=True):
    
    logger.info(f"Starting comprehensive YouTube data fetch for channel ID: {channel_id}")
    
    if not YOUTUBE_API_KEY:
        logger.error("YouTube API key not found or not set properly")
        return {
            "error": "YouTube API key not found",
            "channel_data": {},
            "video_data": [],
            "playlist_data": []
        }
    
    try:
        youtube = build('youtube', 'v3', developerKey=YOUTUBE_API_KEY)
        
        channel_data = get_channel_comprehensive_data(youtube, channel_id)
        if channel_data.get('error'):
            return {
                "error": channel_data['error'],
                "channel_data": {},
                "video_data": [],
                "playlist_data": []
            }
        
        video_data = get_videos_comprehensive_data(youtube, channel_id, video_limit)
        
        playlist_data = []
        if include_playlists:
            playlist_data = get_playlists_comprehensive_data(youtube, channel_id)
        
        result = {
            "channel_data": channel_data,
            "video_data": video_data,
            "playlist_data": playlist_data
        }
        
        logger.info(f"Successfully fetched comprehensive YouTube data for {channel_id}")
        return result
        
    except HttpError as e:
        logger.error(f"YouTube API HTTP error for channel {channel_id}: {e}")
        error_reason = "API error"
        if e.resp.status == 403:
            error_reason = "API quota exceeded or invalid API key"
        elif e.resp.status == 404:
            error_reason = "Channel not found"
        elif e.resp.status == 400:
            error_reason = "Invalid channel ID format"
            
        return {
            "error": error_reason,
            "channel_data": {},
            "video_data": [],
            "playlist_data": []
        }
    
    except Exception as e:
        logger.error(f"Unexpected error fetching comprehensive YouTube data for {channel_id}: {e}")
        return {
            "error": f"Unexpected error: {str(e)}",
            "channel_data": {},
            "video_data": [],
            "playlist_data": []
        }


def get_channel_comprehensive_data(youtube, channel_id):

    try:
        logger.debug(f"Fetching comprehensive channel data for: {channel_id}")
        
        channel_res = youtube.channels().list(
            id=channel_id,
            part='snippet,statistics,contentDetails,brandingSettings'
        ).execute()

        if not channel_res.get('items'):
            logger.error(f"No channel found with ID: {channel_id}")
            return {"error": "Channel not found"}

        channel_info = channel_res['items'][0]
        snippet = channel_info.get('snippet', {})
        statistics = channel_info.get('statistics', {})
        branding = channel_info.get('brandingSettings', {})
        
        channel_data = {
            "channel_name": snippet.get('title', 'N/A'),
            "description": snippet.get('description', 'N/A'),
            "creation_date": snippet.get('publishedAt', 'N/A'),
            "subscriber_count": int(statistics.get('subscriberCount', 0)),
            "total_video_count": int(statistics.get('videoCount', 0)),
            "total_view_count": int(statistics.get('viewCount', 0)),
            "country": snippet.get('country', 'N/A'),
            "profile_picture_url": snippet.get('thumbnails', {}).get('high', {}).get('url', 'N/A'),
            "banner_url": branding.get('image', {}).get('bannerExternalUrl', 'N/A')
        }
        
        logger.info(f"Channel data fetched - Name: {channel_data['channel_name']}, Subscribers: {channel_data['subscriber_count']:,}")
        return channel_data
        
    except Exception as e:
        logger.error(f"Error fetching channel data: {e}")
        return {"error": f"Channel data error: {str(e)}"}


def get_videos_comprehensive_data(youtube, channel_id, video_limit):
    
    try:
        logger.debug(f"Fetching comprehensive video data for channel: {channel_id}")
        
        channel_res = youtube.channels().list(
            id=channel_id,
            part='contentDetails'
        ).execute()
        
        if not channel_res.get('items'):
            return []
            
        uploads_playlist_id = channel_res['items'][0]['contentDetails']['relatedPlaylists']['uploads']
        
        playlist_items = youtube.playlistItems().list(
            playlistId=uploads_playlist_id,
            part='contentDetails',
            maxResults=video_limit
        ).execute()
        
        if not playlist_items.get('items'):
            logger.warning(f"No videos found for channel: {channel_id}")
            return []
        
        video_ids = [item['contentDetails']['videoId'] for item in playlist_items['items']]
        
        videos_res = youtube.videos().list(
            id=','.join(video_ids),
            part='snippet,statistics,contentDetails,status'
        ).execute()
        
        video_data = []
        for video in videos_res.get('items', []):
            snippet = video.get('snippet', {})
            statistics = video.get('statistics', {})
            content_details = video.get('contentDetails', {})
            status = video.get('status', {})
            
            duration_iso = content_details.get('duration', 'PT0S')
            try:
                duration_seconds = int(isodate.parse_duration(duration_iso).total_seconds())
                duration_formatted = format_duration(duration_seconds)
            except:
                duration_seconds = 0
                duration_formatted = "0:00"
            
            thumbnails = snippet.get('thumbnails', {})
            thumbnail_urls = {}
            for size in ['default', 'medium', 'high', 'standard', 'maxres']:
                if size in thumbnails:
                    thumbnail_urls[size] = thumbnails[size]['url']
            
            video_info = {
                "video_id": video['id'],
                "title": snippet.get('title', 'N/A'),
                "description": snippet.get('description', 'N/A'),
                "upload_date": snippet.get('publishedAt', 'N/A'),
                "view_count": int(statistics.get('viewCount', 0)),
                "like_count": int(statistics.get('likeCount', 0)),
                "comment_count": int(statistics.get('commentCount', 0)),
                "duration_seconds": duration_seconds,
                "duration_formatted": duration_formatted,
                "tags": snippet.get('tags', []),
                "category_id": snippet.get('categoryId', 'N/A'),
                "thumbnail_urls": thumbnail_urls,
                "comments_enabled": status.get('publicStatsViewable', True),
                "ratings_enabled": content_details.get('contentRating', {}).get('ytRating', 'ytAgeRestricted') != 'ytAgeRestricted'
            }
            
            video_data.append(video_info)
        
        logger.info(f"Fetched data for {len(video_data)} videos")
        return video_data
        
    except Exception as e:
        logger.error(f"Error fetching video data: {e}")
        return []


def get_playlists_comprehensive_data(youtube, channel_id):
    try:
        logger.debug(f"Fetching comprehensive playlist data for channel: {channel_id}")
        
        playlists_res = youtube.playlists().list(
            channelId=channel_id,
            part='snippet,contentDetails,status',
            maxResults=50
        ).execute()
        
        playlist_data = []
        for playlist in playlists_res.get('items', []):
            snippet = playlist.get('snippet', {})
            content_details = playlist.get('contentDetails', {})
            status = playlist.get('status', {})
            
            playlist_videos = get_playlist_videos(youtube, playlist['id'])
            
            playlist_info = {
                "playlist_id": playlist['id'],
                "title": snippet.get('title', 'N/A'),
                "description": snippet.get('description', 'N/A'),
                "video_count": content_details.get('itemCount', 0),
                "privacy_status": status.get('privacyStatus', 'N/A'),
                "videos": playlist_videos
            }
            
            playlist_data.append(playlist_info)
        
        logger.info(f"Fetched data for {len(playlist_data)} playlists")
        return playlist_data
        
    except Exception as e:
        logger.error(f"Error fetching playlist data: {e}")
        return []


def get_playlist_videos(youtube, playlist_id, max_videos=10):
    try:
        playlist_items = youtube.playlistItems().list(
            playlistId=playlist_id,
            part='snippet',
            maxResults=max_videos
        ).execute()
        
        videos = []
        for item in playlist_items.get('items', []):
            snippet = item.get('snippet', {})
            video_info = {
                "video_id": snippet.get('resourceId', {}).get('videoId', 'N/A'),
                "title": snippet.get('title', 'N/A'),
                "upload_date": snippet.get('publishedAt', 'N/A')
            }
            videos.append(video_info)
        
        return videos
        
    except Exception as e:
        logger.error(f"Error fetching playlist videos: {e}")
        return []


def format_duration(seconds):
    if seconds == 0:
        return "0:00"
    
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    seconds = seconds % 60
    
    if hours > 0:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    else:
        return f"{minutes}:{seconds:02d}"
        