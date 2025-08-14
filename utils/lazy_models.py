import os
import threading
from functools import lru_cache

lock = threading.Lock()
STATE = {}

def lazy_set(key, factory):
    if key in STATE:
        return STATE[key]
    with lock:
        if key in STATE:
            return STATE[key]
        try:
            STATE[key] = factory()
        except Exception as e:
            print(f"[LAZY] Failed to init {key}: {e}")
            STATE[key] = None
        return STATE[key]

def get_sentence_model():
    return lazy_set("sentence_model", lambda: load_sentence())

def load_sentence():
    from sentence_transformers import SentenceTransformer
    model_name = os.getenv("SENTENCE_MODEL", "all-MiniLM-L6-v2")
    return SentenceTransformer(model_name)

def get_clip_model():
    return lazy_set("clip_model", lambda: load_clip())

def load_clip():
    import torch, clip
    device = "cuda" if torch.cuda.is_available() else "cpu"
    return clip.load("ViT-B/32", device=device)

def get_sentiment_pipeline():
    return lazy_set("sentiment_pipeline", lambda: _load_sentiment())

def _load_sentiment():
    from transformers import pipeline
    try:
        return pipeline("sentiment-analysis", model="cardiffnlp/twitter-roberta-base-sentiment")
    except Exception:
        return pipeline("sentiment-analysis")

def get_zero_shot_pipeline():
    return lazy_set("zero_shot_pipeline", lambda: _load_zero_shot())

def _load_zero_shot():
    from transformers import pipeline
    return pipeline("zero-shot-classification", model="facebook/bart-large-mnli")

def get_fer_detector():
    disable = os.getenv("DISABLE_FER") == "1"
    if disable:
        return None
    return lazy_set("fer", lambda: _load_fer())

def _load_fer():
    from fer import FER
    return FER(mtcnn=False)

@lru_cache(maxsize=1024)
def cached_sentence_embedding(text: str):
    model = get_sentence_model()
    if not model:
        return [0.0] * 384
    return model.encode([text])[0].tolist()
