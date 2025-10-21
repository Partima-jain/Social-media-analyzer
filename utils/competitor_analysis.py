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
    
    def __init__(self, duration: int = 14):
        self.api_key = YOUTUBE_API_KEY
        self.duration = duration if duration in [14, 60] else 14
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

    def fetch_comprehensive_channel_data(self, channel_id: str, month: int = None, year: int = None) -> Optional[Dict[str, Any]]:
        try:
            channel_data = self.fetch_channel_basic_info(channel_id)
            if not channel_data:
                return None

            videos = self.fetch_recent_videos(channel_id, max_results=100, month=month, year=year)

            metrics = self.calculate_channel_metrics(videos, channel_data, month=month, year=year)
            
            channel_data.update(metrics)
            logger.info(f"Successfully fetched data for channel: {channel_data.get('channel_name')}")
            return channel_data
            
        except RuntimeError as e:
            logger.error(f"Quota error: {str(e)}")
            raise
        except Exception as e:
            logger.error(f"Error fetching channel data for {channel_id}: {str(e)}")
            return None

    def fetch_recent_videos(self, channel_id: str, max_results: int = 30, month: int = None, year: int = None) -> List[Dict[str, Any]]:
        video_ids = self.get_video_ids(channel_id, max_results,month, year)
        if not video_ids:
            return []
        videos = []
        batch_size = 30
        for i in range(0, len(video_ids), batch_size):
            batch_ids = video_ids[i:i + batch_size]
            batch_videos = self.fetch_video_batch_details(batch_ids)
            videos.extend(batch_videos)
        if month and year:
            filtered = []
            for v in videos:
                print(v)
                pub = v.get("published_at")
                if pub:
                    try:
                        dt = datetime.fromisoformat(pub.replace("Z", "+00:00"))
                        print(dt)
                        print(dt.month, month, dt.year, year)
                        if dt.month == month and dt.year == year:
                            filtered.append(v)
                            print(f"Included video published on {filtered} for filter {month}/{year}")
                    except Exception:
                        continue
            return filtered
        return videos

    def get_video_ids(self, channel_id: str, max_results: int, month: int = None, year: int = None) -> List[str]:
        video_ids = []
        next_page_token = ""
        results_per_page = min(50, max_results)

        if month and year:
            start_date = datetime(year, month, 1)
            if month == 12:
                end_date = datetime(year + 1, 1, 1)
            else:
                end_date = datetime(year, month + 1, 1)

            published_after = start_date.isoformat("T") + "Z"
            print(published_after)
            published_before = end_date.isoformat("T") + "Z"
            print(published_before)
        else:
            published_after = (datetime.utcnow() - timedelta(days=self.duration)).isoformat("T") + "Z"
            published_before = None

        while len(video_ids) < max_results:
            search_url = (
                f"https://www.googleapis.com/youtube/v3/search"
                f"?part=id&channelId={channel_id}&maxResults={results_per_page}"
                f"&order=date&type=video&key={self.api_key}"
                f"&publishedAfter={published_after}"
            )
            if published_before:
                search_url += f"&publishedBefore={published_before}"
            if next_page_token:
                search_url += f"&pageToken={next_page_token}"

            response = requests.get(search_url, timeout=10)
            print(response.status_code, response.text)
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

    def calculate_channel_metrics(self, videos: List[Dict[str, Any]], channel_data: Dict[str, Any], month: int = None, year: int = None) -> Dict[str, Any]:
        if not videos:
            return self.get_empty_metrics()
        now = datetime.now(timezone.utc)
        d = self.duration

        if month and year:
            from calendar import monthrange
            start_month = datetime(year, month, 1, tzinfo=timezone.utc)
            end_month = datetime(year, month, monthrange(year, month)[1], 23, 59, 59, tzinfo=timezone.utc)
            days_in_month = (end_month - start_month).days + 1
            mid_day = days_in_month // 2

            start_first = start_month
            end_first = start_month + timedelta(days=mid_day - 1, hours=23, minutes=59, seconds=59)
            start_second = end_first + timedelta(seconds=1)
            end_second = end_month

            period_label = "halfmonth"
            videos_1 = []
            videos_2 = []
            for v in videos:
                published_at = v.get("published_at")
                if not published_at:
                    continue
                try:
                    dt = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
                except Exception:
                    continue
                if start_first <= dt <= end_first:
                    videos_1.append(v)
                elif start_second <= dt <= end_second:
                    videos_2.append(v)
        else:
            if d == 14:
                period_1 = (0, 7)
                period_2 = (7, 14)
                period_label = "week"
            else:
                period_1 = (0, 30)
                period_2 = (30, 60)
                period_label = "month"
            videos_1 = []
            videos_2 = []
            for v in videos:
                published_at = v.get("published_at")
                if not published_at:
                    continue
                try:
                    dt = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
                except Exception:
                    continue
                delta_days = (now - dt).days
                if period_1[0] <= delta_days < period_1[1]:
                    videos_1.append(v)
                elif period_2[0] <= delta_days < period_2[1]:
                    videos_2.append(v)

        engagement_rate_all = self.calculate_engagement_rate(videos)
        posting_freq_all = self.calculate_posting_frequency([v for v in videos if v.get("published_at")])
        format_mix_all = self.calculate_format_mix(videos)
        engagement_rate_1 = self.calculate_engagement_rate(videos_1)
        posting_freq_1 = self.calculate_posting_frequency(videos_1)
        content_count_1 = len(videos_1)
        engagement_rate_2 = self.calculate_engagement_rate(videos_2)
        posting_freq_2 = self.calculate_posting_frequency(videos_2)
        content_count_2 = len(videos_2)
        format_mix_1 = self.calculate_format_mix(videos_1)
        format_mix_2 = self.calculate_format_mix(videos_2)

        def calc_growth(current, previous):
            if previous == 0 and current == 0:
                return 0.0
            if previous == 0 and current > 0:
                return 100.0
            if current == 0:
                return 0.0
            percent = ((current - previous) / previous) * 100
            if percent <= 0:
                return 0.0
            elif percent >= 100:
                return 100.0
            else:
                return round(percent, 2)

        if content_count_1 == 0 and content_count_2 == 0:
            engagement_rate_growth = 0.0
            posting_freq_growth = 0.0
            content_count_growth = 0.0
        else:
            engagement_rate_growth = calc_growth(engagement_rate_2, engagement_rate_1)
            posting_freq_growth = calc_growth(posting_freq_2, posting_freq_1)
            content_count_growth = calc_growth(content_count_2, content_count_1)

        metrics = {
            "engagement_rate": engagement_rate_all,
            "posting_frequency_per_week": posting_freq_all,
            "content_format_mix_percent": format_mix_all,
            "growth": {
                "engagement_rate": {
                    "first_half": engagement_rate_1,
                    "second_half": engagement_rate_2,
                    "growth_percent": engagement_rate_growth
                },
                "posting_frequency": {
                    "first_half": posting_freq_1,
                    "second_half": posting_freq_2,
                    "growth_percent": posting_freq_growth
                },
                "content_count": {
                    "first_half": content_count_1,
                    "second_half": content_count_2,
                    "growth_percent": content_count_growth
                },
                "content_format": {
                    "first_half": format_mix_1,
                    "second_half": format_mix_2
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
                except Exception:
                    continue
        
        if len(dates) < 2:
            return float(len(dates))
        dates.sort()
        days_span = (dates[-1] - dates[0]).days or 1
        posts_per_week = (len(dates) / days_span) * 7
        
        return round(posts_per_week, 2)

    def calculate_format_mix(self, videos: List[Dict[str, Any]]) -> Dict[str, int]:
        format_counts = {"video": 0, "short": 0, "live": 0, "long_form": 0}
        
        for video in videos:
            video_format = video.get("format", "video")
            if video_format in format_counts:
                format_counts[video_format] += 1
            else:
                format_counts["video"] += 1
        
        return format_counts

    def get_empty_metrics(self) -> Dict[str, Any]:
        return {
            "engagement_rate": 0.0,
            "posting_frequency_per_week": 0.0,
            "content_format_mix_percent": {"video": 0, "short": 0, "live": 0, "long_form": 0},
            "growth": {
                "engagement_rate": {"this_month": 0.0, "previous_month": 0.0, "growth_percent": 0.0},
                "posting_frequency": {"this_month": 0.0, "previous_month": 0.0, "growth_percent": 0.0},
                "content_count": {"this_month": 0, "previous_month": 0, "growth_percent": 0.0},
                "content_format": {"this_month": {"video": 0, "short": 0, "live": 0, "long_form": 0},
                                   "previous_month": {"video": 0, "short": 0, "live": 0, "long_form": 0}}
            },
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
                model="gpt-3.5-turbo",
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
        3. Format diversification
        4. Engagement tactics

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

            month = request.month
            year = request.year
            if month is not None and year is not None:
                try:
                    month = int(month)
                    year = int(year)
                    if not (1 <= month <= 12):
                        month = None
                        year = None
                except Exception:
                    month = None
                    year = None
            duration = request.duration if request.duration in [14, 60] else 14
            try:
                your_channel_data = self.fetch_comprehensive_channel_data(request.channel_id, month=month, year=year)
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
                competitor_data = self.fetch_comprehensive_channel_data(competitor_channel_id, month=month, year=year)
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

            your_growth = your_channel_data.get("growth", 0.0)
            if isinstance(your_growth, dict):
                your_growth = extract_growth_percent(your_growth)
            your_channel_data["growth"] = your_growth

            
            def calc_leaderboard_score(engagement_rate, posting_frequency, growth):
               return round(
                    (0.5 * engagement_rate) +
                    (0.2 * posting_frequency) +
                    (0.3 * growth), 2
                )

            def get_period_content_format(metrics):
                default_format = {"video": 0, "short": 0, "live": 0, "long_form": 0}
                if not isinstance(metrics, dict):
                    return default_format
                growth = metrics.get("growth", {})
                if not isinstance(growth, dict):
                    return metrics.get("content_format_mix_percent", default_format)
                content_format = growth.get("content_format", {})
                if not isinstance(content_format, dict):
                    return default_format
                if "second_half" in content_format:
                    result = content_format.get("second_half", {})
                elif self.duration == 14:
                    result = content_format.get("this_week", {})
                else:
                    result = content_format.get("this_month", {})
                if not result:
                    return default_format
                for k in default_format:
                    result.setdefault(k, 0)
                return result

            leaderboard_unsorted = []
            for c in [your_channel_data] + successful_competitors:
                engagement_rate = float(c.get("engagement_rate", 0))
                posting_frequency = float(c.get("posting_frequency_per_week", 0))
                if c.get("channel_id") == your_channel_data.get("channel_id"):
                    growth_val = your_growth
                else:
                    growth_val = extract_growth_percent(
                        c.get("growth", {}) if isinstance(c.get("growth", {}), dict) else {}
                    )
                content_format = get_period_content_format(c)
                leaderboard_score = calc_leaderboard_score(engagement_rate, posting_frequency, growth_val)
                leaderboard_unsorted.append({
                    "channel_id": c.get("channel_id"),
                    "channel_name": c.get("channel_name"),
                    "engagement_rate": round(engagement_rate, 2),
                    "posting_frequency_per_week": posting_frequency,
                    "content_format": content_format,
                    "leaderboard_score": leaderboard_score,
                    "growth": growth_val
                })

            leaderboard_sorted = sorted(leaderboard_unsorted, key=lambda x: x["leaderboard_score"], reverse=True)
            for idx, entry in enumerate(leaderboard_sorted, 1):
                entry["ranking"] = idx

            result = {
                "success": True,
                "your_channel": your_channel_data,
                "competitor_analyses": competitor_analyses,
                "leaderboard": leaderboard_sorted,
                "summary": {
                    "total_competitors_analyzed": len([c for c in competitor_analyses if c.get("success")]),
                    "failed_competitors": len([c for c in competitor_analyses if not c.get("success")]),
                    "your_ranking": next((i+1 for i, c in enumerate(leaderboard_sorted) if c.get("channel_id") == your_channel_data.get("channel_id")), None)
                },
                "growth": your_growth,
                "message": "Competitor analysis completed successfully"
            }
            if month and year:
                result["analysis_period"] = {"month": month, "year": year}
            return result
        except Exception as e:
            logger.error(f"Error in competitor analysis: {str(e)}")
            return {
                "success": False,
                "error": f"Analysis failed: {str(e)}"
            }

    async def analyze_competitors_with_date_range(self, request_data: Dict[str, Any]) -> Dict[str, Any]:
        
        try:
            channel_id = request_data.get("channel_id")
            competitors = request_data.get("competitors", [])
            start_date = request_data.get("start_date")
            end_date = request_data.get("end_date")
            use_date_filter = request_data.get("use_date_filter", False)
            
            if not channel_id or not channel_id.strip():
                return {"success": False, "error": "channel_id is required"}
            
            if not competitors or len(competitors) < 1 or len(competitors) > 5:
                return {"success": False, "error": "Provide between 1 and 5 competitor channel names"}

            logger.info(f"Fetching data for your channel: {channel_id}")
            
            try:
                your_channel_data = self.fetch_comprehensive_channel_data_with_dates(
                    channel_id, start_date, end_date, use_date_filter
                )
            except RuntimeError as e:
                return {"success": False, "error": str(e)}
            
            if not your_channel_data:
                return {"success": False, "error": "Could not fetch your channel data"}
            
            competitor_analyses = []
            successful_competitors = []
            
            for competitor_name in competitors:
                logger.info(f"Analyzing competitor: {competitor_name}")
                competitor_channel_id = self.search_channel_id(competitor_name)
                
                if not competitor_channel_id:
                    competitor_analyses.append({
                        "channel_name": competitor_name,
                        "error": "Channel not found",
                        "success": False
                    })
                    continue
                
                competitor_data = self.fetch_comprehensive_channel_data_with_dates(
                    competitor_channel_id, start_date, end_date, use_date_filter
                )
                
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
            
            ai_recommendations = []
            if successful_competitors:
                top_competitor = max(successful_competitors, key=lambda x: x.get("engagement_rate", 0))
                ai_recommendations = self.generate_ai_recommendations(your_channel_data, top_competitor)
            
            your_channel_data["ai_recommendations"] = ai_recommendations
            your_channel_data["is_your_channel"] = True
            
            leaderboard = self.create_leaderboard_with_date_metrics(
                your_channel_data, successful_competitors, start_date, end_date, use_date_filter
            )
            
            for data in [your_channel_data] + competitor_analyses:
                data.pop("hooks_sample", None)
                data.pop("videos", None)
            
            result = {
                "success": True,
                "your_channel": your_channel_data,
                "competitor_analyses": competitor_analyses,
                "leaderboard": leaderboard,
                "summary": {
                    "total_competitors_analyzed": len(successful_competitors),
                    "failed_competitors": len([c for c in competitor_analyses if not c.get("success")]),
                    "your_ranking": next((i+1 for i, c in enumerate(leaderboard) if c.get("channel_id") == channel_id), None)
                },
                "message": "Competitor analysis completed successfully"
            }
            
            if use_date_filter and start_date and end_date:
                result["date_range_analysis"] = {
                    "start_date": start_date.isoformat(),
                    "end_date": end_date.isoformat(),
                    "total_days": (end_date - start_date).days + 1
                }
            
            return result
            
        except Exception as e:
            logger.error(f"Error in competitor analysis: {str(e)}")
            return {"success": False, "error": f"Analysis failed: {str(e)}"}

    def fetch_comprehensive_channel_data_with_dates(
        self, 
        channel_id: str, 
        start_date=None, 
        end_date=None, 
        use_date_filter=False
    ) -> Optional[Dict[str, Any]]:
        
        try:
            channel_data = self.fetch_channel_basic_info(channel_id)
            if not channel_data:
                return None

            if use_date_filter and start_date and end_date:
                videos = self.fetch_videos_by_date_range(channel_id, start_date, end_date)
            else:
                videos = self.fetch_recent_videos(channel_id, max_results=100)

            metrics = self.calculate_channel_metrics_with_dates(
                videos, channel_data, start_date, end_date, use_date_filter
            )
            
            channel_data.update(metrics)
            logger.info(f"Successfully fetched data for channel: {channel_data.get('channel_name')}")
            return channel_data
            
        except RuntimeError as e:
            logger.error(f"Quota error: {str(e)}")
            raise
        except Exception as e:
            logger.error(f"Error fetching channel data for {channel_id}: {str(e)}")
            return None

    def fetch_videos_by_date_range(
        self, 
        channel_id: str, 
        start_date, 
        end_date, 
        max_results: int = 200
    ) -> List[Dict[str, Any]]:
        
        try:
            published_after = datetime.combine(start_date, datetime.min.time()).isoformat() + "Z"
            published_before = datetime.combine(end_date, datetime.max.time()).isoformat() + "Z"
            
            video_ids = []
            next_page_token = ""
            results_per_page = 50
            
            while len(video_ids) < max_results:
                search_url = (
                    f"https://www.googleapis.com/youtube/v3/search"
                    f"?part=id&channelId={channel_id}&maxResults={results_per_page}"
                    f"&order=date&type=video&key={self.api_key}"
                    f"&publishedAfter={published_after}&publishedBefore={published_before}"
                )
                
                if next_page_token:
                    search_url += f"&pageToken={next_page_token}"

                response = requests.get(search_url, timeout=10)
                if response.status_code != 200:
                    logger.error(f"Search API failed: {response.text}")
                    break
                
                data = response.json()
                items = data.get("items", [])
                
                for item in items:
                    vid = item.get("id", {}).get("videoId")
                    if vid:
                        video_ids.append(vid)

                next_page_token = data.get("nextPageToken")
                if not next_page_token or len(video_ids) >= max_results:
                    break

            logger.info(f"Fetched {len(video_ids)} video IDs for date range {start_date} to {end_date}")
            
            videos = []
            batch_size = 30
            for i in range(0, len(video_ids), batch_size):
                batch_ids = video_ids[i:i + batch_size]
                batch_videos = self.fetch_video_batch_details(batch_ids)
                videos.extend(batch_videos)
            
            return videos
            
        except Exception as e:
            logger.error(f"Error fetching videos by date range: {str(e)}")
            return []

    def calculate_channel_metrics_with_dates(
        self, 
        videos: List[Dict[str, Any]], 
        channel_data: Dict[str, Any],
        start_date=None,
        end_date=None,
        use_date_filter=False
    ) -> Dict[str, Any]:
        
        if not videos:
            return self.get_empty_metrics()
        
        engagement_rate_all = self.calculate_engagement_rate(videos)
        posting_freq_all = self.calculate_posting_frequency_for_period(videos, start_date, end_date, use_date_filter)
        format_mix_all = self.calculate_format_mix(videos)
        
        if use_date_filter and start_date and end_date:
            growth_metrics = self.calculate_date_range_growth_metrics(videos, start_date, end_date)
        else:
            growth_metrics = self.duration_based_growth(videos)
        
        return {
            "engagement_rate": engagement_rate_all,
            "posting_frequency_per_week": posting_freq_all,
            "content_format_mix_percent": format_mix_all,
            "growth": growth_metrics,
            "total_videos_in_period": len(videos),
            "period_metrics": {
                "total_views": sum(v.get("view_count", 0) for v in videos),
                "total_likes": sum(v.get("like_count", 0) for v in videos),
                "total_comments": sum(v.get("comment_count", 0) for v in videos),
                "avg_views_per_video": sum(v.get("view_count", 0) for v in videos) / len(videos) if videos else 0
            }
        }

    def calculate_date_range_growth_metrics(
        self, 
        videos: List[Dict[str, Any]], 
        start_date, 
        end_date
    ) -> Dict[str, Any]:
        
        try:
            total_days = (end_date - start_date).days + 1
            mid_point = start_date + timedelta(days=total_days // 2)
            
            first_half_videos = []
            second_half_videos = []
            
            for video in videos:
                published_at = video.get("published_at")
                if not published_at:
                    continue
                    
                try:
                    dt = datetime.fromisoformat(published_at.replace("Z", "+00:00")).date()
                    if start_date <= dt < mid_point:
                        first_half_videos.append(video)
                    elif mid_point <= dt <= end_date:
                        second_half_videos.append(video)
                except Exception:
                    continue
            
            engagement_rate_1 = self.calculate_engagement_rate(first_half_videos)
            engagement_rate_2 = self.calculate_engagement_rate(second_half_videos)
            
            posting_freq_1 = self.calculate_posting_frequency_for_videos(first_half_videos, (mid_point - start_date).days)
            posting_freq_2 = self.calculate_posting_frequency_for_videos(second_half_videos, (end_date - mid_point).days + 1)
            
            content_count_1 = len(first_half_videos)
            content_count_2 = len(second_half_videos)
            
            format_mix_1 = self.calculate_format_mix(first_half_videos)
            format_mix_2 = self.calculate_format_mix(second_half_videos)
            
            def calc_growth(current, previous):
                if previous == 0 and current == 0:
                    return 0.0
                if previous == 0 and current > 0:
                    return 100.0
                if current == 0:
                    return -100.0
                return round(((current - previous) / previous) * 100, 2)
            
            return {
                "engagement_rate": {
                    "first_half": engagement_rate_1,
                    "second_half": engagement_rate_2,
                    "growth_percent": calc_growth(engagement_rate_2, engagement_rate_1)
                },
                "posting_frequency": {
                    "first_half": posting_freq_1,
                    "second_half": posting_freq_2,
                    "growth_percent": calc_growth(posting_freq_2, posting_freq_1)
                },
                "content_count": {
                    "first_half": content_count_1,
                    "second_half": content_count_2,
                    "growth_percent": calc_growth(content_count_2, content_count_1)
                },
                "content_format": {
                    "first_half": format_mix_1,
                    "second_half": format_mix_2
                }
            }
            
        except Exception as e:
            logger.error(f"Error calculating date range growth metrics: {str(e)}")
            return self.get_empty_growth_metrics()

    def calculate_posting_frequency_for_period(
        self, 
        videos: List[Dict[str, Any]], 
        start_date=None, 
        end_date=None, 
        use_date_filter=False
    ) -> float:
       
        if not videos:
            return 0.0
        
        if use_date_filter and start_date and end_date:
            total_days = (end_date - start_date).days + 1
            posts_per_week = (len(videos) / total_days) * 7
            return round(posts_per_week, 2)
        else:
            return self.calculate_posting_frequency(videos)

    def calculate_posting_frequency_for_videos(self, videos: List[Dict[str, Any]], days_period: int) -> float:
        
        if not videos or days_period <= 0:
            return 0.0
        
        posts_per_week = (len(videos) / days_period) * 7
        return round(posts_per_week, 2)

    def create_leaderboard_with_date_metrics(
        self, 
        your_channel_data: Dict[str, Any], 
        successful_competitors: List[Dict[str, Any]],
        start_date=None,
        end_date=None,
        use_date_filter=False
    ) -> List[Dict[str, Any]]:
       
        def extract_growth_percent(growth_data):
            if not isinstance(growth_data, dict):
                return 0.0
            
            growth_values = []
            for metric in ["engagement_rate", "posting_frequency", "content_count"]:
                metric_data = growth_data.get(metric, {})
                if isinstance(metric_data, dict):
                    growth_percent = metric_data.get("growth_percent", 0)
                    growth_values.append(abs(growth_percent))
            
            return round(sum(growth_values) / len(growth_values), 2) if growth_values else 0.0

        def calc_leaderboard_score(engagement_rate, posting_frequency, growth, total_videos):
            if use_date_filter:
                return round(
                    (0.4 * engagement_rate) +
                    (0.3 * posting_frequency) +
                    (0.2 * growth) +
                    (0.1 * min(total_videos, 50)), 2
                )
            else:
                return round(
                    (0.5 * engagement_rate) +
                    (0.2 * posting_frequency) +
                    (0.3 * growth), 2
                )

        leaderboard_entries = []
        all_channels = [your_channel_data] + successful_competitors
        
        for channel in all_channels:
            engagement_rate = float(channel.get("engagement_rate", 0))
            posting_frequency = float(channel.get("posting_frequency_per_week", 0))
            growth_data = channel.get("growth", {})
            growth_percent = extract_growth_percent(growth_data)
            total_videos = channel.get("total_videos_in_period", 0)
            
            leaderboard_score = calc_leaderboard_score(
                engagement_rate, posting_frequency, growth_percent, total_videos
            )
            
            entry = {
                "channel_id": channel.get("channel_id"),
                "channel_name": channel.get("channel_name"),
                "engagement_rate": round(engagement_rate, 2),
                "posting_frequency_per_week": posting_frequency,
                "growth_percent": growth_percent,
                "total_videos_in_period": total_videos,
                "leaderboard_score": leaderboard_score,
                "is_your_channel": channel.get("is_your_channel", False)
            }
            
            period_metrics = channel.get("period_metrics", {})
            if period_metrics:
                entry.update({
                    "avg_views_per_video": round(period_metrics.get("avg_views_per_video", 0), 0),
                    "total_views_in_period": period_metrics.get("total_views", 0),
                    "total_engagement_in_period": period_metrics.get("total_likes", 0) + period_metrics.get("total_comments", 0)
                })
            
            leaderboard_entries.append(entry)
        
        leaderboard_sorted = sorted(leaderboard_entries, key=lambda x: x["leaderboard_score"], reverse=True)
        
        for idx, entry in enumerate(leaderboard_sorted, 1):
            entry["ranking"] = idx
        
        return leaderboard_sorted

    def get_empty_growth_metrics(self) -> Dict[str, Any]:
        
        return {
            "engagement_rate": {"first_half": 0.0, "second_half": 0.0, "growth_percent": 0.0},
            "posting_frequency": {"first_half": 0.0, "second_half": 0.0, "growth_percent": 0.0},
            "content_count": {"first_half": 0, "second_half": 0, "growth_percent": 0.0},
            "content_format": {
                "first_half": {"video": 0, "short": 0, "live": 0, "long_form": 0},
                "second_half": {"video": 0, "short": 0, "live": 0, "long_form": 0}
            }
        }

    def duration_based_growth(self, videos: List[Dict[str, Any]]) -> Dict[str, Any]:
        
        if not videos:
            return self.get_empty_growth_metrics()
            
        now = datetime.now(timezone.utc)
        d = self.duration

        if d == 14:
            period_1 = (0, 7)
            period_2 = (7, 14)
        else:
            period_1 = (0, 30)
            period_2 = (30, 60)
            
        videos_1 = []
        videos_2 = []
        
        for v in videos:
            published_at = v.get("published_at")
            if not published_at:
                continue
            try:
                dt = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
            except Exception:
                continue
            delta_days = (now - dt).days
            if period_1[0] <= delta_days < period_1[1]:
                videos_1.append(v)
            elif period_2[0] <= delta_days < period_2[1]:
                videos_2.append(v)

        # Calculate metrics for each period
        engagement_rate_1 = self.calculate_engagement_rate(videos_1)
        engagement_rate_2 = self.calculate_engagement_rate(videos_2)
        
        posting_freq_1 = self.calculate_posting_frequency(videos_1)
        posting_freq_2 = self.calculate_posting_frequency(videos_2)
        
        content_count_1 = len(videos_1)
        content_count_2 = len(videos_2)
        
        format_mix_1 = self.calculate_format_mix(videos_1)
        format_mix_2 = self.calculate_format_mix(videos_2)

        def calc_growth(current, previous):
            if previous == 0 and current == 0:
                return 0.0
            if previous == 0 and current > 0:
                return 100.0
            if current == 0:
                return 0.0
            percent = ((current - previous) / previous) * 100
            if percent <= 0:
                return 0.0
            elif percent >= 100:
                return 100.0
            else:
                return round(percent, 2)

        return {
            "engagement_rate": {
                "first_half": engagement_rate_2,  # More recent period
                "second_half": engagement_rate_1,  # Older period
                "growth_percent": calc_growth(engagement_rate_2, engagement_rate_1)
            },
            "posting_frequency": {
                "first_half": posting_freq_2,
                "second_half": posting_freq_1,
                "growth_percent": calc_growth(posting_freq_2, posting_freq_1)
            },
            "content_count": {
                "first_half": content_count_2,
                "second_half": content_count_1,
                "growth_percent": calc_growth(content_count_2, content_count_1)
            },
            "content_format": {
                "first_half": format_mix_2,
                "second_half": format_mix_1
            }
        }


