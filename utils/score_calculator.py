import logging

log = logging.getLogger(__name__)

def create_default_metrics(platform="instagram"):
    if platform == "instagram":
        return {
            "posts": 50,
            "followers": 1000,
            "avg_likes": 25,
            "avg_comments": 3,
            "error": "Default data used"
        }
    return {
        "videos": 25,
        "subscribers": 750,
        "avg_views": 150,
        "avg_likes": 8,
        "avg_comments": 2,
        "error": "Default data used"
    }
def calculate_brand_score(data):
    
    log.info("Calculating brand score")
    log.debug(f"Input data: {data}")
    
    try:
        weights = {
            'engagement_rate': 0.25,
            'posting_consistency': 0.15,
            'follower_growth': 0.2,
            'platform_diversity': 0.1,
            'content_velocity': 0.15,
            'weekly_progress': 0.15
        }

        missing_keys = [key for key in weights.keys() if key not in data]
        if missing_keys:
            log.warning(f"Missing keys in score data: {missing_keys}")
            for key in missing_keys:
                data[key] = 0

        score = sum(data[key] * weights[key] for key in weights.keys())
        final_score = round(score, 2)
        
        log.info(f"Calculated brand score: {final_score}")
        log.debug(f"Score breakdown: {[(key, data[key], weights[key], data[key] * weights[key]) for key in weights.keys()]}")
        return final_score
        
    except Exception as e:
        log.error(f"Error calculating brand score: {e}")
        log.error(f"Input data was: {data}")
        
        return 50.0