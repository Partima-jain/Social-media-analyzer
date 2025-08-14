import os
import requests
from typing import List, Dict, Any
from dotenv import load_dotenv

load_dotenv()

GOOGLE_CSE_API_KEY = os.getenv("YOUTUBE_API_KEY")
GOOGLE_CSE_CX = os.getenv("GOOGLE_CSE_CX")

def search_collaboration(category: str) -> List[Dict[str, Any]]:
    query = f"{category} collaboration opportunities OR partnerships"
    url = "https://www.googleapis.com/customsearch/v1"
    params = {
        "key": GOOGLE_CSE_API_KEY,
        "cx": GOOGLE_CSE_CX,
        "q": query
    }
    results = []
    try:
        resp = requests.get(url, params=params, timeout=8)
        resp.raise_for_status()
        data = resp.json()

        for item in data.get("items", []):
            company_name = item.get("title", "").split(" - ")[0]
            website = item.get("link")
            snippet = item.get("snippet", "")

            contact_info = None
            if "@" in snippet:
                words = snippet.split()
                contact_candidates = [w for w in words if "@" in w]
                if contact_candidates:
                    contact_info = contact_candidates[0]

            results.append({
                "category": category,
                "company_name": company_name,
                "website": website,
                "contact": contact_info or "Not Found"
            })

    except Exception as e:
        print(f"Error searching for {category}: {e}")

    return results


def get_collaboration_suggestions(categories: List[str]) -> List[Dict[str, Any]]:
    all_results = []
    for category in categories:
        all_results.extend(search_collaboration(category))
    return all_results

