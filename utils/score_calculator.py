import logging
from fastapi import HTTPException
from typing import Dict, Any, Optional
from datetime import datetime, timedelta
from db.tracker import get_snapshot
from openai import OpenAI
import os
from dotenv import load_dotenv
from db.brand_score import get_brand_score

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

log = logging.getLogger(__name__)

def create_default_metrics(platform="instagram"):
    if platform == "instagram":
        return {
            "posts": 0,
            "followers": 0,
            "avg_likes": 0,
            "avg_comments": 0,
            "error": "Default data used"
        }
    return {
        "videos": 0,
        "subscribers": 0,
        "avg_views": 0,
        "avg_likes": 0,
        "avg_comments": 0,
        "error": "Default data used"
    }
    

def get_influencer_tier(total_followers: int) -> str:
    if total_followers < 100000:
        return "nano"
    elif total_followers < 1000000:
        return "micro"
    elif total_followers < 10000000 :
        return "mid"
    elif total_followers < 20000000:
        return "macro"
    else:
        return "mega"

def get_tier_weights(tier: str) -> Dict[str, float]:
    weight_configs = {
        "nano": {
            'engagement_rate': 0.40,
            'posting_consistency': 0.20,
            'follower_growth': 0.25,
            'platform_diversity': 0.05,
            'content_velocity': 0.05,
            'weekly_progress': 0.05
        },
        "micro": {
            'engagement_rate': 0.35,
            'posting_consistency': 0.15,
            'follower_growth': 0.25,
            'platform_diversity': 0.05,
            'content_velocity': 0.15,
            'weekly_progress': 0.05
        },
        "mid": {
            'engagement_rate': 0.30,
            'posting_consistency': 0.15,
            'follower_growth': 0.20,
            'platform_diversity': 0.05,
            'content_velocity': 0.25,
            'weekly_progress': 0.05
        },
        "macro": {
            'engagement_rate': 0.25,
            'posting_consistency': 0.20,
            'follower_growth': 0.15,
            'platform_diversity': 0.10,
            'content_velocity': 0.25,
            'weekly_progress': 0.05
        },
        "mega": {
            'engagement_rate': 0.25,
            'posting_consistency': 0.20,
            'follower_growth': 0.10,
            'platform_diversity': 0.15,
            'content_velocity': 0.25,
            'weekly_progress': 0.05
        }
    }
    return weight_configs.get(tier, weight_configs["mid"])

