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
import openai

load_dotenv()

GOOGLE_CSE_API_KEY = os.getenv("YOUTUBE_API_KEY")
GOOGLE_CSE_CX = os.getenv("GOOGLE_CSE_CX")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
USER_AGENT = "Mozilla/5.0 (compatible; BuildOSCollabBot/1.0; +https://buildos-ai.perimattic.dev)"

openai.api_key = OPENAI_API_KEY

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

EXCLUDED_DOMAINS = {
    'youtube.com', 'facebook.com', 'instagram.com', 'twitter.com', 'x.com',
    'linkedin.com', 'tiktok.com', 'pinterest.com', 'snapchat.com', 'reddit.com',
    'in.linkedin.com', 'fb.com', 'lnkd.in', 'bit.ly', 'goo.gl', 'tinyurl.com',
    
    'amazon.com', 'amazon.in', 'amazon.co.uk', 'ebay.com', 'alibaba.com',
    'aliexpress.com', 'etsy.com', 'flipkart.com', 'shopify.com',
    
    'google.com', 'bing.com', 'yahoo.com', 'duckduckgo.com', 'yandex.com',
    
    'wikipedia.org', 'wikihow.com', 'quora.com', 'stackoverflow.com',
    'medium.com', 'blogspot.com', 'wordpress.com', 'tumblr.com',
    
    'news.google.com', 'news.yahoo.com', 'msn.com', 'feedburner.com',
    
    'reddit.com', 'discord.com', 'slack.com', 'telegram.org',
    
    'yelp.com', 'tripadvisor.com', 'trustpilot.com', 'glassdoor.com',
    
    'yellowpages.com', 'whitepages.com', 'indeed.com', 'monster.com',
    'linkedin.com/jobs', 'angel.co', 'github.com', 'cleartax.in', 'fortuneindia.com'
}

NON_BRAND_PAGE_INDICATORS = {
    'blog', 'article', 'news', 'post', 'forum', 'thread', 'discussion',
    'guide', 'tutorial', 'how-to', 'tips', 'advice', 'review', 'list',
    'directory', 'catalog', 'marketplace', 'compare', 'vs', 'versus',
    'best', 'top', 'ranking', 'comparison'
}

BRAND_PAGE_INDICATORS = {
    'about', 'about-us', 'company', 'contact', 'contact-us', 'partners',
    'partnership', 'collaborate', 'collaboration', 'influencer', 'creator',
    'brand', 'official', 'team', 'careers', 'press', 'media-kit'
}

BLOG_PLATFORMS = {
    'blogspot.com', 'wordpress.com', 'wix.com', 'squarespace.com',
    'weebly.com', 'medium.com', 'substack.com', 'ghost.org',
    'blogger.com', 'tumblr.com', 'livejournal.com'
}

MIN_RESULTS = 10

log = logging.getLogger(__name__)


def is_relevant_domain(domain: str, category: str) -> bool:
    domain_lower = domain.lower()
    
    if domain_lower in EXCLUDED_DOMAINS:
        return False
    
    for platform in BLOG_PLATFORMS:
        if platform in domain_lower:
            return False
    
    if domain_lower.startswith(('blog.', 'news.', 'forum.', 'community.', 'support.', 'help.')):
        return False
    
    return True

def is_brand_page(url: str, title: str, snippet: str) -> bool:
    url_lower = url.lower()
    title_lower = title.lower()
    snippet_lower = snippet.lower()
    
    combined_text = f"{url_lower} {title_lower} {snippet_lower}"
    
    url_path = urlparse(url).path.lower()
    for indicator in NON_BRAND_PAGE_INDICATORS:
        if indicator in url_path or f"/{indicator}/" in url_path:
            return False
    
    brand_score = 0
    for indicator in BRAND_PAGE_INDICATORS:
        if indicator in combined_text:
            brand_score += 1
    
    non_brand_score = 0
    for indicator in NON_BRAND_PAGE_INDICATORS:
        if indicator in combined_text:
            non_brand_score += 1
    
    return brand_score > non_brand_score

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

