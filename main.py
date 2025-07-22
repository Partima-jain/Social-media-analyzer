from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from score_calculator import calculate_brand_score
from utils.instagram import get_instagram_metrics
from utils.youtube import get_youtube_metrics
from db.tracker import store_snapshot, get_snapshot
from datetime import datetime

app = FastAPI()

class UserRequest(BaseModel):
    instagram_username: str
    youtube_channel_id: str
    platforms: list[str]       # ["instagram", "youtube"]

@app.post("/brand-score")
def brand_score(user: UserRequest):
    try:
        instagram_data = get_instagram_metrics(user.instagram_username)
        youtube_data = get_youtube_metrics(user.youtube_channel_id)

        engagement_rate = (
            (instagram_data['avg_likes'] + instagram_data['avg_comments']) / instagram_data['followers']
        ) * 100

        posting_consistency = instagram_data['posts'] / 2  # 2 weeks
        content_velocity = (instagram_data['posts'] + youtube_data['videos']) / 4
        platform_diversity = len(set(user.platforms))

        # Combine Instagram and YouTube data for storage
        combined_data = {
            **instagram_data,
            **youtube_data
        }
        
        now = datetime.utcnow()
        store_snapshot(user.instagram_username, now, combined_data)

        progress = get_snapshot(user.instagram_username, weeks_ago=1)
        if progress:
            follower_growth = (instagram_data['followers'] - progress['followers']) / max(progress['followers'], 1)
            weekly_progress = follower_growth * 100
        else:
            weekly_progress = 0.0

        score_data = {
            'engagement_rate': engagement_rate,
            'posting_consistency': posting_consistency,
            'follower_growth': weekly_progress,
            'platform_diversity': platform_diversity,
            'content_velocity': content_velocity,
            'weekly_progress': weekly_progress
        }

        final_score = calculate_brand_score(score_data)

        return {
            "score": final_score,
            "details": score_data
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))