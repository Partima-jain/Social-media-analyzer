import re
from typing import List, Dict, Optional, Tuple
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class YouTubeTopicsExtractor:    
    def __init__(self):
        self.timestamp_patterns = [
            r'^\s*(\d{1,2}:\d{2}(?::\d{2})?)\s*[-–—]\s*(.+?)(?:\n|$)',
            
            r'^\s*(\d{1,2}:\d{2}(?::\d{2})?)\s*:\s*(.+?)(?:\n|$)',
            
            r'^\s*(\d{1,2}:\d{2}(?::\d{2})?)\s*\.\s*(.+?)(?:\n|$)',
            
            r'^\s*(\d{1,2}:\d{2}(?::\d{2})?)\s*\|\s*(.+?)(?:\n|$)',
            
            r'^\s*\((\d{1,2}:\d{2}(?::\d{2})?)\)\s*(.+?)(?:\n|$)',
            
            r'^\s*\[(\d{1,2}:\d{2}(?::\d{2})?)\]\s*(.+?)(?:\n|$)',
            
            r'^\s*(\d{1,2}:\d{2}(?::\d{2})?)\s+(.+?)(?:\n|$)',
            
            r'^\s*(\d+)\s*mins?\s*[-:–—]\s*(.+?)(?:\n|$)',
            
            r'^\s*Chapter\s*\d+\s*:\s*(.+?)\s*\((\d{1,2}:\d{2}(?::\d{2})?)\)',
            
            r'^\s*\d+[\.)]\s*(.+?)\s*[-–—(]\s*(\d{1,2}:\d{2}(?::\d{2})?)',
        ]
        
        self.noise_patterns = [
            r'^\s*[-–—]+\s*$',
            r'^\s*[•·]\s*$',
            r'^\s*\d+\s*$',
            r'^\s*subscribe\s*',
            r'^\s*like\s+and\s+subscribe',
            r'follow\s+me\s+on',
            r'https?://',
            r'^\s*music\s*:\s*',
            r'^\s*background\s+music',
            r'^\s*credits?\s*:'
        ]

    def extract_topics(self, description: str, 
                      min_length: int = 2, 
                      max_length: int = 150,
                      remove_duplicates: bool = True) -> List[str]:
        
        if not description or not isinstance(description, str):
            return []
        
        topics = []
        processed_lines = set() if remove_duplicates else None
        
        lines = description.split('\n')
        
        for line_num, line in enumerate(lines):
            extracted_topic = self.extract_topic_from_line(line.strip())

            if extracted_topic:
                clean_topic = self.clean_topic(extracted_topic)

                if self.is_valid_topic(clean_topic, min_length, max_length):
                    if remove_duplicates:
                        if clean_topic.lower() not in processed_lines:
                            topics.append(clean_topic)
                            processed_lines.add(clean_topic.lower())
                    else:
                        topics.append(clean_topic)
        
        logger.info(f"Extracted {len(topics)} topics from description")
        return topics

    def extract_topic_from_line(self, line: str) -> Optional[str]:
        if not line or len(line.strip()) < 3:
            return None
        
        for pattern in self.timestamp_patterns:
            match = re.search(pattern, line, re.IGNORECASE | re.MULTILINE)
            if match:
                groups = match.groups()
                
                if len(groups) >= 2:
                    if re.match(r'^\d{1,2}:\d{2}(?::\d{2})?$', groups[0]):
                        topic = groups[1]
                    elif re.match(r'^\d{1,2}:\d{2}(?::\d{2})?$', groups[1]):
                        topic = groups[0]
                    else:
                        topic = groups[1]
                    
                    return topic.strip()
        
        if self.looks_like_topic(line):
            return line.strip()
        
        return None

    def looks_like_topic(self, line: str) -> bool:
        line_lower = line.lower().strip()
        
        for noise_pattern in self.noise_patterns:
            if re.search(noise_pattern, line_lower):
                return False
        
        if re.search(r'^https?://|@|\.(com|org|net)', line_lower):
            return False
        
        if re.match(r'^[\d\s\-–—•·]+$', line):
            return False
        
        topic_indicators = [
            r'\?',
            r'\b(how|what|when|where|why|who)\b',
            r'\b(tips?|guide|tutorial|review|analysis)\b',
            r'\b(discuss|talk|about|cover|explain)\b',
        ]
        
        for indicator in topic_indicators:
            if re.search(indicator, line_lower):
                return True
        
        if 5 <= len(line) <= 100 and re.search(r'[a-zA-Z]{3,}', line):
            return True
        
        return False

    def clean_topic(self, topic: str) -> str:
        if not topic:
            return ""
        
        topic = re.sub(r'\s+', ' ', topic).strip()
        
        topic = re.sub(r'^(Chapter\s*\d+\s*[:\-]\s*)', '', topic, flags=re.IGNORECASE)
        topic = re.sub(r'^(Part\s*\d+\s*[:\-]\s*)', '', topic, flags=re.IGNORECASE)
        topic = re.sub(r'^(Section\s*\d*\s*[:\-]\s*)', '', topic, flags=re.IGNORECASE)
        topic = re.sub(r'^(\d+[\.)]\s*)', '', topic)
        topic = topic.rstrip('.,;:!?-–—')
        
        topic = re.sub(r'\s*\(\d{1,2}:\d{2}(?::\d{2})?\)\s*$', '', topic)
        
        if topic and topic[0].islower() and not topic.isupper():
            topic = topic[0].upper() + topic[1:]
        
        return topic.strip()

    def is_valid_topic(self, topic: str, min_length: int, max_length: int) -> bool:
        if not topic or not topic.strip():
            return False
        
        topic_clean = topic.strip()
        
        if not (min_length <= len(topic_clean) <= max_length):
            return False
        
        if not re.search(r'[a-zA-Z]{2,}', topic_clean):
            return False
        
        for noise_pattern in self.noise_patterns:
            if re.search(noise_pattern, topic_clean.lower()):
                return False
        
        if re.match(r'^\d{1,2}:\d{2}(?::\d{2})?$', topic_clean):
            return False
        
        return True


