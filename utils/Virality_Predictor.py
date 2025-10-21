import os
import re
import requests
import json
import numpy as np
import cv2
from dotenv import load_dotenv
from openai import OpenAI
from typing import List, Dict, Any
from collections import Counter
from utils.youtube import YOUTUBE_CATEGORY_MAP
from db.youtube_db import YouTubeDatabase
from sklearn.metrics.pairwise import cosine_similarity
from utils.lazy_models import get_sentence_model
from PIL import Image
import math
from io import BytesIO

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
_sentence_transformer = None

def get_sentence_transformer():
    global _sentence_transformer
    if _sentence_transformer is None:
        try:
            from sentence_transformers import SentenceTransformer
            _sentence_transformer = SentenceTransformer('all-MiniLM-L6-v2')
        except ImportError:
            print("sentence-transformers not installed. Using fallback.")
            _sentence_transformer = False
    return _sentence_transformer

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


def sentence_embed(texts):
    if isinstance(texts, str):
        texts = [texts]
    model = get_sentence_model()
    if not model:
        return [[0.0] * 384 for _ in texts]
    try:
        return model.encode(texts)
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
        emb_input = sentence_embed([text])
        emb_viral = sentence_embed(viral_samples) if viral_samples else [[0.0] * 384]
        emb_avg = sentence_embed(avg_samples) if avg_samples else [[0.0] * 384]

        if (isinstance(emb_input, list) and all(all(x == 0.0 for x in row) for row in emb_input)) or \
           (isinstance(emb_viral, list) and all(all(x == 0.0 for x in row) for row in emb_viral)):
            raise RuntimeError("Sentence transformer embeddings returned zero vectors")

        if trending_titles:
            emb_trending = sentence_embed(trending_titles[:30])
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
        print(f"[ERROR] Embedding scoring failed: {e}")
        return _fallback_virality_score(text, viral_samples, avg_samples, trending_titles)

def _fallback_virality_score(text, viral_samples, avg_samples, trending_titles=None):
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        
        all_texts = [text] + viral_samples + avg_samples
        if trending_titles:
            all_texts.extend(trending_titles[:30])
        
        vectorizer = TfidfVectorizer(max_features=1000, stop_words='english')
        tfidf_matrix = vectorizer.fit_transform(all_texts)
        
        text_vector = tfidf_matrix[0:1]
        viral_vectors = tfidf_matrix[1:1+len(viral_samples)]
        avg_vectors = tfidf_matrix[1+len(viral_samples):1+len(viral_samples)+len(avg_samples)]
        
        viral_sim = cosine_similarity(text_vector, viral_vectors).max() if len(viral_samples) > 0 else 0
        avg_sim = cosine_similarity(text_vector, avg_vectors).max() if len(avg_samples) > 0 else 0
        
        if trending_titles:
            trending_start = 1 + len(viral_samples) + len(avg_samples)
            trending_vectors = tfidf_matrix[trending_start:trending_start+len(trending_titles[:30])]
            trending_sim = cosine_similarity(text_vector, trending_vectors).max()
        else:
            trending_sim = 0
        
        raw_score = (viral_sim + 0.3 * trending_sim - avg_sim + 1) / 2 * 100
        virality_score = round(min(max(raw_score, 0), 100), 2)
        historical_match_score = round(viral_sim * 100, 2)
        
        return {
            "virality_score": virality_score,
            "historical_match_score": historical_match_score
        }
    except Exception as e:
        print(f"[ERROR] Fallback scoring also failed: {e}")
        return {
            "virality_score": 50.0,
            "historical_match_score": 25.0
        }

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
 

def get_virality_suggestions(content):
    prompt = f"""
     You are a content strategist and analyst.
     Analyze the following caption: \"\"\"{content}\"\"\"
     vocabulary_score should be out of 0-100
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

def get_image_based_analysis(text: str, image_metrics: dict):
    try:
        prompt = f"""
        You are a content strategist and media analyst.
        Caption: \"\"\"{text}\"\"\"
        vocabulary_score should be out of 0-100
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

