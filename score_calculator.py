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
    weights = {
        'engagement_rate': 0.25,
        'posting_consistency': 0.15,
        'follower_growth': 0.2,
        'platform_diversity': 0.1,
        'content_velocity': 0.15,
        'weekly_progress': 0.15
    }

    score = sum(data[key] * weights[key] for key in data)
    return round(score, 2)