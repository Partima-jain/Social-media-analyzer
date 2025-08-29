from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from dotenv import load_dotenv
import os
import re
import requests
import logging
import isodate
from datetime import datetime

log = logging.getLogger(__name__)

load_dotenv()

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

YOUTUBE_CATEGORY_MAP = {
    "1": "Film & Animation",
    "2": "Autos & Vehicles",
    "10": "Music",
    "15": "Pets & Animals",
    "17": "Sports",
    "18": "Short Movies",
    "19": "Travel & Events",
    "20": "Gaming",
    "21": "Videoblogging",
    "22": "People & Blogs",
    "23": "Comedy",
    "24": "Entertainment",
    "25": "News & Politics",
    "26": "Howto & Style",
    "27": "Education",
    "28": "Science & Technology",
    "29": "Nonprofits & Activism",
    "30": "Movies",
    "31": "Anime/Animation",
    "32": "Action/Adventure",
    "33": "Classics",
    "34": "Comedy",
    "35": "Documentary",
    "36": "Drama",
    "37": "Family",
    "38": "Foreign",
    "39": "Horror",
    "40": "Sci-Fi/Fantasy",
    "41": "Thriller",
    "42": "Shorts",
    "43": "Shows",
    "44": "Trailers"
}

def get_youtube_metrics(channel_id, video_limit=10):
    log.info(f"Starting YouTube data fetch for channel ID: {channel_id}")
    
    default_youtube_data = {
        "videos": 0,
        "subscribers": 0,
        "avg_views": 0,
        "avg_likes": 0,
        "avg_comments": 0,
        "video_details": [],
        "error": None
    }
    if not channel_id or channel_id.strip() == "":
        return default_youtube_data
    if not YOUTUBE_API_KEY:
        log.error("YouTube API key not found or not set properly")
        return {**default_youtube_data, "error": "YouTube API key not found"}
    
    try:
        youtube = build('youtube', 'v3', developerKey=YOUTUBE_API_KEY)
        
        log.debug(f"Fetching channel data for: {channel_id}")
        channel_res = youtube.channels().list(
            id=channel_id,
            part='statistics,contentDetails'
        ).execute()

        if not channel_res.get('items'):
            return {**default_youtube_data, "error": f"No channel found with ID: {channel_id}"}
            
        channel_info = channel_res['items'][0]
        channel_stats = channel_info['statistics']
        
        subscriber_count = int(channel_stats.get('subscriberCount', 0))
        video_count = int(channel_stats.get('videoCount', 0))
        
        uploads_playlist_id = channel_info['contentDetails']['relatedPlaylists']['uploads']

        playlist_items = youtube.playlistItems().list(
            playlistId=uploads_playlist_id,
            part='contentDetails',
            maxResults=video_limit
        ).execute()

        if not playlist_items.get('items'):
            return {**default_youtube_data, "error": f"No videos found in uploads playlist for channel: {channel_id}"}
            

        video_ids = [item['contentDetails']['videoId'] for item in playlist_items['items']]

        video_stats = youtube.videos().list(
            id=','.join(video_ids),
            part='statistics,snippet'
        ).execute()
        
        if not video_stats.get('items'):
            return {**default_youtube_data, "error": f"No video statistics found for channel: {channel_id}"}

        total_views = total_likes = total_comments = 0
        analyzed_videos = 0
        video_details = []
        
        for video in video_stats.get('items', []):
            stats = video.get('statistics', {})
            snippet = video.get('snippet', {})
            
            view_count = int(stats.get('viewCount', 0))
            like_count = int(stats.get('likeCount', 0))
            comment_count = int(stats.get('commentCount', 0))
            
            total_views += view_count
            total_likes += like_count
            total_comments += comment_count
            analyzed_videos += 1
            
            # Store individual video data
            video_details.append({
                'video_id': video['id'],
                'title': snippet.get('title', 'N/A'),
                'published_at': snippet.get('publishedAt', ''),
                'view_count': view_count,
                'like_count': like_count,
                'comment_count': comment_count
            })
            
        avg_views = total_views // analyzed_videos if analyzed_videos else 0
        avg_likes = total_likes // analyzed_videos if analyzed_videos else 0
        avg_comments = total_comments // analyzed_videos if analyzed_videos else 0

        result = {
            "videos": video_count,
            "subscribers": subscriber_count,
            "avg_views": avg_views,
            "avg_likes": avg_likes,
            "avg_comments": avg_comments,
            "video_details": video_details
        }
        log.info(f"Successfully fetched YouTube metrics for {channel_id}: {result}")
        return result

    except HttpError as e:
        log.error(f"YouTube API HTTP error for channel {channel_id}: {e}")
        error_reason = f"status:{e.resp.status} , Error Occured"
        return {**default_youtube_data, "error": error_reason}
    
    except Exception as e:
        log.error(f"Unexpected error fetching YouTube metrics for {channel_id}: {e}")
        return {**default_youtube_data, "error": f"Unexpected error: {str(e)}"}
        


