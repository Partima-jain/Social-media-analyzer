import os
import json
import random
from googleapiclient.discovery import build
import re
from db.youtube_db import YouTubeDatabase
import time
from openai import OpenAI
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()
youtube_api_key = os.getenv("YOUTUBE_API_KEY")
client = OpenAI()

def get_video_percent(total_videos):
    rules = [
        {'min': 1, 'max': 25, 'percentage': 100},
        {'min': 26, 'max': 75, 'percentage': 80},
        {'min': 76, 'max': 200, 'percentage': 50},
        {'min': 201, 'max': 500, 'percentage': 30},
        {'min': 501, 'max': 999, 'percentage': 20},
        {'min': 1000, 'max': float('inf'), 'percentage': 10},
    ]
    for rule in rules:
        if rule['min'] <= total_videos <= rule['max']:
            return max(1, int((rule['percentage'] / 100) * total_videos))
    return max(1, int((10 / 100) * total_videos))

def get_comment_ranges(total_comments):
    ranges = [
        {'min': 0, 'max': 50, 'percentage': 100},
        {'min': 51, 'max': 200, 'percentage': 60},
        {'min': 201, 'max': 1000, 'percentage': 40},
        {'min': 1001, 'max': 3000, 'percentage': 25},
        {'min': 3001, 'max': 9999, 'percentage': 15},
        {'min': 10000, 'max': float('inf'), 'percentage': 10},
    ]

    for i in ranges:
        if i['min'] <= total_comments <= i['max']:
            return max(1, int((i['percentage'] / 100) * total_comments))
    return max(1, int((40 / 100) * total_comments))


def get_channel_videos(channel_id):
    try:
        if not channel_id or channel_id.strip() == "":
            return []
        videos = YouTubeDatabase.get_videos_by_channel_id(channel_id)
        if videos:
            return videos
        youtube = build('youtube', 'v3', developerKey=youtube_api_key,cache_discovery=False)
        channel_response = youtube.channels().list(
            part='contentDetails,statistics',
            id=channel_id
        ).execute()

        if not channel_response['items']:
            return []

        uploads_playlist_id = channel_response['items'][0]['contentDetails']['relatedPlaylists']['uploads']
        videos = []
        next_page_token = None

        while True:
            playlist_response = youtube.playlistItems().list(
                part='snippet',
                playlistId=uploads_playlist_id,
                maxResults=50,
                pageToken=next_page_token
            ).execute()

            for item in playlist_response['items']:
                videos.append({
                    'video_id': item['snippet']['resourceId']['videoId'],
                    'title': item['snippet']['title'],
                    'published_at': item['snippet']['publishedAt']
                })

            next_page_token = playlist_response.get('nextPageToken')
            if not next_page_token:
                break

            time.sleep(0.1)

        return videos

    except Exception:
        return []

def get_video_comments(video_id, max_comments=100):
    try:
        comments = []
        next_page_token = None
        youtube = build('youtube', 'v3', developerKey=youtube_api_key,cache_discovery=False)
        while True:
            response = youtube.commentThreads().list(
                part='snippet',
                videoId=video_id,
                maxResults=max_comments if max_comments else 50,
                pageToken=next_page_token,
                order='relevance'
            ).execute()
            if response['items'] is None:
                break
            for item in response['items']:
                comment = item['snippet']['topLevelComment']['snippet']['textDisplay']
                comments.append(comment)

            next_page_token = response.get('nextPageToken')
            if not next_page_token or (max_comments and len(comments) >= max_comments):
                break

            time.sleep(0.1)

        return comments[:max_comments] if max_comments else comments

    except Exception:
        return []

def clean_text(text):
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    text = re.sub(r'http[s]?://[^\s]+', '', text)
    return text


def rule_based_sentiment(text):
    positive_keyword = {
        'great', 'awesome', 'love', 'good', 'amazing', 'fantastic', 'superb', 'best', 'excellent',
        'wonderful', 'brilliant', 'outstanding', 'perfect', 'beautiful', 'epic', 'cool', 'insane',
        'legendary', 'well done', 'kudos', 'loved it', 'top-notch', 'incredible', 'nice', 'banger',
        'fire', 'goat', 'class', 'adorable', 'sweet', 'appreciate', 'uplifting', 'motivational',
        'respect', 'informative', 'helpful', 'relatable', 'fun', 'funny', 'entertaining',
        'inspiring', 'powerful', 'smooth', 'clean', 'wow', 'dope'
        }

    negative_keyword = {
        'bad', 'worst', 'terrible', 'boring', 'hate', 'awful', 'disappointed', 'lame', 'poor',
        'cringe', 'sucks', 'horrible', 'waste', 'garbage', 'fail', 'painful', 'annoying',
        'nonsense', 'mediocre', 'flop', 'unwatchable', 'ridiculous', 'buggy', 'glitchy',
        'dumb', 'stupid', 'meaningless', 'lazy', 'copy', 'clickbait', 'useless', 'trash',
        'low effort', 'problematic', 'repetitive', 'offensive', 'inappropriate', 'fake'
    }
    
    text = text.lower()
    positive_hits = any(word in text for word in positive_keyword)
    negative_hits = any(word in text for word in negative_keyword)

    if positive_hits and not negative_hits:
        return {'sentiment': 'positive', 'polarity': 0.6, 'subjectivity': 0.7}
    elif negative_hits and not positive_hits:
        return {'sentiment': 'negative', 'polarity': -0.6, 'subjectivity': 0.7}
    elif positive_hits and negative_hits:
        return {'sentiment': 'neutral', 'polarity': 0, 'subjectivity': 0.5}
    else:
        return None 
 
