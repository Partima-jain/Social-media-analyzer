import requests

def get_city_country(ip: str) -> str:
    try:
        if not ip or ip.startswith(("127.", "192.168.", "10.")) or ip == "localhost":
            return "Unknown"

        resp = requests.get(f"https://ipapi.co/{ip}/json/", timeout=2)
        if resp.status_code == 200:
            data = resp.json()
            city = data.get("city")
            country = data.get("country_name")
            
            if city and country:
                return f"{city}, {country}"
            if country:
                return country
    except Exception:
        pass
    return "Unknown"

def get_country_from_ip(ip):
    try:
        if not ip or ip.startswith("127.") or ip.startswith("192.168.") or ip == "localhost":
            return None
        resp = requests.get(f"https://ipapi.co/{ip}/country_name/", timeout=2)
        if resp.status_code == 200:
            return resp.text.strip()
    except Exception:
        pass
    return None

def get_traffic_source(user_agent, referer):
    if referer:
        referer = referer.lower()
        if "linkedin" in referer:
            return "linkedin"
        if "instagram" in referer:
            return "instagram"
        if "facebook" in referer:
            return "facebook"
        if "twitter" in referer or "t.co" in referer:
            return "twitter"
        if "mail" in referer or "email" in referer or "mailto:" in referer:
            return "mail"
        if "whatsapp" in referer:
            return "whatsapp"
        if "t.me" in referer or "telegram" in referer:
            return "telegram"
        if "youtube" in referer:
            return "youtube"
        if "google" in referer:
            return "google"
        if "reddit" in referer:
            return "reddit"
        if "snapchat" in referer:
            return "snapchat"
        if "pinterest" in referer:
            return "pinterest"
        if "slack" in referer:
            return "slack"
        if "discord" in referer:
            return "discord"
        if "quora" in referer:
            return "quora"
        if "blog" in referer:
            return "blog"
        if "sms" in referer:
            return "sms"
        if "direct" in referer:
            return "direct"
        return referer.split("//")[-1].split("/")[0]
    else:
        return "direct"