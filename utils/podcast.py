import requests
import re
from datetime import datetime, timedelta
import os
import math
from dotenv import load_dotenv
from pytrends.request import TrendReq
from isodate import parse_duration
load_dotenv()

PODCAST_KEYWORDS = ["podcast", "episode", "ep.", "talk", "interview", "fo"]
MIN_DURATION_SECONDS = 20 * 60
MAX_DURATION_SECONDS = 180 * 60
YOUTUBE_API_KEY= os.getenv("YOUTUBE_API_KEY")
SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
VIDEO_URL = "https://www.googleapis.com/youtube/v3/videos"

def analyze_guest_performance(episodes):
   
    guest_stats = {}
    for ep in episodes:
        guest = ep.get("guest") or ep.get("guest_name") or "Unknown"
        views = ep.get("viewCount", 0)
        likes = ep.get("likeCount", 0)
        guest_stats.setdefault(guest, {"episodes": 0, "total_views": 0, "total_likes": 0})
        guest_stats[guest]["episodes"] += 1
        guest_stats[guest]["total_views"] += int(views)
        guest_stats[guest]["total_likes"] += int(likes)
    for guest in guest_stats:
        stats = guest_stats[guest]
        stats["virality"] = stats["total_views"] + 2 * stats["total_likes"]
    return guest_stats

def preprocess_comment(text):
    import re
    
    text = re.sub(r'http\S+|www\S+|https\S+', '', text, flags=re.MULTILINE)
    text = re.sub(r'[^a-zA-Z0-9\s,]', '', text)
    text = text.lower()
    stopwords = set([
        "the", "is", "and", "a", "an", "to", "of", "in", "for", "on", "with", "at", "by", "from", "up", "about", "as",
        "into", "like", "through", "after", "over", "between", "out", "against", "during", "without", "before", "under",
        "around", "among"
    ])
    text = " ".join([word for word in text.split() if word not in stopwords])
    return text

def analyze_sentiment_for_episodes(episodes, max_comments=200):
    try:
        from utils.comment_analysis import get_video_comments
        from nltk.sentiment.vader import SentimentIntensityAnalyzer
        import nltk
        nltk.download("vader_lexicon", quiet=True)
        sia = SentimentIntensityAnalyzer()
    except Exception:
        sia = None

    from datetime import datetime, timedelta, timezone

   
    now = datetime.now(timezone.utc)
    cutoff_date = now - timedelta(days=30)
    prev_cutoff_date = now - timedelta(days=60)

    
    filtered_episodes = []
    for ep in episodes:
        published_at = ep.get("publishedAt")
        if not published_at:
            continue
        try:
            if published_at.endswith("Z"):
                pub_date = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
            else:
                pub_date = datetime.fromisoformat(published_at)
            if pub_date.tzinfo is None:
                pub_date = pub_date.replace(tzinfo=timezone.utc)
            else:
                pub_date = pub_date.astimezone(timezone.utc)
        except Exception:
            continue
        if pub_date >= prev_cutoff_date:
            ep["_pub_date"] = pub_date
            filtered_episodes.append(ep)

    fast_max_comments = min(max_comments, 50)

    total_comments = 0
    pos_count, neu_count, neg_count = 0, 0, 0
    prev_total_comments = 0
    prev_pos_count, prev_neu_count, prev_neg_count = 0, 0, 0

    for ep in filtered_episodes:
        pub_date = ep["_pub_date"]
        vid = ep.get("videoId")
        try:
            comments = get_video_comments(vid, max_comments=fast_max_comments)
        except Exception:
            comments = []
        if not isinstance(comments, list):
            comments = []

        
        if len(comments) > 25:
            comments = comments[:25]

        if pub_date >= cutoff_date:
            for c in comments:
                text = c["text"] if isinstance(c, dict) and "text" in c else str(c)
                if not text.strip():
                    continue
                if sia:
                    try:
                        score = sia.polarity_scores(text)["compound"]
                    except Exception:
                        continue
                    total_comments += 1
                    if score > 0.05:
                        pos_count += 1
                    elif score < -0.05:
                        neg_count += 1
                    else:
                        neu_count += 1
        elif prev_cutoff_date <= pub_date < cutoff_date:
            for c in comments:
                text = c["text"] if isinstance(c, dict) and "text" in c else str(c)
                if not text.strip():
                    continue
                if sia:
                    try:
                        score = sia.polarity_scores(text)["compound"]
                    except Exception:
                        continue
                    prev_total_comments += 1
                    if score > 0.05:
                        prev_pos_count += 1
                    elif score < -0.05:
                        prev_neg_count += 1
                    else:
                        prev_neu_count += 1

    sentiment_scores = {
        "positive": round((pos_count / total_comments) * 100, 2) if total_comments else 0,
        "neutral": round((neu_count / total_comments) * 100, 2) if total_comments else 0,
        "negative": round((neg_count / total_comments) * 100, 2) if total_comments else 0,
        "total_comments": total_comments
    }

    previous_sentiment_scores = {
        "positive": round((prev_pos_count / prev_total_comments) * 100, 2) if prev_total_comments else 0,
        "neutral": round((prev_neu_count / prev_total_comments) * 100, 2) if prev_total_comments else 0,
        "negative": round((prev_neg_count / prev_total_comments) * 100, 2) if prev_total_comments else 0,
        "total_comments": prev_total_comments
    }

    return sentiment_scores, previous_sentiment_scores




