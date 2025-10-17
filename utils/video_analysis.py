import re
import numpy as np
import cv2
from PIL import Image
import torch
from typing import Dict, Any
import json
import subprocess
import openai
import os
from pathlib import Path
from openai import OpenAI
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

def validate_video_file(video_path: str) -> bool:
    try:
        probe_cmd = [
            "ffprobe", "-v", "quiet", "-print_format", "json",
            "-show_format", "-show_streams", video_path
        ]
        result = subprocess.run(probe_cmd, capture_output=True, check=True, text=True)
        
        if result.returncode != 0:
            return False
            
        probe_data = json.loads(result.stdout)
        
        streams = probe_data.get("streams", [])
        if not streams:
            return False
            
        video_streams = [s for s in streams if s.get("codec_type") == "video"]
        if not video_streams:
            return False
            
        return True
        
    except (subprocess.CalledProcessError, json.JSONDecodeError, Exception):
        return False

def get_frames(video_path: str, max_frames: int = 32):
    max_frames = int(os.getenv("MAX_FRAMES", max_frames))
    
    if not validate_video_file(video_path):
        print(f"Video file validation failed: {video_path}")
        return []
        
    if cv2 is None:
        return []
        
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"OpenCV couldn't open video: {video_path}")
        return []
        
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
    if total == 0:
        print(f"Video has no frames: {video_path}")
        cap.release()
        return []
        
    step = max(1, total // max_frames) if total else 1
    frames, i = [], 0
    
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if i % step == 0 and Image is not None:
            try:
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                frames.append(Image.fromarray(rgb))
            except Exception as e:
                print(f"Frame conversion error: {e}")
                continue
        i += 1
        if len(frames) >= max_frames:
            break
            
    cap.release()
    print(f"Extracted {len(frames)} frames from video")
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
            
            if frame_array.shape[-1] == 3:
                frame_array = cv2.cvtColor(frame_array, cv2.COLOR_RGB2BGR)
            
            if len(frame_array.shape) == 3 and frame_array.shape[2] == 3:
                try:
                    frame_array = cv2.resize(frame_array, (224, 224))
                    
                    frame_array = np.ascontiguousarray(frame_array, dtype=np.uint8)
                    
                    emotion_results = emotion_detector.detect_emotions(frame_array)
                    
                    if emotion_results is None:
                        continue
                        
                except Exception as frame_error:
                    print(f"Frame processing error: {frame_error}")
                    continue
            else:
                continue
            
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
        
    except Exception as e:
        print(f"Emotion detection failed, using base score: {e}")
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


def analyze_video(video_path: str, script: str = None):
    
    if not os.path.exists(video_path):
        print(f"Video file does not exist: {video_path}")
        return {
            "success": False,
            "error": "Video file not found",
            "transcript": "",
            "virality_score": 0.0
        }
    
    if not script:
        try:
            print("Attempting audio extraction...")
            audio_path = extract_audio_from_video(video_path)
            print(f"Audio extracted to: {audio_path}")
            
            script = transcribe_audio(audio_path)
            print(f"Transcription completed: {len(script)} characters")
            
            try:
                os.remove(audio_path)
            except:
                pass
                
        except Exception as e:
            print(f"Transcription failed, using empty script: {e}")
            script = ""
    
    if not script or script.strip() == "":
        script = "Video content analysis without audio transcription."
        print("Using fallback script for analysis")
    
    frames = get_frames(video_path, max_frames=32)
    if not frames:
        print("No frames extracted, using default visual scores")
    
    clip_score = 0.0
    if frames and (clip is not None and torch is not None):
        analysis_text = script if len(script.strip()) > 10 else "Video content with visual elements"
        clip_score = get_clip_score(frames, analysis_text)
        if clip_score == 0.0:
            frame_score = get_alignment(frames, script)
            clip_score = frame_score
    else:
        clip_score = 25.0 if len(script) > 20 else 15.0

    emotion_score = get_emotion(frames) if frames else 20.0
    visual = round(min(100.0, clip_score * 0.7 + emotion_score * 0.3), 2)

    readability = get_readability(script)
    sentiment = get_sentiment(script)
    hooks = get_hooks(script)
    script_appeal = round(min(100.0, readability * 0.5 + sentiment * 0.3 + hooks * 0.2), 2)

    score = 0.55 * script_appeal + 0.45 * visual
    score = round(max(0.0, min(100.0, score)), 2)

    return {
        "success": True,
        "transcript": script,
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

def get_vocab_suggestion(content, video_result, transcript):
   
    try:
        content = str(content) if content else "No content provided"
        transcript = str(transcript) if transcript else "No transcript available"
        
        hindi_chars = len([c for c in transcript if '\u0900' <= c <= '\u097F'])
        is_hindi = hindi_chars > len(transcript) * 0.1  # More than 10% Hindi characters
        
        components = {}
        if video_result and isinstance(video_result, dict):
            components = video_result.get('components', {})
        elif video_result:
            print(f"Unexpected video_result type: {type(video_result)}")
            components = {}
        
        if is_hindi:
            prompt = f"""
            Analyze the Hindi/Indian content and video transcript to provide vocabulary enhancement suggestions:
            
            Content: "{content}"
            Video Transcript: "{transcript}"
            Video Analysis Results: {json.dumps(components, ensure_ascii=False)}
            
            Provide suggestions to improve vocabulary and engagement for Hindi/Indian audience. Respond ONLY with valid JSON (no markdown formatting):
            
            {{
                "vocabulary_summary": "Brief analysis of current vocabulary effectiveness in English",
                "vocabulary_score": 75,
                "Suggestions": ["English suggestion 1", "English suggestion 2", "English suggestion 3"],
                "enhanced_script": "Improved version maintaining original language but with better structure"
            }}
            """
        else:
            prompt = f"""
            Analyze the content and video transcript to provide vocabulary enhancement suggestions:
            
            Content: "{content}"
            Video Transcript: "{transcript}"
            Video Analysis Results: {json.dumps(components, ensure_ascii=False)}
            
            Provide suggestions to improve vocabulary and engagement. Respond ONLY with valid JSON (no markdown formatting):
            
            {{
                "vocabulary_summary": "Brief analysis of current vocabulary effectiveness",
                "vocabulary_score": 75,
                "Suggestions": ["suggestion 1", "suggestion 2", "suggestion 3"],
                "enhanced_script": "Improved version of the transcript with better vocabulary"
            }}
            """
        
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.6,
            max_tokens=500
        )
        
        result = response.choices[0].message.content.strip()
        
        result = re.sub(r'```(?:json)?\s*', '', result)
        result = re.sub(r'```\s*$', '', result)
        
        start_idx = result.find('{')
        end_idx = result.rfind('}') + 1
        
        if start_idx != -1 and end_idx > start_idx:
            json_str = result[start_idx:end_idx]
            
            try:
                parsed_result = json.loads(json_str)
                
                vocabulary_summary = str(parsed_result.get("vocabulary_summary", "")).strip()
                if not vocabulary_summary:
                    if is_hindi:
                        vocabulary_summary = "The script uses engaging conversational Hindi that connects well with Indian audiences through relatable scenarios and humor."
                    else:
                        vocabulary_summary = "The script demonstrates good conversational flow with engaging content structure."
                
                vocabulary_score = parsed_result.get("vocabulary_score")
                if vocabulary_score is None or not isinstance(vocabulary_score, (int, float)):
                    vocabulary_score = 75.0
                else:
                    vocabulary_score = max(0, min(100, float(vocabulary_score)))
                
                suggestions = parsed_result.get("Suggestions", [])
                if not suggestions or not isinstance(suggestions, list):
                    if is_hindi:
                        suggestions = [
                            "Add more emotional expressions and exclamations to increase engagement",
                            "Include popular Hindi internet slang and trending phrases",
                            "Enhance storytelling with more descriptive and vivid language"
                        ]
                    else:
                        suggestions = [
                            "Enhance emotional language to increase viewer connection",
                            "Add trending phrases and current terminology",
                            "Improve storytelling with more descriptive vocabulary"
                        ]
                
                enhanced_script = str(parsed_result.get("enhanced_script", transcript)).strip()
                if not enhanced_script or enhanced_script == transcript:
                    enhanced_script = transcript
                
                return {
                    "vocabulary_summary": vocabulary_summary,
                    "vocabulary_score": vocabulary_score,
                    "Suggestions": suggestions[:3],
                    "enhanced_script": enhanced_script
                }
                
            except json.JSONDecodeError as json_error:
                print(f"JSON decode error: {json_error}")
                print(f"Attempted to parse: {json_str[:200]}...")
                
        if is_hindi:
            return {
                "vocabulary_summary": "The script uses engaging conversational Hindi with relatable scenarios, humor, and direct audience interaction that works well for Indian social media content.",
                "vocabulary_score": 78.0,
                "Suggestions": [
                    "Add more emotional expressions and exclamations to boost engagement",
                    "Include trending Hindi phrases and current internet slang",
                    "Enhance the storytelling with more vivid and descriptive language"
                ],
                "enhanced_script": transcript
            }
        else:
            return {
                "vocabulary_summary": "The script demonstrates good conversational flow with engaging content structure and audience interaction.",
                "vocabulary_score": 72.0,
                "Suggestions": [
                    "Enhance emotional language to increase viewer connection",
                    "Add trending phrases and current terminology", 
                    "Improve storytelling with more descriptive vocabulary"
                ],
                "enhanced_script": transcript
            }
            
    except Exception as e:
        print(f"Vocabulary analysis error: {e}")
        hindi_chars = len([c for c in str(transcript) if '\u0900' <= c <= '\u097F'])
        is_hindi = hindi_chars > len(str(transcript)) * 0.1
        
        if is_hindi:
            return {
                "vocabulary_summary": "Hindi content analysis completed - engaging conversational style with good audience connection.",
                "vocabulary_score": 75.0,
                "Suggestions": [
                    "Enhance emotional expressions for better engagement",
                    "Include trending Hindi phrases and slang",
                    "Add more descriptive storytelling elements"
                ],
                "enhanced_script": transcript
            }
        else:
            return {
                "vocabulary_summary": "Content analysis completed - shows good engagement potential with room for vocabulary enhancement.",
                "vocabulary_score": 70.0,
                "Suggestions": [
                    "Improve vocabulary variety and emotional language",
                    "Add trending phrases and current terminology",
                    "Enhance storytelling with more descriptive elements"
                ],
                "enhanced_script": transcript
            }

def extract_audio_from_video(video_path):
    try:
        if not validate_video_file(video_path):
            raise Exception("Video file is corrupted or invalid")
            
        audio_path = str(Path(video_path).with_suffix(".wav"))
        
        probe_cmd = [
            "ffprobe", "-v", "quiet", "-show_entries", 
            "stream=codec_type", "-of", "csv=p=0", video_path
        ]
        probe_result = subprocess.run(probe_cmd, capture_output=True, text=True)
        
        has_audio = "audio" in probe_result.stdout
        if not has_audio:
            print("Video has no audio stream, skipping audio extraction")
            raise Exception("No audio stream found in video")
        
        command = [
            "ffmpeg", "-i", video_path, 
            "-vn", "-acodec", "pcm_s16le", 
            "-ar", "16000", "-ac", "1", 
            audio_path, "-y", "-loglevel", "error"
        ]
        
        result = subprocess.run(command, capture_output=True, check=True)
        
        if not os.path.exists(audio_path):
            raise Exception("Audio file was not created")
            
        if os.path.getsize(audio_path) == 0:
            raise Exception("Audio file is empty")
            
        return audio_path
        
    except subprocess.CalledProcessError as e:
        error_msg = e.stderr.decode() if e.stderr else "Unknown FFmpeg error"
        print(f"FFmpeg stderr: {error_msg}")
        raise Exception(f"Audio extraction failed: {error_msg}")
    except Exception as e:
        raise Exception(f"Audio extraction error: {str(e)}")

def transcribe_audio(audio_path):
   
    try:
        if not os.path.exists(audio_path):
            raise Exception(f"Audio file not found: {audio_path}")
            
        file_size = os.path.getsize(audio_path)
        if file_size == 0:
            raise Exception("Audio file is empty")
            
        if file_size > 25 * 1024 * 1024:
            raise Exception("Audio file too large for Whisper API (>25MB)")
        
        with open(audio_path, "rb") as audio_file:
            transcript = client.audio.transcriptions.create(
                model="whisper-1",
                file=audio_file,
                response_format="text"
            )
        
        result_text = transcript if isinstance(transcript, str) else getattr(transcript, 'text', '')
        print(f"Transcription successful: {len(result_text)} characters")
        return result_text
        
    except Exception as e:
        print(f"Transcription failed: {e}")
        return ""

def compress_video_if_needed(video_path: str, max_size_mb: int = 25) -> str:
  
    try:
        file_size = os.path.getsize(video_path) / (1024 * 1024)
        
        if file_size <= max_size_mb:
            return video_path
        
        compressed_path = str(Path(video_path).with_suffix(f"_compressed{Path(video_path).suffix}"))
        
        compression_ratio = max_size_mb / file_size
        
        command = [
            "ffmpeg", "-i", video_path,
            "-vf", f"scale=iw*{compression_ratio:.2f}:ih*{compression_ratio:.2f}",
            "-c:v", "libx264", "-crf", "28",
            "-c:a", "aac", "-b:a", "64k",
            compressed_path, "-y", "-loglevel", "quiet"
        ]
        
        subprocess.run(command, capture_output=True, check=True)
        
        compressed_size = os.path.getsize(compressed_path) / (1024 * 1024)
        print(f"Video compressed from {file_size:.1f}MB to {compressed_size:.1f}MB")
        
        return compressed_path
        
    except Exception as e:
        print(f"Video compression failed: {e}")
        return video_path

def split_large_video(video_path: str, max_size_mb: int = 25) -> list:
   
    try:
        file_size = os.path.getsize(video_path) / (1024 * 1024)
        
        if file_size <= max_size_mb:
            return [video_path]
        
        probe_cmd = [
            "ffprobe", "-v", "quiet", "-show_entries", 
            "format=duration", "-of", "csv=p=0", video_path
        ]
        result = subprocess.run(probe_cmd, capture_output=True, text=True)
        duration = float(result.stdout.strip())
        
        num_chunks = int(np.ceil(file_size / max_size_mb))
        chunk_duration = duration / num_chunks
        
        chunks = []
        for i in range(num_chunks):
            start_time = i * chunk_duration
            chunk_path = str(Path(video_path).with_suffix(f"_chunk_{i}{Path(video_path).suffix}"))
            
            command = [
                "ffmpeg", "-i", video_path,
                "-ss", str(start_time), "-t", str(chunk_duration),
                "-c", "copy", chunk_path, "-y", "-loglevel", "quiet"
            ]
            
            subprocess.run(command, capture_output=True, check=True)
            chunks.append(chunk_path)
        
        print(f"Video split into {len(chunks)} chunks")
        return chunks
        
    except Exception as e:
        print(f"Video splitting failed: {e}")
        return [video_path]

def analyze_video_content(video_path, transcript):
   
    try:
        if not transcript or not transcript.strip():
            return {
                "virality_score": 25.0,
                "content_quality": 25,
                "hook_strength": 25,
                "emotional_impact": 25,
                "trending_potential": 25,
                "call_to_action": 25,
                "retention_factors": 25,
                "strengths": ["Video analysis available", "Basic content structure", "Visual elements present"],
                "improvements": ["Add audio/speech content", "Include engaging hooks", "Add call-to-action elements"],
                "viral_elements": ["Visual content"]
            }
            
        prompt = f"""
        Analyze this video content for virality potential based on the transcript:
        
        Transcript: "{transcript}"
        
        Rate the following factors (0-100):
        1. Content Quality: How engaging and well-structured is the content?
        2. Hook Strength: How compelling is the opening/hook?
        3. Emotional Impact: How likely is this to evoke strong emotions?
        4. Trending Potential: How well does this align with viral content patterns?
        5. Call-to-Action: How effective are any CTAs or engagement prompts?
        6. Retention Factors: How likely is this to keep viewers watching?
        
        Provide analysis in JSON format:
        {{
            "virality_score": <overall score 0-100>,
            "content_quality": <score>,
            "hook_strength": <score>,
            "emotional_impact": <score>,
            "trending_potential": <score>,
            "call_to_action": <score>,
            "retention_factors": <score>,
            "strengths": [<list of 3 key strengths>],
            "improvements": [<list of 3 improvement suggestions>],
            "viral_elements": [<list of viral elements found>]
        }}
        """
        
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7
        )
        
        result = response.choices[0].message.content.strip()
        
        start_idx = result.find('{')
        end_idx = result.rfind('}') + 1
        
        if start_idx != -1 and end_idx != -1:
            json_str = result[start_idx:end_idx]
            analysis = json.loads(json_str)
            
            return {
                "virality_score": float(analysis.get("virality_score", 50.0)),
                "content_quality": float(analysis.get("content_quality", 50)),
                "hook_strength": float(analysis.get("hook_strength", 50)),
                "emotional_impact": float(analysis.get("emotional_impact", 50)),
                "trending_potential": float(analysis.get("trending_potential", 50)),
                "call_to_action": float(analysis.get("call_to_action", 50)),
                "retention_factors": float(analysis.get("retention_factors", 50)),
                "strengths": analysis.get("strengths", ["Content analyzed", "Structure identified", "Elements detected"])[:3],
                "improvements": analysis.get("improvements", ["Enhance engagement", "Improve hooks", "Add CTAs"])[:3],
                "viral_elements": analysis.get("viral_elements", ["Basic content elements"])
            }
        else:
            return {"virality_score": 50.0, "error": "Failed to parse analysis response"}
            
    except json.JSONDecodeError as e:
        print(f"JSON parsing error in video content analysis: {e}")
        return {"virality_score": 30.0, "error": f"JSON parsing failed: {str(e)}"}
    except Exception as e:
        print(f"Video content analysis error: {e}")
        return {"virality_score": 0.0, "error": f"Content analysis failed: {str(e)}"}