def get_youtube_data(channel_id, video_limit=200, include_playlists=True):
    
    log.info(f"Starting comprehensive YouTube data fetch for channel ID: {channel_id}")
    
    if not YOUTUBE_API_KEY:
        log.error("YouTube API key not found or not set properly")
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
        
        log.info(f"Successfully fetched comprehensive YouTube data for {channel_id}")
        return result
    except Exception as e:
        return {
            "error": f"Unexpected error fetching comprehensive YouTube data for {channel_id}: {str(e)}",
            "channel_data": {},
            "video_data": [],
            "playlist_data": []
        }


def get_channel_comprehensive_data(youtube, channel_id):

    try:
        
        channel_res = youtube.channels().list(
            id=channel_id,
            part='snippet,statistics,contentDetails,brandingSettings'
        ).execute()

        if not channel_res.get('items'):
            log.error(f"No channel found with ID: {channel_id}")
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
        
        log.info(f"Channel data fetched - Name: {channel_data['channel_name']}, Subscribers: {channel_data['subscriber_count']:,}")
        return channel_data
        
    except Exception as e:
        log.error(f"Error fetching channel data: {e}")
        return {"error": f"Channel data error: {str(e)}"}


def get_videos_comprehensive_data(youtube, channel_id, video_limit):
    
    try:
        log.debug(f"Fetching comprehensive video data for channel: {channel_id}")
        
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
            log.warning(f"No videos found for channel: {channel_id}")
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
        
        log.info(f"Fetched data for {len(video_data)} videos")
        return video_data
        
    except Exception as e:
        log.error(f"Error fetching video data: {e}")
        return []


def get_playlists_comprehensive_data(youtube, channel_id):
    try:
        log.debug(f"Fetching comprehensive playlist data for channel: {channel_id}")
        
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
        
        log.info(f"Fetched data for {len(playlist_data)} playlists")
        return playlist_data
        
    except Exception as e:
        log.error(f"Error fetching playlist data: {e}")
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
        log.error(f"Error fetching playlist videos: {e}")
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
        
        
def compute_video_analytics(video_data: list[dict]) -> dict:
    total_views = total_likes = total_comments = 0
    for video in video_data:
        total_views += video.get('view_count', 0)
        total_likes += video.get('like_count', 0)
        total_comments += video.get('comment_count', 0)
    
    count = len(video_data) or 1
    return {
        "total_views": total_views,
        "total_likes": total_likes,
        "total_comments": total_comments,
        "avg_views_per_video": total_views // count,
        "avg_likes_per_video": total_likes // count,
        "avg_comments_per_video": total_comments // count,
        "engagement_rate": round((total_likes + total_comments) / max(total_views, 1) * 100, 2)
    }


def get_channel_id_from_url(url: str) -> str:
    channel_id_match = re.search(r'youtube\.com/channel/([a-zA-Z0-9_-]+)', url)
    if channel_id_match:
        return channel_id_match.group(1)

    username_match = re.search(r'youtube\.com/(c/|user/|@)([a-zA-Z0-9_-]+)', url)
    if username_match:
        username = username_match.group(2)

        search_url = f"https://www.googleapis.com/youtube/v3/search"
        params = {
            "part": "snippet",
            "q": username,
            "type": "channel",
            "key": os.getenv("YOUTUBE_API_KEY"),
            "maxResults": 1
        }
        response = requests.get(search_url, params=params)
        data = response.json()

        if data.get("items"):
            return data["items"][0]["snippet"]["channelId"]
        else:
            raise ValueError("Channel not found using YouTube Data API.")

    raise ValueError("Invalid or unsupported YouTube channel URL format.")

