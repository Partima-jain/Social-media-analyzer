# BuildOS-AI
# Brand Score Module – BuildOS-AI

This module calculates and tracks a user's Personal Brand Score based on social media metrics like engagement, consistency, follower growth, and platform activity.

## Setup Instructions

###  Clone the repo
git clone https://github.com/Perimattic/BuildOS-AI.git
cd BuildOS-AI/brand_score

###Create virtual environment:
python3 -m venv venv
source venv/bin/activate

###Install dependencies:
pip install -r requirements.txt

###Initialize the database
python init_db.py

###Running the App
uvicorn main:app --reload

###Run Snapshot Job (optional):
python cron/snapshot_job.py

0 */12 * * * cd /Users/partimajain/BuildOS-AI && /path/to/your/python -m cron.snapshot_job >> /Users/partimajain/BuildOS-AI/cron/snapshot.log 2>&1 (Replace /path/to/your/python with the full path to your Python interpreter)


#About Brand Score

Engagement Rate: How much people interact with posts
Formula: (likes + comments) ÷ followers × 100
Higher = people really like their content

Posting Consistency: How often they post
Formula: number of posts ÷ 2
More posts = more consistent

Content Velocity: How active they are overall
Formula: (Instagram posts + YouTube videos) ÷ 4
Higher = very active creator

Platform Diversity: How many platforms they use
Just counts how many different social media platforms
More platforms = better reach

Weekly Progress: How much they've grown recently
Compares current followers to 1 week ago
Positive = growing, negative = losing followers


Save a Snapshot
Saves all their current numbers in database
This helps track their growth over time

Calculate Final Brand Score 
Takes all the small scores and combines them into one big score
Uses a special formula to make a number between 0-1000
Higher score = better brand/more influential

What the numbers mean:
Score 0-200: Small influencer
Score 200-500: Medium influencer
Score 500-800: Big influencer
Score 800-1000: Mega celebrity level

**POST** `/youtube-data`

## Request Body

```json
{
  "youtube_channel_id": "UCBJycsmduvYEL83R_U4JriQ",
  "video_limit": 50,
  "include_playlists": true
}
```

### Parameters

- **youtube_channel_id** (required): The YouTube channel ID to fetch data for
- **video_limit** (optional, default: 50): Number of recent videos to analyze (1-200)
- **include_playlists** (optional, default: true): Whether to include playlist data