def get_collaboration_suggestions_from_openai(category: str, tier: str, country: str = None) -> List[str]:
    try:
        tier_descriptions = {
            "nano": "small influencers with under 10K followers",
            "micro": "micro-influencers with 10K-100K followers", 
            "mid": "mid-tier influencers with 100K-500K followers",
            "macro": "macro-influencers with 500K-1M followers",
            "mega": "mega-influencers with over 1M followers"
        }
        
        tier_desc = tier_descriptions.get(tier, "influencers")
        country_text = f" in {country}" if country else ""
        
        prompt = f"""
        You are a collaboration expert. Please provide 15 real website URLs of companies/brands in the {category} industry{country_text} that would be interested in collaborating with {tier_desc}.

        Requirements:
        - Only return actual, working website URLs (not social media links)
        - Focus on companies that have collaboration/partnership programs
        - Include a mix of well-known brands and smaller companies
        - URLs should be in the format: https://domain.com
        - One URL per line
        - No explanations, just URLs

        Example format:
        https://company1.com
        https://company2.com
        """
        
        response = openai.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "You are a helpful assistant that provides accurate website URLs for business collaboration opportunities."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=500,
            temperature=0.7
        )
        
        content = response.choices[0].message.content
        
        urls = []
        for line in content.strip().split('\n'):
            line = line.strip()
            if line.startswith('http'):
                url = line.strip('.,;')
                if is_valid_url(url):
                    urls.append(url)
        
        log.info(f"OpenAI generated {len(urls)} URLs for {category} in {country}")
        return urls[:15]
        
    except Exception as e:
        log.error(f"Error getting suggestions from OpenAI: {e}")
        return []

def is_valid_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return bool(parsed.netloc) and bool(parsed.scheme)
    except:
        return False

def process_openai_suggestions(urls: List[str], category: str, tier: str, country: str = None, scrape_limit: int = 3) -> List[Dict[str, Any]]:
    results = []
    seen_domains = set()
    
    for idx, website in enumerate(urls):
        if len(results) >= 10:
            break
            
        try:
            parsed_url = urlparse(website)
            domain = parsed_url.netloc.lower().replace("www.", "")
            
            if domain in seen_domains:
                continue
                
            if not is_relevant_domain(domain, category):
                log.debug(f"Skipping irrelevant domain: {domain}")
                continue
                
            seen_domains.add(domain)
            
            company_name = extract_company_name(domain, "")
            
            logo_url = f"https://logo.clearbit.com/{domain}"
            
            contacts = (
                find_contacts(website) if idx < scrape_limit else
                {"emails": set(), "phones": set(), "facebook": set(), "instagram": set(), "linkedin": set(), "twitter": set()}
            )
            
            filtered_emails = _clean_emails(contacts["emails"])
            
            title = f"{company_name} - {category} Brand"
            snippet = f"AI-suggested collaboration opportunity in {category} industry"
            
            result = {
                "category": category,
                "tier": tier,
                "company_name": company_name,
                "website": website,
                "logo": logo_url,
                "emails": filtered_emails[:3],
                "phones": sorted(contacts["phones"])[:3],
                "facebook": sorted(contacts["facebook"])[:2],
                "instagram": sorted(contacts["instagram"])[:2],
                "linkedin": sorted(contacts["linkedin"])[:2],
                "twitter": sorted(contacts["twitter"])[:2],
                "country": country,
                "title": title[:100],
                "snippet": snippet[:200],
                "relevance_score": 4.0,
                "is_brand_verified": True,
                "source": "openai"
            }
            
            results.append(result)
            
        except Exception as e:
            log.error(f"Error processing URL {website}: {e}")
            continue
    
    return results

