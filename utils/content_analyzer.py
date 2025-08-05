from openai import OpenAI
import cohere
import os
import numpy as np
import re
from dotenv import load_dotenv
from db.youtube_db import YouTubeDatabase
from sklearn.metrics.pairwise import cosine_similarity
import json


load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
co = cohere.ClientV2(os.getenv("COHERE_API_KEY"))


def cohere_embed(texts):
    if isinstance(texts, str):
        texts = [texts]
    text_inputs = [{"content": [{"type": "text", "text": t}]} for t in texts]
    response = co.embed(
    inputs=text_inputs,
    model="embed-v4.0",
    input_type="classification",
    embedding_types=["float"],
    )

    return response.embeddings.float_
       
def get_viral_samples(channel_id=None):
    like_ratio=0.05
    videos = YouTubeDatabase.get_videos_by_channel_id(channel_id)

    viral_texts = []
    avg_texts = []
    for video in videos:
        views = video.get("view_count", 0)
        likes = video.get("like_count", 0)
        comments = video.get("comment_count", 0)

       
        if (views > 0 and likes > 0 and likes / views > like_ratio):
            viral_texts.append(video["title"])
        else:
            avg_texts.append(video["title"])

    return viral_texts[:50], avg_texts[:50]

def get_virality_score(text, channel_id=None):
    viral_samples, avg_samples = get_viral_samples(channel_id)

    try:
        emb_input = cohere_embed([text])
        emb_viral = cohere_embed(viral_samples)
        emb_avg = cohere_embed(avg_samples)

        viral_sim = cosine_similarity(emb_input, emb_viral)[0].max()
        avg_sim = cosine_similarity(emb_input, emb_avg)[0].max()

        raw_score = (viral_sim - avg_sim + 1) / 2 * 100
        return round(min(max(raw_score, 0), 100), 2)
    except Exception as e:
        print(f"[ERROR] Cohere scoring failed: {e}")
        return 0.0



def parse_scores(raw_text: str):
    try:
        scores = {}
        platform_scores = {}

        for line in raw_text.splitlines():
            line = line.strip()
            if not line or ':' not in line:
                continue

            key, rest = line.split(":", 1)
            key = key.strip().lower()
            match = re.search(r"\d+", rest)

            if not match:
                continue

            score = int(match.group())

            if key in {"clarity", "intrigue", "virality"}:
                scores[key] = score
            elif key.startswith("instagram") or key.startswith("youtube") or key.startswith("podcast"):
                platform_scores[key] = score

        scores["platform_fit"] = platform_scores
        return scores

    except Exception as e:
        print(f"[ERROR] Score parsing failed: {e}")
        return {
            "clarity": 0,
            "intrigue": 0,
            "virality": 0,
            "platform_fit": {
                "instagram reel": 0,
                "youtube short": 0,
                "youtube video": 0,
                "podcast": 0
            }
        }
    
def evaluate_content(text: str):
    prompt = f"""
    You are a world-class strategist specializing in analyzing **captions and hooks** used in short-form and long-form video content. You deeply understand how these elements impact viewer behavior across platforms like Instagram, YouTube, and podcasts, accounting for cultural, linguistic, and regional nuances.

    Analyze the following **caption or hook** — this may represent either the visual text shown to the viewer, or the spoken opening lines of a video. Evaluate it across three key criteria:

    ---

    1. **Clarity (0–100)**  
    → How easily can a broad audience understand the message or value being communicated? Consider simplicity, structure, directness, and clarity of intent.

    2. **Intrigue (0–100)**  
    → How well does it create curiosity, emotional pull, suspense, or a sense of novelty that encourages viewers to keep watching or listening?

    3. **Platform Fit (0–100 per platform)**  
    → How well does the **style, structure, tone, and engagement style** of the caption or hook align with the following platforms:
    - Instagram Reels
    - YouTube Shorts
    - YouTube Videos (long-form)
    - Podcasts
    ---
    Respond **strictly** in this format:

    Clarity: <score> - <brief reason>  
    Intrigue: <score> - <brief reason>  
    Platform Fit:  
     Instagram Reels: <score> - <brief reason>  
     YouTube Shorts: <score> - <brief reason>  
     YouTube Videos: <score> - <brief reason>  
     Podcast: <score> - <brief reason>
    ---
    Video Content (caption or Hook content):
    "{text}"
    """
    response = client.chat.completions.create(
        model="gpt-4",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3
    )
    scores = parse_scores(response.choices[0].message.content.strip())
    return scores


def get_appealing_percentages(text: str):
    prompt = f"""
You are a cultural analyst and cation strategist.
Analyze the following **caption or video hook**, and estimate what percentage of its appeal aligns with each of the following age groups based on tone, references, style, and emotional triggers:
- **Gen Z (1997–2012)**: Internet-native, fast-paced, meme-driven, informal, irony-heavy
- **Millennials (1981–1996)**: Emotionally engaging, nostalgic, structured, socially conscious
- **Gen X (1965–1980)**: Practical, direct, skeptical, prefers substance and clarity
Hook:{text}

Respond only in this JSON format:
{{
  "Gen Z": <percent>,
  "Millennials": <percent>,
  "Gen X": <percent>
}}
    """

    response = client.chat.completions.create(
        model="gpt-4",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.4
    )
    return json.loads(response.choices[0].message.content.strip())


tones = [
    "Bold",
  "Playful",
  "Serious",
  "Persuasive",
  "Informative",
  "Conversational",
  "Optimistic",
  "Humorous",
  "Confident",
  "Friendly",
  "Professional",
  "Empowering",
  "Authentic",
  "Urgent",
  "Inspirational",
  "Caring",
  "Sincere",
  "Direct",
  "Thoughtful",
  "Engaging",
  "Creative",
  "Passionate",
  "Respectful",
  "Witty",
  "Inspirational",
  "Emotional",
  "Authoritative",
  "Casual",
  "Educational",
  "Controversial",
  "Urgent",
  "Professional",
  "Empathetic",
  "Dramatic",
  "Minimalist",
  "Conversational",
  "Nostalgic"
]

def get_modify_content(content:str, tone:str):
    prompt = f"""
You are a culturally aware, multilingual copywriter specializing in tone shifts.

Your task is to rewrite the given content using the desired tone. Tone must be clearly reflected in sentence structure, word choice, and rhythm — **not just vocabulary**.

Do NOT translate regional expressions into English.
Maintain hashtags and original language unless instructed otherwise.
Respect code-mixed format (Hindi + English,Punjabi + English, Gujrati etc) if used.
Content:"{content}"
Desired Tone: "{tone}"
Respond ONLY with the rewritten content — no extra text, no explanation, no quotation marks.

"""
    response = client.chat.completions.create(
        model="gpt-4",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3
    )
    return response.choices[0].message.content.strip()

