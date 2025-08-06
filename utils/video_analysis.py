import base64
import json
from openai import OpenAI
from fastapi.responses import JSONResponse
from dotenv import load_dotenv
import os
import shutil
import cv2
import whisper
from scenedetect import VideoManager, SceneManager
from scenedetect.detectors import ContentDetector


load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

def extract_key_frames(video_path):
    video_manager = VideoManager([video_path])
    scene_manager = SceneManager()
    scene_manager.add_detector(ContentDetector())

    video_manager.set_downscale_factor()
    video_manager.start()

    scene_manager.detect_scenes(frame_source=video_manager)
    scene_list = scene_manager.get_scene_list()

    frames = []
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS)

    for start_time, _ in scene_list[:3]:
        frame_idx = int(start_time.get_seconds() * fps)
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        success, frame = cap.read()
        if success:
            _, buffer = cv2.imencode('.jpg', frame)
            frames.append(buffer.tobytes())

    cap.release()
    video_manager.release()

    return frames




def transcribe_audio(video_path):
    model = whisper.load_model("base")
    result = model.transcribe(video_path)
    return result["text"]



def get_video_based_analysis(video_path: str, caption: str):
    transcript = transcribe_audio(video_path)

    frames = extract_key_frames(video_path)
    if not frames:
        raise ValueError("No frames could be extracted.")

    selected_frames = frames[:5]
    images_base64 = [
        base64.b64encode(frame_bytes).decode("utf-8") for frame_bytes in selected_frames
    ]

    prompt = f"""
    You are a video content analyst.

    Video transcript: "{transcript}"
    caption and Hook : {caption}

    ---
    1. Vocabulary Appeal Analysis (from the text)**
    - Identify age group most appealed: Gen Z / Millennials / Gen X  
    - Give a 6–9 word sentence summarizing why  
    - Give a score (0–100) for strength of appeal
    ---
    2. Virality Suggestions (consider both)
    Give 3 short (10–12 word) suggestions for making this content or Video transcript: to go more viral.  

    {{
        "vocabulary_summary": "<short sentence>",
        "vocabulary_score": <float>,
        "visual_summary": "<frame insights>",
        "suggestions": [
            "...", "...", "..."
        ]
    }}
    """

    messages = [{
        "role": "user",
        "content": [{"type": "text", "text": prompt}] + [
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}}
            for img_b64 in images_base64
        ]
    }]

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=messages,
            temperature=0.7,
            max_tokens=700
        )

        print("[DEBUG] Raw OpenAI response:")
        print(response)

        if not response.choices:
            raise ValueError("No choices returned from OpenAI")

        raw = response.choices[0].message.content.strip()

        # Clean up code block formatting
        if raw.startswith("```json"):
            raw = raw.removeprefix("```json").removesuffix("```").strip()
        elif raw.startswith("```"):
            raw = raw.removeprefix("```").removesuffix("```").strip()

        return json.loads(raw)

    except Exception as e:
        print(f"[GPT-4o Error] {e}")
        return {
            "vocabulary_summary": "Could not analyze video.",
            "vocabulary_score": 0.0,
            "visual_summary": "No insights extracted.",
            "suggestions": [f"Internal Server Error: {e}"]
        }