def get_engagement_rate(insta_data: dict, yt_data: dict, tier: str) -> float:
    insta_engagement = 0
    yt_engagement = 0
    
    if insta_data and insta_data.get("followers", 0) > 0:
        followers = insta_data["followers"]
        likes = insta_data.get("avg_likes", 0)
        comments = insta_data.get("avg_comments", 0)
        
        basic_er = (likes + comments) / followers
        basic_er = min(basic_er, 0.1)
        like_to_comment_ratio = likes / comments if comments > 0 else 100
        
        suspicious_signals = 0
        if basic_er > 0.15:
            suspicious_signals += 2
        if like_to_comment_ratio > 50:
            suspicious_signals += 1
        if like_to_comment_ratio < 5:
            suspicious_signals += 1
        
        penalty_multiplier = 1.0
        if suspicious_signals >= 3:
            penalty_multiplier = 0.3
        elif suspicious_signals == 2:
            penalty_multiplier = 0.6
        elif suspicious_signals == 1:
            penalty_multiplier = 0.8

        insta_engagement = basic_er * penalty_multiplier
    
    if yt_data and yt_data.get("subscribers", 0) > 100:
        avg_views = yt_data.get("avg_views", 0)
        likes = yt_data.get("avg_likes", 0)
        comments = yt_data.get("avg_comments", 0)
        
        if avg_views > 0:
            yt_engagement = ((comments) + (likes * 0.5)) / avg_views
        else:
            yt_engagement = 0
    
    if insta_engagement > 0 and yt_engagement > 0:
        combined_engagement = (insta_engagement + yt_engagement) / 2
    elif insta_engagement > 0:
        combined_engagement = insta_engagement * 0.90
    elif yt_engagement > 0:
        combined_engagement = yt_engagement * 0.90
    else:
        combined_engagement = 0
    
    tier_benchmarks = {
        "nano": {"excellent": 0.8, "good": 0.5, "average": 0.3, "poor": 0.0},
        "micro": {"excellent": 0.6, "good": 0.4, "average": 0.25, "poor": 0.1},
        "mid": {"excellent": 0.4, "good": 0.25, "average": 0.15, "poor": 0.08},
        "macro": {"excellent": 0.3, "good": 0.2, "average": 0.12, "poor": 0.06},
        "mega": {"excellent": 0.25, "good": 0.15, "average": 0.1, "poor": 0.05}
    }
    
    benchmarks = tier_benchmarks[tier]
    
    if combined_engagement >= benchmarks["excellent"]:
        score = min(90, 85 + (combined_engagement / benchmarks["excellent"] - 1) * 10)
    elif combined_engagement >= benchmarks["good"]:
        score = 60 + ((combined_engagement - benchmarks["good"]) / (benchmarks["excellent"] - benchmarks["good"])) * 20
    elif combined_engagement >= benchmarks["average"]:
        score = 40 + ((combined_engagement - benchmarks["average"]) / (benchmarks["good"] - benchmarks["average"])) * 20
    elif combined_engagement >= benchmarks["poor"]:
        score = 20 + ((combined_engagement - benchmarks["poor"]) / (benchmarks["average"] - benchmarks["poor"])) * 20
    else:
        score = max(10, (combined_engagement / benchmarks["poor"]) * 25)
    
    return min(100.0, max(10.0, score))



def get_posting_consistency(insta_data: dict, yt_data: dict, tier: str) -> float:
    from datetime import datetime, timedelta
    
    insta_posts = insta_data.get("posts", 0) if insta_data else 0
    insta_weekly = insta_posts / 4.3
     
    yt_videos_count = 0
    if yt_data and yt_data.get("video_details"):
        current_date = datetime.now()
        thirty_days_ago = current_date - timedelta(days=30)
        
        for video in yt_data["video_details"]:
            if "published_at" in video:
                try:
                    
                    published_date = datetime.strptime(video["published_at"], "%Y-%m-%dT%H:%M:%SZ")
                    if published_date >= thirty_days_ago:
                        yt_videos_count += 1
                except ValueError:
                    continue
    
    yt_weekly = yt_videos_count / 4.3
    
    tier_expectations = {
        "nano": {"insta_min": 3, "insta_ideal": 5, "yt_min": 1, "yt_ideal": 2},
        "micro": {"insta_min": 4, "insta_ideal": 7, "yt_min": 1, "yt_ideal": 2},
        "mid": {"insta_min": 5, "insta_ideal": 8, "yt_min": 2, "yt_ideal": 3},
        "macro": {"insta_min": 6, "insta_ideal": 10, "yt_min": 2, "yt_ideal": 3},
        "mega": {"insta_min": 7, "insta_ideal": 14, "yt_min": 3, "yt_ideal": 4}
    }
    
    expectations = tier_expectations[tier]
    
    insta_score = 0
    if insta_posts > 0:
        if insta_weekly >= expectations["insta_ideal"]:
            insta_score = 100
        elif insta_weekly >= expectations["insta_min"]:
            insta_score = 60 + ((insta_weekly - expectations["insta_min"]) / 
                              (expectations["insta_ideal"] - expectations["insta_min"])) * 40
        else:
            insta_score = (insta_weekly / expectations["insta_min"]) * 60
    
    yt_score = 0
    if yt_videos_count > 0:
        if yt_weekly >= expectations["yt_ideal"]:
            yt_score = 100
        elif yt_weekly >= expectations["yt_min"]:
            yt_score = 60 + ((yt_weekly - expectations["yt_min"]) / 
                            (expectations["yt_ideal"] - expectations["yt_min"])) * 40
        else:
            yt_score = (yt_weekly / expectations["yt_min"]) * 60
    
    if insta_score > 0 and yt_score > 0:
        return (insta_score + yt_score) / 2
    elif insta_score > 0:
        return insta_score * 0.8
    elif yt_score > 0:
        return yt_score * 0.8
    else:
        return 1

