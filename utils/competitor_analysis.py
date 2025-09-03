import os
import requests
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Optional, Any
import logging
import openai
from models.models import CompetitorAnalysisRequest
import re
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

class YouTubeCompetitorAnalyzer:
    
    def __init__(self):
        self.api_key = YOUTUBE_API_KEY
        if not self.api_key:
            raise ValueError("YOUTUBE_API_KEY environment variable is required")
    
    def search_channel_id(self, channel_name_or_id: str) -> Optional[str]:
        if channel_name_or_id.startswith("UC") and len(channel_name_or_id) == 24:
            return channel_name_or_id
        
        try:
            search_url = (
                f"https://www.googleapis.com/youtube/v3/search"
                f"?part=snippet&type=channel&q={urllib.parse.quote(channel_name_or_id)}"
                f"&key={self.api_key}&maxResults=5"
            )
            
            response = requests.get(search_url, timeout=10)
            if response.status_code == 200:
                items = response.json().get("items", [])
                
                for item in items:
                    if item["snippet"]["title"].lower() == channel_name_or_id.lower():
                        return item["id"]["channelId"]

                if items:
                    return items[0]["id"]["channelId"]

            logger.warning(f"Channel not found: {channel_name_or_id}")
            return None
            
        except Exception as e:
            logger.error(f"Error searching for channel {channel_name_or_id}: {str(e)}")
            return None

    def fetch_channel_basic_info(self, channel_id: str) -> Optional[Dict[str, Any]]:
        channel_url = (
            f"https://www.googleapis.com/youtube/v3/channels"
            f"?part=snippet,statistics,brandingSettings&id={channel_id}&key={self.api_key}"
        )

        try:
            response = requests.get(channel_url, timeout=10)
            if response.status_code != 200:
                logger.error(f"fetch_channel_basic_info failed for {channel_id}: {response.text}")
                if response.status_code == 403 and "quota" in response.text.lower():
                    raise RuntimeError("YouTube Data API quota exceeded. Please check your API quota and try again later.")
                return None

            data = response.json()
            logger.debug(f"fetch_channel_basic_info response for {channel_id}: {data}")
            items = data.get("items", [])
            if not items:
                logger.error(f"fetch_channel_basic_info got no items for {channel_id}: {data}")
                return None

            channel_info = items[0]
            stats = channel_info.get("statistics", {})

            return {
                "channel_id": channel_id,
                "channel_name": channel_info["snippet"].get("title", "Unknown"),
                "subscriber_count": int(stats.get("subscriberCount", 0)),
                "total_video_count": int(stats.get("videoCount", 0)),
                "total_view_count": int(stats.get("viewCount", 0)),
                "created_at": channel_info["snippet"].get("publishedAt"),
            }
        except RuntimeError as e:
            logger.error(str(e))
            raise
        except Exception as e:
            logger.error(f"Exception in fetch_channel_basic_info for {channel_id}: {str(e)}")
            return None

    def fetch_comprehensive_channel_data(self, channel_id: str) -> Optional[Dict[str, Any]]:
        try:
            channel_data = self.fetch_channel_basic_info(channel_id)
            if not channel_data:
                return None

            videos = self.fetch_recent_videos(channel_id, max_results=100)

            metrics = self.calculate_channel_metrics(videos, channel_data)
            
            channel_data.update(metrics)
            logger.info(f"Successfully fetched data for channel: {channel_data.get('channel_name')}")
            return channel_data
            
        except RuntimeError as e:
            logger.error(f"Quota error: {str(e)}")
            raise
        except Exception as e:
            logger.error(f"Error fetching channel data for {channel_id}: {str(e)}")
            return None

    def fetch_recent_videos(self, channel_id: str, max_results: int = 30) -> List[Dict[str, Any]]:
        video_ids = self.get_video_ids(channel_id, max_results)
        
        if not video_ids:
            return []
        
        videos = []
        batch_size = 30
        
        for i in range(0, len(video_ids), batch_size):
            batch_ids = video_ids[i:i + batch_size]
            batch_videos = self.fetch_video_batch_details(batch_ids)
            videos.extend(batch_videos)
        
        return videos

    def get_video_ids(self, channel_id: str, max_results: int) -> List[str]:
        video_ids = []
        next_page_token = ""
        results_per_page = min(50, max_results)
        
        published_after = (datetime.utcnow() - timedelta(days=60)).isoformat("T") + "Z"

        while len(video_ids) < max_results:
            search_url = (
                f"https://www.googleapis.com/youtube/v3/search"
                f"?part=id&channelId={channel_id}&maxResults={results_per_page}"
                f"&order=date&type=video&key={self.api_key}"
                f"&publishedAfter={published_after}"
            )
            if next_page_token:
                search_url += f"&pageToken={next_page_token}"

            response = requests.get(search_url, timeout=10)
            data = response.json()
            logger.debug(f"Search API raw response: {data}")

            items = data.get("items", [])
            for item in items:
                vid = item.get("id", {}).get("videoId")
                if vid:
                    video_ids.append(vid)
                else:
                    logger.warning(f"Unexpected item format: {item}")

            next_page_token = data.get("nextPageToken")
            if not next_page_token or len(video_ids) >= max_results:
                break

        logger.info(f"Fetched {len(video_ids)} video IDs for channel {channel_id}")
        return video_ids[:max_results]

    def fetch_video_batch_details(self, video_ids: List[str]) -> List[Dict[str, Any]]:
        if not video_ids:
            return []
        
        video_ids_str = ",".join(video_ids)
        stats_url = (
            f"https://www.googleapis.com/youtube/v3/videos"
            f"?part=statistics,snippet,contentDetails&id={video_ids_str}&key={self.api_key}"
        )
        
        response = requests.get(stats_url, timeout=10)
        if response.status_code != 200:
            return []
        
        videos = []
        for item in response.json().get("items", []):
            video_data = self.parse_video_item(item)
            if video_data:
                videos.append(video_data)
        
        return videos

    def parse_video_item(self, item: Dict[str, Any]) -> Dict[str, Any]:
        snippet = item.get("snippet", {})
        stats = item.get("statistics", {})
        content_details = item.get("contentDetails", {})
        
        duration = content_details.get("duration", "PT0S")
        video_format = self.determine_video_format(duration, snippet.get("title", ""))

        return {
            "video_id": item["id"],
            "title": snippet.get("title", ""),
            "published_at": snippet.get("publishedAt"),
            "duration": duration,
            "view_count": int(stats.get("viewCount", 0)),
            "like_count": int(stats.get("likeCount", 0)),
            "comment_count": int(stats.get("commentCount", 0)),
            "format": video_format,
            "thumbnail": snippet.get("thumbnails", {}).get("high", {}).get("url", ""),
        }

    def determine_video_format(self, duration: str, title: str) -> str:
        duration_match = re.search(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', duration)
        
        if duration_match:
            hours = int(duration_match.group(1) or 0)
            minutes = int(duration_match.group(2) or 0)
            seconds = int(duration_match.group(3) or 0)
            total_seconds = hours * 3600 + minutes * 60 + seconds
            
            title_lower = title.lower()
            
            if total_seconds <= 60:
                return "short"
            elif "live" in title_lower or "stream" in title_lower:
                return "live"
            elif total_seconds > 3600:
                return "long_form"
            else:
                return "video"
        
        return "video"

    def calculate_channel_metrics(self, videos: List[Dict[str, Any]], channel_data: Dict[str, Any]) -> Dict[str, Any]:
        if not videos:
            return self.get_empty_metrics()
        
        now = datetime.now(timezone.utc)
        recent_cutoff = now - timedelta(days=90)
        # Split videos into 0-30 days (this month), 30-60 days (previous month)
        videos_0_30 = []
        videos_30_60 = []
        for v in videos:
            published_at = v.get("published_at")
            if not published_at:
                continue
            try:
                dt = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
            except Exception:
                continue
            delta_days = (now - dt).days
            if 0 <= delta_days < 30:
                videos_0_30.append(v)
            elif 30 <= delta_days < 60:
                videos_30_60.append(v)

        # Calculate metrics for all, 0-30, and 30-60 days
        engagement_rate_all = self.calculate_engagement_rate(videos)
        posting_freq_all = self.calculate_posting_frequency([
            v for v in videos if v.get("published_at")
        ])
        format_mix_all = self.calculate_format_mix(videos)

        engagement_rate_0_30 = self.calculate_engagement_rate(videos_0_30)
        posting_freq_0_30 = self.calculate_posting_frequency(videos_0_30)
        content_count_0_30 = len(videos_0_30)

        engagement_rate_30_60 = self.calculate_engagement_rate(videos_30_60)
        posting_freq_30_60 = self.calculate_posting_frequency(videos_30_60)
        content_count_30_60 = len(videos_30_60)

        # Growth calculations (current - previous) / (previous or 1) * 100
        def calc_growth(current, previous):
            if previous == 0:
                return 100.0 if current > 0 else 0.0
            return round(((current - previous) / previous) * 100, 2)

        engagement_rate_growth = calc_growth(engagement_rate_0_30, engagement_rate_30_60)
        posting_freq_growth = calc_growth(posting_freq_0_30, posting_freq_30_60)
        content_count_growth = calc_growth(content_count_0_30, content_count_30_60)

        metrics = {
            "engagement_rate": engagement_rate_all,
            "posting_frequency_per_week": posting_freq_all,
            "content_format_mix_percent": format_mix_all,
            "growth": {
                "engagement_rate": {
                    "this_month": engagement_rate_0_30,
                    "previous_month": engagement_rate_30_60,
                    "growth_percent": engagement_rate_growth
                },
                "posting_frequency": {
                    "this_month": posting_freq_0_30,
                    "previous_month": posting_freq_30_60,
                    "growth_percent": posting_freq_growth
                },
                "content_count": {
                    "this_month": content_count_0_30,
                    "previous_month": content_count_30_60,
                    "growth_percent": content_count_growth
                }
            }
        }
        return metrics

    def calculate_engagement_rate(self, videos: List[Dict[str, Any]]) -> float:
        engagement_rates = []
        
        for video in videos:
            views = video.get("view_count", 0)
            likes = video.get("like_count", 0)
            comments = video.get("comment_count", 0)
            
            if views > 0:
                engagement_rate = ((likes + comments) / views) * 100
                engagement_rates.append(engagement_rate)
        
        return round(sum(engagement_rates) / len(engagement_rates), 3) if engagement_rates else 0.0

    def calculate_posting_frequency(self, videos: List[Dict[str, Any]]) -> float:
        if not videos:
            return 0.0
        
        dates = []
        for video in videos:
            if video.get("published_at"):
                try:
                    date = datetime.fromisoformat(video["published_at"].replace("Z", "+00:00"))
                    dates.append(date)
                except:
                    continue
        
        if len(dates) < 2:
            return len(dates)
        
        dates.sort()
        days_span = (dates[-1] - dates[0]).days or 1
        posts_per_week = (len(dates) / days_span) * 7
        
        return round(posts_per_week, 2)

    def calculate_format_mix(self, videos: List[Dict[str, Any]]) -> Dict[str, float]:
        format_counts = {"video": 0, "short": 0, "live": 0, "long_form": 0}
        
        for video in videos:
            video_format = video.get("format", "video")
            if video_format in format_counts:
                format_counts[video_format] += 1
            else:
                format_counts["video"] += 1
        
        total = sum(format_counts.values()) or 1
        return {k: round((v / total) * 100, 1) for k, v in format_counts.items()}

    def analyze_hook_structure(self, videos: List[Dict[str, Any]]) -> List[str]:
        return [video.get("title", "")[:100] for video in videos[:15] if video.get("title")]


    def get_empty_metrics(self) -> Dict[str, Any]:
        return {
            "engagement_rate": 0.0,
            "posting_frequency_per_week": 0.0,
            "content_format_mix_percent": {"video": 0, "short": 0, "live": 0, "long_form": 0},
            "top_post_breakdowns": []
        }

    def generate_ai_recommendations(self, your_data: Dict[str, Any], competitor_data: Dict[str, Any]) -> list:
        try:
            if not OPENAI_API_KEY:
                return ["AI recommendations unavailable: OpenAI API key not configured"]
            
            import openai
            openai.api_key = OPENAI_API_KEY

            prompt = self.create_recommendation_prompt(your_data, competitor_data)
            response = openai.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system", "content": "You are a YouTube growth expert and competitive intelligence analyst. Provide specific, actionable strategies."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=400,
                temperature=0.7,
            )
            text = response.choices[0].message.content.strip()
            recommendations = self.parse_recommendations_to_list(text)
            return recommendations
        except Exception as e:
            logger.error(f"Error generating AI recommendations: {str(e)}")
            return [f"AI recommendations unavailable: {str(e)}"]

    def parse_recommendations_to_list(self, text: str) -> list:
        items = re.split(r"\n\s*\d+\.\s*", text)
        if len(items) > 1:
            items = [item.strip(" \n-") for item in items[1:]]
        else:
            items = [line.strip(" \n-") for line in text.split("\n") if line.strip()]
        return [item for item in items if item]

    def create_recommendation_prompt(self, your_data: Dict[str, Any], competitor_data: Dict[str, Any]) -> str:
        competitor_name = competitor_data.get("channel_name", "Competitor")
        
        prompt = f"""
        Analyze this YouTube channel performance comparison and provide 5 specific strategies in form of list to outperform the competitor.

        MY CHANNEL PERFORMANCE:
        - Engagement Rate: {your_data.get('engagement_rate', 0):.2f}%
        - Posting Frequency: {your_data.get('posting_frequency_per_week', 0)} posts/week  
        - Content Mix: {your_data.get('content_format_mix_percent', {})}

        COMPETITOR ({competitor_name}) PERFORMANCE:
        - Engagement Rate: {competitor_data.get('engagement_rate', 0):.2f}%
        - Posting Frequency: {competitor_data.get('posting_frequency_per_week', 0)} posts/week
        - Content Mix: {competitor_data.get('content_format_mix_percent', {})}

        COMPETITOR'S TOP PERFORMING CONTENT:
        {self.format_top_content_for_prompt(competitor_data.get('top_post_breakdowns', []))}

        Provide 5 specific, actionable strategies to beat this competitor. Focus on:
        1. Content strategy improvements
        2. Posting optimization  
        3. Hook/title improvements
        4. Format diversification
        5. Engagement tactics

        Be specific and data-driven in your recommendations.
        """
        return prompt

    def format_top_content_for_prompt(self, top_content: List[Dict[str, Any]]) -> str:
        if not top_content:
            return "No top content data available"
        
        formatted = []
        for i, content in enumerate(top_content[:3], 1):
            formatted.append(f"{i}. '{content.get('title', '')}' - {content.get('views', 0):,} views, {content.get('engagement_rate', 0):.1f}% engagement")
        
        return "\n".join(formatted)

    async def analyze_competitors(self, request: CompetitorAnalysisRequest) -> Dict[str, Any]:
        try:
            if not request.channel_id or not request.channel_id.strip():
                return {"success": False, "error": "channel_id is required"}
            
            if not request.competitors or len(request.competitors) < 1 or len(request.competitors) > 5:
                return {"success": False, "error": "Provide between 1 and 5 competitor channel names"}
            
            logger.info(f"Fetching data for your channel: {request.channel_id}")
            try:
                your_channel_data = self.fetch_comprehensive_channel_data(request.channel_id)
            except RuntimeError as e:
                return {"success": False, "error": str(e)}
            
            if not your_channel_data:
                return {"success": False, "error": "Could not fetch your channel data"}
            
            competitor_analyses = []
            successful_competitors = []
            
            for competitor_name in request.competitors:
                logger.info(f"Analyzing competitor: {competitor_name}")
                competitor_channel_id = self.search_channel_id(competitor_name)
                if not competitor_channel_id:
                    competitor_analyses.append({
                        "channel_name": competitor_name,
                        "error": "Channel not found",
                        "success": False
                    })
                    continue
                competitor_data = self.fetch_comprehensive_channel_data(competitor_channel_id)
                if not competitor_data:
                    competitor_analyses.append({
                        "channel_name": competitor_name,
                        "channel_id": competitor_channel_id,
                        "error": "Could not fetch channel data",
                        "success": False
                    })
                    continue
                competitor_data["success"] = True
                competitor_analyses.append(competitor_data)
                successful_competitors.append(competitor_data)
            
            leaderboard = sorted(
                successful_competitors,
                key=lambda x: x.get("engagement_rate", 0),
                reverse=True
            )
            
            your_channel_data["is_your_channel"] = True

            all_channels_for_leaderboard = [your_channel_data] + successful_competitors
            sorted_leaderboard = sorted(
                all_channels_for_leaderboard,
                key=lambda x: x.get("engagement_rate", 0),
                reverse=True
            )

            ai_recommendations = []
            if successful_competitors:
                top_competitor = sorted_leaderboard[0]
                ai_recommendations = self.generate_ai_recommendations(your_channel_data, top_competitor)
            your_channel_data["ai_recommendations"] = ai_recommendations

            your_channel_data.pop("hooks_sample", None)
            your_channel_data.pop("videos", None)
            for comp in competitor_analyses:
                comp.pop("hooks_sample", None)
                comp.pop("videos", None)

            # --- Calculate single growth percent for your_channel_data ---
            def extract_growth_percent(growth_data):
                if not isinstance(growth_data, dict):
                    return 0.0
                vals = []
                for k in ("engagement_rate", "posting_frequency", "content_count"):
                    v = growth_data.get(k, {})
                    percent = v.get("growth_percent", None)
                    if percent is not None:
                        vals.append(abs(percent))
                if vals:
                    return round(sum(vals) / len(vals), 2)
                return 0.0

            # Calculate and flatten growth for your_channel_data
            your_growth = your_channel_data.get("growth", 0.0)
            if isinstance(your_growth, dict):
                your_growth = extract_growth_percent(your_growth)
            your_channel_data["growth"] = your_growth

            # Add growth to leaderboard entries
            leaderboard = []
            for idx, c in enumerate(sorted_leaderboard, 1):
                # For your channel, use the already-calculated growth value
                if c.get("channel_id") == your_channel_data.get("channel_id"):
                    growth_val = your_growth
                else:
                    growth_val = extract_growth_percent(
                        c.get("growth", {}) if isinstance(c.get("growth", {}), dict) else {}
                    )
                entry = {
                    "channel_id": c.get("channel_id"),
                    "channel_name": c.get("channel_name"),
                    "engagement_rate": round(float(c.get("engagement_rate", 0)), 2),
                    "posting_frequency_per_week": c.get("posting_frequency_per_week", 0),
                    "content_format": c.get("content_format_mix_percent", {}),
                    "leaderboard_score": round(float(c.get("engagement_rate", 0)), 2),
                    "growth": growth_val,
                    "ranking": idx
                }
                leaderboard.append(entry)

            return {
                "success": True,
                "your_channel": your_channel_data,
                "competitor_analyses": competitor_analyses,
                "leaderboard": leaderboard,
                "summary": {
                    "total_competitors_analyzed": len([c for c in competitor_analyses if c.get("success")]),
                    "failed_competitors": len([c for c in competitor_analyses if not c.get("success")]),
                    "your_ranking": next((i+1 for i, c in enumerate(leaderboard) if c.get("channel_id") == your_channel_data.get("channel_id")), None)
                },
                "growth": your_growth,
                "message": "Competitor analysis completed successfully"
            }
        except Exception as e:
            logger.error(f"Error in competitor analysis: {str(e)}")
            return {
                "success": False,
                "error": f"Analysis failed: {str(e)}"
            }
