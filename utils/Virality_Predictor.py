import os
import re
import requests
import json
import numpy as np
import cv2
from dotenv import load_dotenv
from openai import OpenAI
from typing import List
from collections import Counter
from utils.youtube import YOUTUBE_CATEGORY_MAP
from db.youtube_db import YouTubeDatabase
from sklearn.metrics.pairwise import cosine_similarity
from PIL import Image
from io import BytesIO

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
co = None


def get_youtube_trends(region_code, category_name, max_results=20):
    category_id = None
    for key, value in YOUTUBE_CATEGORY_MAP.items():
            if value.lower() == category_name.lower():
                category_id = key
                break
            
    youtube_api_key = os.getenv("YOUTUBE_API_KEY")
    url = "https://www.googleapis.com/youtube/v3/videos"
    params = {
        "part": "snippet",
        "chart": "mostPopular",
        "regionCode": region_code,
        "maxResults": max_results,
        "videoCategoryId": category_id,
        "key": youtube_api_key
    }

    try:
        response = requests.get(url, params=params)
        data = response.json()

        trending_titles = []
        trending_tags = []

        for item in data.get("items", []):
            snippet = item.get("snippet", {})
            vid_category_id = snippet.get("categoryId")
            if vid_category_id != category_id:
                continue
            trending_titles.append(snippet.get("title", ""))
            trending_tags.extend(snippet.get("tags", []))

        return trending_titles, trending_tags

    except Exception as e:
        print(f"[Trending Fetch Error] {e}")
        return [], []


def cohere_embed(texts):
    if isinstance(texts, str):
        texts = [texts]
    try:
        api_key = os.getenv("COHERE_API_KEY")
        if not api_key:
            raise RuntimeError("Missing COHERE_API_KEY")
        global co
        if co is None:
            try:
                import cohere
            except ImportError:
                raise RuntimeError("cohere package is not installed. Please install it or set COHERE_API_KEY.")
            try:
                co = cohere.ClientV2(api_key)
            except AttributeError:
                co = cohere.Client(api_key)
        try:
            text_inputs = [{"content": [{"type": "text", "text": t}]} for t in texts]
            resp = co.embed(
                inputs=text_inputs,
                model="embed-v4.0",
                input_type="classification",
                embedding_types=["float"],
            )
            return resp.embeddings.float_
        except Exception:
            emb = co.embed(texts=texts, model="embed-english-v3.0")
            return emb.embeddings
    except Exception:
        return [[0.0] * 384 for _ in texts]

def get_viral_samples(channel_id=None):
    like_ratio=0.05
    videos = YouTubeDatabase.get_videos_by_channel_id(channel_id)

    viral_texts = []
    avg_texts = []
    for video in videos:
        views = video.get("view_count", 0)
        likes = video.get("like_count", 0)
       
        if (views > 0 and likes > 0 and likes / views > like_ratio):
            viral_texts.append(video["title"])
        else:
            avg_texts.append(video["title"])

    return viral_texts[:50], avg_texts[:50]

def get_virality_score(text, channel_id=None, trending_titles=None):
    viral_samples, avg_samples = get_viral_samples(channel_id)

    try:
        emb_input = cohere_embed([text])
        emb_viral = cohere_embed(viral_samples)
        emb_avg = cohere_embed(avg_samples)

        if trending_titles:
            emb_trending = cohere_embed(trending_titles[:30])
            trending_sim = cosine_similarity(emb_input, emb_trending)[0].max()
        else:
            trending_sim = 0
            
        viral_sim = cosine_similarity(emb_input, emb_viral)[0].max()
        avg_sim = cosine_similarity(emb_input, emb_avg)[0].max()

        raw_score = (viral_sim + 0.3 * trending_sim - avg_sim + 1) / 2 * 100
        virality_score = round(min(max(raw_score, 0), 100), 2)
        historical_match_score = round(viral_sim * 100, 2)

        return {
            "virality_score": virality_score,
            "historical_match_score": historical_match_score
        }
    except Exception as e:
        print(f"[ERROR] Cohere scoring failed: {e}")
        return 0.0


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
            model="gpt-3.5-turbo",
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

        if len(top_hashtags) < 15:
            ai_tags = get_ai_hashtags(title)
            for tag in ai_tags:
                if tag not in top_hashtags:
                    top_hashtags.append(tag)
            top_hashtags = top_hashtags[:20]
            
        return {
            "hashtags": top_hashtags
        }
    except Exception as e:
        print(f"Error analyzing hashtags for channel {channel_id}: {e}")
        return {
            "hashtags": []
        }

