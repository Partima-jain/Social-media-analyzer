import os
import requests
from typing import List, Dict, Any
from dotenv import load_dotenv
import re
from urllib.parse import urlparse
import phonenumbers
from typing import Dict, Any
from email.utils import parseaddr
from functools import lru_cache
import time
import logging

load_dotenv()

GOOGLE_CSE_API_KEY = os.getenv("YOUTUBE_API_KEY")
GOOGLE_CSE_CX = os.getenv("GOOGLE_CSE_CX")
USER_AGENT = "Mozilla/5.0 (compatible; BuildOSCollabBot/1.0; +https://buildos-ai.perimattic.dev)"

PHONE_REGEX = re.compile(r"""(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{2,4}\)?[\s-]?)+\d{3,4}""",re.VERBOSE)

EMAIL_REGEX = re.compile(
    r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", re.I
)

INVALID_SUFFIXES = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".bmp", ".tiff"}


HREF_REGEX = re.compile(r'href=["\'](.*?)["\']', re.I)

SOCIAL_PATTERNS = {
    "facebook": re.compile(r"facebook\.com/(?!share\.php)([A-Za-z0-9_.-]+)/?", re.I),
    "instagram": re.compile(r"instagram\.com/([A-Za-z0-9_.-]+)/?", re.I),
    "linkedin": re.compile(r"linkedin\.com/(company|in)/([A-Za-z0-9_.-]+)/?", re.I),
    "twitter": re.compile(r"(?:x|twitter)\.com/([A-Za-z0-9_.-]+)/?", re.I),
}

HEX_LOCAL_RE = re.compile(r"^[0-9a-f]{24,}$")

EXCLUDED_SOCIAL_TOKENS = {
    "share", "sharer", "intent", "dialog", "feed", "feeds", "events",
    "topics", "explore", "hashtag", "search", "home", "login", "signup",
    "oauth", "sharearticle", "sharer.php"
}
MIN_RESULTS = 10

log = logging.getLogger(__name__)

def get_creator_tier(subscribers: int) -> str:
    if subscribers is None:
        subscribers = 0
    thresholds = {
        "nano": 10_000,
        "micro": 100_000,
        "mid": 500_000,
        "macro": 1_000_000,
    }
    for tier, limit in thresholds.items():
        if subscribers < limit:
            return tier
    return "mega"

@lru_cache(maxsize=50)
def _get_cached_collaboration_data(category: str, subscribers: int, total_limit: int = 10, country: str = None) -> List[Dict[str, Any]]:
    try:
        if subscribers is None:
            log.warning("Subscribers value is None, defaulting to 0")
            subscribers = 0
        log.info(f"Fetching collaboration data for category: {category}, subscribers: {subscribers}, country: {country}")
        start_time = time.time()
        
        collected: Dict[tuple, Dict[str, Any]] = {}
        attempt = 0
        current_limit = 10
        
        while attempt < 2 and len(collected) < total_limit:
            rows = search_collaboration(
                category,
                subscribers,
                per_category_limit=current_limit,
                scrape_limit=min(3, current_limit),
                country=country
            )
            
            for r in rows:
                key = (r["company_name"].lower(), r["website"])
                if key not in collected:
                    collected[key] = r
                    
            if len(collected) >= total_limit:
                break
                
            current_limit = min(15, current_limit + 5)
            attempt += 1
        
        result = list(collected.values())[:total_limit]
        
        end_time = time.time()
        log.info(f"Collaboration data fetch completed in {end_time - start_time:.2f} seconds, found {len(result)} results")
        
        return result
        
    except Exception as e:
        log.error(f"Error fetching collaboration data: {e}")
        return []

