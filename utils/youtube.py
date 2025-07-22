from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from dotenv import load_dotenv
import os

load_dotenv()

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

def get_youtube_metrics(channel_id, video_limit=10):
    if not YOUTUBE_API_KEY:
        print("Warning: YouTube API key not found or not set properly")
        return "YouTube API key not found"
    
    try:
        youtube = build('youtube', 'v3', developerKey=YOUTUBE_API_KEY)
        
        print(f"Fetching data for channel ID: {channel_id}")
        channel_res = youtube.channels().list(
            id=channel_id,
            part='statistics,contentDetails'
        ).execute()

        if not channel_res.get('items'):
            raise ValueError(f"No channel found with ID: {channel_id}")

        channel_info = channel_res['items'][0]
        channel_stats = channel_info['statistics']
        
        print(f"Channel found: {channel_stats.get('subscriberCount', 'Hidden')} subscribers")
        
        uploads_playlist_id = channel_info['contentDetails']['relatedPlaylists']['uploads']

        playlist_items = youtube.playlistItems().list(
            playlistId=uploads_playlist_id,
            part='contentDetails',
            maxResults=video_limit
        ).execute()

        if not playlist_items.get('items'):
            print("No videos found in uploads playlist")
            return {
                "videos": int(channel_stats.get('videoCount', 0)),
                "subscribers": int(channel_stats.get('subscriberCount', 0)),
                "avg_views": 0,
                "avg_likes": 0,
                "avg_comments": 0
            }

        video_ids = [item['contentDetails']['videoId'] for item in playlist_items['items']]
        print(f"Analyzing {len(video_ids)} recent videos")

        video_stats = youtube.videos().list(
            id=','.join(video_ids),
            part='statistics'
        ).execute()
        
        if not video_stats.get('items'):
            print("No video statistics found")
            return {
                "videos": int(channel_stats.get('videoCount', 0)),
                "subscribers": int(channel_stats.get('subscriberCount', 0)),
                "avg_views": 0,
                "avg_likes": 0,
                "avg_comments": 0
            }
            
        total_views = total_likes = total_comments = 0
        video_count = 0
        
        for video in video_stats.get('items', []):
            stats = video.get('statistics', {})
            total_views += int(stats.get('viewCount', 0))
            total_likes += int(stats.get('likeCount', 0))
            total_comments += int(stats.get('commentCount', 0))
            video_count += 1

        avg_views = total_views // video_count if video_count else 0
        avg_likes = total_likes // video_count if video_count else 0
        avg_comments = total_comments // video_count if video_count else 0

        result = {
            "videos": int(channel_stats.get('videoCount', 0)),
            "subscribers": int(channel_stats.get('subscriberCount', 0)),
            "avg_views": avg_views,
            "avg_likes": avg_likes,
            "avg_comments": avg_comments
        }
        
        print(f"YouTube metrics: {result}")
        return result

    except HttpError as e:
        print(f"YouTube API error: {e}")
        if e.resp.status == 403:
            print("API quota exceeded or invalid API key")
        elif e.resp.status == 404:
            print("Channel not found")
        return "No data available due to API error"
    
    except Exception as e:
        print(f"Error fetching YouTube metrics: {e}")
        # Return mock data on any error
        return "No data available due to API error"
        