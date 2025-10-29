import os
import requests
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Optional, Any, Tuple
import logging
from collections import defaultdict
import re
from dotenv import load_dotenv
import asyncio
from concurrent.futures import ThreadPoolExecutor

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

class YouTubeCompetitorAnalyzer:
    
    def __init__(self):
        self.api_key = YOUTUBE_API_KEY
        if not self.api_key:
            raise ValueError("YOUTUBE_API_KEY environment variable is required")
        
        self.request_count = 0
        self.max_requests = 10000
        
    async def analyze_competitors(self, request) -> Dict[str, Any]:
        
        try:
            validation_error = self._validate_request(request)
            if validation_error:
                return {"status": False, "error": validation_error}
            
            start_date, end_date = self._parse_date_range(
                request.start_date, request.end_date
            )
            
            logger.info(f"Analyzing period: {start_date.date()} to {end_date.date()}")
            
            channels_data = await self._fetch_all_channels_data(
                request.channel_id,
                request.competitors,
                start_date,
                end_date
            )
            
            if not channels_data['your_channel']:
                return {
                    "status": False,
                    "error": "Could not fetch your channel data. Please verify the channel ID."
                }
            
            analyzed_channels = self._calculate_all_metrics(
                channels_data['your_channel'],
                channels_data['competitors'],
                start_date,
                end_date
            )
            
            leaderboard = self._generate_leaderboard(analyzed_channels)
            
            ai_recommendations = await self._generate_ai_recommendations(
                analyzed_channels['your_channel'],
                [c for c in analyzed_channels['competitors'] if c.get('status')]
            )
            
            result = self._prepare_response(
                analyzed_channels,
                leaderboard,
                ai_recommendations,
                start_date,
                end_date
            )
            
            return result
            
        except Exception as e:
            logger.error(f"Error in competitor analysis: {str(e)}", exc_info=True)
            return {
                "status": False,
                "error": f"Analysis failed: {str(e)}"
            }
    
    def _validate_request(self, request) -> Optional[str]:
        if not request.channel_id or not request.channel_id.strip():
            return "channel_id is required"
        
        if not hasattr(request, 'competitors') or not request.competitors:
            return "At least one competitor channel is required"
        
        if len(request.competitors) > 10:
            return "Maximum 10 competitors allowed"
        
        return None
    
    def _parse_date_range(self, start_date: Optional[str], end_date: Optional[str]) -> Tuple[datetime, datetime]:
        now = datetime.now(timezone.utc)
        try:
            if end_date:
                end_dt = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
                if end_dt.tzinfo is None:
                    end_dt = end_dt.replace(tzinfo=timezone.utc)
            else:
                end_dt = now

            if start_date:
                start_dt = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
                if start_dt.tzinfo is None:
                    start_dt = start_dt.replace(tzinfo=timezone.utc)
            else:
                start_dt = end_dt - timedelta(days=30)

            if start_date and end_date:
                if start_dt >= end_dt:
                    start_dt = end_dt - timedelta(days=30)
                elif (end_dt - start_dt).days > 180:
                    start_dt = end_dt - timedelta(days=180)
            else:
                if start_dt >= end_dt:
                    start_dt = end_dt - timedelta(days=30)
                if (end_dt - start_dt).days > 180:
                    start_dt = end_dt - timedelta(days=180)

            return start_dt, end_dt

        except Exception as e:
            logger.warning(f"Date parse error: {e}. Using default 30-day range.")
            end_dt = now
            start_dt = now - timedelta(days=30)
            return start_dt, end_dt
    
    async def _fetch_all_channels_data(
        self,
        your_channel_id: str,
        competitor_ids: List[str],
        start_date: datetime,
        end_date: datetime
    ) -> Dict[str, Any]:
        
        loop = asyncio.get_event_loop()
        
        with ThreadPoolExecutor(max_workers=5) as executor:
            your_channel_future = loop.run_in_executor(
                executor,
                self._fetch_channel_complete_data,
                your_channel_id,
                start_date,
                end_date,
                True
            )
            
            competitor_futures = [
                loop.run_in_executor(
                    executor,
                    self._fetch_channel_complete_data,
                    comp_id,
                    start_date,
                    end_date,
                    False
                )
                for comp_id in competitor_ids
            ]
            
            your_channel = await your_channel_future
            competitors = await asyncio.gather(*competitor_futures, return_exceptions=True)
            
            valid_competitors = []
            for comp in competitors:
                if isinstance(comp, dict) and comp.get('channel_id'):
                    valid_competitors.append(comp)
                elif isinstance(comp, Exception):
                    logger.error(f"Competitor fetch failed: {comp}")
            
            return {
                'your_channel': your_channel,
                'competitors': valid_competitors
            }
    
    def _fetch_channel_complete_data(
        self,
        channel_identifier: str,
        start_date: datetime,
        end_date: datetime,
        is_your_channel: bool = False
    ) -> Optional[Dict[str, Any]]:
        
        try:
            channel_id = self._resolve_channel_id(channel_identifier)
            if not channel_id:
                return {
                    'channel_id': channel_identifier,
                    'status': False,
                    'error': 'Channel not found'
                }
            
            channel_info = self._fetch_channel_info(channel_id)
            if not channel_info:
                return {
                    'channel_id': channel_id,
                    'status': False,
                    'error': 'Could not fetch channel information'
                }
            
            videos = self._fetch_videos_in_range(channel_id, start_date, end_date)
            
            channel_info['videos'] = videos
            channel_info['video_count_in_period'] = len(videos)
            channel_info['is_your_channel'] = is_your_channel
            channel_info['status'] = True
            channel_info['analysis_period'] = {
                'start': start_date.isoformat(),
                'end': end_date.isoformat(),
                'days': (end_date - start_date).days
            }
            
            return channel_info
            
        except Exception as e:
            logger.error(f"Error fetching channel {channel_identifier}: {e}")
            return {
                'channel_id': channel_identifier,
                'status': False,
                'error': str(e)
            }
    
    def _resolve_channel_id(self, identifier: str) -> Optional[str]:
        
        if identifier.startswith('UC') and len(identifier) == 24:
            return identifier
        
        try:
            search_url = (
                f"https://www.googleapis.com/youtube/v3/search"
                f"?part=snippet&type=channel&q={urllib.parse.quote(identifier)}"
                f"&key={self.api_key}&maxResults=5"
            )
            
            response = requests.get(search_url, timeout=10)
            response.raise_for_status()
            
            items = response.json().get('items', [])
            
            for item in items:
                if item['snippet']['title'].lower() == identifier.lower():
                    return item['id']['channelId']
            
            if items:
                return items[0]['id']['channelId']
            
            return None
            
        except Exception as e:
            logger.error(f"Error resolving channel {identifier}: {e}")
            return None
    
    def _fetch_channel_info(self, channel_id: str) -> Optional[Dict[str, Any]]:
        
        try:
            url = (
                f"https://www.googleapis.com/youtube/v3/channels"
                f"?part=snippet,statistics,brandingSettings&id={channel_id}"
                f"&key={self.api_key}"
            )
            
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            items = data.get('items', [])
            
            if not items:
                return None
            
            channel = items[0]
            snippet = channel.get('snippet', {})
            stats = channel.get('statistics', {})
            
            return {
                'channel_id': channel_id,
                'channel_name': snippet.get('title', 'Unknown'),
                'description': snippet.get('description', ''),
                'thumbnail': snippet.get('thumbnails', {}).get('high', {}).get('url', ''),
                'subscriber_count': int(stats.get('subscriberCount', 0)),
                'total_video_count': int(stats.get('videoCount', 0)),
                'total_view_count': int(stats.get('viewCount', 0)),
                'created_at': snippet.get('publishedAt', ''),
                'country': snippet.get('country', 'Unknown')
            }
            
        except Exception as e:
            logger.error(f"Error fetching channel info for {channel_id}: {e}")
            return None
    
    def _fetch_videos_in_range(
        self,
        channel_id: str,
        start_date: datetime,
        end_date: datetime
    ) -> List[Dict[str, Any]]:
        
        video_ids = self._get_video_ids_in_range(channel_id, start_date, end_date)
        
        if not video_ids:
            return []
        
        videos = []
        batch_size = 50
        
        for i in range(0, len(video_ids), batch_size):
            batch = video_ids[i:i + batch_size]
            batch_videos = self._fetch_video_details(batch)
            videos.extend(batch_videos)
        
        filtered_videos = []
        for video in videos:
            try:
                pub_date = datetime.fromisoformat(video['published_at'].replace('Z', '+00:00'))
                if start_date <= pub_date <= end_date:
                    filtered_videos.append(video)
            except:
                continue
        
        return filtered_videos
    
    def _get_video_ids_in_range(
        self,
        channel_id: str,
        start_date: datetime,
        end_date: datetime
    ) -> List[str]:
        
        video_ids = []
        next_page_token = None
        
        published_after = start_date.isoformat().replace('+00:00', 'Z')
        published_before = end_date.isoformat().replace('+00:00', 'Z')
        
        try:
            while len(video_ids) < 500:
                url = (
                    f"https://www.googleapis.com/youtube/v3/search"
                    f"?part=id&channelId={channel_id}&type=video"
                    f"&publishedAfter={published_after}"
                    f"&publishedBefore={published_before}"
                    f"&order=date&maxResults=50"
                    f"&key={self.api_key}"
                )
                
                if next_page_token:
                    url += f"&pageToken={next_page_token}"
                
                response = requests.get(url, timeout=10)
                response.raise_for_status()
                
                data = response.json()
                items = data.get('items', [])
                
                for item in items:
                    vid_id = item.get('id', {}).get('videoId')
                    if vid_id:
                        video_ids.append(vid_id)
                
                next_page_token = data.get('nextPageToken')
                if not next_page_token:
                    break
            
            return video_ids
            
        except Exception as e:
            logger.error(f"Error fetching video IDs: {e}")
            return video_ids
    
    def _fetch_video_details(self, video_ids: List[str]) -> List[Dict[str, Any]]:
        """Fetch detailed information for videos"""
        
        if not video_ids:
            return []
        
        try:
            ids_str = ','.join(video_ids)
            url = (
                f"https://www.googleapis.com/youtube/v3/videos"
                f"?part=snippet,statistics,contentDetails"
                f"&id={ids_str}&key={self.api_key}"
            )
            
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            
            items = response.json().get('items', [])
            videos = []
            
            for item in items:
                video = self._parse_video_item(item)
                if video:
                    videos.append(video)
            
            return videos
            
        except Exception as e:
            logger.error(f"Error fetching video details: {e}")
            return []
    
    def _parse_video_item(self, item: Dict[str, Any]) -> Dict[str, Any]:
        
        snippet = item.get('snippet', {})
        stats = item.get('statistics', {})
        content = item.get('contentDetails', {})
        
        duration_str = content.get('duration', 'PT0S')
        duration_seconds = self._parse_duration(duration_str)
        video_type = self._classify_video_type(duration_seconds, snippet.get('title', ''))
        
        return {
            'video_id': item['id'],
            'title': snippet.get('title', ''),
            'description': snippet.get('description', ''),
            'published_at': snippet.get('publishedAt', ''),
            'thumbnail': snippet.get('thumbnails', {}).get('high', {}).get('url', ''),
            'duration': duration_str,
            'duration_seconds': duration_seconds,
            'view_count': int(stats.get('viewCount', 0)),
            'like_count': int(stats.get('likeCount', 0)),
            'comment_count': int(stats.get('commentCount', 0)),
            'type': video_type,
            'tags': snippet.get('tags', [])
        }
    
    def _parse_duration(self, duration: str) -> int:
        
        match = re.match(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', duration)
        if not match:
            return 0
        
        hours = int(match.group(1) or 0)
        minutes = int(match.group(2) or 0)
        seconds = int(match.group(3) or 0)
        
        return hours * 3600 + minutes * 60 + seconds
    
    def _classify_video_type(self, duration_seconds: int, title: str) -> str:
        
        title_lower = title.lower()
        
        if duration_seconds <= 60:
            return 'short'
        elif 'live' in title_lower or 'stream' in title_lower:
            return 'live'
        elif duration_seconds > 3600:
            return 'long_form'
        else:
            return 'video'
    
    def _calculate_all_metrics(
        self,
        your_channel: Dict[str, Any],
        competitors: List[Dict[str, Any]],
        start_date: datetime,
        end_date: datetime
    ) -> Dict[str, Any]:
        
        period_days = (end_date - start_date).days
        mid_point = start_date + timedelta(days=period_days // 2)
        
        your_metrics = self._calculate_channel_metrics(
            your_channel,
            start_date,
            mid_point,
            end_date,
            period_days
        )
        your_channel.update(your_metrics)
        
        analyzed_competitors = []
        for comp in competitors:
            if comp.get('status'):
                comp_metrics = self._calculate_channel_metrics(
                    comp,
                    start_date,
                    mid_point,
                    end_date,
                    period_days
                )
                comp.update(comp_metrics)
                analyzed_competitors.append(comp)
            else:
                analyzed_competitors.append(comp)
        
        return {
            'your_channel': your_channel,
            'competitors': analyzed_competitors
        }
    
    def _calculate_channel_metrics(
        self,
        channel: Dict[str, Any],
        start_date: datetime,
        mid_point: datetime,
        end_date: datetime,
        period_days: int
    ) -> Dict[str, Any]:
        
        videos = channel.get('videos', [])
        
        if not videos:
            return self._get_empty_metrics()
        
        first_half = []
        second_half = []
        
        for video in videos:
            try:
                pub_date = datetime.fromisoformat(video['published_at'].replace('Z', '+00:00'))
                if start_date <= pub_date < mid_point:
                    first_half.append(video)
                elif mid_point <= pub_date <= end_date:
                    second_half.append(video)
            except:
                continue
        
        metrics_all = self._calculate_period_metrics(videos, period_days)
        metrics_first = self._calculate_period_metrics(first_half, period_days // 2)
        metrics_second = self._calculate_period_metrics(second_half, period_days // 2)
        
        growth = self._calculate_growth(metrics_first, metrics_second)
        
        top_content = self._get_top_content(videos, limit=5)
        
        return {
            'engagement_rate': metrics_all['engagement_rate'],
            'avg_views': metrics_all['avg_views'],
            'avg_likes': metrics_all['avg_likes'],
            'avg_comments': metrics_all['avg_comments'],
            'posting_frequency_per_week': metrics_all['posting_frequency'],
            'total_views_in_period': metrics_all['total_views'],
            'total_videos_in_period': len(videos),
            'content_type_distribution': metrics_all['content_distribution'],
            'velocity_score': metrics_all['velocity_score'],
            'growth': growth,
            'top_content': top_content,
            'first_half_metrics': metrics_first,
            'second_half_metrics': metrics_second
        }
    
    def _calculate_period_metrics(self, videos: List[Dict[str, Any]], days: int) -> Dict[str, Any]:
        
        if not videos:
            return {
                'engagement_rate': 0.0,
                'avg_views': 0,
                'avg_likes': 0,
                'avg_comments': 0,
                'total_views': 0,
                'posting_frequency': 0.0,
                'content_distribution': {'video': 0, 'short': 0, 'live': 0, 'long_form': 0},
                'velocity_score': 0.0
            }
        
        total_views = sum(v.get('view_count', 0) for v in videos)
        total_likes = sum(v.get('like_count', 0) for v in videos)
        total_comments = sum(v.get('comment_count', 0) for v in videos)
        
        engagement_rates = []
        for video in videos:
            views = video.get('view_count', 0)
            if views > 0:
                likes = video.get('like_count', 0)
                comments = video.get('comment_count', 0)
                eng_rate = ((likes + comments) / views) * 100
                engagement_rates.append(eng_rate)
        
        avg_engagement = sum(engagement_rates) / len(engagement_rates) if engagement_rates else 0.0
        
        posting_freq = (len(videos) / max(days, 1)) * 7  # Per week
        
        content_dist = defaultdict(int)
        for video in videos:
            vid_type = video.get('type', 'video')
            content_dist[vid_type] += 1
        
        velocity = (total_views / max(len(videos), 1)) / max(days, 1)
        
        return {
            'engagement_rate': round(avg_engagement, 3),
            'avg_views': int(total_views / len(videos)) if videos else 0,
            'avg_likes': int(total_likes / len(videos)) if videos else 0,
            'avg_comments': int(total_comments / len(videos)) if videos else 0,
            'total_views': total_views,
            'posting_frequency': round(posting_freq, 2),
            'content_distribution': dict(content_dist),
            'velocity_score': round(velocity, 2)
        }
    
    def _calculate_growth(self, first: Dict[str, Any], second: Dict[str, Any]) -> Dict[str, Any]:
        
        def calc_percent_change(current, previous):
            if previous == 0:
                return 100.0 if current > 0 else 0.0
            return round(((current - previous) / previous) * 100, 2)
        
        return {
            'engagement_rate': {
                'first_half': first['engagement_rate'],
                'second_half': second['engagement_rate'],
                'growth_percent': calc_percent_change(second['engagement_rate'], first['engagement_rate'])
            },
            'avg_views': {
                'first_half': first['avg_views'],
                'second_half': second['avg_views'],
                'growth_percent': calc_percent_change(second['avg_views'], first['avg_views'])
            },
            'posting_frequency': {
                'first_half': first['posting_frequency'],
                'second_half': second['posting_frequency'],
                'growth_percent': calc_percent_change(second['posting_frequency'], first['posting_frequency'])
            },
            'velocity': {
                'first_half': first['velocity_score'],
                'second_half': second['velocity_score'],
                'growth_percent': calc_percent_change(second['velocity_score'], first['velocity_score'])
            },
            'content_distribution': {
                'first_half': first['content_distribution'],
                'second_half': second['content_distribution']
            }
        }
    
    def _get_top_content(self, videos: List[Dict[str, Any]], limit: int = 5) -> List[Dict[str, Any]]:
        
        scored_videos = []
        for video in videos:
            views = video.get('view_count', 0)
            if views > 0:
                likes = video.get('like_count', 0)
                comments = video.get('comment_count', 0)
                engagement = ((likes + comments) / views) * 100
                
                scored_videos.append({
                    'video_id': video.get('video_id'),
                    'title': video.get('title'),
                    'type': video.get('type'),
                    'published_at': video.get('published_at'),
                    'views': views,
                    'likes': likes,
                    'comments': comments,
                    'engagement_rate': round(engagement, 2),
                    'thumbnail': video.get('thumbnail')
                })
        
        scored_videos.sort(key=lambda x: x['engagement_rate'], reverse=True)
        
        return scored_videos[:limit]
    
    def _generate_leaderboard(self, analyzed: Dict[str, Any]) -> List[Dict[str, Any]]:
        all_channels = [analyzed['your_channel']] + [
            c for c in analyzed['competitors'] if c.get('status')
        ]

        metrics = {
            'engagement_rate': [c.get('engagement_rate', 0) for c in all_channels],
            'posting_frequency': [c.get('posting_frequency_per_week', 0) for c in all_channels],
            'velocity_score': [c.get('velocity_score', 0) for c in all_channels],
            'eng_growth': [c.get('growth', {}).get('engagement_rate', {}).get('growth_percent', 0) for c in all_channels],
            'velocity_growth': [c.get('growth', {}).get('velocity', {}).get('growth_percent', 0) for c in all_channels],
            'subscriber_count': [c.get('subscriber_count', 0) for c in all_channels]
        }

        def normalize(val, vals):
            min_v, max_v = min(vals), max(vals)
            if max_v == min_v:
                return 0.0
            return (val - min_v) / (max_v - min_v)

        leaderboard = []
        for idx, channel in enumerate(all_channels):
            engagement = channel.get('engagement_rate', 0)
            posting_freq = channel.get('posting_frequency_per_week', 0)
            velocity = channel.get('velocity_score', 0)
            growth_data = channel.get('growth', {})
            eng_growth = growth_data.get('engagement_rate', {}).get('growth_percent', 0)
            velocity_growth = growth_data.get('velocity', {}).get('growth_percent', 0)
            subscribers = channel.get('subscriber_count', 0)

            engagement_n = normalize(engagement, metrics['engagement_rate'])
            posting_freq_n = normalize(posting_freq, metrics['posting_frequency'])
            velocity_n = normalize(velocity, metrics['velocity_score'])
            eng_growth_n = normalize(eng_growth, metrics['eng_growth'])
            velocity_growth_n = normalize(velocity_growth, metrics['velocity_growth'])
            subscribers_n = normalize(subscribers, metrics['subscriber_count'])

            composite_score = (
                engagement_n * 0.20 +
                posting_freq_n * 0.12 +
                velocity_n * 0.18 +
                eng_growth_n * 0.12 +
                velocity_growth_n * 0.13 +
                subscribers_n * 0.25
            ) * 100

            leaderboard.append({
                'channel_id': channel.get('channel_id'),
                'channel_name': channel.get('channel_name'),
                'is_your_channel': channel.get('is_your_channel', False),
                'engagement_rate': round(engagement, 2),
                'posting_frequency': round(posting_freq, 2),
                'velocity_score': round(velocity, 2),
                'avg_views': channel.get('avg_views', 0),
                'total_videos': channel.get('total_videos_in_period', 0),
                'content_distribution': channel.get('content_type_distribution', {}),
                'growth_score': round((eng_growth + velocity_growth) / 2, 2),
                'subscriber_count': subscribers,
                'composite_score': round(composite_score, 2)
            })

        leaderboard.sort(key=lambda x: x['composite_score'], reverse=True)
        for idx, entry in enumerate(leaderboard, 1):
            entry['rank'] = idx
        return leaderboard
    
    async def _generate_ai_recommendations(
        self,
        your_channel: Dict[str, Any],
        competitors: List[Dict[str, Any]]
    ) -> List[str]:
        
        if not OPENAI_API_KEY or not competitors:
            return []
        
        try:
            import openai
            openai.api_key = OPENAI_API_KEY
            
            top_competitor = max(competitors, key=lambda x: x.get('engagement_rate', 0))
            
            prompt = self._create_recommendation_prompt(your_channel, top_competitor)
            
            response = openai.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "You are a YouTube growth strategist. Provide specific, actionable recommendations."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=500,
                temperature=0.7
            )
            
            text = response.choices[0].message.content.strip()
            recommendations = []

            for line in text.split('\n'):
                clean_line = re.sub(r'^[-*\.\s]+', '', line).strip()

                clean_line = clean_line.replace('*', '')

                if clean_line and not clean_line.startswith('#'):
                    recommendations.append(clean_line)

            return recommendations
            
        except Exception as e:
            logger.error(f"AI recommendation error: {e}")
            return []
    
    def _create_recommendation_prompt(self, your_channel: Dict[str, Any], top_competitor: Dict[str, Any]) -> str:
        
        your_metrics = {
            'engagement': your_channel.get('engagement_rate', 0),
            'posting_freq': your_channel.get('posting_frequency_per_week', 0),
            'avg_views': your_channel.get('avg_views', 0),
            'content_mix': your_channel.get('content_type_distribution', {})
        }
        
        comp_metrics = {
            'engagement': top_competitor.get('engagement_rate', 0),
            'posting_freq': top_competitor.get('posting_frequency_per_week', 0),
            'avg_views': top_competitor.get('avg_views', 0),
            'content_mix': top_competitor.get('content_type_distribution', {})
        }
        
        top_content = top_competitor.get('top_content', [])[:3]
        
        return f"""
Analyze this YouTube performance data and provide 7 specific strategies:

YOUR CHANNEL:
- Engagement Rate: {your_metrics['engagement']:.2f}%
- Posting Frequency: {your_metrics['posting_freq']:.1f}/week
- Avg Views: {your_metrics['avg_views']:,}
- Content Mix: {your_metrics['content_mix']}

TOP COMPETITOR ({top_competitor.get('channel_name', 'Competitor')}):
- Engagement Rate: {comp_metrics['engagement']:.2f}%
- Posting Frequency: {comp_metrics['posting_freq']:.1f}/week
- Avg Views: {comp_metrics['avg_views']:,}
- Content Mix: {comp_metrics['content_mix']}

COMPETITOR'S TOP CONTENT:
{self._format_top_content(top_content)}

Provide 7 specific, actionable strategies to improve performance. Focus on:
1. Content strategy gaps
2. Posting optimization
3. Format opportunities
4. Engagement tactics
5. Growth acceleration

Format as numbered list.
"""
    
    def _format_top_content(self, top_content: List[Dict[str, Any]]) -> str:
        """Format top content for prompt"""
        if not top_content:
            return "No data available"
        
        lines = []
        for i, content in enumerate(top_content, 1):
            lines.append(
                f"{i}. {content['title']} - "
                f"{content['views']:,} views, "
                f"{content['engagement_rate']:.1f}% engagement"
            )
        return '\n'.join(lines)
    
    def _prepare_response(
        self,
        analyzed: Dict[str, Any],
        leaderboard: List[Dict[str, Any]],
        recommendations: List[str],
        start_date: datetime,
        end_date: datetime
    ) -> Dict[str, Any]:
        
        your_channel = analyzed['your_channel']
        competitors = analyzed['competitors']
        
        your_channel['ai_recommendations'] = recommendations
        
        your_channel_clean = self._clean_channel_data(your_channel)
        competitors_clean = [self._clean_channel_data(c) for c in competitors]
        
        your_rank = next(
            (entry['rank'] for entry in leaderboard if entry.get('is_your_channel')),
            None
        )
        
        successful_competitors = [c for c in competitors if c.get('status')]
        
        return {
            'status': True,
            'analysis_period': {
                'start_date': start_date.date().isoformat(),
                'end_date': end_date.date().isoformat(),
                'days': (end_date - start_date).days
            },
            'leaderboard': leaderboard,
            'recommendations': recommendations,
            'message': 'Competitor analysis completed successfully'
        }
    
    def _clean_channel_data(self, channel: Dict[str, Any]) -> Dict[str, Any]:
        
        clean = channel.copy()
        
        clean.pop('videos', None)
        
        essential_keys = [
            'channel_id', 'channel_name', 'is_your_channel', 'status',
            'subscriber_count', 'total_video_count', 'total_view_count',
            'engagement_rate', 'avg_views', 'avg_likes', 'avg_comments',
            'posting_frequency_per_week', 'total_views_in_period',
            'total_videos_in_period', 'content_type_distribution',
            'velocity_score', 'growth', 'top_content', 'thumbnail',
            'ai_recommendations', 'error', 'analysis_period'
        ]
        
        return {k: v for k, v in clean.items() if k in essential_keys}
    
    def _get_empty_metrics(self) -> Dict[str, Any]:
        
        return {
            'engagement_rate': 0.0,
            'avg_views': 0,
            'avg_likes': 0,
            'avg_comments': 0,
            'posting_frequency_per_week': 0.0,
            'total_views_in_period': 0,
            'total_videos_in_period': 0,
            'content_type_distribution': {'video': 0, 'short': 0, 'live': 0, 'long_form': 0},
            'velocity_score': 0.0,
            'growth': {
                'engagement_rate': {'first_half': 0.0, 'second_half': 0.0, 'growth_percent': 0.0},
                'avg_views': {'first_half': 0, 'second_half': 0, 'growth_percent': 0.0},
                'posting_frequency': {'first_half': 0.0, 'second_half': 0.0, 'growth_percent': 0.0},
                'velocity': {'first_half': 0.0, 'second_half': 0.0, 'growth_percent': 0.0},
                'content_distribution': {
                    'first_half': {'video': 0, 'short': 0, 'live': 0, 'long_form': 0},
                    'second_half': {'video': 0, 'short': 0, 'live': 0, 'long_form': 0}
                }
            },
            'top_content': []
        }

