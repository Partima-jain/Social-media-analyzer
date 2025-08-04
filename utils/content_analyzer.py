from openai import OpenAI
import os
from sentence_transformers import SentenceTransformer, util
from transformers import pipeline
import textstat
from dotenv import load_dotenv
from db.youtube_db import YouTubeDatabase

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
model = SentenceTransformer('all-MiniLM-L6-v2')
classifier = pipeline("zero-shot-classification")
zero_shot = pipeline("zero-shot-classification", model="facebook/bart-large-mnli")



def get_clarity_score(text: str) -> int:
    prompt = f"""
    Evaluate the clarity of the following content. Rate it on a scale from 0 to 100, where 100 is extremely clear, well-structured, and easy to understand:

    Content:
    \"\"\"{text}\"\"\"

    Respond with only a single number.
    """

    response = client.chat.completions.create(
        model="gpt-4",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3
    )

    score_text = response.choices[0].message.content.strip()
    try:
        return min(max(int(score_text), 0), 100)
    except:
        return 0
       


def get_viral_samples(channel_id=None):
    like_ratio=0.05
    videos = YouTubeDatabase.get_videos_by_channel_id(channel_id)

    viral_texts = []
    for video in videos:
        views = video.get("view_count", 0)
        likes = video.get("like_count", 0)
        comments = video.get("comment_count", 0)

       
        if (views > 0 and likes > 0 and likes / views > like_ratio):
            viral_texts.append(video["title"])

    return viral_texts[:50]

def get_virality_score(text, channel_id=None):
    viral_samples = get_viral_samples(channel_id)

    if viral_samples:
        try:
            emb_input = model.encode(text, convert_to_tensor=True)
            emb_viral = model.encode(viral_samples, convert_to_tensor=True)
            score = util.cos_sim(emb_input, emb_viral).max().item()
            return round(score * 100, 2)
        except Exception as e:
            print(f"Embedding similarity error: {e}")

    try:
        labels = ["viral"]
        result = zero_shot(text, candidate_labels=labels, multi_label=True)
        viral_score = result["scores"][result["labels"].index("viral")]
        return round(viral_score * 100, 2)
    except Exception as e:
        print(f"Zero-shot fallback error: {e}")
        return 0

platform_labels = {
    "Instagram Reel": (
        "Visually engaging, fast-paced, trendy hooks, often uses music or effects, "
        "strong opening within 1 second, designed for high shareability and looping, "
        "uses popular sounds and relevant hashtags"
    ),
    "YouTube Shorts": (
        "Short-form vertical video (under 60s), punchy storytelling, high energy delivery, "
        "clear message in first 2 seconds, visual hooks, uses platform memes or challenges, "
        "aimed at retention and replays"
    ),
    "YouTube Video": (
        "Long-form horizontal video (5–15 mins), structured storytelling, in-depth content, "
        "educational or entertaining, includes intro-hook, context, value, and CTA, "
        "well-edited with audience retention strategies (chapters, teasers, engagement prompts)"
    ),
    "Podcast": (
        "Voice-first, deep-dive discussions or storytelling, emotionally resonant or educational, "
        "conversational tone, clear audio quality, hooks within first minute, "
        "targets passive listening (commutes, workouts), ideal for building authority or narrative depth"
    )
}


def get_platform_fit_score(text):
    scores = {}
    
    result = classifier(
        text,
        candidate_labels=list(platform_labels.keys()),
        hypothesis_template="This content is best suited for {}."
    )

    for label, score in zip(result['labels'], result['scores']):
        scores[label] = round(score * 100, 2)

    return scores

def get_intrigue_score(text: str) -> int:
    first_sentence = text.split('.')[0].strip()

    prompt = f"""
    Rate the intrigue level of the following hook from 0 to 100. Consider curiosity, emotional appeal, suspense, and uniqueness.
    Hook:
    "{first_sentence}" Respond with only a single number.
    """
    response = client.chat.completions.create(
        model="gpt-4",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3
    )

    score_text = response.choices[0].message.content
    
    base_score = min(max(int(score_text.strip()), 0), 100)
    return min(base_score, 100)

