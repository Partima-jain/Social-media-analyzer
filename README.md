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



**POST** `/youtube-comprehensive-data`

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