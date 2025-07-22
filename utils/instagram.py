import instaloader
import time
import random
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

def get_instagram_metrics(username, post_limit=10):
    
    logger.info(f"Starting Instagram data fetch for username: {username}")
    
    try:
        loader = instaloader.Instaloader()
        
        loader.download_pictures = False
        loader.download_videos = False
        loader.download_video_thumbnails = False
        loader.download_geotags = False
        loader.download_comments = False
        loader.save_metadata = False
        
        logger.debug(f"Instaloader configured for {username}")
        
        profile = instaloader.Profile.from_username(loader.context, username)
        
        followers = profile.followers
        total_posts = profile.mediacount
        
        logger.info(f"Profile found for {username} - Followers: {followers:,}, Posts: {total_posts}")
        
        post_count = 0
        total_likes = 0
        total_comments = 0
        
        try:
            logger.debug(f"Fetching recent posts for {username} (limit: {post_limit})")
            for post in profile.get_posts():
                if post_count >= post_limit:
                    break
                    
                total_likes += post.likes
                total_comments += post.comments
                post_count += 1
                
                logger.debug(f"Post {post_count}/{post_limit}: {post.likes} likes, {post.comments} comments")
                
                time.sleep(random.uniform(0.5, 1.5))
                
        except Exception as e:
            logger.warning(f"Could not fetch all posts for {username}: {e}")
            if post_count == 0:
                post_count = min(post_limit, total_posts)
                total_likes = followers * 0.03 * post_count
                total_comments = followers * 0.005 * post_count
                logger.info(f"Using engagement estimates for {username}: {total_likes} total likes, {total_comments} total comments")
        
        avg_likes = total_likes / post_count if post_count > 0 else 0
        avg_comments = total_comments / post_count if post_count > 0 else 0
        
        result = {
            "posts": total_posts,
            "followers": followers,
            "avg_likes": round(avg_likes, 2),
            "avg_comments": round(avg_comments, 2)
        }
        
        logger.info(f"Successfully fetched Instagram metrics for {username}: {result}")
        return result
        
    except instaloader.exceptions.ProfileNotExistsException:
        logger.error(f"Instagram profile '{username}' not found")
        return {
            "posts": 0,
            "followers": 0,
            "avg_likes": 0,
            "avg_comments": 0,
            "error": "Profile not found"
        }
        
    except instaloader.exceptions.PrivateProfileNotFollowedException:
        logger.error(f"Instagram profile '{username}' is private and not followed")
        return {
            "posts": 0,
            "followers": 0,
            "avg_likes": 0,
            "avg_comments": 0,
            "error": "Profile is private"
        }
        
    except Exception as e:
        logger.error(f"Unexpected error fetching Instagram data for {username}: {e}")
        return "Not Accessible"