def get_collaboration_suggestions(category: str, subscribers: int = 1000, per_category_limit: int = 10, min_results: int = MIN_RESULTS, country: str = None) -> Dict[str, Any]:
    try:
        if subscribers is None:
            log.warning("Subscribers value is None, defaulting to 0")
            subscribers = 0
        
        tier = get_creator_tier(subscribers)
        
        if OPENAI_API_KEY:
            urls = get_collaboration_suggestions_from_openai(category, tier, country)
            if urls:
                results = process_openai_suggestions(urls, category, tier, country, scrape_limit=3)
                if results:
                    return {
                        "suggestions": results[:per_category_limit],
                        "total_count": len(results),
                        "category": category,
                        "country": country,
                        "source": "openai"
                    }
        
        all_results = _get_cached_collaboration_data(category, subscribers, max(min_results, per_category_limit), country)

        return {
            "suggestions": all_results,
            "total_count": len(all_results),
            "category": category,
            "country": country,
            "source": "fallback"
        }
        
    except Exception as e:
        log.error(f"Error in collaboration suggestions: {e}")
        return {
            "suggestions": [],
            "total_count": 0,
            "category": category,
            "country": country,
            "error": str(e),
            "source": "error"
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
        "nano": ["influencer", "creator", "collaboration", "partnership"],
        "micro": ["brand partnership", "influencer marketing", "creator collaboration"],
        "mid": ["sponsored content", "brand ambassador", "influencer campaign"],
        "macro": ["brand partnership", "sponsored", "collaboration"],
        "mega": ["partnership", "sponsored", "brand collaboration"],
    }

    base_terms = [category, f"{category} brands", f"{category} companies"]
    intent_terms = intent_map.get(tier, intent_map["micro"])
    
    queries = []
    
    for base in base_terms[:2]:
        for intent in intent_terms[:2]:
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
                "num": min(10, per_category_limit * 2),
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
                
                if domain in seen_domains:
                    continue
                
                if not is_relevant_domain(domain, category):
                    log.debug(f"Skipping irrelevant domain: {domain}")
                    continue
                
                snippet = item.get("snippet", "")
                title = item.get("title", "")
                
                if not is_brand_page(website, title, snippet):
                    log.debug(f"Skipping non-brand page: {website}")
                    continue
                
                seen_domains.add(domain)
                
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
                    "emails": filtered_emails[:3],
                    "phones": sorted(contacts["phones"])[:3],
                    "facebook": sorted(contacts["facebook"])[:2],
                    "instagram": sorted(contacts["instagram"])[:2],
                    "linkedin": sorted(contacts["linkedin"])[:2],
                    "twitter": sorted(contacts["twitter"])[:2],
                    "country": country,
                    "title": title[:100],
                    "snippet": snippet[:200],
                    "relevance_score": calculate_relevance_score(title, snippet, category),
                    "is_brand_verified": True,
                }
                
                all_results.append(result)
                
        except Exception as e:
            log.error(f"Error with query {query_idx + 1} for {category}: {e}")
            continue

    all_results.sort(key=lambda x: x.get("relevance_score", 0), reverse=True)
    
    log.info(f"Found {len(all_results)} verified brand results for {category}")
    return all_results


def extract_company_name(domain: str, title: str) -> str:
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
            for word in title_words:
                clean_word = re.sub(r'[^a-zA-Z0-9]', '', word)
                if len(clean_word) > 3:
                    company_name = clean_word
                    break

    return company_name.title()

def is_relevant_company(company_name: str, category: str) -> bool:
    irrelevant_names = {
        'unknown', 'www', 'http', 'https', 'search', 'google', 'blog', 'news',
        'article', 'post', 'page', 'site', 'web', 'home'
    }
    
    return company_name.lower() not in irrelevant_names and len(company_name) > 2

def extract_emails_from_text(text: str) -> set:
    if not text:
        return set()
        
    emails = set(EMAIL_REGEX.findall(text))
    filtered = set()
    for email in emails:
        email_lower = email.lower()
        if not any(skip in email_lower for skip in ['example', 'test', 'noreply', 'donotreply']):
            filtered.add(email_lower)
    
    return filtered

