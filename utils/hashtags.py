from db.youtube_db import YouTubeDatabase
from collections import Counter
import re
import openai
import os

openai.api_key = os.getenv("OPENAI_API_KEY")

def get_ai_hashtags(title) -> list[str]:
    prompt = (
        "You are a social media expert specializing in YouTube content optimization.\n\n"
        f"Generate a list of 20 unique, relevant, and trending hashtags for the following YouTube video title:\n\n"
        f"Title: {title}\n\n"
        "The hashtags should:\n"
        "- Be popular and currently trending.\n"
        "- Be relevant to the title's topic.\n"
        "- Include a mix of broad and niche tags.\n"
        "- Be short (1–3 words max).\n"
        "- Use lowercase.\n"
        "- Only include hashtags (no explanations, no extra text).\n\n"
        "Return the hashtags in a comma-separated list like: #example1, #example2, #example3..."
    )

    try:
        client = openai.OpenAI()
        response = client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            max_tokens=100,
        )
        result_text = response.choices[0].message.content
        ai_hashtags = re.findall(r"#\w+", result_text)
        return list(set(tag.lower() for tag in ai_hashtags))[:20]
    except Exception as e:
        print(f"AI hashtag generation failed: {e}")
        return []

def get_hashtag_recommendations(channel_id: str, title: str):
    try:
        videos = YouTubeDatabase.get_videos_by_channel_id(channel_id)

        if not videos:
            return {
                "top_hashtags": [],
                "recommended_trending_hashtags": []
            }

        hashtag_pattern = re.compile(r"#\w+")
        all_hashtags = []
        
        for video in videos:
            title = video.get("title", "")
            hashtags = hashtag_pattern.findall(title)
            all_hashtags.extend([tag.lower() for tag in hashtags])

        hashtag_counts = Counter(all_hashtags)
        top_hashtags = hashtag_counts.most_common(10)
        ai_generated = get_ai_hashtags(title)
        
        return {
            "top_hashtags": [{"tag": tag, "count": count} for tag, count in top_hashtags],
            "recommended_hashtags": ai_generated
        }

    except Exception as e:
        print(f"Error analyzing hashtags for channel {channel_id}: {e}")
        return {
            "top_hashtags": [],
            "recommended_trending_hashtags": []
        }
        