def get_follower_growth(insta_data: dict, yt_data: dict, tier: str, username: Optional[str] = None, channel_id: Optional[str] = None) -> float:
    # Default values
    insta_current = 0
    yt_current = 0
    insta_previous = 0
    yt_previous = 0

    # Instagram logic
    if insta_data and insta_data.get("followers", 0) > 0:
        insta_current = insta_data.get("followers", 0)
        insta_previous = insta_current * 0.995
        if username:
            try:
                historical_data = get_snapshot(username, weeks_ago=1)
                if historical_data:
                    insta_previous = historical_data.get("followers", insta_current * 0.995)
            except Exception as e:
                logging.exception(f"Error fetching historical snapshot for {username}: {e}")

    # YouTube logic
    if yt_data and yt_data.get("subscribers", 0) > 0:
        yt_current = yt_data.get("subscribers", 0)
        yt_previous = yt_current * 0.995
        if channel_id:
            try:
                historical_data = get_snapshot(channel_id, weeks_ago=1)
                if historical_data:
                    yt_previous = historical_data.get("subscriber_count", yt_current * 0.995)
            except Exception as e:
                logging.exception(f"Error fetching historical snapshot for {channel_id}: {e}")

    # Only Instagram data present
    if insta_current > 0 and yt_current == 0:
        if insta_previous <= 0:
            return 1
        growth_rate = (insta_current - insta_previous) / insta_previous
        weekly_growth_percentage = growth_rate * 100
        suspicious_growth_threshold = {
            "nano": 15,
            "micro": 10,
            "mid": 7,
            "macro": 5,
            "mega": 3
        }
        engagement_to_growth_ratio = 1.0
        if weekly_growth_percentage > 0:
            new_followers = insta_current - insta_previous
            if new_followers > 0:
                total_engagement = insta_data.get("avg_likes", 0) + insta_data.get("avg_comments", 0)
                expected_engagement_from_new = new_followers * 0.02
                engagement_to_growth_ratio = min(2.0, total_engagement / expected_engagement_from_new) if expected_engagement_from_new > 0 else 0.5
        if weekly_growth_percentage > suspicious_growth_threshold[tier]:
            base_score = 40
            penalty_multiplier = 0.7
        elif 0.5 <= weekly_growth_percentage <= 2:
            base_score = 80 + (engagement_to_growth_ratio - 1) * 20
        elif 0.1 <= weekly_growth_percentage < 0.5:
            base_score = 60 + (weekly_growth_percentage / 0.5) * 20
        elif -0.5 <= weekly_growth_percentage < 0.1:
            base_score = 40 + ((weekly_growth_percentage + 0.5) / 0.6) * 20
        else:
            base_score = max(20, 40 + weekly_growth_percentage * 10)
            penalty_multiplier = 1.0
        final_score = base_score * engagement_to_growth_ratio
        if weekly_growth_percentage > suspicious_growth_threshold[tier]:
            final_score *= penalty_multiplier
        return min(100.0, max(20.0, final_score))

    # Only YouTube data present
    if yt_current > 0 and insta_current == 0:
        if yt_previous <= 0:
            return 1
        growth_rate = (yt_current - yt_previous) / yt_previous
        weekly_growth_percentage = growth_rate * 100
        suspicious_growth_threshold = {
            "nano": 15,
            "micro": 10,
            "mid": 7,
            "macro": 5,
            "mega": 3
        }
        engagement_to_growth_ratio = 1.0
        if weekly_growth_percentage > 0:
            new_followers = yt_current - yt_previous
            if new_followers > 0:
                total_engagement = yt_data.get("avg_likes", 0) + yt_data.get("avg_comments", 0)
                expected_engagement_from_new = new_followers * 0.02
                engagement_to_growth_ratio = min(2.0, total_engagement / expected_engagement_from_new) if expected_engagement_from_new > 0 else 0.5
        if weekly_growth_percentage > suspicious_growth_threshold[tier]:
            base_score = 40
            penalty_multiplier = 0.7
        elif 0.5 <= weekly_growth_percentage <= 2:
            base_score = 80 + (engagement_to_growth_ratio - 1) * 20
        elif 0.1 <= weekly_growth_percentage < 0.5:
            base_score = 60 + (weekly_growth_percentage / 0.5) * 20
        elif -0.5 <= weekly_growth_percentage < 0.1:
            base_score = 40 + ((weekly_growth_percentage + 0.5) / 0.6) * 20
        else:
            base_score = max(20, 40 + weekly_growth_percentage * 10)
            penalty_multiplier = 1.0
        final_score = base_score * engagement_to_growth_ratio
        if weekly_growth_percentage > suspicious_growth_threshold[tier]:
            final_score *= penalty_multiplier
        return min(100.0, max(20.0, final_score))

    # Both Instagram and YouTube data present
    if insta_current > 0 and yt_current > 0:
        total_current = insta_current + yt_current
        total_previous = insta_previous + yt_previous
        if total_previous <= 0:
            return 1
        growth_rate = (total_current - total_previous) / total_previous
        weekly_growth_percentage = growth_rate * 100
        suspicious_growth_threshold = {
            "nano": 15,
            "micro": 10,
            "mid": 7,
            "macro": 5,
            "mega": 3
        }
        engagement_to_growth_ratio = 1.0
        if weekly_growth_percentage > 0:
            new_followers = total_current - total_previous
            if new_followers > 0:
                total_engagement = (
                    insta_data.get("avg_likes", 0) + insta_data.get("avg_comments", 0) +
                    yt_data.get("avg_likes", 0) + yt_data.get("avg_comments", 0)
                )
                expected_engagement_from_new = new_followers * 0.02
                engagement_to_growth_ratio = min(2.0, total_engagement / expected_engagement_from_new) if expected_engagement_from_new > 0 else 0.5
        if weekly_growth_percentage > suspicious_growth_threshold[tier]:
            base_score = 40
            penalty_multiplier = 0.7
        elif 0.5 <= weekly_growth_percentage <= 2:
            base_score = 80 + (engagement_to_growth_ratio - 1) * 20
        elif 0.1 <= weekly_growth_percentage < 0.5:
            base_score = 60 + (weekly_growth_percentage / 0.5) * 20
        elif -0.5 <= weekly_growth_percentage < 0.1:
            base_score = 40 + ((weekly_growth_percentage + 0.5) / 0.6) * 20
        else:
            base_score = max(20, 40 + weekly_growth_percentage * 10)
            penalty_multiplier = 1.0
        final_score = base_score * engagement_to_growth_ratio
        if weekly_growth_percentage > suspicious_growth_threshold[tier]:
            final_score *= penalty_multiplier
        return min(100.0, max(20.0, final_score))

    # If no data at all
    return 1

