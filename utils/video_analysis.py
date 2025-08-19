import re
import numpy as np
import cv2
from PIL import Image
import torch
from typing import Dict, Any
import json
from openai import OpenAI
import os
from utils.lazy_models import (
    get_clip_model,
    get_sentiment_pipeline,
    get_zero_shot_pipeline,
    get_fer_detector
)
import clip

from dotenv import load_dotenv
FER_available = True
try:
    from fer import FER
except ImportError:
    FER_available = False

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

def get_frames(video_path: str, max_frames: int = 32):
    max_frames = int(os.getenv("MAX_FRAMES", max_frames))
    if cv2 is None:
        return []
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return []
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
    step = max(1, total // max_frames) if total else 1
    frames, i = [], 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if i % step == 0 and Image is not None:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            frames.append(Image.fromarray(rgb))
        i += 1
        if len(frames) >= max_frames:
            break
    cap.release()
    return frames

def get_clip_score(frames, text: str):
    if not frames:
        return 0.0
    try:
        model_tuple = get_clip_model()
        if not model_tuple:
            return 0.0
        model, prep = model_tuple
        dev = next(model.parameters()).device
        txt = clip.tokenize([text]).to(dev)
        with torch.no_grad():
            tfeat = model.encode_text(txt)
            tfeat = tfeat / tfeat.norm(dim=-1, keepdim=True)
            sims = []
            for img in frames:
                im = prep(img).unsqueeze(0).to(dev)
                ifeat = model.encode_image(im)
                ifeat = ifeat / ifeat.norm(dim=-1, keepdim=True)
                sims.append((ifeat @ tfeat.T).squeeze().item())
        s = float(np.mean(sims)) if sims else 0.0
        return max(0.0, min(1.0, (s + 1) / 2)) * 100.0
    except Exception:
        return 0.0

def get_emotion(frames):
    if not frames:
        return 0.0

    try:
        frame_arrays = [np.asarray(frame) for frame in frames[:16]]
        color_variance_scores = []
        
        for frame in frame_arrays:
            red_green_diff = np.abs(frame[..., 0] - frame[..., 1]).mean()
            yellow_blue_diff = np.abs(0.5 * (frame[..., 0] + frame[..., 1]) - frame[..., 2]).mean()
            color_variance_scores.append(red_green_diff + yellow_blue_diff)
        
        avg_color_variance = float(np.mean(color_variance_scores)) if color_variance_scores else 0.0
        base_emotion_score = max(0.0, min(100.0, (avg_color_variance / 40.0) * 100.0))
    except Exception:
        base_emotion_score = 0.0

    fer_det = get_fer_detector()
    if fer_det is None:
        return base_emotion_score
    
    try:
        emotion_detector = fer_det
        total_positive_emotion_score, detected_faces = 0.0, 0
        
        for frame in frames[:12]:
            frame_array = np.asarray(frame)
            emotion_results = emotion_detector.detect_emotions(frame_array) or []
            
            for result in emotion_results:
                emotions = result.get("emotions", {})
                happy_score = float(emotions.get("happy", 0.0))
                surprise_score = float(emotions.get("surprise", 0.0))
                neutral_score = float(emotions.get("neutral", 0.0))
                sad_score = float(emotions.get("sad", 0.0))
                angry_score = float(emotions.get("angry", 0.0))
                
                face_emotion_score = happy_score + 0.6 * surprise_score + 0.2 * neutral_score - 0.5 * sad_score - 0.5 * angry_score
                total_positive_emotion_score += max(0.0, face_emotion_score)
                detected_faces += 1
        
        if detected_faces == 0:
            return base_emotion_score
        
        avg_face_emotion_score = max(0.0, min(100.0, (total_positive_emotion_score / detected_faces) * 100.0))
        
        final_emotion_score = round(min(100.0, 0.7 * avg_face_emotion_score + 0.3 * base_emotion_score), 2)
        return final_emotion_score
    except Exception:
        return base_emotion_score


def count_syllables(word: str) -> int:
    word = word.lower()
    syllables = re.findall(r'[aeiouy]+', word)
    count = len(syllables)
    if word.endswith("e"):
        count = max(1, count - 1)
    return max(count, 1)

def flesch_reading_ease(text: str) -> float:
    sentences = re.split(r'[.!?]+', text)
    sentences = [s.strip() for s in sentences if s.strip()]
    words = re.findall(r'\w+', text)
    
    if not sentences or not words:
        return 0.0
    
    syllable_count = sum(count_syllables(w) for w in words)
    
    words_per_sentence = len(words) / len(sentences)
    syllables_per_word = syllable_count / len(words)
    
    score = 206.835 - 1.015 * words_per_sentence - 84.6 * syllables_per_word
    return round(score, 2)

def get_readability(text: str):
    try:
        sentences = re.split(r'[.!?]+', text)
        sentences = [s.strip() for s in sentences if s.strip()]
        words = re.findall(r'\w+', text)
        
        if not sentences or not words:
            return 0.0
        
        syllable_count = sum(count_syllables(w) for w in words)
        
        words_per_sentence = len(words) / len(sentences)
        syllables_per_word = syllable_count / len(words)
        
        grade = 0.39 * words_per_sentence + 11.8 * syllables_per_word - 15.59
        return round(grade, 2)
    except Exception:
        return 0.0

def get_sentiment(text: str):
    if not text or not text.strip():
        return 0.0
    try:
        clf = get_sentiment_pipeline()
        if clf is None:
            raise RuntimeError("No pipeline")
        sentiment = clf(text[:1000])[0]
        label = str(sentiment.get("label", "")).lower()
        score = float(sentiment.get("score", 0.5))

        if label in {"label_0", "negative"}:
            return float(max(10.0, 40 - score * 30))
        elif label in {"label_1", "neutral"}:
            return float(40 + score * 20)
        elif label in {"label_2", "positive"}:
            return float(60 + score * 40)
        else:
            return float(50.0)

    except Exception:
        try:
            text_lower = text.lower()
            positive = {"great", "amazing", "win", "best", "wow", "success", "love", "awesome", "excited"}
            negative = {"bad", "worst", "hate", "fail", "terrible", "boring", "awful", "sad", "angry"}
            pos_count = sum(word in text_lower for word in positive)
            neg_count = sum(word in text_lower for word in negative)
            exclamatory_count = text.count("!")
            raw = (pos_count - neg_count) * 10 + min(exclamatory_count, 5) * 3
            return float(max(5.0, min(95.0, 50 + raw)))
        except Exception:
            return 0.0


def get_hooks(text: str):
    if not text:
        return 0.0
    try:
        classifier = get_zero_shot_pipeline()
        if classifier is None:
            raise RuntimeError("no zero-shot pipeline")
        candidate_labels = ["engaging", "boring", "clickbait", "informative"]
        result = classifier(text, candidate_labels)
        scores = dict(zip(result['labels'], result['scores']))
        hook_score = scores.get("engaging", 0.0) + scores.get("clickbait", 0.0)
        return min(100.0, hook_score * 100)
    except Exception:
        return 0.0


def get_alignment(frames, text: str) -> float:
    if cv2 is None or not frames:
        return 0.0
    try:
        gray_frames = []
        for img in frames:
            arr = np.array(img)
            gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY) if arr.ndim == 3 else arr
            gray_frames.append(gray)

        face_presence_ratio = 0.0
        try:
            cv_data = getattr(cv2, "data", None)
            haar_path = getattr(cv_data, "haarcascades", "")
            face_xml = haar_path + "haarcascade_frontalface_default.xml" if haar_path else ""
            face_detector = cv2.CascadeClassifier(face_xml) if face_xml else None
            if face_detector and not face_detector.empty():
                face_hits, frame_count = 0, 0
                step = max(1, len(gray_frames)//12 or 1)
                for frame in gray_frames[::step]:
                    faces = face_detector.detectMultiScale(frame, scaleFactor=1.1, minNeighbors=3, minSize=(30, 30))
                    face_hits += 1 if len(faces) > 0 else 0
                    frame_count += 1
                face_presence_ratio = face_hits / max(1, frame_count)
        except Exception:
            face_presence_ratio = 0.0

        frame_diffs = []
        for curr_frame, next_frame in zip(gray_frames, gray_frames[1:]):
            height = min(curr_frame.shape[0], next_frame.shape[0])
            width = min(curr_frame.shape[1], next_frame.shape[1])
            if height == 0 or width == 0:
                continue
            curr_crop = curr_frame[:height, :width].astype(np.float32)
            next_crop = next_frame[:height, :width].astype(np.float32)
            frame_diffs.append(np.mean(np.abs(curr_crop - next_crop)) / 255.0)
        motion_score = float(np.mean(frame_diffs)) if frame_diffs else 0.0

        edge_ratios = []
        step = max(1, len(gray_frames)//12 or 1)
        for frame in gray_frames[::step]:
            edges = cv2.Canny(frame, 100, 200)
            edge_ratios.append((edges > 0).mean())
        edge_score = float(np.mean(edge_ratios)) if edge_ratios else 0.0

        text_lower = (text or "").lower()
        has_pronouns = bool(re.search(r"\b(i|we|you|me|us|our|my|your)\b", text_lower))
        has_actions = any(word in text_lower for word in ["how","learn","watch","build","make","try","fix","discover","guide"])
        has_numbers = any(ch.isdigit() for ch in text_lower)
        has_cta = any(word in text_lower for word in ["subscribe","follow","like","share","comment","download","join","buy","link"])

        text_score = 0
        text_score += 20 if has_pronouns else 0
        text_score += 30 if has_actions else 0
        text_score += 20 if has_numbers else 0
        text_score += 30 if has_cta else 0
        text_score = min(100, text_score)

        face_score = min(100.0, face_presence_ratio * 100.0)
        motion_score = min(100.0, motion_score * 200.0)
        edge_score = min(100.0, edge_score * 200.0)

        visual_proxy = (motion_score * 0.5 + edge_score * 0.5)
        alignment_score = (text_score * 0.5) + (face_score * 0.3) + (visual_proxy * 0.2)
        return float(max(0.0, min(100.0, alignment_score)))
    except Exception:
        return 0.0


def analyze_video(video_path: str, script: str):
    frames = get_frames(video_path, max_frames=32)

    clip_score = 0.0
    if frames and (clip is not None and torch is not None):
        clip_score = get_clip_score(frames, script)
        if clip_score == 0.0:
            frame_score = get_alignment(frames, script)
            clip_score = frame_score
    else:
        clip_score = get_alignment(frames, script)

    emotion_score = get_emotion(frames)
    visual = round(min(100.0, clip_score * 0.7 + emotion_score * 0.3), 2)

    readability = get_readability(script)
    sentiment = get_sentiment(script)
    hooks = get_hooks(script)
    script_appeal = round(min(100.0, readability * 0.5 + sentiment * 0.3 + hooks * 0.2), 2)

    score = 0.55 * script_appeal + 0.45 * visual
    score = round(max(0.0, min(100.0, score)), 2)

    return {
        "success": True,
        "components": {
            "visual": {
                "clip_similarity": clip_score,
                "emotion_score": emotion_score,
                "visual_appeal": visual
            },
            "script": {
                "readability": readability,
                "sentiment": sentiment,
                "hooks": hooks,
                "script_appeal": script_appeal
            }
        },
        "virality_score": score
    }

def get_vocab_suggestion(content: str, analysis: dict, script: str) -> Dict[str, Any]:
    try:
        prompt = f"""
        You are a content strategist. Below are computed metrics for a video, the caption is: {content}, and the script for the video is: {script}.
        Use ONLY these metrics, caption, and script to:
        1. Infer a concise vocabulary appeal summary.
        2. Give a 0–100 vocabulary score.
        3. Provide 3 short suggestions to improve virality.
        4. Return an enhanced or improved version of the script (keep it concise, engaging,keeping the humour if any and relevant).

        Do not invent or quote any unrelated content.

        Metrics (JSON):
        {json.dumps(analysis, ensure_ascii=False)}

        Respond strictly as JSON:
        {{
          "vocabulary_summary": "<one short sentence>",
          "vocabulary_score": <float>,
          "Suggestions": [
            "<suggestion 1>",
            "<suggestion 2>",
            "<suggestion 3>"
          ],
          "enhanced_script": "<improved script text>"
        }}
        """
        resp = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.6,
            max_tokens=350,
        )
        raw = (resp.choices[0].message.content or "").strip()
        if raw.startswith("```"):
            raw = raw.strip("`").split("\n", 1)[-1]
        data = json.loads(raw)
        return {
            "vocabulary_summary": data.get("vocabulary_summary", "").strip(),
            "vocabulary_score": float(data.get("vocabulary_score", 0.0)),
            "Suggestions": data.get("Suggestions", [])[:3],
            "enhanced_script": data.get("enhanced_script", "").strip()
        }
    except Exception as e:
        print(f"[ERROR] Vocabulary generation failed: {e}")
        return {
            "vocabulary_summary": "",
            "vocabulary_score": "",
            "Suggestions": [],
            "enhanced_script": ""
        }