def get_collaboration_suggestions_paginated(
    category: str, 
    subscribers: int,
    page: int = 1, 
    page_size: int = 10,
    country: str = None
) -> Dict[str, Any]:
    try:
        if subscribers is None:
            log.warning("Subscribers value is None, defaulting to 0")
            subscribers = 0
        page = max(1, page)
        page_size = max(1, min(50, page_size)) 
        
        total_limit = max(50, page * page_size + 20)
        all_data = _get_cached_collaboration_data(category, subscribers, total_limit, country)

        if not all_data:
            return {
                "suggestions": [],
                "total_count": 0,
                "page": page,
                "page_size": page_size,
                "total_pages": 0,
                "category": category,
                "country": country,
                "has_next": False,
                "has_previous": False
            }
        
        total_count = len(all_data)
        total_pages = (total_count + page_size - 1) // page_size
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        
        paginated_suggestions = all_data[start_idx:end_idx]
        
        return {
            "suggestions": paginated_suggestions,
            "total_count": total_count,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "category": category,
            "country": country,
            "has_next": page < total_pages,
            "has_previous": page > 1
        }
        
    except Exception as e:
        log.error(f"Error in paginated collaboration suggestions: {e}")
        return {
            "suggestions": [],
            "total_count": 0,
            "page": page,
            "page_size": page_size,
            "total_pages": 0,
            "category": category,
            "country": country,
            "has_next": False,
            "has_previous": False,
            "error": str(e)
        }

def get_collaboration_suggestions(category: str, subscribers: int = 1000, per_category_limit: int = 10, min_results: int = MIN_RESULTS, country: str = None) -> Dict[str, Any]:
    try:
        if subscribers is None:
            log.warning("Subscribers value is None, defaulting to 0")
            subscribers = 0
        all_results = _get_cached_collaboration_data(category, subscribers, max(min_results, per_category_limit), country)

        return {
            "suggestions": all_results,
            "total_count": len(all_results),
            "category": category,
            "country": country
        }
        
    except Exception as e:
        log.error(f"Error in collaboration suggestions: {e}")
        return {
            "suggestions": [],
            "total_count": 0,
            "category": category,
            "country": country,
            "error": str(e)
        }

def clear_collaboration_cache():
    
    _get_cached_collaboration_data.cache_clear()
    log.info("Collaboration cache cleared")

def get_collaboration_cache_info():
   
    return _get_cached_collaboration_data.cache_info()

def is_valid_phone(p: str) -> bool:
    digits_only = re.sub(r"\D", "", p)

    if not (10 <= len(digits_only) <= 13):
        return False

    if digits_only == digits_only[0] * len(digits_only):
        return False

    if re.search(r"(px|em|rem|%|rgba?|#)", p, re.I):
        return False

    try:
        num_obj = phonenumbers.parse(p, None)
        if not phonenumbers.is_possible_number(num_obj):
            return False
        if not phonenumbers.is_valid_number(num_obj):
            return False
    except Exception:
        return False

    return True

def is_valid_email(email: str) -> bool:
    
    parsed = parseaddr(email)[1]
    if not parsed:
        return False
    if any(parsed.lower().endswith(suffix) for suffix in INVALID_SUFFIXES):
        return False
    return "@" in parsed and "." in parsed.split("@")[-1]

def _clean_emails(raw) -> list:
    cleaned = []
    for email in raw:
        email_low = email.strip().strip(".,;:()<>\"'").lower()
        if not email_low or "@" not in email_low or len(email_low.split("@")) < 2 or len(email_low.split("@")) > 2:
            continue
        local, domain = email_low.split("@", 1)

        if HEX_LOCAL_RE.fullmatch(local) and len(local) >= 24:
            continue
        if len(local) > 40:
            continue
        if "." not in domain or len(domain.split(".")[-1]) > 10 or len(domain.split(".")) < 2 or len(domain.split(".")) > 2:
            continue
        cleaned.append(email_low)
    return sorted(set(cleaned))

def safe_fetch(url: str, timeout: int = 6) -> str:
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
        if resp.status_code < 400 and "text/html" in resp.headers.get("Content-Type", ""):
        
            return resp.text[:1000_000]
    except Exception:
        pass
    return ""