def search_guest_episodes(guest_name, max_results=50, min_duration_minutes=20):
   
    params = {
        "part": "snippet",
        "q": f"{guest_name} podcast",
        "type": "video",
        "maxResults": max_results,
        "key": YOUTUBE_API_KEY
    }
    response = requests.get(SEARCH_URL, params=params).json()
    video_ids = []

    for item in response.get("items", []):
        video_ids.append(item["id"]["videoId"])

    if not video_ids:
        return []

    params = {
        "part": "contentDetails",
        "id": ",".join(video_ids),
        "key": YOUTUBE_API_KEY
    }
    response = requests.get(VIDEO_URL, params=params).json()
    filtered_ids = []

    for item in response.get("items", []):
        duration = parse_duration(item["contentDetails"]["duration"])
        if duration.total_seconds() >= min_duration_minutes * 60:
            filtered_ids.append(item["id"])

    return filtered_ids


def fetch_video_stats(video_ids):
   
    if not video_ids:
        return []

    params = {
        "part": "statistics",
        "id": ",".join(video_ids),
        "key": YOUTUBE_API_KEY
    }
    response = requests.get(VIDEO_URL, params=params).json()
    stats = []

    for item in response.get("items", []):
        video_data = {
            "videoId": item["id"],
            "views": int(item["statistics"].get("viewCount", 0)),
            "likes": int(item["statistics"].get("likeCount", 0)),
            "comments": int(item["statistics"].get("commentCount", 0))
        }
        stats.append(video_data)

    return stats


def fetch_google_trends_score(guest_name: str, timeframe="today 12-m", geo="IN"):
    try:
        pytrends = TrendReq(hl='en-US', tz=360)
        query = f"{guest_name} podcast"
        pytrends.build_payload([query], cat=0, timeframe=timeframe, geo=geo, gprop='')
        data = pytrends.interest_over_time()
        if data.empty:
            return 0
        column_name = query
        if column_name not in data.columns:
            return 0
        max_score = int(data[column_name].max())
        return max_score
    except Exception as e:
        print(f"Google Trends error: {e}")
        return 0


def calculate_guest_performance(stats, guest_name: str):
    
    if not stats:
        return {
            "videos": [],
            "youtube_gpi": 0,
            "google_trends_score": 0,
            "overall_gpi": 0
        }

    gpi_scores = []
    for s in stats:
        gpi = (s["views"] * 0.5) + (s["likes"] * 0.3) + (s["comments"] * 0.2)
        gpi_scores.append({
            "videoId": s["videoId"],
            "views": s["views"],
            "likes": s["likes"],
            "comments": s["comments"],
            "raw_GPI": gpi
        })

    max_gpi = max([v["raw_GPI"] for v in gpi_scores])
    for v in gpi_scores:
        v["GPI_scaled"] = round((math.log1p(v["raw_GPI"]) / math.log1p(max_gpi)) * 100, 2)

    youtube_gpi = round(sum([v["GPI_scaled"] for v in gpi_scores]) / len(gpi_scores), 2)
    trends_score = fetch_google_trends_score(guest_name)

    trends_score_scaled = min(trends_score, 100)

    overall_gpi = round((youtube_gpi * 0.7) + (trends_score_scaled * 0.3), 2)

    return {
        "videos": gpi_scores,
        "youtube_gpi": youtube_gpi,
        "google_trends_score": trends_score_scaled,
        "overall_gpi": overall_gpi
    }