def parse_json_reply(reply: str):
    try:
        match = re.search(r"(\[.*\])", reply, re.DOTALL)
        if match:
            return json.loads(match.group(1))
        else:
            print("No JSON array found in reply.")
            return []
    except json.JSONDecodeError:
        print("Failed to decode JSON:")
        print(reply)
        return []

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
          {{ "idea": "...", "content_type": "..." }},
          {{ "idea": "...", "content_type": "..." }},
          {{ "idea": "...", "content_type": "..." }}
        ]
        Ensure all ideas are different, fresh, and not generic.
    """
    response = client.chat.completions.create(
        model="gpt-3.5-turbo",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.85,
    )
    reply = (response.choices[0].message.content or "").strip()
    ideas = parse_json_reply(reply)
    return ideas if isinstance(ideas, list) else []
    return ideas if isinstance(ideas, list) else []
 

def get_virality_suggestions(content):
    prompt = f"""
     You are a content strategist and analyst.
     Analyze the following caption: \"\"\"{content}\"\"\"
     Respond only in JSON:
     {{
       "vocabulary_appeal": "<short sentence>",
       "vocabulary_score": <float>,
       "suggestions": ["<s1>","<s2>","<s3>"]
     }}
    """
    try:
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.8,
            max_tokens=250
        )
        raw = (response.choices[0].message.content or "").strip()
        data = json.loads(raw)
        return {
            "summary": data.get("vocabulary_appeal", "").strip(),
            "score": round(float(data.get("vocabulary_score", 0.0)), 2),
            "suggestions": data.get("suggestions", [])[:3]
        }
    except Exception as e:
        return {"summary": "Language appeal unclear", "score": 0.0, "suggestions": [f"Internal Server Error: {e}"]}

# Re-add image-aware helpers used by main.py
def get_image_based_analysis(text: str, image_metrics: dict):
    try:
        prompt = f"""
        You are a content strategist and media analyst.
        Caption: \"\"\"{text}\"\"\"
        Image Metrics (JSON): {json.dumps(image_metrics, ensure_ascii=False)}
        Respond ONLY as strict JSON:
        {{
          "vocabulary_appeal": "<short sentence>",
          "vocabulary_score": <float>,
          "suggestions": ["<s1>","<s2>","<s3>"]
        }}
        """.strip()
        resp = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=220,
        )
        raw = (resp.choices[0].message.content or "").strip()
        if raw.startswith("```"):
            raw = raw.strip("`").split("\n", 1)[-1]
        data = json.loads(raw)
        return {
            "vocabulary_appeal": data.get("vocabulary_appeal", "").strip(),
            "vocabulary_score": float(data.get("vocabulary_score", 0.0)),
            "suggestions": (data.get("suggestions") or [])[:3],
        }
    except Exception:
        return {"vocabulary_appeal": "Language appeal unclear", "vocabulary_score": 0.0, "suggestions": []}

def analyze_image_virality(image_bytes: bytes) -> dict:
    image = Image.open(BytesIO(image_bytes)).convert("RGB")
    img_np = np.array(image)
    gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
    brightness = np.mean(gray) / 255
    (B, G, R) = cv2.split(img_np)
    rg = np.abs(R - G)
    yb = np.abs(0.5 * (R + G) - B)
    colorfulness = np.sqrt(np.mean(rg**2) + np.mean(yb**2))
    color_score = min(colorfulness / 100, 1)
    face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5)
    face_score = min(len(faces) / 3, 1)
    virality_score = (brightness * 0.35  + color_score * 0.30 + face_score * 0.35) * 100
    return {
        "brightness": round(brightness, 2),
        "colorfulness": round(colorfulness, 2),
        "faces_detected": len(faces),
        "score": round(virality_score, 2),
    }