def get_platform_diversity(insta_data: dict, yt_data: dict) -> float:
    
    has_instagram = bool(insta_data and insta_data.get("followers", 0) > 0)
    has_youtube = bool(yt_data and yt_data.get("subscribers", 0) > 0)
    
    if has_instagram and has_youtube:
        base_score = 85
        
        insta_followers = insta_data.get("followers", 0)
        yt_subscribers = yt_data.get("subscribers", 0)
        
        total_followers = insta_followers + yt_subscribers
        if total_followers > 0:
            balance_ratio = min(insta_followers, yt_subscribers) / total_followers
            if balance_ratio > 0.3:
                base_score += 15 
        
        return min(100.0, base_score)
    elif has_instagram or has_youtube:
        return 60.0
    else:
        return 0.0
    
def get_content_velocity(insta_data: dict, yt_data: dict, tier: str) -> float:
    insta_posts = insta_data.get("posts", 0) if insta_data else 0
    yt_videos = yt_data.get("videos", 0) if yt_data else 0

    insta_per_week = insta_posts / 12
    yt_per_week = yt_videos / 12

    tier_expectations = {
        "nano":  {"insta": 4.0, "yt": 1.8},
        "micro": {"insta": 2.8, "yt": 1.6},
        "mid":   {"insta": 2.5, "yt": 1.5},
        "macro": {"insta": 2.2, "yt": 1.4},
        "mega":  {"insta": 2.0, "yt": 1.3},
    }

    expectations = tier_expectations.get(tier, tier_expectations["micro"])

    insta_score = min(insta_per_week / expectations["insta"], 1.5)
    yt_score = min(yt_per_week / expectations["yt"], 1.5)

    total_weighted_score = (insta_score * 1.2 + yt_score * 1.0) / (1.2 + 1.0)

    if total_weighted_score >= 1.0:
        score = 90 + min((total_weighted_score - 1.0) * 10, 10)
    elif total_weighted_score >= 0.6:
        score = 60 + ((total_weighted_score - 0.6) / (1.0 - 0.6)) * 30
    else:
        score = max(20, total_weighted_score / 0.6 * 60)

    return round(min(score, 100.0), 2)


