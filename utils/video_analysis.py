import cv2
import numpy as np
import re
from PIL import Image
from utils.Virality_Predictor import get_youtube_trends
try:
    import cv2
except Exception:
    cv2 = None

try:
    from PIL import Image
except Exception:
    Image = None

try:
    import torch
    import clip
except Exception:
    torch = None
    clip = None

try:
    from transformers import pipeline
except Exception:
    pipeline = None

try:
    import textstat
except Exception:
    textstat = None

try:
    from fer import FER
except Exception:
    FER = None


def get_frames(video_path: str, max_frames: int = 32):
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

def clip_score(frames, text: str):
    if not frames or clip is None or torch is None:
        return 0.0
    try:
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        model, prep = clip.load("ViT-B/32", device=dev)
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
    if FER is None or cv2 is None:
        try:
            vals = []
            for img in frames:
                arr = np.array(img)
                rg = np.abs(arr[..., 0] - arr[..., 1]).mean()
                yb = np.abs(0.5 * (arr[..., 0] + arr[..., 1]) - arr[..., 2]).mean()
                vals.append(rg + yb)
            c = float(np.mean(vals)) if vals else 0.0
            return max(0.0, min(100.0, (c / 50.0) * 100.0))
        except Exception:
            return 0.0
    try:
        emo = FER(mtcnn=True)
        pos, n = 0, 0
        for img in frames[:12]:
            arr = np.array(img)
            det = emo.detect_emotions(arr) or []
            for d in det:
                e = d.get("emotions", {})
                pos += max(0.0, e.get("happy", 0.0) + 0.5 * e.get("neutral", 0.0) - 0.5 * e.get("sad", 0.0))
                n += 1
        if n == 0:
            return 0.0
        return max(0.0, min(100.0, (pos / n) * 100.0))
    except Exception:
        return 0.0

def get_readability(text: str):
    if not text:
        return 0.0
    if textstat is None:
        words = len(text.split())
        punct = sum(1 for c in text if c in ".!?")
        return float(min(1.0, words / 200.0) * 60.0 + min(1.0, punct / 10.0) * 40.0)
    try:
        fre = textstat.flesch_reading_ease(text)
        fre = max(0.0, min(100.0, fre))
        sl = max(1, textstat.avg_sentence_length(text))
        var = max(0.0, min(40.0, (20.0 / sl) * 10.0))
        return float(max(0.0, min(100.0, fre * 0.7 + var)))
    except Exception:
        return 0.0

def get_sentiment(text: str):
    if not text or not text.strip():
        return 0.0
    if pipeline is None:
        print("[ERROR] Transformers pipeline not available for sentiment analysis.")
        text = text.lower()
        positive = {"great","amazing","win","best","wow","success","love","awesome","excited"}
        negative = {"bad","worst","hate","fail","terrible","boring","awful","sad","angry"}
        pos_count = sum(word in text for word in positive)
        neg_count = sum(word in text for word in negative)
        exclamatory_count = text.count("!")
        raw = (pos_count - neg_count) * 10 + min(exclamatory_count, 5) * 3
        return float(max(5.0, min(95.0, 50 + raw)))
    try:
        try:
            clf = pipeline("sentiment-analysis", model="cardiffnlp/twitter-roberta-base-sentiment")
        except Exception:
            clf = pipeline("sentiment-analysis")
    except Exception:
        return 0.0
    try:
        r = clf(text[:1000])[0]
        lab = str(r.get("label", "")).lower()
        sc = float(r.get("score", 0.5))
        if lab in {"label_0", "negative"}:
            m = "negative"
        elif lab in {"label_1", "neutral"}:
            m = "neutral"
        elif lab in {"label_2", "positive"}:
            m = "positive"
        else:
            m = lab
        if m == "positive":
            return float(60 + sc * 40)
        if m == "negative":
            return float(max(10.0, 40 - sc * 30))
        return float(40 + sc * 20)
    except Exception:
        return 0.0

def get_hooks(text: str):
    if not text:
        return 0.0
    q = text.count("?")
    ex = text.count("!")
    nums = sum(ch.isdigit() for ch in text)
    caps = sum(1 for w in re.findall(r"\b[A-Z]{3,}\b", text))
    s = 0
    s += min(q, 3) * 10
    s += min(ex, 3) * 6
    s += min(nums, 5) * 4
    s += min(caps, 3) * 5
    return max(0.0, min(100.0, s))

