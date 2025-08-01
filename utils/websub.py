import requests

def subscribe_to_channel(channel_id: str, callback_url: str):
    topic_url = f"https://www.youtube.com/xml/feeds/videos.xml?channel_id={channel_id}"
    hub_url = "https://pubsubhubbub.appspot.com/subscribe"

    data = {
        "hub.mode": "subscribe",
        "hub.topic": topic_url,
        "hub.callback": callback_url,
        "hub.verify": "async"
    }

    response = requests.post(hub_url, data=data)
    print(f"Subscription Status: {response.status_code} - {response.text}")
    return response.status_code == 202

