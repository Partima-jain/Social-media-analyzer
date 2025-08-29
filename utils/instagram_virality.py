import random
from db.instagram_db import InstagramDatabase
import requests
import os
from openai import OpenAI

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

def get_instagram_trends(username, max_results=10):
    # Fetch captions from Instagram posts in the database
    captions = []
    try:
        user = InstagramDatabase.get_instagram_credentials_by_username(username)
        if user:
            user_id = user.get("user_id")
            profile_and_media = InstagramDatabase.get_instagram_profile_and_media(user_id)
            media_data = profile_and_media.get("media_data", []) if profile_and_media else []
            for post in media_data:
                caption = post.get("caption")
                if caption:
                    captions.append(caption)
    except Exception:
        pass

    if not captions:
        captions = [
            "Check out my latest post!", "Behind the scenes!", "New collab!", "Giveaway time!", "Transformation Tuesday!",
            "Monday Motivation!", "Weekend Vibes!", "OOTD", "Travel Diaries", "Foodie Life"
        ]

    trending_tags = []
    try:
        from pytrends.request import TrendReq
        pytrends = TrendReq(hl='en-US', tz=360)
        kw_list = [username]
        pytrends.build_payload(kw_list, cat=0, timeframe='now 7-d', geo='', gprop='')
        related_queries = pytrends.related_queries()
        hashtags = set()
        for kw in related_queries.values():
            if kw and kw.get('top') is not None:
                for row in kw['top'].to_dict('records'):
                    tag = row.get('query', '')
                    if tag:
                        hashtags.add(f"#{tag.replace(' ', '').lower()}")
        trending_tags = list(hashtags)
    except Exception:
        trending_tags = [
            "#instagood", "#photooftheday", "#fashion", "#beautiful", "#happy", "#cute",
            "#tbt", "#like4like", "#followme", "#picoftheday", "#instadaily"
        ]

    # Shuffle and limit
    random.shuffle(captions)
    random.shuffle(trending_tags)
    return captions[:max_results], trending_tags[:max_results]

def get_instagram_virality_score(content, username, trending_titles=None):
    base_score = 50.0

    try:
        user = InstagramDatabase.get_instagram_credentials_by_username(username)
        avg_likes = avg_comments = followers = 0
        if user:
            user_id = user.get("user_id")
            profile_and_media = InstagramDatabase.get_instagram_profile_and_media(user_id)
            profile_data = profile_and_media.get("profile_data", {}) if profile_and_media else {}
            followers = profile_data.get("followers_count", 0)
            media_data = profile_and_media.get("media_data", []) if profile_and_media else []
            if media_data:
                likes = [post.get("like_count", 0) for post in media_data if post.get("like_count") is not None]
                comments = [post.get("comments_count", 0) for post in media_data if post.get("comments_count") is not None]
                avg_likes = sum(likes) / len(likes) if likes else 0
                avg_comments = sum(comments) / len(comments) if comments else 0

        engagement_rate = ((avg_likes + avg_comments) / followers) if followers > 0 else 0
        if engagement_rate > 0.05:
            base_score += 10
        elif engagement_rate > 0.02:
            base_score += 5
        elif engagement_rate < 0.01:
            base_score -= 5
    except Exception:
        pass

    if trending_titles:
        matches = sum(1 for t in trending_titles if t.lower() in content.lower())
        base_score += matches * 5

    if len(content) > 100:
        base_score += 10
    elif len(content) < 40:
        base_score -= 5

    hashtag_count = content.count("#")
    if hashtag_count >= 5:
        base_score += 5
    elif hashtag_count == 0:
        base_score -= 5

    score = min(100.0, max(10.0, base_score + random.uniform(-3, 3)))
    historical_match_score = min(100.0, max(10.0, base_score + random.uniform(-8, 8)))
    return {"virality_score": round(score, 2), "historical_match_score": round(historical_match_score, 2)}

def get_instagram_hashtag_recommendations(username, trending_titles, trending_tags):

    hashtags_from_captions = set()
    try:
        user = InstagramDatabase.get_instagram_credentials_by_username(username)
        if user:
            user_id = user.get("user_id")
            profile_and_media = InstagramDatabase.get_instagram_profile_and_media(user_id)
            media_data = profile_and_media.get("media_data", []) if profile_and_media else []
            for post in media_data:
                caption = post.get("caption", "")
                hashtags_in_caption = [word for word in caption.split() if word.startswith("#")]
                hashtags_from_captions.update(hashtags_in_caption)
    except Exception:
        pass

    all_tags = list(hashtags_from_captions) + [tag for tag in trending_tags if tag not in hashtags_from_captions]
    random.shuffle(all_tags)
    return {"hashtags": all_tags[:10]}

