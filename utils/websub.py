import requests

def subscribe_to_channel(channel_id: str, callback_url: str):
    topic_url = f"https://www.youtube.com/xml/feeds/videos.xml?channel_id={channel_id}"
    hub_url = "https://pubsubhubbub.appspot.com/subscribe"

    data = {
        "hub.mode": "subscribe",
        "hub.topic": topic_url,
        "hub.callback": callback_url,
        "hub.verify": "async",
        "hub.lease_seconds": 864000
    }

    try:
        response = requests.post(hub_url, data=data, timeout=10)
        return response.status_code in (202, 204)
    except Exception as e:
        return False

