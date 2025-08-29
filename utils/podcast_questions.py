import re
from transformers import pipeline

# Load zero-shot classifier once (can be reused across calls)
classifier = pipeline("zero-shot-classification", model="facebook/bart-large-mnli")

def fetch_guest_questions(text: str, threshold: float = 0.7):
    """
    Extracts and filters meaningful questions from text using regex + zero-shot ML classification.
    
    Args:
        text (str): Input transcript or text.
        threshold (float): Confidence threshold for ML classification (default=0.7).
    
    Returns:
        List[str]: Cleaned, unique, meaningful questions.
    """

    if not isinstance(text, str) or not text.strip():
        return []

    cleaned = re.sub(r'https?://\S+', '', text)  
    cleaned = re.sub(r'\d{1,2}:\d{2}(:\d{2})?', '', cleaned)
    cleaned = re.sub(r'#\w+', '', cleaned)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()

    candidates = re.split(r'(?<=[.?!])\s+', cleaned)
    questions = [s.strip() for s in candidates if s.endswith("?") and len(s) > 8]

    seen, unique_questions = set(), []
    for q in questions:
        if q not in seen:
            seen.add(q)
            unique_questions.append(q)

    meaningful = []
    for q in unique_questions:
        result = classifier(q, candidate_labels=["meaningful question", "not meaningful question"])
        if result["labels"][0] == "meaningful question" and result["scores"][0] >= threshold:
            meaningful.append(q)

    return meaningful