import json
from typing import List
from openai import OpenAI
import os
from db.youtube_db import YouTubeDatabase
from collections import Counter
import re
from dotenv import load_dotenv
from db.brand_score import get_brand_score

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

def get_ai_hashtags(title):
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

def get_hashtag_recommendations(channel_id: str, title: str, trending_titles: List[str], trending_tags: List[str]):
    try:
        
        hashtag_pattern = re.compile(r"#\w+")
        all_hashtags = []
        videos = YouTubeDatabase.get_videos_by_channel_id(channel_id)
        
        for video in videos:
            video_title = video.get("title", "")
            all_hashtags.extend(hashtag_pattern.findall(video_title))

        for trend_title in trending_titles:
            all_hashtags.extend(hashtag_pattern.findall(trend_title))

        all_hashtags.extend([f"#{tag}" for tag in trending_tags if tag])

        cleaned = [tag.lower() for tag in all_hashtags if tag.strip()]
        top_hashtags = [tag for tag, _ in Counter(cleaned).most_common(20)]

        if not top_hashtags:
            top_hashtags = get_ai_hashtags(title)
        
        return {
            "hashtags": top_hashtags
        }
    except Exception as e:
        print(f"Error analyzing hashtags for channel {channel_id}: {e}")
        return {
            "hashtags": []
        }

def suggest_content(followers: str, domain: str, trending_context: str = ""):
    trending_part = (
        f"\n\nHere are some currently trending topics in this niche: {trending_context}\n"
        "Use these as inspiration to make your suggestions highly relevant and timely."
        if trending_context else ""
    )
    prompt = f"""
        You are a top-tier content strategist. An influencer with "{followers}" followers in the "{domain}" niche needs unique and impactful content ideas to grow their brand.
        {trending_part}

        Suggest 3 different ideas. For each idea, include:
        1. A creative and realistic content concept.
        2. The most suitable content type (e.g., Reel, Story, Carousel, Short, Live, Tutorial).

        Return the response in this JSON array format:
        [
        {{
            "idea": "...",
            "content_type": "..."
        }},
        ...
        ]
        Ensure all ideas are different, fresh, and not generic.
        """

    response = client.chat.completions.create(
        model="gpt-4",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.85,
    )

    reply = response.choices[0].message.content.strip()

    try:
        return json.loads(reply)
    except json.JSONDecodeError:
        print("Failed to parse JSON from model:")
        print(reply)
        return []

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
            model="gpt-4",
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