def get_weekly_progress(insta_data: dict, yt_data: dict, username: Optional[str] = None, channel_id: Optional[str] = None) -> float:

    insta_current_followers = insta_data.get("followers", 0) if insta_data else 0
    yt_current_subscribers = yt_data.get("subscribers", 0) if yt_data else 0
    
    insta_current_posts = insta_data.get("posts", 0) if insta_data else 0
    yt_current_videos = yt_data.get("videos", 0) if yt_data else 0
    
    insta_previous_followers = insta_current_followers
    yt_previous_subscribers = yt_current_subscribers
    insta_previous_posts = insta_current_posts
    yt_previous_videos = yt_current_videos
    if username:
        try:
            historical_data = get_snapshot(username, weeks_ago=1)
            if historical_data:
                insta_previous_followers = historical_data.get("followers", insta_current_followers)
                insta_previous_posts = historical_data.get("posts", insta_current_posts)
        except Exception as e:
            logging.exception(f"Error fetching weekly progress data for {username}: {e}")
    if channel_id:
        try:
            historical_data = get_snapshot(channel_id, weeks_ago=1)
            if historical_data:
                yt_previous_subscribers = historical_data.get("subscriber_count", yt_current_subscribers)
                yt_previous_videos = historical_data.get("total_video_count", yt_current_videos)
        except Exception as e:
            logging.exception(f"Error fetching weekly progress data for {channel_id}: {e}")

    total_current_followers = insta_current_followers + yt_current_subscribers
    total_previous_followers = insta_previous_followers + yt_previous_subscribers
    
    follower_growth_score = 50.0
    if total_previous_followers > 0:
        growth_rate = (total_current_followers - total_previous_followers) / total_previous_followers
        weekly_growth_percentage = growth_rate * 100
        
        if weekly_growth_percentage >= 5:
            follower_growth_score = 90.0
        elif weekly_growth_percentage >= 2:
            follower_growth_score = 80.0
        elif weekly_growth_percentage >= 0.5:
            follower_growth_score = 70.0
        elif weekly_growth_percentage >= 0:
            follower_growth_score = 60.0
        elif weekly_growth_percentage >= -2:
            follower_growth_score = 40.0
        else:
            follower_growth_score = 20.0
    
    new_insta_posts = max(0, insta_current_posts - insta_previous_posts)
    new_yt_videos = max(0, yt_current_videos - yt_previous_videos)
    
    activity_score = 30.0
    if new_insta_posts > 0 or new_yt_videos > 0:
        activity_score = 50.0

        if new_insta_posts >= 3:
            activity_score += 20.0
        elif new_insta_posts >= 1:
            activity_score += 10.0
            
        if new_yt_videos >= 2:
            activity_score += 25.0
        elif new_yt_videos >= 1:
            activity_score += 15.0
        
        activity_score = min(100.0, activity_score)
    
    final_score = (follower_growth_score * 0.6) + (activity_score * 0.4)
    
    return round(min(100.0, max(10.0, final_score)), 1)


