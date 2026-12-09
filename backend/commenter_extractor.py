import json
import os
import re
import sys
import warnings
from pathlib import Path
from typing import Dict, List, Tuple

warnings.filterwarnings("ignore", message=".*urllib3 v2 only supports OpenSSL.*")

import requests
# pyrefly: ignore[missing-import]
from dotenv import load_dotenv

from post_finder import build_posts_from_manual_urls, find_linkedin_posts
from schemas import LinkedInPost, RawCommenter

# Load API keys from backend/.env
ENV_PATH = Path(__file__).resolve().parent / ".env"
SAMPLE_DATA_PATH = Path(__file__).resolve().parent / "sample_data.json"
load_dotenv(dotenv_path=ENV_PATH)

# Compliant no-cookie public Apify Actor endpoint (runs & returns JSON items in 1 call)
APIFY_ACTOR_ID = "harvestapi~linkedin-post-comments"
APIFY_RUN_SYNC_URL = (
    f"https://api.apify.com/v2/acts/{APIFY_ACTOR_ID}/run-sync-get-dataset-items"
)


def extract_activity_id(url: str) -> str:
    """
    Extract the 18-20 digit LinkedIn activity ID from any post or comment URL.
    Used to accurately link each comment back to which of the 5 posts it came from!
    """
    match = re.search(r"activity[:-](\d{18,20})", url)
    return match.group(1) if match else ""


def clean_profile_url(url: str) -> str:
    """Normalize LinkedIn profile URLs so the same person is never duplicated."""
    if not url:
        return ""
    return url.split("?")[0].rstrip("/")


def redact_personal_pii(text: str) -> str:
    """
    Responsible Data Handling (Constraint #4):
    Remove any personal email addresses or phone numbers pasted in public headlines/comments.
    We only keep professional context needed for LinkedIn outreach.
    """
    if not text:
        return ""
    # Redact emails
    cleaned = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[email-redacted]", text)
    # Redact 10+ digit phone numbers
    cleaned = re.sub(r"(?:\+?\d[\d\s-]{8,}\d)", "[phone-redacted]", cleaned)
    return cleaned.strip()


def split_headline_into_role_and_org(headline: str) -> Tuple[str, str]:
    """
    Simple helper to extract an initial Role and Organisation from a LinkedIn headline.
    Example: 'School Growth Consultant at EduSpark India' -> ('School Growth Consultant', 'EduSpark India')
    (Phase 4 AI Analysis will refine this even further!)
    """
    if not headline:
        return "Not specified", "Not specified"

    first_part = headline.split("|")[0].strip()

    for sep in [" at ", " @ ", " - "]:
        if sep in first_part:
            role, org = first_part.split(sep, 1)
            return role.strip() or "Not specified", org.strip() or "Not specified"

    return first_part, "Not specified"


