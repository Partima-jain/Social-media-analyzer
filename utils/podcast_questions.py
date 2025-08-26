from typing import List
from fastapi import requests
from openai import OpenAI
import re
import os
import wikipedia
import tweepy
import requests


from dotenv import load_dotenv


load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
OMDB_API_KEY = os.getenv("OMDB_API_KEY")
TWITTER_BEARER_TOKEN = os.getenv("TWITTER_BEARER_TOKEN")

def fetch_wikipedia_data(guest_name: str):
    try:
        summary = wikipedia.summary(guest_name, sentences=3)
        page = wikipedia.page(guest_name)
        sections = {s.lower(): s for s in page.sections}
        recent_projects = []
        key_achievements = []

        if 'filmography' in sections:
            recent_projects = page.section(sections['filmography']).split('\n')[:5]  # get top 5 projects
        if 'awards' in sections:
            key_achievements = page.section(sections['awards']).split('\n')[:5]  # top 5 awards

        return {
            "bio": summary,
            "recent_projects": recent_projects,
            "key_achievements": key_achievements
        }
    except Exception as e:
        print(f"Wikipedia fetch error: {e}")
        return {
            "bio": "",
            "recent_projects": [],
            "key_achievements": []
        }
        
def fetch_omdb_movies(guest_name: str):
    url = f"http://www.omdbapi.com/?s={guest_name}&apikey={OMDB_API_KEY}"
    try:
        response = requests.get(url).json()
        if response.get("Search"):
            return [movie["Title"] for movie in response["Search"][:5]]  # top 5 movies
        return []
    except Exception as e:
        print(f"OMDb fetch error: {e}")
        return []
    

def fetch_twitter_posts(username: str, count: int = 5):
    try:
        client = tweepy.Client(bearer_token=TWITTER_BEARER_TOKEN)
        tweets = client.get_users_tweets(id=username, max_results=count)
        return [t.text for t in tweets.data] if tweets.data else []
    except Exception as e:
        print(f"Twitter fetch error: {e}")
        return []

def fetch_guest_data(guest_name: str, twitter_handle: str = None):
    wiki_data = fetch_wikipedia_data(guest_name)
    movies = fetch_omdb_movies(guest_name)
    tweets = fetch_twitter_posts(twitter_handle) if twitter_handle else []

    return {
        "name": guest_name,
        "profession": wiki_data.get("bio", "Unknown"),
        "recent_projects": movies or wiki_data.get("recent_projects", []),
        "key_achievements": wiki_data.get("key_achievements", []),
        "social_media_posts": tweets,
        "previous_interviews": []
    }


def extract_topics(posts: List[str]) -> List[str]:
    
    topics = set()
    for post in posts:
        # Match capitalized words as potential proper nouns
        matches = re.findall(r'\b[A-Z][a-zA-Z0-9&]+\b', post)
        topics.update(matches)
    return list(topics)

def clean_and_split_questions(text: str) -> List[str]:
    questions = re.split(r'\n|\? ', text)
    questions = [q.strip("-•0123456789. ?") + "?" for q in questions if q.strip()]
    seen = set()
    deduped = []
    for q in questions:
        q_lower = q.lower()
        if q_lower not in seen:
            seen.add(q_lower)
            deduped.append(q)
    return deduped

def generate_questions(guest_data: dict, category: str, gap_topics: List[str], num_questions: int = 3) -> List[dict]:
    prompt = f"""
    Generate {num_questions} unique {category} questions for a podcast guest:

    Name: {guest_data['name']}
    Profession: {guest_data['profession']}
    Recent Projects: {guest_data['recent_projects']}
    Key Achievements: {guest_data['key_achievements']}
    Topics not discussed before: {gap_topics}

    Questions should be engaging, insightful, and suitable for a podcast.
    """
    try:
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=500
        )
        raw_text = response.choices[0].message.content
        questions_list = clean_and_split_questions(raw_text)
        return [{"category": category, "question": q, "source": "AI Generated"} for q in questions_list[:num_questions]]
    except Exception as e:
        print("Error generating questions:", e)
        return []