def calculate_brand_score(data: dict, tier: str):
    log.info(f"Calculating brand score for tier: {tier}")
    log.debug(f"Input data: {data}")
    
    try:
        weights = get_tier_weights(tier)
        
        required_keys = ['engagement_rate', 'posting_consistency', 'follower_growth', 
                        'platform_diversity', 'content_velocity', 'weekly_progress']
        
        missing_keys = [key for key in required_keys if key not in data]
        if missing_keys:
            log.warning(f"Missing keys in score data: {missing_keys}")
            for key in missing_keys:
                data[key] = 50.0
        
        score = sum(data[key] * weights[key] for key in required_keys)
        
        tier_multipliers = {
            "nano": 0.95,
            "micro": 1.0,
            "mid": 1.0,
            "macro": 1.05,
            "mega": 1.1
        }
        
        final_score = score * tier_multipliers.get(tier, 1.0)
        
        final_score = max(0.0, min(100.0, final_score))
        
        log.info(f"Calculated final score: {final_score} for tier {tier}")
        return round(final_score, 2)
        
    except Exception as e:
        log.error(f"Error calculating brand score: {e}")
        log.error(f"Input data was: {data}")
        return 50.0
    
def get_growth_suggestions(channel_id: str):
    if not channel_id:
        return ["Channel ID is required to fetch growth suggestions."]
    
    snapshots = get_brand_score(channel_id)
    if not snapshots:
        return ["No data found for this channel. Please generate a brand score first."]

    if len(snapshots) == 1:
        snap = snapshots[0]
        prompt = f"""
            You are a growth strategist for influencers and personal brands.
            Here are the latest metrics for a channel:
            Engagement Rate: {snap['engagement_rate']}
            Posting Consistency: {snap['posting_consistency']}
            Follower Growth: {snap['follower_growth']}
            Platform Diversity: {snap['platform_diversity']}
            Content Velocity: {snap['content_velocity']}
            Weekly Progress: {snap['weekly_progress']}
            Brand Score: {snap['brand_score']}
            Tier: {snap['tier']}
            Based on these, give 3 specific, actionable suggestions on which areas to focus on for growth.
            Output only the 3 suggestions in bullet points.
        """
    else:
        latest = snapshots[0]
        previous = snapshots[1]
        prompt = f"""
            You are a growth strategist for influencers and personal brands.
            Here are the two most recent snapshots for a channel:
            Latest Metrics:
            Engagement Rate: {latest['engagement_rate']}
            Posting Consistency: {latest['posting_consistency']}
            Follower Growth: {latest['follower_growth']}
            Platform Diversity: {latest['platform_diversity']}
            Content Velocity: {latest['content_velocity']}
            Weekly Progress: {latest['weekly_progress']}
            Brand Score: {latest['brand_score']}
            Tier: {latest['tier']}
            Previous Metrics:
            Engagement Rate: {previous['engagement_rate']}
            Posting Consistency: {previous['posting_consistency']}
            Follower Growth: {previous['follower_growth']}
            Platform Diversity: {previous['platform_diversity']}
            Content Velocity: {previous['content_velocity']}
            Weekly Progress: {previous['weekly_progress']}
            Brand Score: {previous['brand_score']}
            Tier: {previous['tier']}
            Analyze the changes and trends. Give 3 specific, actionable suggestions on which areas the user should focus on to improve their growth, mentioning improvements or declines.
            Output only the 3 suggestions in bullet points.
        """
    
    try:
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "You are a smart, sharp, growth-focused content strategist."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.9,
            max_tokens=300,
        )
        ai_suggestions_raw = response.choices[0].message.content.strip()
        suggestions = [s.strip("-• \n") for s in ai_suggestions_raw.split("\n") if s.strip()]
    except Exception as e:
        suggestions = [f"AI generation failed: {str(e)}"]

    return suggestions



