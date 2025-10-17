from openai import OpenAI
import os, re, json
import numpy as np
from dotenv import load_dotenv
from db.youtube_db import YouTubeDatabase
from sklearn.metrics.pairwise import cosine_similarity
from utils.lazy_models import get_sentence_model, cached_sentence_embedding
from datetime import datetime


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

def sentence_embed(texts):
    if isinstance(texts, str):
        texts = [texts]
    model = get_sentence_model()
    if not model:
        return [[0.0] * 384 for _ in texts]
    out = []
    for t in texts:
        try:
            out.append(cached_sentence_embedding(t))
        except Exception:
            out.append([0.0] * 384)
    return out
       
def get_viral_samples(channel_id=None):
    if not channel_id:
        print("[ERROR] get_viral_samples called with None channel_id")
        return [], []
        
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
        emb_input = sentence_embed([text])
        emb_viral = sentence_embed(viral_samples)
        emb_avg = sentence_embed(avg_samples)

        viral_sim = cosine_similarity(emb_input, emb_viral)[0].max()
        avg_sim = cosine_similarity(emb_input, emb_avg)[0].max()

        raw_score = (viral_sim - avg_sim + 1) / 2 * 100
        return round(min(max(raw_score, 0), 100), 2)
    except Exception as e:
        print(f"[ERROR] embedding scoring failed: {e}")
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
    
def evaluate_content(text: str, platform: str):
    prompt = f"""
    You are a world-class strategist specializing in analyzing **captions and hooks** used in short-form and long-form video content. You understand what makes content go viral across platforms like Instagram, YouTube, and podcasts.

    Analyze the following **caption or hook** for {platform.upper()}. Evaluate it across four key criteria AND provide real-time feedback:

    ---

    1. **Clarity (0–100)**  
    → How easy is it to understand? Is the message clear and structured?

    2. **Intrigue (0–100)**  
    → Does it spark curiosity, emotion, suspense, or novelty?

    3. **Virality (0–100)**  
    → Based on structure, language, emotional impact, and trends, how likely is this to go viral?

    4. **Platform Fit (0–100)**  
    → How well does it match the audience and style of {platform}?

    5. **Real-time Feedback Array**
    → Provide 3-5 specific, actionable feedback points for {platform} optimization

    ---

    Respond **strictly** in this format:

    Clarity: <score>  
    Intrigue: <score>
    Virality: <score>
    Platform Fit: <score>
    Feedback: ["<feedback1>", "<feedback2>", "<feedback3>", "<feedback4>", "<feedback5>"]

    ---
    Caption or Hook:
    "{text}"
    Platform: {platform}
    """
    
    response = client.chat.completions.create(
        model="gpt-4",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3
    )

    scores = parse_scores(response.choices[0].message.content.strip())
    scores["selected_platform"] = platform
    
    return scores

def parse_scores(raw_text: str):
    try:
        scores = {}
        feedback_list = []

        for line in raw_text.splitlines():
            line = line.strip()
            if not line or ':' not in line:
                continue

            key, rest = line.split(":", 1)
            key = key.strip().lower()
            
            if key in {"clarity", "intrigue", "virality", "platform fit"}:
                match = re.search(r"\d+", rest)
                if match:
                    scores[key.replace(" ", "_")] = int(match.group())
            
            elif key == "feedback":
                feedback_match = re.search(r'\[(.*?)\]', rest, re.DOTALL)
                if feedback_match:
                    feedback_str = feedback_match.group(1)
                    feedback_list = [
                        item.strip().strip('"').strip("'") 
                        for item in re.split(r'",\s*"|",\s*\'|",|\'",|\'",\'', feedback_str)
                        if item.strip().strip('"').strip("'")
                    ]

        scores["real_time_feedback"] = feedback_list
        return scores

    except Exception as e:
        print(f"[ERROR] Score parsing with feedback failed: {e}")
        return {
            "clarity": 0,
            "intrigue": 0,
            "virality": 0,
            "platform_fit": 0,
            "real_time_feedback": ["Error generating feedback"]
        }

def get_appealing_percentages(text: str):
    prompt = f"""
        You are a cultural analyst and caption strategist.

        Analyze the following **caption or video hook**, and score how strongly it appeals to each of these age groups — **independently, out of 100** — based on its tone, references, vocabulary, pacing, emotional style, and cultural relevance.

        Age groups to evaluate:

        - **Gen Z (1997–2012)**: Internet-native, meme-driven, fast-paced, informal, irony-heavy, uses modern slang, short-form content tone, highly relatable, hypercurrent pop culture references.
        - **Millennials (1981–1996)**: Emotionally resonant, nostalgic references, structured and story-driven, socially aware, semi-formal to professional tone.
        - **Gen X (1965–1980)**: Practical and skeptical, prefers clarity and depth, straightforward communication, less trend-focused, values substance over flash.

        Caption or Hook:
        \"\"\"{text}\"\"\"

        Respond only in **valid JSON** like:
        {{
        "Gen Z": <score out of 100>,
        "Millennials": <score out of 100>,
        "Gen X": <score out of 100>
        }}

        Each score must be:
        - An integer between 0 and 100
        - Scored independently (do **not** sum to 100)
        - No extra text — only the JSON object
    """

    response = client.chat.completions.create(
        model="gpt-3.5-turbo",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.4
    )
    return json.loads(response.choices[0].message.content.strip())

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
        model="gpt-3.5-turbo",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3
    )
    return response.choices[0].message.content.strip()

# To address the warning about the HuggingFace pipeline device, add this utility:
def get_hf_pipeline(task, model_name):
    try:
        from transformers import pipeline
        import torch
        device = 0 if torch.cuda.is_available() else -1
        return pipeline(task, model=model_name, device=device)
    except Exception as e:
        print(f"[WARN] Could not initialize pipeline with device: {e}")
        return None

def evaluate_thumbnail_content(text):
    """
    Evaluate content specifically for thumbnail text analysis
    """
    try:
        prompt = f"""
        You are a world-class strategist specializing in analyzing **thumbnail text** used across platforms like YouTube, Instagram, TikTok, etc. You understand what makes thumbnail text effective and clickable.

        Analyze the following **thumbnail text**. Evaluate it across four key criteria AND provide real-time feedback:

        ---

        1. **Clarity (0–100)**  
        → How easy is it to understand? Is the message clear and readable at thumbnail size?

        2. **Intrigue (0–100)**  
        → Does it spark curiosity, create urgency, or make viewers want to click?

        3. **Virality (0–100)**  
        → Based on trending thumbnail text patterns, emotional triggers, and click-psychology, how likely is this to drive clicks?

        4. **Platform Fit (0–100)**  
        → How well does this thumbnail text work across different platforms (YouTube, Instagram, TikTok)?

        5. **Real-time Feedback Array**
        → Provide 3-5 specific, actionable feedback points for thumbnail text optimization

        ---

        Respond **strictly** in this format:

        Clarity: <score>  
        Intrigue: <score>
        Virality: <score>
        Platform Fit: <score>
        Feedback: ["<feedback1>", "<feedback2>", "<feedback3>", "<feedback4>", "<feedback5>"]

        ---
        Thumbnail Text:
        "{text}"
        """
        
        response = client.chat.completions.create(
            model="gpt-4",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3
        )

        scores = parse_scores(response.choices[0].message.content.strip())
        scores["selected_platform"] = "thumbnail"
        
        return scores
        
    except Exception as e:
        return {
            "clarity": 0,
            "intrigue": 0,
            "virality": 0,
            "platform_fit": 0,
            "real_time_feedback": ["Error generating thumbnail feedback"],
            "selected_platform": "thumbnail"
        }

