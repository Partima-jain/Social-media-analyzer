from datetime import datetime
from sqlalchemy.orm import sessionmaker
from init_db import engine
from db.tracker import store_snapshot
from utils.instagram import get_instagram_metrics
from utils.youtube import get_youtube_metrics
from db.models import Snapshot

Session = sessionmaker(bind=engine)
db = Session()

users_to_track = [
    {
        "instagram_username": "creator_1",
        "youtube_channel_id": "UCxxxxxxxxxxxx",
    },
    {
        "instagram_username": "creator_2",
        "youtube_channel_id": "UCyyyyyyyyyyyy",
    },
]

def run_snapshot_job():
    for user in users_to_track:
        try:
            instagram_data = get_instagram_metrics(user["instagram_username"])
            youtube_data = get_youtube_metrics(user["youtube_channel_id"])

            combined_data = {
                **instagram_data,
                **youtube_data,
            }

            timestamp = datetime.utcnow()
            store_snapshot(
                username=user["instagram_username"],
                timestamp=timestamp,
                data=combined_data,
                db=db
            )

            print(f"[✓] Snapshot stored for {user['instagram_username']} at {timestamp}")

        except Exception as e:
            print(f"[X] Error storing snapshot for {user['instagram_username']}: {str(e)}")


if __name__ == "__main__":
    run_snapshot_job()