def normalize_url(url: str) -> str:
    try:
        parsed = urlparse(url)
        if not parsed.scheme:
            return "https://" + url
        return url
    except Exception:
        return url

def clean_path(platform: str, path: str) -> bool:
    
    if not path or "?" in path or "#" in path or "=" in path:
        return False
    segs = [s for s in path.split("/") if s]
    if platform == "linkedin":
        if len(segs) != 2:
            return False
        if segs[0] not in {"company", "in"}:
            return False
        user = segs[1]
    else:
        if len(segs) != 1:
            return False
        user = segs[0]
    low_user = user.lower()
    if low_user in EXCLUDED_SOCIAL_TOKENS:
        return False
    if not (2 <= len(user) <= 40):
        return False
    return True

def extract_social_link(href: str) -> Dict[str, str]:
    out = {}
    try:
        parsed = urlparse(href)
        host = (parsed.netloc or "").lower()
        path = parsed.path.strip("/")
        if host.endswith("instagram.com"):
            if clean_path("instagram", path):
                user = path.split("/")[-1]
                out["instagram"] = f"https://www.instagram.com/{user}/"
        elif host.endswith("facebook.com"):
            if clean_path("facebook", path):
                user = path.split("/")[-1]
                if user not in EXCLUDED_SOCIAL_TOKENS:
                    out["facebook"] = f"https://www.facebook.com/{user}/"
        elif host.endswith("twitter.com") or host.endswith("x.com"):
            if clean_path("twitter", path):
                user = path.split("/")[-1]
                out["twitter"] = f"https://twitter.com/{user}"
        elif host.endswith("linkedin.com"):
            if clean_path("linkedin", path):
                segs = [s for s in path.split("/") if s]
                kind, handle = segs[0], segs[1]
                out["linkedin"] = f"https://www.linkedin.com/{kind}/{handle}/"
    except Exception:
        pass
    return out

def extract_contacts(html: str) -> Dict[str, Any]:
    if not html:
        return {
            "emails": set(),
            "phones": set(),
            "facebook": set(),
            "instagram": set(),
            "linkedin": set(),
            "twitter": set(),
        }
    raw_emails = set(EMAIL_REGEX.findall(html))

    # Validate
    emails = {e for e in raw_emails if is_valid_email(e)}
    html_no_svg = re.sub(r'<svg[\s\S]*?</svg>', ' ', html, flags=re.I)

    phones = set()
    for mobile in PHONE_REGEX.finditer(html_no_svg):
        p = mobile.group().strip()
        if is_valid_phone(p):
            phones.add(p)
    
    hrefs = HREF_REGEX.findall(html)
    social = {"facebook": set(), "instagram": set(), "linkedin": set(), "twitter": set()}
    for link in hrefs:
        found = extract_social_link(link)
        for k, v in found.items():
            social[k].add(v)
    footer_match = re.search(r"<footer[^>]*>(.*?)</footer>", html, re.I | re.S)
    if footer_match:
        footer_html = footer_match.group(1)
        footer_hrefs = HREF_REGEX.findall(footer_html)
        footer_social = {"facebook": set(), "instagram": set(), "linkedin": set(), "twitter": set()}
        for link in footer_hrefs:
            found = extract_social_link(link)
            for k, v in found.items():
                footer_social[k].add(v)
        for k in social:
            if footer_social[k]:
                social[k] = footer_social[k]
    return {
        "emails": emails,
        "phones": phones,
        "facebook": social["facebook"],
        "instagram": social["instagram"],
        "linkedin": social["linkedin"],
        "twitter": social["twitter"],
    }