def clean_hashtags(hashtags_list):
    
    if not hashtags_list or not isinstance(hashtags_list, list):
        return []
    
    cleaned_hashtags = []
    
    for tag in hashtags_list:
        if not tag or not isinstance(tag, str):
            continue
            
        tag = str(tag).strip()
        
        if not tag or len(tag) <= 1:
            continue
            
        tag = re.sub(r'["\'""`\[\]\\]+', '', tag)
        
        tag = re.sub(r'^#+', '', tag)
        tag = re.sub(r'#+$', '', tag)
        
        tag = re.sub(r'[^\w]', '', tag)
        
        tag = tag.strip()
        
        if not tag:
            continue
        
        tag = '#' + tag
        
        if re.match(r'^#[a-zA-Z0-9_]+$', tag) and len(tag) > 1:
            cleaned_hashtags.append(tag.lower())
    
    seen = set()
    unique_hashtags = []
    for tag in cleaned_hashtags:
        if tag not in seen:
            seen.add(tag)
            unique_hashtags.append(tag)
    
    return unique_hashtags[:20]  # Limit to 20 hashtags

def process_hashtags_from_response(response_hashtags):
   
    if not response_hashtags:
        return []
    
    if isinstance(response_hashtags, str):
        response_hashtags = re.split(r'[,\s]+', response_hashtags)
    elif not isinstance(response_hashtags, list):
        return []
    
    processed = []
    
    for tag in response_hashtags:
        if not tag or not isinstance(tag, str):
            continue
            
        original_tag = str(tag).strip()
        
        if original_tag in ['[', ']', '{', '}', '"', "'", '#', '']:
            continue
            
       
        clean_tag = re.sub(r'["\'""`\[\]{}\\]+', '', original_tag)
        
        clean_tag = re.sub(r'^#+', '', clean_tag)
        clean_tag = re.sub(r'#+$', '', clean_tag)
        
        clean_tag = re.sub(r'[^a-zA-Z0-9_]', '', clean_tag)
        
        if not clean_tag or len(clean_tag) < 2:
            continue
        
        final_tag = '#' + clean_tag.lower()
        
        if re.match(r'^#[a-zA-Z][a-zA-Z0-9_]*$', final_tag):
            processed.append(final_tag)
    
    return list(dict.fromkeys(processed))[:20]

def sanitize_text_for_analysis(text):
    if not text or not isinstance(text, str):
        return "content analysis"
    
    text = re.sub(r'[^\w\s#@.,!?-]', ' ', text)
    
    text = text[:1000]
    
    if len(text.strip()) < 5:
        text = "social media content analysis"
    
    return text.strip()



