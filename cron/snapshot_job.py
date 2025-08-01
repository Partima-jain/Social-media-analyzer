
# from datetime import datetime, timedelta
# from db.users_db import get_db_connection
# from db.tracker import store_snapshot
# from utils.instagram import fetch_instagram_metrics
# from utils.youtube import get_youtube_metrics
# from db.models import User, YouTubeCredentials, Snapshot
# import logging

# log = logging.getLogger(__name__)

# STATIC_INSTAGRAM_USERNAME = "static_username"

# def run_snapshot_job():
#     db = get_db_connection()
#     try:
#         users = db.query(User).all()
#         for user in users:
#             try:
#                 user_id = user.id
#                 credential = db.query(YouTubeCredentials).filter(
#                     YouTubeCredentials.user_id == user_id
#                 ).order_by(YouTubeCredentials.updated_at.desc()).first()
#                 if not credential or not credential.channel_id:
#                     log.warning(f"[X] No YouTube channel found for user_id {user_id}")
#                     continue

#                 channel_id = credential.channel_id

#                 ten_hours_ago = datetime.utcnow() - timedelta(hours=10)
#                 recent_snapshot = db.query(Snapshot).filter(
#                     Snapshot.channel_id == channel_id,
#                     Snapshot.timestamp >= ten_hours_ago
#                 ).first()

#                 if recent_snapshot:
#                     continue

#                 youtube_data = get_youtube_metrics(channel_id)
#                 instagram_data = fetch_instagram_metrics(STATIC_INSTAGRAM_USERNAME)

#                 store_snapshot(
#                     username=STATIC_INSTAGRAM_USERNAME,
#                     insta_data=instagram_data,
#                     yt_data=youtube_data,
#                     youtube_channel_id=channel_id
#                 )
#                 log.info(f"[✓] Snapshot stored for user_id {user_id}, channel {channel_id} at {datetime.utcnow()}")

#             except Exception as e:
#                 log.error(f"[X] Error storing snapshot for user_id {user.id}: {str(e)}")
#     finally:
#         db.close()

# if __name__ == "__main__":
#     run_snapshot_job()