def fetch_guest_questions(description: str) -> List[str]:
    """
    Use OpenAI to extract a list of questions directly from the description, 
    reducing the number of API calls and leveraging the model's contextual understanding.
    Falls back to the local extractor if OpenAI is unavailable.
    """
    try:
        from openai import OpenAI
        import os
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise Exception("No OpenAI API key")
        client = OpenAI(api_key=api_key)
        prompt = (
            "Given the following YouTube podcast description, extract a concise list of the main questions or topics covered in the episode. "
            "Return only the list of questions, one per line, phrased as natural interview questions. "
            "If a topic is not a question, convert it into a relevant question.\n\n"
            f"Description:\n{description}\n\nQuestions:"
        )
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=512
        )
        content = response.choices[0].message.content.strip()
        questions = [line.strip("-• \t") for line in content.splitlines() if line.strip()]
        questions = [q if q.endswith("?") else q + "?" for q in questions if len(q) > 5]
        return questions
    except Exception:
        extractor = YouTubeTopicsExtractor()
        topics = extractor.extract_topics(
            description=description,
            min_length=3,
            max_length=120,
            remove_duplicates=True
        )
        processed_topics = []
        for topic in topics:
            cleaned_topic = clean_guest_topic(topic)
            if cleaned_topic and len(cleaned_topic.strip()) >= 3:
                processed_topics.append(cleaned_topic)
        logger.info(f"Successfully extracted {len(processed_topics)} guest questions/topics (fallback)")
        return processed_topics

def clean_guest_topic(topic: str) -> str:
   
    if not topic:
        return ""
    
    topic = re.sub(r'^(Question\s*\d*\s*[:\-]\s*)', '', topic, flags=re.IGNORECASE)
    topic = re.sub(r'^(Q\s*\d*\s*[:\-]\s*)', '', topic, flags=re.IGNORECASE)
    topic = re.sub(r'^(Topic\s*\d*\s*[:\-]\s*)', '', topic, flags=re.IGNORECASE)
    
    topic = re.sub(r'\s*with\s+[A-Z][a-z]+\s*', '', topic, flags=re.IGNORECASE)
    topic = re.sub(r'\s*-\s*Guest\s*', '', topic, flags=re.IGNORECASE)

    topic = re.sub(r'\s+', ' ', topic).strip()
    topic = topic.strip('.,;:!?-–—')
    
    if topic and topic[0].islower():
        topic = topic[0].upper() + topic[1:]
    
    return topic.strip()

def get_suggested_questions(guest_name: str, niche: Optional[str] = None) -> list:
    suggested_questions = []
    try:
        from openai import OpenAI
        import os
        api_key = os.getenv("OPENAI_API_KEY")
        client = None
        if api_key:
            client = OpenAI(api_key=api_key)
            if niche:
                prompt = (
                    f"Suggest 5 insightful podcast questions for a guest in the '{niche}' niche. "
                    f"Base the questions on their trending topics and recent podcast appearances. "
                    f"Guest Name: {guest_name}\n"
                    f"Reply with a clean list of questions."
                )
            else:
                prompt = (
                    f"Suggest 5 insightful podcast questions for the guest '{guest_name}'. "
                    f"Base the questions on their expertise and recent podcast appearances. "
                    f"Reply with a clean list of questions."
                )
            response = client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.4,
                max_tokens=256
            )
            content = response.choices[0].message.content.strip()
            for line in content.splitlines():
                line = line.strip()
                if not line:
                    continue
                suggested_questions.append(line)
        return suggested_questions
    except Exception:
        return []