def find_contacts(website: str) -> Dict[str, Any]:
    site = normalize_url(website)
    main_html = safe_fetch(site)
    contacts_main = extract_contacts(main_html)
    
    if len(contacts_main["emails"]) < 1:
        for suffix in ("/contact", "/contact-us", "/about", "/about-us"):
            contact_html = safe_fetch(site.rstrip("/") + suffix)
            if contact_html:
                extra = extract_contacts(contact_html)
                for key in contacts_main:
                    contacts_main[key].update(extra[key])
            if len(contacts_main["emails"]) > 0:
                break
    return contacts_main

def build_dynamic_query(category: str, tier: str, country: str = None) -> str:
    intent_map = {
        "nano": ["small business", "creator program", "affiliate program", "open collaboration", "apply for partnership"],
        "micro": ["brand collaboration", "creator partnership", "affiliate", "ambassador program"],
        "mid": ["creator collaboration", "influencer marketing", "brand sponsorship", "work with creators"],
        "macro": ["brand partnership", "creator sponsorship", "joint campaign", "collaboration"],
        "mega": ["official brand partnership", "sponsorship", "influencer campaign", "collaborate with us"],
    }

    intents = intent_map.get(tier, intent_map["micro"])
    joined_intents = " OR ".join(f'"{i}"' for i in intents)

    query = (
        f'("{category} brand" OR "{category} company" OR "{category} product") '
        f'({joined_intents}) '
        '("available for collaboration" OR "partnership")'
        f' ("in {country}")'  # ISSUE 2: This is malformed - missing condition
    )
    
    if country:
        query += f' ("{country}" OR "based in {country}" OR "{country} company")'

    return query

def build_dynamic_query(category: str, tier: str, country: str = None) -> str:
    intent_map = {
        "nano": ["influencer", "creator", "collaboration", "partnership"],
        "micro": ["brand partnership", "influencer marketing", "creator collaboration"],
        "mid": ["sponsored content", "brand ambassador", "influencer campaign"],
        "macro": ["brand partnership", "sponsored", "collaboration"],
        "mega": ["partnership", "sponsored", "brand collaboration"],
    }

    base_terms = [category, f"{category} brands", f"{category} companies"]
    intent_terms = intent_map.get(tier, intent_map["micro"])
    
    queries = []
    
    for base in base_terms[:2]:  # Limit to avoid complexity
        for intent in intent_terms[:2]:  # Limit to avoid complexity
            query_parts = [f'"{base}"', f'"{intent}"']
            if country:
                query_parts.append(f'"{country}"')
            queries.append(" ".join(query_parts))
    
    return queries[0] if queries else f'"{category}" "collaboration"'

