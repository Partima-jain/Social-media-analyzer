import requests
import logging
from datetime import datetime
from db.instagram_db import InstagramDatabase

log = logging.getLogger(__name__)

def fetch_instagram_profile_and_posts(user_id: int):
   
    creds = InstagramDatabase.get_instagram_credentials(user_id)
    if not creds:
        log.error(f"No Instagram credentials found for user_id={user_id}")
        return None

    instagram_id = creds.get("instagram_id")
    access_token = creds.get("access_token")
    if not instagram_id or not access_token:
        log.error(f"Missing instagram_id or access_token for user_id={user_id}")
        return None

    profile_url = f"https://graph.facebook.com/v19.0/{instagram_id}"
    profile_fields = "id,username,media_count,followers_count,follows_count,name,profile_picture_url"
    profile_resp = requests.get(
        profile_url,
        params={
            "fields": profile_fields,
            "access_token": access_token
        }
    )
    if profile_resp.status_code != 200:
        log.error(f"Failed to fetch Instagram profile: {profile_resp.text}")
        return None
    profile_data = profile_resp.json()

    media_url = f"https://graph.facebook.com/v19.0/{instagram_id}/media"
    media_fields = "id,caption,media_type,media_url,permalink,thumbnail_url,timestamp,like_count,comments_count"
    media_resp = requests.get(
        media_url,
        params={
            "fields": media_fields,
            "access_token": access_token,
            "limit": 100
        }
    )
    if media_resp.status_code != 200:
        log.error(f"Failed to fetch Instagram media: {media_resp.text}")
        media_data = []
    else:
        media_data = media_resp.json().get("data", [])

    result = InstagramDatabase.insert_instagram_data(
        user_id=user_id,
        instagram_id=instagram_id,
        profile_data=profile_data,
        media_data=media_data,
        fetched_at=datetime.utcnow()
    )
    return result

def fetch_instagram_metrics(username: str):
   
    creds = InstagramDatabase.get_instagram_credentials_by_username(username)
    if not creds:
        log.error(f"No Instagram credentials found for username={username}")
        return None

    user_id = creds.get("user_id")
    instagram_id = creds.get("instagram_id")
    if not user_id or not instagram_id:
        log.error(f"Missing user_id or instagram_id for username={username}")
        return None

    data = InstagramDatabase.get_instagram_data(user_id, instagram_id)
    if not data:
        log.error(f"No Instagram data found for user_id={user_id}, instagram_id={instagram_id}")
        return None

    return data

def fetch_and_store_instagram_data(user_id: int):
    creds = InstagramDatabase.get_instagram_credentials(user_id)
    if not creds:
        log.error(f"No Instagram credentials found for user_id={user_id}")
        return None

    instagram_id = creds.get("instagram_id")
    access_token = creds.get("access_token")
    username = creds.get("username")
    if not instagram_id or not access_token or not username:
        log.error(f"Missing instagram_id, access_token, or username for user_id={user_id}")
        return None

    profile_url = f"https://graph.facebook.com/v19.0/{instagram_id}"
    profile_fields = "id,username,media_count,followers_count,follows_count,name,profile_picture_url"
    profile_resp = requests.get(
        profile_url,
        params={
            "fields": profile_fields,
            "access_token": access_token
        }
    )
    if profile_resp.status_code != 200:
        log.error(f"Failed to fetch Instagram profile: {profile_resp.text}")
        return None
    profile_data = profile_resp.json()

    media_url = f"https://graph.facebook.com/v19.0/{instagram_id}/media"
    media_fields = "id,caption,media_type,media_url,permalink,thumbnail_url,timestamp,like_count,comments_count"
    media_resp = requests.get(
        media_url,
        params={
            "fields": media_fields,
            "access_token": access_token,
            "limit": 100
        }
    )
    print(media_resp)
    if media_resp.status_code != 200:
        log.error(f"Failed to fetch Instagram media: {media_resp.text}")
        media_data = []
    else:
        media_data = media_resp.json().get("data", [])

    result = InstagramDatabase.upsert_instagram_profile_and_media(
        user_id=user_id,
        instagram_id=instagram_id,
        username=username,
        profile_data=profile_data,
        media_data=media_data,
        fetched_at=datetime.utcnow()
    )
    if not result.get("success"):
        log.error(f"Failed to store Instagram data: {result.get('error')}")
        return None
    return {
        "profile_data": profile_data,
        "media_data": media_data
    }
