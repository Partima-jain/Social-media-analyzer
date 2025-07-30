import json
from typing import List
from openai import OpenAI
import os
from dotenv import load_dotenv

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


def get_growth_suggestions(follower_count: str):
   
    prompt = f"""
        You are a growth strategist for influencers and personal brands.
        Based on the fact that the influencer has {follower_count} followers,
        give 3 highly strategic, creative, and actionable market growth strategies.
        Output only the 3 strategies in bullet points.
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

