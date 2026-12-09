import os
import re
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

# Hide harmless macOS LibreSSL warning in terminal output
warnings.filterwarnings("ignore", message=".*urllib3 v2 only supports OpenSSL.*")

import requests
# pyrefly: ignore[missing-import]
from dotenv import load_dotenv

from schemas import LinkedInPost

# Load API keys from backend/.env
ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

SERPER_URL = "https://google.serper.dev/search"


def clean_linkedin_url(url: str) -> str:
    """Remove tracking query params (?utm_source=...) so duplicate links don't slip in."""
    return url.split("?")[0].rstrip("/")


def resolve_short_linkedin_url(url: str) -> str:
    """Expand short lnkd.in links into full linkedin.com/posts/... URLs for Apify."""
    if "lnkd.in/" not in url:
        return url
    try:
        resp = requests.get(
            url,
            allow_redirects=True,
            timeout=10,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        return resp.url
    except Exception:
        return url


def extract_date_from_linkedin_url(url: str, fallback_date: str = "Recent") -> str:
    """
    LinkedIn post URLs contain an activity ID (e.g. activity-7532294195320020992).
    LinkedIn encodes the exact post creation timestamp inside the top bits (id >> 22).
    """
    match = re.search(r"activity[:-](\d{18,20})", url)
    if match:
        try:
            activity_id = int(match.group(1))
            timestamp_ms = activity_id >> 22
            dt = datetime.fromtimestamp(timestamp_ms / 1000.0, tz=timezone.utc)
            return dt.strftime("%Y-%m-%d")
        except Exception:
            pass
    return fallback_date


def extract_author_from_result(title: str, url: str) -> str:
    """
    Extract author name cleanly from Google's LinkedIn post title.
    Handles formats like:
      - 'Rohan Verma on LinkedIn: ...'
      - 'Post text... | Amanda Lanicek'
      - 'Rohan Verma’s Post'
    """
    if " on LinkedIn" in title:
        return title.split(" on LinkedIn")[0].strip()
    if "'s Post" in title:
        return title.split("'s Post")[0].strip()
    if "’s Post" in title:
        return title.split("’s Post")[0].strip()
    if " | " in title:
        parts = [p.strip() for p in title.split(" | ") if p.strip().lower() != "linkedin"]
        if len(parts) >= 2 and len(parts[-1].split()) <= 5:
            return parts[-1]

    # Fallback: read author slug from URL (/posts/first-last_topic-activity-123)
    if "/posts/" in url:
        slug = url.split("/posts/")[1].split("_")[0]
        words = [w for w in slug.split("-") if not w.isdigit() and len(w) > 1]
        if words:
            return " ".join(words).title()

    return "LinkedIn Member"


def search_serper(query: str, api_key: str, num_results: int = 10, recent_only: bool = False) -> List[dict]:
    """Send one search request to Serper Google Search API."""
    headers = {
        "X-API-KEY": api_key,
        "Content-Type": "application/json",
    }
    payload = {
        "q": query,
        "num": num_results,
    }
    if recent_only:
        # Prioritize posts from the past year ("qdr:y")
        payload["tbs"] = "qdr:y"

    response = requests.post(SERPER_URL, headers=headers, json=payload, timeout=15)
    response.raise_for_status()
    data = response.json()
    return data.get("organic", [])


def find_linkedin_posts(phrase: str, limit: int = 5) -> List[LinkedInPost]:
    """
    STAGE 2: Discover `limit` (default 5) recent public LinkedIn posts for a phrase.
    1. Search recent exact-phrase LinkedIn posts (past year).
    2. If fewer than 5 found, search all-time exact phrase, then broad match to reach 5.
    """
    api_key = os.getenv("SERPER_API_KEY", "").strip()
    if not api_key:
        raise ValueError("SERPER_API_KEY is missing in backend/.env")

    search_plan = [
        (f'site:linkedin.com/posts "{phrase}"', True),
        (f'site:linkedin.com/posts "{phrase}"', False),
        (f"site:linkedin.com/posts {phrase}", True),
        (f"site:linkedin.com/posts {phrase}", False),
    ]

    posts: List[LinkedInPost] = []
    seen_urls = set()

    for query, recent_only in search_plan:
        if len(posts) >= limit:
            break

        organic_results = search_serper(
            query=query,
            api_key=api_key,
            num_results=10,
            recent_only=recent_only,
        )

        for item in organic_results:
            raw_link = item.get("link", "")
            if "/posts/" not in raw_link and "/feed/update/" not in raw_link:
                continue

            clean_url = clean_linkedin_url(raw_link)
            if clean_url in seen_urls:
                continue

            seen_urls.add(clean_url)
            title = item.get("title", "")
            author = extract_author_from_result(title, clean_url)
            serper_date = item.get("date", "Recent")
            post_date = extract_date_from_linkedin_url(clean_url, fallback_date=serper_date)
            snippet = item.get("snippet", "").strip() or title

            posts.append(
                LinkedInPost(
                    post_url=clean_url,
                    author=author,
                    date=post_date,
                    snippet=snippet,
                )
            )

            if len(posts) >= limit:
                break

    return posts


def build_posts_from_manual_urls(urls: List[str], limit: int = 5) -> List[LinkedInPost]:
    """Convert user-supplied LinkedIn post URLs into LinkedInPost objects."""
    posts: List[LinkedInPost] = []
    seen = set()

    for raw_url in urls:
        expanded_url = resolve_short_linkedin_url(raw_url.strip())
        clean_url = clean_linkedin_url(expanded_url)
        if not clean_url or clean_url in seen:
            continue
        seen.add(clean_url)
        posts.append(
            LinkedInPost(
                post_url=clean_url,
                author=extract_author_from_result("", clean_url),
                date=extract_date_from_linkedin_url(clean_url, fallback_date="User Supplied"),
                snippet="Manually supplied LinkedIn post URL",
            )
        )
        if len(posts) >= limit:
            break

    return posts


# ==========================================
# Quick Terminal Test (Run this file directly!)
# ==========================================
if __name__ == "__main__":
    test_phrase = sys.argv[1] if len(sys.argv) > 1 else "K12 B2B Sales"
    print(f'\nSearching 5 recent LinkedIn posts for phrase: "{test_phrase}" ...\n')

    discovered_posts = find_linkedin_posts(test_phrase, limit=5)

    for idx, post in enumerate(discovered_posts, start=1):
        print(f"Post #{idx}")
        print(f"  Author  : {post.author}")
        print(f"  Date    : {post.date}")
        print(f"  URL     : {post.post_url}")
        print(f"  Snippet : {post.snippet}")
        print("-" * 65)

    print(f"\nTotal Posts Found: {len(discovered_posts)}")