def calculate_relevance_score(title: str, snippet: str, category: str) -> float:
    score = 0.0
    text = f"{title} {snippet}".lower()
    category_lower = category.lower()
    
    if category_lower in text:
        score += 3.0
    
    collab_keywords = ['partnership', 'collaboration', 'sponsor', 'influencer', 'creator', 'brand']
    for keyword in collab_keywords:
        if keyword in text:
            score += 1.0
    
    negative_keywords = ['wikipedia', 'reddit', 'forum', 'blog', 'news', 'article']
    for keyword in negative_keywords:
        if keyword in text:
            score -= 2.0
    
    return max(0.0, score)



def search_collaboration_by_query(search_query: str, per_category_limit: int = 5, scrape_limit: int = 3) -> List[Dict[str, Any]]:
    
    if not OPENAI_API_KEY:
        log.error("Missing required OpenAI API key")
        return []

    try:
        prompt = f"""
        You are a collaboration expert. Based on the search query: "{search_query}", please provide 10 real website URLs of companies/brands that would be interested in collaboration opportunities.

        Requirements:
        - Only return actual, working website URLs (not social media links)
        - Focus on companies that match the search intent: {search_query}
        - Include companies that have collaboration/partnership programs
        - URLs should be in the format: https://domain.com
        - One URL per line
        - No explanations, just URLs

        Example format:
        https://company1.com
        https://company2.com
        """
        
        response = openai.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "You are a helpful assistant that provides accurate website URLs for business collaboration opportunities based on search queries."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=400,
            temperature=0.7
        )
        
        content = response.choices[0].message.content
        
        urls = []
        for line in content.strip().split('\n'):
            line = line.strip()
            if line.startswith('http'):
                url = line.strip('.,;')
                if is_valid_url(url):
                    urls.append(url)
        
        log.info(f"OpenAI generated {len(urls)} URLs for query: {search_query}")
        
        results = []
        seen_domains = set()
        
        for idx, website in enumerate(urls[:per_category_limit]):
            try:
                parsed_url = urlparse(website)
                domain = parsed_url.netloc.lower().replace("www.", "")
                
                if domain in seen_domains:
                    continue
                    
                if not is_relevant_domain(domain, "custom"):
                    continue
                    
                seen_domains.add(domain)
                
                company_name = extract_company_name(domain, "")
                
                logo_url = f"https://logo.clearbit.com/{domain}"
                
                contacts = (
                    find_contacts(website) if idx < scrape_limit else
                    {"emails": set(), "phones": set(), "facebook": set(), "instagram": set(), "linkedin": set(), "twitter": set()}
                )
                
                all_emails = contacts["emails"]
                filtered_emails = _clean_emails(all_emails)
                
                title = f"{company_name} - Collaboration Opportunity"
                snippet = f"AI-suggested collaboration opportunity based on search: {search_query}"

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
                    "enhanced_query": f"{search_query} (AI-generated)",
                    "is_brand_verified": True,
                    "source": "openai"
                })
                
            except Exception as e:
                log.error(f"Error processing URL {website}: {e}")
                continue
        
        return results
        
    except Exception as e:
        log.error(f"Error in OpenAI collaboration search for query '{search_query}': {e}")
        
        if not GOOGLE_CSE_API_KEY or not GOOGLE_CSE_CX:
            log.error("Missing Google Custom Search API credentials for fallback")
            return []
            
        try:
            url = "https://www.googleapis.com/customsearch/v1"
            enhanced_query = f"{search_query} (collaboration OR partnership OR sponsor OR brand OR marketing OR contact)"
            
            params = {
                "key": GOOGLE_CSE_API_KEY,
                "cx": GOOGLE_CSE_CX,
                "q": enhanced_query,
                "num": min(per_category_limit, 5)
            }

            results = []
            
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
                
                company_name = extract_company_name(domain, title)
                logo_url = f"https://logo.clearbit.com/{domain}"
                contact_seed_emails = extract_emails_from_text(snippet)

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
                    "enhanced_query": enhanced_query,
                    "is_brand_verified": True,
                    "source": "fallback"
                })
        except Exception as fallback_error:
            log.error(f"Fallback search also failed: {fallback_error}")

        return results