def predict_potential_views(
    virality_score: float,
    followers: int,
    platform: str = "youtube",
    content_type: str = "video",
    category: str = None,
    duration: float = None,
    thumbnail_score: float = None,
    caption_sentiment: float = None,
    hashtags_quality: float = None,
    audio_trend_score: float = None,
    visual_tempo: float = None,
    posting_consistency: float = None,
    posting_time_score: float = None,
    platform_trend_score: float = None,
    recent_engagement_velocity: float = None,
    topic_trend_score: float = None,
    follower_growth_rate: float = None,
    avg_engagement_rate: float = None,
    posting_frequency: float = None,
    audience_retention: float = None,
    past_virality_ratio: float = None,
    niche_consistency: float = None
) -> Dict[str, Any]:
   
    try:
        followers = int(followers) if followers is not None and str(followers).isdigit() else 0
        virality_score = float(virality_score) if virality_score is not None else 0.0
        
        if followers <= 0:
            return {"predicted_views": 0, "error": "Invalid follower count"}

        def normalize(value, default=0.5):
            try:
                if value is None:
                    return default
                if isinstance(value, str):
                    if value.strip() == "" or value.lower() in ['none', 'null']:
                        return default
                    value = float(value)
                elif not isinstance(value, (int, float)):
                    return default
                
                if math.isnan(value) or math.isinf(value):
                    return default
                    
                return min(max(float(value) / 100.0, 0), 1)
            except (ValueError, TypeError):
                return default

        platform_configs = {
            "youtube": {
                "base_reach_rate": 0.12,
                "viral_multiplier": 3.0,
                "max_reach_factor": 25,
                "weights": {
                    "virality_score": 0.20,
                    "thumbnail_score": 0.15,
                    "audience_retention": 0.12,
                    "avg_engagement_rate": 0.10,
                    "duration": 0.08,
                    "recent_engagement_velocity": 0.07,
                    "topic_trend_score": 0.06,
                    "caption_sentiment": 0.05,
                    "platform_trend_score": 0.05,
                    "hashtags_quality": 0.04,
                    "past_virality_ratio": 0.04,
                    "posting_time_score": 0.02,
                    "niche_consistency": 0.02
                }
            },
            "instagram": {
                "base_reach_rate": 0.08,
                "viral_multiplier": 4.0,
                "max_reach_factor": 30,
                "weights": {
                    "virality_score": 0.18,
                    "hashtags_quality": 0.12,
                    "visual_tempo": 0.10,
                    "avg_engagement_rate": 0.10,
                    "recent_engagement_velocity": 0.08,
                    "audio_trend_score": 0.08,
                    "caption_sentiment": 0.07,
                    "topic_trend_score": 0.06,
                    "platform_trend_score": 0.06,
                    "posting_time_score": 0.05,
                    "past_virality_ratio": 0.04,
                    "posting_consistency": 0.03,
                    "niche_consistency": 0.03
                }
            }
        }
        
        config = platform_configs.get(platform.lower(), platform_configs["youtube"])
        weights = config["weights"]
        print(f"[DEBUG] Using platform config for: {platform.lower()}")
        
        factor_scores = {}
        
        print("[DEBUG] Calculating factor scores...")
        factor_scores["virality_score"] = normalize(virality_score)
        factor_scores["caption_sentiment"] = normalize(caption_sentiment, 0.6)
        factor_scores["hashtags_quality"] = normalize(hashtags_quality, 0.5)
        
        factor_scores["thumbnail_score"] = normalize(thumbnail_score, 0.7)
        factor_scores["visual_tempo"] = normalize(visual_tempo, 0.6)
        factor_scores["audio_trend_score"] = normalize(audio_trend_score, 0.5)
        
        try:
            if duration is not None and isinstance(duration, (int, float)) and not math.isnan(duration):
                if platform.lower() == "youtube":
                    if 8 <= duration <= 12:
                        duration_score = 1.0
                    elif 4 <= duration < 8 or 12 < duration <= 20:
                        duration_score = 0.8
                    elif 1 <= duration < 4 or 20 < duration <= 30:
                        duration_score = 0.6
                    else:
                        duration_score = 0.4
                else:
                    if 0.25 <= duration <= 1.0:
                        duration_score = 1.0
                    elif duration <= 0.25 or 1.0 < duration <= 2.0:
                        duration_score = 0.7
                    else:
                        duration_score = 0.4
                factor_scores["duration"] = duration_score
            else:
                factor_scores["duration"] = 0.6
        except (TypeError, ValueError):
            factor_scores["duration"] = 0.6
        
        # Channel Performance Factors with safe handling
        try:
            if avg_engagement_rate is not None:
                engagement_normalized = normalize(float(avg_engagement_rate) * 25, 0.5)
            else:
                engagement_normalized = 0.5
            factor_scores["avg_engagement_rate"] = engagement_normalized
        except (TypeError, ValueError):
            factor_scores["avg_engagement_rate"] = 0.5
            
        factor_scores["recent_engagement_velocity"] = normalize(recent_engagement_velocity, 0.5)
        factor_scores["audience_retention"] = normalize(audience_retention, 0.6)
        factor_scores["past_virality_ratio"] = normalize(past_virality_ratio, 0.3)
        
        factor_scores["topic_trend_score"] = normalize(topic_trend_score, 0.5)
        factor_scores["platform_trend_score"] = normalize(platform_trend_score, 0.5)
        factor_scores["posting_time_score"] = normalize(posting_time_score, 0.6)
        
        factor_scores["posting_consistency"] = normalize(posting_consistency, 0.6)
        factor_scores["niche_consistency"] = normalize(niche_consistency, 0.7)
        
        try:
            if follower_growth_rate is not None and isinstance(follower_growth_rate, (int, float)):
                if follower_growth_rate >= 5:
                    growth_score = 1.0
                elif follower_growth_rate >= 2:
                    growth_score = 0.8
                elif follower_growth_rate >= 0:
                    growth_score = 0.6
                else:
                    growth_score = 0.3
                factor_scores["follower_growth"] = growth_score
            else:
                factor_scores["follower_growth"] = 0.6
        except (TypeError, ValueError):
            factor_scores["follower_growth"] = 0.6

        try:
            if posting_frequency is not None and isinstance(posting_frequency, (int, float)):
                if 3 <= posting_frequency <= 5:
                    freq_score = 1.0
                elif 1 <= posting_frequency < 3 or 5 < posting_frequency <= 7:
                    freq_score = 0.8
                else:
                    freq_score = 0.5
                factor_scores["posting_frequency"] = freq_score
            else:
                factor_scores["posting_frequency"] = 0.6
        except (TypeError, ValueError):
            factor_scores["posting_frequency"] = 0.6
        
        weighted_score = 0.0
        total_weight = 0.0
        
        for factor, score in factor_scores.items():
            weight = weights.get(factor, 0.01)
            if isinstance(score, (int, float)) and not math.isnan(score):
                weighted_score += score * weight
                total_weight += weight
        
        if "follower_growth" in factor_scores and isinstance(factor_scores["follower_growth"], (int, float)):
            weighted_score += factor_scores["follower_growth"] * 0.02
            total_weight += 0.02
        if "posting_frequency" in factor_scores and isinstance(factor_scores["posting_frequency"], (int, float)):
            weighted_score += factor_scores["posting_frequency"] * 0.02
            total_weight += 0.02
        
        final_score = weighted_score / total_weight if total_weight > 0 else 0.5
        
        category_multipliers = {
            "Entertainment": 1.4, "Comedy": 1.5, "Music": 1.3, "Gaming": 1.2,
            "Education": 1.0, "Technology": 0.9, "News & Politics": 0.8,
            "Sports": 1.3, "Travel": 1.1, "Food": 1.2, "Fashion": 1.1, "Lifestyle": 1.0
        }
        category_mult = category_multipliers.get(category, 1.1) if category else 1.1
        
        if followers < 1000:
            tier_multiplier = 0.8
            base_reach_rate = config["base_reach_rate"] * 1.5
        elif followers < 10000:
            tier_multiplier = 1.0
            base_reach_rate = config["base_reach_rate"] * 1.2
        elif followers < 100000:
            tier_multiplier = 1.2
            base_reach_rate = config["base_reach_rate"]
        elif followers < 1000000:
            tier_multiplier = 1.4
            base_reach_rate = config["base_reach_rate"] * 0.9
        else:
            tier_multiplier = 1.6
            base_reach_rate = config["base_reach_rate"] * 0.8
        
        base_views = int(followers * base_reach_rate * category_mult * tier_multiplier)
        
        quality_multiplier = max(1 + (final_score - 0.5) * 2, 0.1)  # Ensure minimum multiplier
        virality_multiplier = max(1 + (factor_scores.get("virality_score", 0.5) * config["viral_multiplier"]), 1.0)
        
        predicted_views = int(base_views * quality_multiplier * virality_multiplier)
        
        if final_score > 0.7:
            viral_reach = int(followers * config["max_reach_factor"] * (final_score - 0.7) / 0.3 * 0.1)
            predicted_views += viral_reach
        
        min_views = max(int(followers * 0.02), 50)
        max_views = followers * config["max_reach_factor"]
        predicted_views = max(min(predicted_views, max_views), min_views)
        
        valid_factor_scores = {k: v for k, v in factor_scores.items() if isinstance(v, (int, float)) and not math.isnan(v)}
        factor_percentages = {k: round(v * 100, 1) for k, v in valid_factor_scores.items()}
        top_factors = sorted(factor_percentages.items(), key=lambda x: x[1], reverse=True)[:5]
        weak_factors = sorted(factor_percentages.items(), key=lambda x: x[1])[:3]
        
        reach_percentage = (predicted_views / followers) * 100 if followers > 0 else 0
        if reach_percentage < 5:
            performance_band = "Low Reach"
        elif reach_percentage < 20:
            performance_band = "Average Performance"
        elif reach_percentage < 50:
            performance_band = "High Potential"
        else:
            performance_band = "Viral Potential"
        
        return {
            "predicted_views": predicted_views,
            "confidence_score": round(final_score * 100, 1),
            "performance_band": performance_band,
            "reach_percentage": round(reach_percentage, 1),
            "factor_analysis": {
                "final_score": round(final_score * 100, 1),
                "top_factors": top_factors,
                "weak_factors": weak_factors
            },
            "contributing_factors": {
                "base_views": base_views,
                "quality_multiplier": round(quality_multiplier, 2),
                "virality_multiplier": round(virality_multiplier, 2),
                "category_multiplier": category_mult,
                "tier_multiplier": tier_multiplier
            },
            "platform_details": {
                "platform": platform,
                "base_reach_rate": round(base_reach_rate * 100, 1),
                "followers": followers,
                "category": category
            }
        }
        
    except Exception as e:
        print(f"[ERROR] predict_potential_views failed: {e}")
        print(f"Parameters: virality_score={virality_score}, followers={followers}, platform={platform}")
        
        return {
            "predicted_views": max(int(followers * 0.05) if followers and followers > 0 else 100, 100),
            "confidence_score": 50.0,
            "error": f"Calculation error handled: {str(e)}",
            "performance_band": "Estimated",
            "factor_analysis": {
                "final_score": 50.0,
                "top_factors": [["virality_score", 50.0]],
                "weak_factors": [["unknown_factors", 50.0]]
            },
            "contributing_factors": {
                "base_views": max(int(followers * 0.05) if followers and followers > 0 else 100, 100),
                "quality_multiplier": 1.0,
                "virality_multiplier": 1.0,
                "category_multiplier": 1.1,
                "tier_multiplier": 1.0
            },
            "platform_details": {
                "platform": platform or "youtube",
                "base_reach_rate": 5.0,
                "followers": followers or 0,
                "category": category or "Unknown"
            }
        }