def list_podcast_playlists(channel_id):
    YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
    url = "https://www.googleapis.com/youtube/v3/playlists"
    params = {
        "part": "snippet,status",
        "channelId": channel_id,
        "maxResults": 50,
        "key": YOUTUBE_API_KEY
    }
    out = []
    while True:
        r = requests.get(url, params=params).json()
        for pl in r.get("items", []):
            if pl.get("status", {}).get("podcastStatus") == "enabled":
                out.append({
                    "id": pl["id"],
                    "title": pl["snippet"].get("title"),
                    "description": pl["snippet"].get("description"),
                    "thumbnails": pl["snippet"].get("thumbnails"),
                })
        token = r.get("nextPageToken")
        if not token: break
        params["pageToken"] = token
    return out


def format_iso_duration_hm(iso_duration):
    try:
        td = parse_duration(iso_duration)
        total_seconds = int(td.total_seconds())
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        parts = []
        if hours > 0:
            parts.append(f"{hours}h")
        if minutes > 0 or hours == 0:
            parts.append(f"{minutes}m")
        return " ".join(parts)
    except Exception:
        return None


def list_episode_video_ids(playlist_id):
    YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
    url = "https://www.googleapis.com/youtube/v3/playlistItems"
    params = {
        "part": "snippet,contentDetails",
        "playlistId": playlist_id,
        "maxResults": 50,
        "key": YOUTUBE_API_KEY
    }
    vids = []
    while True:
        r = requests.get(url, params=params).json()
        video_ids = [it["contentDetails"]["videoId"] for it in r.get("items", []) if "contentDetails" in it and "videoId" in it["contentDetails"]]

        durations_map = {}
        if video_ids:
            video_url = "https://www.googleapis.com/youtube/v3/videos"
            video_params = {
                "part": "contentDetails",
                "id": ",".join(video_ids),
                "key": YOUTUBE_API_KEY
            }
            video_resp = requests.get(video_url, params=video_params).json()
            for v in video_resp.get("items", []):
                durations_map[v["id"]] = v["contentDetails"].get("duration")
        for it in r.get("items", []):
            vid = it["contentDetails"]["videoId"]
            vids.append({
                "videoId": vid,
                "title": it["snippet"].get("title"),
                "publishedAt": it["contentDetails"].get("videoPublishedAt"),
                "description": it["snippet"].get("description"),
                "thumbnails": it["snippet"].get("thumbnails"),
                "duration": format_iso_duration_hm(durations_map.get(vid))
            })
        token = r.get("nextPageToken")
        if not token:
            break
        params["pageToken"] = token
    return vids

def get_video_details(video_ids):
    YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
    if not video_ids:
        return []
    url = "https://www.googleapis.com/youtube/v3/videos"
    details = []
    for i in range(0, len(video_ids), 50):
        batch = video_ids[i:i+50]
        params = {
            "part": "snippet,contentDetails,statistics",
            "id": ",".join(batch),
            "key": YOUTUBE_API_KEY
        }
        r = requests.get(url, params=params).json()
        for v in r.get("items", []):
            iso_duration = v["contentDetails"].get("duration")
            details.append({
                "videoId": v["id"],
                "title": v["snippet"].get("title"),
                "description": v["snippet"].get("description"),
                "publishedAt": v["snippet"].get("publishedAt"),
                "duration": format_iso_duration_hm(iso_duration),  # Use formatted duration
                "viewCount": v["statistics"].get("viewCount"),
                "likeCount": v["statistics"].get("likeCount"),
                "commentCount": v["statistics"].get("commentCount"),
                "thumbnails": v["snippet"].get("thumbnails"),
            })
    return details

def add_rank_and_virality_to_episodes(episodes):
    for ep in episodes:
        try:
            views = int(ep.get("viewCount", 0) or 0)
            likes = int(ep.get("likeCount", 0) or 0)
        except Exception:
            views, likes = 0, 0
        ep["virality"] = views + 2 * likes

    sorted_eps = sorted(episodes, key=lambda x: x.get("virality", 0), reverse=True)
    for idx, ep in enumerate(sorted_eps, 1):
        ep["rank"] = idx

    virality_scores = [ep.get("virality", 0) for ep in episodes if ep.get("virality", 0) > 0]
    if virality_scores:
        max_v = max(virality_scores)
        min_v = min(virality_scores)
        avg_v = sum(virality_scores) / len(virality_scores)

        sorted_scores = sorted(virality_scores)
        p80 = sorted_scores[int(0.8 * len(sorted_scores)) - 1] if len(sorted_scores) >= 5 else max_v
        p50 = sorted_scores[int(0.5 * len(sorted_scores)) - 1] if len(sorted_scores) >= 5 else avg_v
        p25 = sorted_scores[int(0.25 * len(sorted_scores)) - 1] if len(sorted_scores) >= 5 else min_v
    else:
        p80 = p50 = p25 = 0

    for ep in episodes:
        v = ep.get("virality", 0)
        if v >= p80 and v > 0:
            ep["performance"] = "Excellent"
        elif v >= p50 and v > 0:
            ep["performance"] = "Good"
        elif v > p25 and v > 0:
            ep["performance"] = "Average"
        else:
            ep["performance"] = "Low"

    vid_to_rank = {ep["videoId"]: ep["rank"] for ep in sorted_eps if "videoId" in ep}
    for ep in episodes:
        ep["rank"] = vid_to_rank.get(ep.get("videoId"), ep.get("rank"))
    return episodes

