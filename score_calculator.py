import logging

log = logging.getLogger(__name__)

def calculate_brand_score(data):
    """
    Calculate brand score from engagement metrics.
    
    Args:
        data (dict): Brand metrics including engagement rate, posting consistency,
                    follower growth, platform diversity, content velocity, and weekly progress
    
    Returns:
        float: Final score out of 100
    """
    log.info("Calculating brand score")
    log.debug(f"Input data: {data}")
    
    try:
        # Define score weights for different metrics
        weights = {
            'engagement_rate': 0.25,
            'posting_consistency': 0.15,
            'follower_growth': 0.2,
            'platform_diversity': 0.1,
            'content_velocity': 0.15,
            'weekly_progress': 0.15
        }

        # Handle missing data points
        missing_keys = [key for key in weights.keys() if key not in data]
        if missing_keys:
            log.warning(f"Missing keys in score data: {missing_keys}")
            for key in missing_keys:
                data[key] = 0

        # Calculate weighted score
        score = sum(data[key] * weights[key] for key in weights.keys())
        final_score = round(score, 2)
        
        log.info(f"Calculated brand score: {final_score}")
        log.debug(f"Score breakdown: {[(key, data[key], weights[key], data[key] * weights[key]) for key in weights.keys()]}")
        
        return final_score
        
    except Exception as e:
        log.error(f"Error calculating brand score: {e}")
        log.error(f"Input data was: {data}")
        
        # Return default score on error
        return 50.0