def search_collaboration(category: str, subscribers: int, per_category_limit: int = 5, scrape_limit: int = 3, country: str = None) -> List[Dict[str, Any]]:
    tier = get_creator_tier(subscribers)
    
    queries_to_try = [
        f'"{category}" collaboration OR partnership OR sponsor',
        f'"{category} brands" OR "{category} companies" marketing collaboration',
        f'"{category}" influencer OR creator {f"site:*.{country.lower()}" if country else ""}',
        f'{category} brand partnership OR sponsorship',
    ]
    
    all_results = []
    seen_domains = set()
    
    for query_idx, query in enumerate(queries_to_try):
        if len(all_results) >= per_category_limit:
            break
            
        try:
            url = "https://www.googleapis.com/customsearch/v1"
            params = {
                "key": GOOGLE_CSE_API_KEY,
                "cx": GOOGLE_CSE_CX,
                "q": query,
                "num": min(10, per_category_limit * 2),  # Get more results to filter
            }
            
            if country:
                params["cr"] = f"country{country.upper()[:2]}"
                params["gl"] = country.upper()[:2]

            log.info(f"Trying query {query_idx + 1}: {query}")
            resp = requests.get(url, params=params, timeout=10)
            resp.raise_for_status()
            data = resp.json()

            items = data.get("items", [])
            log.info(f"Query {query_idx + 1} returned {len(items)} items")

            for idx, item in enumerate(items):
                if len(all_results) >= per_category_limit:
                    break
                    
                website = item.get("link")
                if not website:
                    continue
                    
                parsed_url = urlparse(website)
                domain = parsed_url.netloc.lower().replace("www.", "")
                
                if domain in seen_domains or not is_relevant_domain(domain, category):
                    continue
                    
                seen_domains.add(domain)
                
                snippet = item.get("snippet", "")
                title = item.get("title", "")
                
                company_name = extract_company_name(domain, title)
                
                if not is_relevant_company(company_name, category):
                    continue

                logo_url = f"https://logo.clearbit.com/{domain}"

                contact_seed_emails = extract_emails_from_text(snippet)

                contacts = (
                    find_contacts(website) if idx < scrape_limit and len(all_results) < scrape_limit else
                    {"emails": contact_seed_emails, "phones": set(), "facebook": set(), "instagram": set(), "linkedin": set(), "twitter": set()}
                )

                all_emails = contacts["emails"] | contact_seed_emails
                filtered_emails = _clean_emails(all_emails)

                result = {
                    "category": category,
                    "tier": tier,
                    "company_name": company_name,
                    "website": website,
                    "logo": logo_url,
                    "emails": filtered_emails[:3],  # Reduced to avoid spam
                    "phones": sorted(contacts["phones"])[:3],
                    "facebook": sorted(contacts["facebook"])[:2],
                    "instagram": sorted(contacts["instagram"])[:2],
                    "linkedin": sorted(contacts["linkedin"])[:2],
                    "twitter": sorted(contacts["twitter"])[:2],
                    "country": country,
                    "title": title[:100],  # Add title for context
                    "snippet": snippet[:200],  # Add snippet for context
                    "relevance_score": calculate_relevance_score(title, snippet, category),
                }
                
                all_results.append(result)
                
        except Exception as e:
            log.error(f"Error with query {query_idx + 1} for {category}: {e}")
            continue

    all_results.sort(key=lambda x: x.get("relevance_score", 0), reverse=True)
    
    log.info(f"Found {len(all_results)} total results for {category}")
    return all_results

def is_relevant_domain(domain: str, category: str) -> bool:
    """Check if domain is likely relevant for the category"""
    irrelevant_domains = {
        'youtube.com', 'facebook.com', 'instagram.com', 'twitter.com', 'linkedin.com',
        'wikipedia.org', 'reddit.com', 'pinterest.com', 'tiktok.com',
        'amazon.com', 'ebay.com', 'alibaba.com',  # Generic marketplaces
        'google.com', 'bing.com', 'yahoo.com',  # Search engines
    }
    
    if domain in irrelevant_domains:
        return False
        
    # Check for category relevance in domain
    category_words = category.lower().split()
    domain_lower = domain.lower()
    
    # Bonus points if category appears in domain
    if any(word in domain_lower for word in category_words if len(word) > 3):
        return True
        
    return True  # Default to relevant, let other filters handle it

def extract_company_name(domain: str, title: str) -> str:
    """Extract a meaningful company name"""
    if domain:
        domain_parts = domain.split(".")
        if len(domain_parts) >= 2:
            company_name = domain_parts[0]
        else:
            company_name = domain
    else:
        company_name = "unknown"

    # Improve company name from title
    if len(company_name) <= 3 or company_name in ["www", "http", "https"]:
        title_words = title.split()
        if title_words:
            # Look for first meaningful word
            for word in title_words:
                clean_word = re.sub(r'[^a-zA-Z0-9]', '', word)
                if len(clean_word) > 3:
                    company_name = clean_word
                    break

    return company_name.title()

def is_relevant_company(company_name: str, category: str) -> bool:
    """Check if company name suggests relevance"""
    irrelevant_names = {
        'unknown', 'www', 'http', 'https', 'search', 'google', 'blog', 'news',
        'article', 'post', 'page', 'site', 'web', 'home'
    }
    
    return company_name.lower() not in irrelevant_names and len(company_name) > 2

