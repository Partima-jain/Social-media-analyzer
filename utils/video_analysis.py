import base64
import json
from openai import OpenAI
from fastapi.responses import JSONResponse
from dotenv import load_dotenv
import os
import cv2
import whisper


load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def extract_keyframes(video_path, interval_sec=2):
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    frames = []
    count = 0
    success, image = cap.read()

    while success:
        if int(count % (fps * interval_sec)) == 0:
            _, buffer = cv2.imencode('.jpg', image)
            frames.append(buffer.tobytes())
        success, image = cap.read()
        count += 1

    cap.release()
    return frames


def transcribe_audio(video_path):
    model = whisper.load_model("base")
    result = model.transcribe(video_path)
    return result["text"]



def get_video_based_analysis(video_path: str,caption:str):

    transcript = transcribe_audio(video_path)

    frames = extract_keyframes(video_path, interval_sec=2)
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
        raw = response.choices[0].message.content.strip()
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