def get_instagram_virality_suggestions(content):
    prompt = f"""
    You are a social media strategist specializing in Instagram content.
    Analyze the following Instagram caption for virality and engagement:
    \"\"\"{content}\"\"\"
    Respond ONLY in JSON:
    {{
      "score": <float, 0-100>,
      "suggestions": ["<suggestion1>", "<suggestion2>", "<suggestion3>"],
      "vocabulary_score": <float, 0-100>
    }}
    Suggestions should be actionable, specific, and tailored for Instagram.
    """
    try:
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=200
        )
        raw = (response.choices[0].message.content or "").strip()
        if raw.startswith("```"):
            raw = raw.strip("`").split("\n", 1)[-1]
        data = {}
        try:
            import json
            data = json.loads(raw)
        except Exception:
            data = {"score": 75, "suggestions": ["Try using more engaging captions.", "Use trending hashtags.", "Post at optimal times."], "vocabulary_score": 80}
        return {
            "score": float(data.get("score", 75)),
            "suggestions": data.get("suggestions", ["Try using more engaging captions.", "Use trending hashtags.", "Post at optimal times."]),
            "vocabulary_score": float(data.get("vocabulary_score", 80))
        }
    except Exception:
        suggestions = []
        content_lower = content.lower()
        hashtag_count = content.count("#")
        if len(content) < 50:
            suggestions.append("Increase caption length for better storytelling and engagement.")
        elif len(content) > 200:
            suggestions.append("Keep captions concise and focused for higher retention.")
        if hashtag_count == 0:
            suggestions.append("Add relevant hashtags to boost discoverability.")
        elif hashtag_count < 3:
            suggestions.append("Use at least 5-10 relevant hashtags for optimal reach.")
        elif hashtag_count > 15:
            suggestions.append("Limit hashtags to 10-15 to avoid spammy appearance.")
        if "giveaway" in content_lower:
            suggestions.append("Include clear instructions and rules for your giveaway.")
        if "link in bio" not in content_lower and ("bio" in content_lower or "visit" in content_lower):
            suggestions.append("Mention 'link in bio' to drive traffic to your profile link.")
        if "comment" not in content_lower:
            suggestions.append("Encourage your audience to comment or share their thoughts.")
        suggestions.append("Post when your audience is most active (e.g., evenings, weekends).")
        if "question" not in content_lower and "?" not in content:
            suggestions.append("Ask a question to encourage more comments and interaction.")
        vocab_score = 80
        if len(content) > 100:
            vocab_score += 5
        if hashtag_count >= 5:
            vocab_score += 3
        vocab_score = min(100, vocab_score)
        return {
            "score": 75,
            "suggestions": suggestions or ["Try using more engaging captions.", "Use trending hashtags.", "Post at optimal times."],
            "vocabulary_score": vocab_score
        }

def suggest_instagram_content(followers, trending_context):
    prompt = f"""
    You are an expert Instagram content strategist.
    The influencer has {followers} followers.
    Trending topics/captions: {trending_context}
    Suggest 3 unique, creative, and actionable Instagram content ideas (not generic), each with a recommended content type (e.g., Reel, Story, Carousel, Live).
    Respond ONLY as a JSON array:
    [
      {{ "idea": "...", "content_type": "..." }},
      {{ "idea": "...", "content_type": "..." }},
      {{ "idea": "...", "content_type": "..." }}
    ]
    """
    try:
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.8,
            max_tokens=220
        )
        raw = (response.choices[0].message.content or "").strip()
        if raw.startswith("```"):
            raw = raw.strip("`").split("\n", 1)[-1]
        import json
        ideas = json.loads(raw)
        return ideas if isinstance(ideas, list) else []
    except Exception:
        if followers < 1000:
            base = "Share authentic personal stories, behind-the-scenes moments, or daily routines to connect with your audience."
        elif followers < 10000:
            base = "Engage your audience with interactive posts, Q&A sessions, polls, or challenges. Collaborate with micro-influencers in your niche."
        elif followers < 100000:
            base = "Leverage user-generated content, announce giveaways, and share expert tips or tutorials to build authority."
        else:
            base = "Announce major collaborations, exclusive offers, or host live sessions to maintain high engagement with your large audience."
        return [
            {"idea": f"{base} Trending topics/captions: {trending_context}", "content_type": "Reel"},
            {"idea": "Create a carousel post summarizing trending topics with your own insights.", "content_type": "Carousel"},
            {"idea": "Host a live Q&A about a trending topic.", "content_type": "Live"}
        ]
