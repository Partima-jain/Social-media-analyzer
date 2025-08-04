from openai import OpenAI
import cohere
import os
import numpy as np
import re
from dotenv import load_dotenv
from db.youtube_db import YouTubeDatabase
from sklearn.metrics.pairwise import cosine_similarity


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
You are a world-class content strategist, deeply experienced in analyzing short-form and long-form content for creators ranging from beginners to global celebrities. You understand cultural, linguistic, and regional nuances in how content performs across platforms worldwide.

Analyze the following **hook** and score it across four key criteria:

---

1. **Clarity (0–100)**  
   → How easily can the general audience (regardless of region or language) understand the core idea or value proposition? Consider language simplicity, structure, and intention clarity.

2. **Intrigue (0–100)**  
   → How well does it spark curiosity, suspense, emotional pull, novelty, or a desire to continue watching/listening?

3. **Platform Fit (0–100 for each platform)**  
   → How suitable is this hook (tone, structure, attention-grabbing nature) for:
   - Instagram Reel
   - YouTube Short
   - YouTube Video (long-form)
   - Podcast

---

Respond **strictly** in this structured format:

Clarity: <score> - <brief reason>  
Intrigue: <score> - <brief reason>  
Platform Fit:  
 Instagram Reel: <score> - <brief reason>  
 YouTube Short: <score> - <brief reason>  
 YouTube Video: <score> - <brief reason>  
 Podcast: <score> - <brief reason>

---

Hook (can be in any language or regional dialect):
\"\"\"{text}\"\"\"
"""
    response = client.chat.completions.create(
        model="gpt-4",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3
    )
    scores = parse_scores(response.choices[0].message.content.strip())
    return scores