def mix_scores(a: float, b: float):
    v = 0.55 * a + 0.45 * b 
    return round(max(0.0, min(100.0, v)), 2)

def get_alignment(frames, text: str) -> float:
    if cv2 is None or not frames:
        return 0.0
    try:
        gs = []
        for img in frames:
            arr = np.array(img)
            g = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY) if arr.ndim == 3 else arr
            gs.append(g)

        face_ratio = 0.0
        try:
            cp = getattr(cv2, "data", None)
            cd = getattr(cp, "haarcascades", "")
            xml = cd + "haarcascade_frontalface_default.xml" if cd else ""
            face = cv2.CascadeClassifier(xml) if xml else None
            if face and not face.empty():
                hits, n = 0, 0
                step = max(1, len(gs)//12 or 1)
                for g in gs[::step]:
                    f = face.detectMultiScale(g, scaleFactor=1.1, minNeighbors=3, minSize=(30, 30))
                    hits += 1 if len(f) > 0 else 0
                    n += 1
                face_ratio = hits / max(1, n)
        except Exception:
            face_ratio = 0.0

        diffs = []
        for a0, b0 in zip(gs, gs[1:]):
            h = min(a0.shape[0], b0.shape[0])
            w = min(a0.shape[1], b0.shape[1])
            if h == 0 or w == 0:
                continue
            da = a0[:h, :w].astype(np.float32)
            db = b0[:h, :w].astype(np.float32)
            diffs.append(np.mean(np.abs(da - db)) / 255.0)
        motion = float(np.mean(diffs)) if diffs else 0.0

        edges = []
        step = max(1, len(gs)//12 or 1)
        for g in gs[::step]:
            e = cv2.Canny(g, 100, 200)
            edges.append((e > 0).mean())
        edge = float(np.mean(edges)) if edges else 0.0

        t = (text or "").lower()
        has_p = bool(re.search(r"\b(i|we|you|me|us|our|my|your)\b", t))
        has_a = any(w in t for w in ["how","learn","watch","build","make","try","fix","discover","guide"])
        has_n = any(ch.isdigit() for ch in t)
        has_c = any(w in t for w in ["subscribe","follow","like","share","comment","download","join","buy","link"])

        sig = 0
        sig += 20 if has_p else 0
        sig += 30 if has_a else 0
        sig += 20 if has_n else 0
        sig += 30 if has_c else 0
        sig = min(100, sig)

        fs = min(100.0, face_ratio * 100.0)
        ms = min(100.0, motion * 200.0)
        es = min(100.0, edge * 200.0)

        vproxy = (ms * 0.5 + es * 0.5)
        align = (sig * 0.5) + (fs * 0.3) + (vproxy * 0.2)
        return float(max(0.0, min(100.0, align)))
    except Exception:
        return 0.0

def analyze_video(video_path: str, script: str, region_code: str = "US", category_id: str = "22"):
    frames = get_frames(video_path, max_frames=32)

    backend = "heuristic"
    cscore = 0.0
    if frames and (clip is not None and torch is not None):
        cscore = clip_score(frames, script)
        backend = "openai-clip"
        if cscore == 0.0:
            fb = get_alignment(frames, script)
            if fb > 0.0:
                cscore = fb
                backend = "heuristic"
    else:
        cscore = get_alignment(frames, script)
        backend = "heuristic"

    emo = get_emotion(frames)
    visual = round(min(100.0, cscore * 0.7 + emo * 0.3), 2)

    read = get_readability(script)
    sent = get_sentiment(script)
    hook = get_hooks(script)
    s_appeal = round(min(100.0, read * 0.5 + sent * 0.3 + hook * 0.2), 2)


    score = mix_scores(s_appeal, visual)

    return {
        "success": True,
        "components": {
            "visual": {
                "clip_similarity": cscore,
                "clip_backend": backend,
                "emotion_score": emo,
                "visual_appeal": visual
            },
            "script": {
                "readability": read,
                "sentiment": sent,
                "hooks": hook,
                "script_appeal": s_appeal
            }
        },
        "virality_score": score
    }

    return {
        "success": True,
        "components": {
            "visual": {
                "clip_similarity": vis_clip,
                "clip_backend": clip_backend,
                "emotion_score": vis_emotion,
                "visual_appeal": visual_appeal
            },
            "script": {
                "readability": readability,
                "sentiment": sent,
                "hooks": hooks,
                "script_appeal": script_appeal
            },
            "trend_alignment": trend_align
        },
        "virality_score": virality
    }