def extract_emails_from_text(text: str) -> set:
    """More conservative email extraction"""
    if not text:
        return set()
        
    emails = set(EMAIL_REGEX.findall(text))
    # Filter out obviously fake or template emails
    filtered = set()
    for email in emails:
        email_lower = email.lower()
        if not any(skip in email_lower for skip in ['example', 'test', 'noreply', 'donotreply']):
            filtered.add(email_lower)
    
    return filtered

def calculate_relevance_score(title: str, snippet: str, category: str) -> float:
    """Calculate relevance score for ranking results"""
    score = 0.0
    text = f"{title} {snippet}".lower()
    category_lower = category.lower()
    
    # Category matching
    if category_lower in text:
        score += 3.0
    
    # Collaboration keywords
    collab_keywords = ['partnership', 'collaboration', 'sponsor', 'influencer', 'creator', 'brand']
    for keyword in collab_keywords:
        if keyword in text:
            score += 1.0
    
    # Negative indicators
    negative_keywords = ['wikipedia', 'reddit', 'forum', 'blog', 'news', 'article']
    for keyword in negative_keywords:
        if keyword in text:
            score -= 2.0
    
    return max(0.0, score)



def search_collaboration_by_query(search_query: str, per_category_limit: int = 5, scrape_limit: int = 3) -> List[Dict[str, Any]]:
    
    if not GOOGLE_CSE_API_KEY or not GOOGLE_CSE_CX:
        log.error("Missing required Google Custom Search API credentials")
        return []

    url = "https://www.googleapis.com/customsearch/v1"
    
    enhanced_query = f"{search_query} (collaboration OR partnership OR sponsor OR brand OR marketing OR contact)"
    
    params = {
        "key": GOOGLE_CSE_API_KEY,
        "cx": GOOGLE_CSE_CX,
        "q": enhanced_query,
        "num": min(per_category_limit, 5)
    }

    results = []
    try:
        resp = requests.get(url, params=params, timeout=8, headers={
            "User-Agent": USER_AGENT
        })
        resp.raise_for_status()
        data = resp.json()

        for idx, item in enumerate(data.get("items", [])[:per_category_limit]):
            website = item.get("link")
            snippet = item.get("snippet", "")
            title = item.get("title", "")
            parsed_url = urlparse(website)
            domain = parsed_url.netloc.lower().replace("www.", "")
            
            if domain:
                domain_parts = domain.split(".")
                if len(domain_parts) >= 2:
                    company_name = domain_parts[0]
                else:
                    company_name = domain
            else:
                company_name = "unknown"

            if len(company_name) <= 3 or company_name in ["www", "http", "https"]:
                title_words = title.split()
                if title_words:
                    company_name = title_words[0]

            logo_url = f"https://logo.clearbit.com/{domain}"

            contact_seed_emails = {
                token.strip(".,;()<>\"'")
                for token in snippet.split()
                if "@" in token and "." in token
            }

            contacts = (
                find_contacts(website) if idx < scrape_limit else
                {"emails": contact_seed_emails, "phones": set(), "facebook": set(), "instagram": set(), "linkedin": set(), "twitter": set()}
            )

            all_emails = contacts["emails"] | contact_seed_emails
            filtered_emails = _clean_emails(all_emails)

            results.append({
                "category": "custom_search",
                "tier": "unknown",
                "company_name": company_name.title(),
                "website": website,
                "logo": logo_url,
                "emails": filtered_emails[:5],
                "phones": sorted(contacts["phones"])[:5],
                "facebook": sorted(contacts["facebook"])[:3],
                "instagram": sorted(contacts["instagram"])[:3],
                "linkedin": sorted(contacts["linkedin"])[:3],
                "twitter": sorted(contacts["twitter"])[:3],
                "title": title,
                "snippet": snippet,
                "search_query": search_query,
                "enhanced_query": enhanced_query
            })
    except Exception as e:
        log.error(f"Error searching for custom query '{search_query}': {e}")

    return results

