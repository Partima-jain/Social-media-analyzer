import json
from typing import List
from openai import OpenAI
import os
from dotenv import load_dotenv
from db.snapshot import get_latest_snapshots

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

def suggest_content(followers: str, domain: str):
    prompt = f"""
        You are a top-tier content strategist. A influencer with "{followers}" followers  in the "{domain}" niche needs unique and impactful content ideas to grow their brand.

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
    
    snapshots = get_latest_snapshots(channel_id)
    if not snapshots:
        return ["No data found for this channel. Please generate a brand score first."]

    if len(snapshots) == 1:
        snap = snapshots[0]
        prompt = f"""
            You are a growth strategist for influencers and personal brands.
            Here are the latest metrics for a channel:
            Followers: {snap['followers']}
            Subscribers: {snap['subscribers']}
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
            Followers: {latest['followers']}
            Subscribers: {latest['subscribers']}
            Engagement Rate: {latest['engagement_rate']}
            Posting Consistency: {latest['posting_consistency']}
            Follower Growth: {latest['follower_growth']}
            Platform Diversity: {latest['platform_diversity']}
            Content Velocity: {latest['content_velocity']}
            Weekly Progress: {latest['weekly_progress']}
            Brand Score: {latest['brand_score']}
            Tier: {latest['tier']}
            Previous Metrics:
            Followers: {previous['followers']}
            Subscribers: {previous['subscribers']}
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

