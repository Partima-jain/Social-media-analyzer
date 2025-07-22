import logging

logger = logging.getLogger(__name__)

def calculate_brand_score(data):
    """
    Expects dict:
    {
        'engagement_rate': float,
        'posting_consistency': float,
        'follower_growth': float,
        'platform_diversity': int,
        'content_velocity': float,
        'weekly_progress': float
    }
    Returns final score out of 100
    """
    logger.info("Calculating brand score")
    logger.debug(f"Input data: {data}")
    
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
            logger.warning(f"Missing keys in score data: {missing_keys}")
            for key in missing_keys:
                data[key] = 0

        score = sum(data[key] * weights[key] for key in weights.keys())
        final_score = round(score, 2)
        
        logger.info(f"Calculated brand score: {final_score}")
        logger.debug(f"Score breakdown: {[(key, data[key], weights[key], data[key] * weights[key]) for key in weights.keys()]}")
        
        return final_score
        
    except Exception as e:
        logger.error(f"Error calculating brand score: {e}")
        logger.error(f"Input data was: {data}")
        
        return 50.0