def safe_json_parse(json_str):
    json_str = re.sub(r'\\u(?![0-9a-fA-F]{4})', '\\\\u', json_str)
    return json.loads(json_str)

def analyze_sentiment_batch(comments):
    prompt = (
        "Analyze each of the following YouTube comments. Respond ONLY with a JSON array. "
        "Each item should contain: 'text', 'sentiment' (positive/neutral/negative), "
        "'polarity' (-1 to 1 float), and 'subjectivity' (0 to 1 float).\n\n"
        "Comments:\n" + json.dumps(comments, indent=2)
    )

    try:
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2
        )
        content = response.choices[0].message.content.strip()

        if content.startswith('['):
            return safe_json_parse(content)

        return ast.literal_eval(content)

    except Exception as e:
        print(f"OpenAI batch error: {e}")
        return [
            {
                'text': comment,
                'sentiment': 'neutral',
                'polarity': 0,
                'subjectivity': 0
            }
            for comment in comments
        ]

        
def analyze_comments(comments):
    if not comments:
        return {
            'total_comments': 0,
            "positive_comments" :0,
            'positive_percentage': 0,
            "negative_comments" :0,
            'negative_percentage': 0,
            "neutral_comments" :0,
            'neutral_percentage': 0
        }

    sentiment_results = {'positive': [], 'negative': [], 'neutral': []}
    batch_size=10

    to_analyze_with_gpt = []
    rule_based_results = []

    for comment in comments:
        cleaned = clean_text(comment)
        rule_result = rule_based_sentiment(cleaned)
        if rule_result:
            rule_result['text'] = cleaned
            rule_based_results.append(rule_result)
        else:
            to_analyze_with_gpt.append(cleaned)

    for result in rule_based_results:
        sentiment_results[result['sentiment']].append(result)

    for i in range(0, len(to_analyze_with_gpt), batch_size):
        batch = to_analyze_with_gpt[i:i + batch_size]
        gpt_results = analyze_sentiment_batch(batch)
        for result in gpt_results:
            sentiment_results[result['sentiment']].append(result)

    total_comments = len(comments)

    return {
        'total_comments': total_comments,
        "positive_comments" :len(sentiment_results['positive']),
        'positive_percentage': round(len(sentiment_results['positive']) / total_comments * 100, 2),
        "negative_comments" :len(sentiment_results['negative']),
        'negative_percentage': round(len(sentiment_results['negative']) / total_comments * 100, 2),
        "neutral_comments" :len(sentiment_results['neutral']),
        'neutral_percentage': round(len(sentiment_results['neutral']) / total_comments * 100, 2)
    }

def analyze_channel(channel_id):
   
    youtube = build('youtube', 'v3', developerKey=youtube_api_key,cache_discovery=False)
    
    all_videos = get_channel_videos(channel_id)
    if not all_videos:
        return None

    total_videos = len(all_videos)

    
    videos_to_analyze = get_video_percent(total_videos)

    selected_videos = random.sample(all_videos, videos_to_analyze)
    all_comments = []

    for video in selected_videos:
        try:
            video_stats = youtube.videos().list(
                part='statistics',
                id=video['video_id']
            ).execute()

            if video_stats['items']:
                comment_count = int(video_stats['items'][0]['statistics'].get('commentCount', 0))
                if comment_count == 0:
                    continue

                comment_analysis_percentage = get_comment_ranges(comment_count)
                video_comments = get_video_comments(video['video_id'], comment_analysis_percentage)

                if video_comments:
                    all_comments.extend(video_comments)

        except Exception:
            continue

    if not all_comments:
        return None

    sentiment_results = analyze_comments(all_comments)

    return {
        'channel_id': channel_id,
        'summary': {
            'total_videos': total_videos,
            'videos_analyzed': videos_to_analyze,
            'total_comments_analyzed': len(all_comments)
        },
        'comments_analysis': sentiment_results,
        'updated_at': datetime.utcnow().isoformat()
    }