def extract_commenters_from_posts(
    posts: List[LinkedInPost],
    max_comments_per_post: int = 25,
) -> List[RawCommenter]:
    """
    STAGE 3: Fetch all public commenters across the 5 LinkedIn posts via Apify,
    deduplicate people who commented on multiple posts, and preserve post traceability.
    """
    apify_token = os.getenv("APIFY_API_TOKEN", "").strip()
    if not apify_token:
        raise ValueError("APIFY_API_TOKEN is missing in backend/.env")

    if not posts:
        return []

    post_urls = [p.post_url for p in posts]

    # Map activity_id -> original post_url for exact post-to-commenter traceability
    activity_to_post_url: Dict[str, str] = {}
    for p in posts:
        act_id = extract_activity_id(p.post_url)
        if act_id:
            activity_to_post_url[act_id] = p.post_url

    payload = {
        "posts": post_urls,
        "maxItems": max_comments_per_post,
        "scrapeReplies": True,
    }

    response = requests.post(
        APIFY_RUN_SYNC_URL,
        params={"token": apify_token},
        json=payload,
        timeout=180,
    )
    response.raise_for_status()
    raw_items = response.json()

    # Dictionary keyed by profile_url -> RawCommenter (Deduplication!)
    unique_commenters: Dict[str, RawCommenter] = {}

    for item in raw_items:
        author_obj = item.get("author") or item.get("actor") or {}
        name = (author_obj.get("name") or "").strip()
        raw_profile_url = (
            author_obj.get("linkedinUrl")
            or author_obj.get("profileUrl")
            or author_obj.get("url")
            or ""
        )
        profile_url = clean_profile_url(raw_profile_url)

        # Skip empty or non-person entries
        if not name or not profile_url:
            continue

        headline = redact_personal_pii(
            (
                author_obj.get("headline")
                or author_obj.get("position")
                or author_obj.get("occupation")
                or ""
            ).strip()
        )
        location = (author_obj.get("location") or "").strip()
        comment_text = redact_personal_pii(
            (item.get("text") or item.get("commentary") or "").strip()
        )

        # Match comment back to the exact post URL out of the 5 discovered posts
        comment_link = (
            item.get("linkedinUrl")
            or item.get("postUrl")
            or item.get("inputUrl")
            or ""
        )
        query_obj = item.get("query") or {}
        if isinstance(query_obj, dict) and query_obj.get("post"):
            matched_post_url = clean_profile_url(query_obj["post"])
        else:
            act_id = extract_activity_id(comment_link)
            matched_post_url = activity_to_post_url.get(act_id, comment_link.split("?")[0])

        role, org = split_headline_into_role_and_org(headline)

        # Deduplicate: If person already seen, just append the new post URL & comment!
        if profile_url not in unique_commenters:
            unique_commenters[profile_url] = RawCommenter(
                name=name,
                profile_url=profile_url,
                headline=headline,
                current_role=role,
                organisation=org,
                location=location or "Not specified",
                comments=[comment_text] if comment_text else [],
                commented_post_urls=[matched_post_url] if matched_post_url else [],
            )
        else:
            existing = unique_commenters[profile_url]
            if matched_post_url and matched_post_url not in existing.commented_post_urls:
                existing.commented_post_urls.append(matched_post_url)
            if comment_text and comment_text not in existing.comments:
                existing.comments.append(comment_text)

    return list(unique_commenters.values())


def load_labelled_demo_dataset() -> Tuple[List[LinkedInPost], List[RawCommenter]]:
    """
    Load the clearly-labelled offline test dataset ONLY when user explicitly chooses mode='demo'.
    Never called in live mode!
    """
    with open(SAMPLE_DATA_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    posts = [LinkedInPost(**p) for p in data.get("posts", [])]
    commenters = [RawCommenter(**c) for c in data.get("commenters", [])]
    return posts, commenters


# ==========================================
# Quick Terminal Test (Live Stage 2 + Stage 3!)
# ==========================================
if __name__ == "__main__":
    user_arg = sys.argv[1] if len(sys.argv) > 1 else "K12 B2B Sales"

    # If user passes a direct LinkedIn post URL (including lnkd.in short links), extract from that exact post!
    if "linkedin.com/" in user_arg or "lnkd.in/" in user_arg:
        raw_urls = [u.strip() for u in user_arg.split(",") if u.strip()]
        print(f"\n[Manual Post Mode] Using {len(raw_urls)} particular LinkedIn post URL(s)...")
        posts = build_posts_from_manual_urls(raw_urls, limit=5)
    else:
        print(f'\n[Stage 2] Discovering 5 LinkedIn posts for: "{user_arg}" ...')
        posts = find_linkedin_posts(user_arg, limit=5)

    print(f"Ready with {len(posts)} post(s)! Fetching commenters via Apify (takes ~20-40 sec)...\n")

    commenters = extract_commenters_from_posts(posts, max_comments_per_post=20)

    for idx, person in enumerate(commenters, start=1):
        print(f"Commenter #{idx}: {person.name}")
        print(f"  Profile URL : {person.profile_url}")
        print(f"  Headline    : {person.headline}")
        print(f"  Role / Org  : {person.current_role} | {person.organisation}")
        print(f"  Commented On: {len(person.commented_post_urls)} post(s) -> {person.commented_post_urls[0] if person.commented_post_urls else ''}")
        if person.comments:
            snippet = person.comments[0][:100].replace("\n", " ")
            print(f'  Comment     : "{snippet}..."')
        print("-" * 65)

    print(f"\nTotal Unique Deduplicated Commenters Extracted: {len(commenters)}")
    if len(commenters) == 0:
        print(
            "Note: 0 public comments returned. Either this post has no comments yet, "
            "or its LinkedIn privacy is 'Connections Only' (compliant no-cookie APIs only access Public posts)."
        )
