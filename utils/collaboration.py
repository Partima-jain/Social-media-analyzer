import re
import requests
from typing import List, Dict, Any
from bs4 import BeautifulSoup
import os
from dotenv import load_dotenv

load_dotenv()
GOOGLE_CSE_API_KEY = os.getenv("GOOGLE_CSE_API_KEY")
GOOGLE_CSE_CX = os.getenv("GOOGLE_CSE_CX")

def _safe_get(url: str, timeout: int = 6) -> str:
    try:
        hdrs = {"User-Agent": "Mozilla/5.0 (compatible; BuildOSBot/1.0)"}
        r = requests.get(url, timeout=timeout, headers=hdrs)
        if r.status_code < 400 and "text/html" in r.headers.get("Content-Type",""):
            return r.text
    except Exception:
        pass
    return ""

def _extract_company_profile(html: str, base_url: str) -> dict:
    soup = BeautifulSoup(html, "html.parser") if html else None
    if not soup:
        return {}
    title = (soup.title.string or "").strip() if soup.title else ""
    h1 = (soup.find("h1").get_text(strip=True) if soup.find("h1") else "")
    name = h1 or title.split("|")[0].strip()
    meta_desc = ""
    md = soup.find("meta", attrs={"name": "description"}) or soup.find("meta", attrs={"property":"og:description"})
    if md:
        meta_desc = (md.get("content") or "").strip()
    og_img = soup.find("meta", attrs={"property":"og:image"})
    logo = (og_img.get("content") if og_img else "") or ""
    if not logo:
        icon = soup.find("link", rel=lambda v: v and "icon" in v.lower())
        if icon:
            logo = icon.get("href","")
    email_matches = re.findall(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", html, flags=re.I)
    email = email_matches[0] if email_matches else ""
    # Try /contact page if no email
    if not email:
        contact_html = _safe_get(base_url.rstrip("/") + "/contact")
        if contact_html:
            email_matches = re.findall(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", contact_html, flags=re.I)
            email = email_matches[0] if email_matches else ""
    return {
        "company_name": name[:120],
        "description": meta_desc[:220],
        "logo_url": logo,
        "contact_email": email
    }

def _domain(url: str) -> str:
    try:
        return re.sub(r"^www\.", "", re.findall(r"https?://([^/]+)", url)[0])
    except Exception:
        return url

def _match_score(categories: List[str], text_blob: str) -> float:
    if not categories or not text_blob:
        return 0.0
    tb = text_blob.lower()
    hits = sum(1 for c in categories if c.lower() in tb)
    return round(hits / max(1, len(categories)) * 100, 2)

def _google_search(categories: List[str], limit: int, api_key: str, cx: str) -> List[dict]:
    results = []
    seen_domains = set()
    session = requests.Session()
    q = " ".join(categories) + " SaaS platform"
    try:
        params = {"key": api_key, "cx": cx, "q": q, "num": min(10, limit)}
        resp = session.get("https://www.googleapis.com/customsearch/v1", params=params, timeout=10)
        data = resp.json()
        for item in data.get("items", []):
            link = item.get("link")
            if not link:
                continue
            dom = _domain(link)
            if dom in seen_domains:
                continue
            seen_domains.add(dom)
            results.append({
                "name": item.get("title","").strip()[:120],
                "website": link,
                "snippet": item.get("snippet",""),
            })
            if len(results) >= limit:
                break
    except Exception as e:
        print(f"[WARN] Google search failed: {e}")
    return results

def get_collaboration_suggestions(categories: List[str], limit: int = 8, use_ai: bool = False) -> Dict[str, Any]:
    """
    Dynamic collaboration suggestions using Google Custom Search + lightweight scraping.
    Env Vars required: GOOGLE_CSE_API_KEY, GOOGLE_CSE_CX
    Fallback: local seed list.
    """
    categories = [c.strip().lower() for c in categories if c and isinstance(c,str)]
    api_key = os.getenv("GOOGLE_CSE_API_KEY")
    cx = os.getenv("GOOGLE_CSE_CX")
    companies: List[Dict[str,Any]] = []
    if api_key and cx and categories:
        search_hits = _google_search(categories, limit*2, api_key, cx)
        for hit in search_hits:
            html = _safe_get(hit["website"])
            prof = _extract_company_profile(html, hit["website"])
            blob = " ".join([hit.get("snippet",""), prof.get("description",""), prof.get("company_name","")])
            score = _match_score(categories, blob)
            companies.append({
                "name": prof.get("company_name") or hit["name"],
                "website": hit["website"],
                "logo_url": prof.get("logo_url",""),
                "contact_email": prof.get("contact_email",""),
                "match_score": score,
                "reason": f"Overlap in: {', '.join([c for c in categories if c in blob.lower()]) or 'related domain'}",
                "description": prof.get("description","")
            })
    companies.sort(key=lambda x: x["match_score"], reverse=True)
    companies = companies[:limit]
    return {
        "categories": categories,
        "count": len(companies),
        "suggestions": companies
    }