from openai import OpenAI

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
client = OpenAI(api_key=OPENAI_API_KEY)

def extract_guest_name_from_video(video):
    text = f"""
    Title: {video.get("title")}
    Description: {video.get("description")}
    """

    prompt = f"""
    You are a podcast analyzer. 
    Extract only the guest name from the given YouTube video data. 
    Reply with only the guest name as plain text, no JSON, no extra words.

    Video Info:
    {text}
    """

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0
    )

    guest_name = response.choices[0].message.content.strip()
    guest_name = guest_name.strip(' "\'\n')
    guest_name = re.sub(r"^(guest\s*[:-]?\s*)", "", guest_name, flags=re.IGNORECASE)
    return guest_name



def get_guest_niche(guest_name, title=None, caption=None, description=None):
    """
    Use OpenAI to infer the niche of a guest based on their public presence and video context.
    """
    prompt = f"""
    You are an expert in social media and influencer analytics.
    Given the name of a podcast guest and their video context, determine their primary niche or area of expertise (e.g., Technology, Finance, Health, Comedy, Sports, etc.).
    Reply with only the niche as a single word or short phrase, no extra words.

    Guest: {guest_name}
    """
    # Add more context if available
    if title or caption or description:
        prompt += "\n\nContext:"
        if title:
            prompt += f"\nTitle: {title}"
        if caption:
            prompt += f"\nCaption: {caption}"
        if description:
            prompt += f"\nDescription: {description}"

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0
        )
        niche = response.choices[0].message.content.strip()
        return niche
    except Exception:
        return "Unknown"

def suggest_guests_for_niche(niche, exclude_guests=None, max_results=3, context_examples=None):
   
    exclude_guests = exclude_guests or []
    context_str = ""
    if context_examples:
        context_lines = []
        for ex in context_examples:
            line = f"- Guest: {ex.get('guest_name','')}"
            if ex.get('title'):
                line += f", Title: {ex.get('title')}"
            if ex.get('caption'):
                line += f", Caption: {ex.get('caption')}"
            if ex.get('description'):
                line += f", Description: {ex.get('description')}"
            context_lines.append(line)
        context_str = "\nHere are some example guests and their video context in this niche:\n" + "\n".join(context_lines)

    prompt = f"""
    You are a podcast guest recommender.
    Suggest {max_results} well-known or emerging personalities who would be great podcast guests in the '{niche}' niche.
    Do not include these names: {', '.join(exclude_guests)}.
    {context_str}
    Reply with a comma-separated list of names, no extra words.
    """
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2
        )
        names = [n.strip() for n in response.choices[0].message.content.split(",") if n.strip()]
        return names
    except Exception:
        return []

def suggest_guests_by_niche(top_guests_info):
    
    guest_niche_map = {}
    for guest_info in top_guests_info:
        guest_name = guest_info.get("guest_name")
        title = guest_info.get("title")
        caption = guest_info.get("caption")
        description = guest_info.get("description")
        niche = get_guest_niche(guest_name, title=title, caption=caption, description=description)
        guest_niche_map[guest_name] = niche

    unique_niches = set(n for n in guest_niche_map.values() if n and n != "Unknown")

    suggestions = []
    for niche in unique_niches:
        exclude = [g for g, n in guest_niche_map.items() if n == niche]
        context_examples = [info for info in top_guests_info if guest_niche_map.get(info.get("guest_name")) == niche]
        suggested_guests = suggest_guests_for_niche(niche, exclude_guests=exclude, context_examples=context_examples)
        suggestions.append({
            "niche": niche,
            "suggested_guests": suggested_guests
        })
    return suggestions
