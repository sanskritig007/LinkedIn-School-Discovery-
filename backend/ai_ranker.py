import json
import math
import os
import re
import sys
import time
import warnings
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

warnings.filterwarnings("ignore", message=".*urllib3 v2 only supports OpenSSL.*")

import requests
from dotenv import load_dotenv

from commenter_extractor import load_labelled_demo_dataset
from schemas import RankedCommenter, RawCommenter

# Load API keys from backend/.env
ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

# Reference profile representing EDXSO's ideal target people (from Assignment Page 1 & 2)
IDEAL_TARGET_PERSONA = (
    "School and education consultants or advisors, Former School Principals, "
    "School Directors, School Owners, Trustees, K-12 education entrepreneurs, "
    "curriculum and EdTech partnership leaders, school ERP or institutional funding "
    "professionals who work across multiple K-12 schools and hold direct relationships "
    "with school decision-makers."
)

GROQ_MODEL = "openai/gpt-oss-120b"
GEMINI_EMBEDDING_MODEL = "gemini-embedding-001"
GEMINI_LLM_MODEL = "gemini-2.5-flash"


# ==========================================
# STEP 1: Pure-Python Cosine Similarity
# ==========================================
def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    """Compute cosine similarity between two vectors (-1.0 to 1.0)."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot_product = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot_product / (norm_a * norm_b)


def similarity_to_100_scale(raw_sim: float, mode: str = "local_subword") -> float:
    """
    Convert raw cosine similarity into an intuitive 0-100 semantic score.
    - Cloud neural embeddings typically range from 0.45 to 0.80.
    - Subword TF-IDF vectors typically range from 0.04 to 0.32.
    """
    if mode == "gemini_cloud":
        scaled = (raw_sim - 0.45) / (0.80 - 0.45) * 100.0
    else:
        scaled = (raw_sim - 0.04) / (0.32 - 0.04) * 100.0
    return round(max(0.0, min(100.0, scaled)), 1)


# ==========================================
# STEP 2: Vector Embeddings (40% Weight)
# ==========================================
def compute_local_subword_vectors(texts: List[str]) -> List[List[float]]:
    """
    Pure-Python Character 4-Gram TF-IDF Vectorizer.
    Captures morphological & domain root similarity (e.g. 'educator' <-> 'education',
    'institutional' <-> 'institution', 'curriculum' <-> 'curricular') in <5ms!
    """
    tokenized_docs: List[Counter] = []
    doc_freq: Counter = Counter()

    for raw in texts:
        clean = re.sub(r"[^a-z0-9\s]", " ", raw.lower())
        padded = f" {clean} "
        ngrams = [
            padded[i : i + 4]
            for i in range(len(padded) - 3)
            if padded[i : i + 4].strip()
        ]
        counts = Counter(ngrams)
        tokenized_docs.append(counts)
        for ng in counts.keys():
            doc_freq[ng] += 1

    vocab = sorted(doc_freq.keys())
    n_docs = len(texts)
    vectors: List[List[float]] = []

    for counts in tokenized_docs:
        total = sum(counts.values()) or 1
        vec = [
            (counts[term] / total) * (math.log((n_docs + 1) / (doc_freq[term] + 1)) + 1.0)
            for term in vocab
        ]
        vectors.append(vec)

    return vectors


def fetch_embeddings(texts: List[str], gemini_key: str) -> Tuple[List[List[float]], str]:
    """
    Generate vector embeddings:
    - Uses Gemini cloud embeddings if a standard AI Studio key ('AIza...') is configured.
    - Otherwise uses fast, zero-cost Subword TF-IDF vector embeddings.
    """
    if gemini_key.startswith("AIza"):
        headers = {"Content-Type": "application/json", "x-goog-api-key": gemini_key}
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_EMBEDDING_MODEL}:batchEmbedContents"
        payload = {
            "requests": [
                {
                    "model": f"models/{GEMINI_EMBEDDING_MODEL}",
                    "content": {"parts": [{"text": t[:1500]}]},
                }
                for t in texts
            ]
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=30)
        if resp.status_code == 200:
            vecs = [e.get("values", []) for e in resp.json().get("embeddings", [])]
            if vecs and vecs[0]:
                return vecs, "gemini_cloud"

    return compute_local_subword_vectors(texts), "local_subword"


# ==========================================
# STEP 3: LLM Context Classification (50% Weight)
# ==========================================
def extract_json_list(raw_text: str) -> list:
    """Safely parse a JSON array or {'results': [...]} object even if wrapped in markdown fences."""
    cleaned = raw_text.strip()
    if "```" in cleaned:
        match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
        if match:
            cleaned = match.group(1).strip()

    # Find first '{' or '[' if any extra text precedes the JSON
    start_obj = cleaned.find("{")
    start_arr = cleaned.find("[")
    starts = [i for i in (start_obj, start_arr) if i != -1]
    if starts:
        cleaned = cleaned[min(starts) :]

    parsed = json.loads(cleaned)
    if isinstance(parsed, dict):
        return parsed.get("results", [])
    if isinstance(parsed, list):
        return parsed
    return []


def call_llm_json(prompt: str, groq_key: str, gemini_key: str) -> list:
    """
    Call Groq (with automatic fallback & 429/400 retry) or Gemini,
    and return parsed JSON list.
    """
    if groq_key:
        headers = {
            "Authorization": f"Bearer {groq_key}",
            "Content-Type": "application/json",
        }
        # Try primary model, fallback to 20B / Qwen model on empty content or 429
        models_to_try = [GROQ_MODEL, "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
        last_error = ""

        for attempt in range(4):
            model_name = models_to_try[min(attempt, len(models_to_try) - 1)]
            payload = {
                "model": model_name,
                "messages": [
                    {
                        "role": "system",
                        "content": "You are a precise B2B education analyst. Respond ONLY with valid JSON containing a 'results' array. No markdown or extra prose.",
                    },
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.1,
                "max_completion_tokens": 2500,
            }
            if "gpt-oss" in model_name:
                payload["reasoning_effort"] = "low"

            resp = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers=headers,
                json=payload,
                timeout=60,
            )
            if resp.status_code == 200:
                msg = resp.json()["choices"][0]["message"]
                content = (msg.get("content") or "").strip()
                if not content:
                    last_error = f"Empty response from {model_name}"
                    continue
                try:
                    return extract_json_list(content)
                except Exception as parse_exc:
                    last_error = f"JSON parse error: {parse_exc}"
                    continue

            last_error = f"Groq API Error ({resp.status_code}): {resp.text[:400]}"
            if resp.status_code == 429 and attempt < 3:
                if attempt >= 1:
                    time.sleep(15)
                continue
            if resp.status_code == 400 and attempt < 3:
                continue
            raise RuntimeError(last_error)

        raise RuntimeError(last_error)

    if gemini_key.startswith("AIza"):
        headers = {"Content-Type": "application/json", "x-goog-api-key": gemini_key}
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_LLM_MODEL}:generateContent"
        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=60)
        if resp.status_code != 200:
            raise RuntimeError(f"Gemini API Error ({resp.status_code}): {resp.text[:400]}")
        text_out = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text_out)
        return parsed.get("results", parsed) if isinstance(parsed, dict) else parsed

    raise ValueError("No valid GROQ_API_KEY (gsk_...) or GEMINI_API_KEY (AIza...) found in backend/.env")


def classify_commenters_batch(
    phrase: str,
    batch: List[RawCommenter],
    groq_key: str,
    gemini_key: str,
) -> Dict[str, dict]:
    """
    Send a batch of commenters to the LLM to evaluate professional school-ecosystem fit,
    extract clean Role/Org/Location, identify indicators, and write explanations.
    """
    items_for_prompt = [
        {
            "profile_url": c.profile_url,
            "name": c.name,
            "headline": c.headline,
            "initial_role": c.current_role,
            "initial_org": c.organisation,
            "initial_location": c.location,
            "sample_comment": c.comments[0][:250] if c.comments else "",
        }
        for c in batch
    ]

    prompt = f"""
You are an AI Analyst for EDXSO, an education company building a school-network outreach list.
Search topic phrase: "{phrase}"

Target People We Want to Surface:
- School and education consultants or advisors
- Former Principals, School Directors, School Owners, and Trustees
- Education entrepreneurs and school network professionals
- Professionals who work with multiple K-12 schools (curriculum, school ERP, school finance, EdTech B2B sales/partnerships)
- People with direct relationships with school decision-makers

Analyze each LinkedIn commenter below based on their professional context (NOT simple keyword matching).
Return a JSON object with a single key "results" containing an array. Each object in "results" must have these exact keys:
- "profile_url": exact same profile_url from input
- "current_role": clean job title/role (or "Not specified")
- "organisation": clean company/school/organisation name (or "Not specified")
- "location": city/region/country if inferable from headline or comment (else "Not specified")
- "school_ecosystem_indicators": array of short tags that genuinely apply (choose from or adapt: "School Consultant", "Former Principal", "School Director / Owner", "Trustee", "Edu-Entrepreneur", "Multi-School Network", "K-12 B2B Partnerships", "School Decision-Maker Access"; empty array [] if none apply)
- "llm_score": integer 0 to 100 measuring relevance to EDXSO school-ecosystem outreach:
    * 85-100: Former Principals, Directors, Trustees, School Consultants, Edu-Entrepreneurs, or senior leaders directly serving multiple schools
    * 65-84: Experienced K-12 B2B sales, school publishing, school ERP, or institutional school partnership professionals with school connections
    * 35-64: General EdTech / higher-ed / generic B2B SaaS professionals with indirect relevance
    * 0-34: Unrelated industries (e.g. telecom, supply chain, generic job seekers with no school ecosystem context)
- "explanation": 1-2 concise sentences explaining WHY this person matches (or does not match) EDXSO's school outreach goal.

Input Commenters JSON:
{json.dumps(items_for_prompt, ensure_ascii=False)}
"""

    parsed_list = call_llm_json(prompt, groq_key=groq_key, gemini_key=gemini_key)
    result_map: Dict[str, dict] = {}
    for entry in parsed_list:
        p_url = entry.get("profile_url", "")
        if p_url:
            result_map[p_url] = entry
    return result_map


# ==========================================
# STEP 4: Engagement Bonus + Final Ranking
# ==========================================
def compute_engagement_score(person: RawCommenter) -> float:
    """
    10% weight signal:
    - Commenting across multiple posts out of the 5 shows strong active topic engagement.
    - Thoughtful comments score higher than generic 1-word comments like 'Interested' or '#cfbr'.
    """
    score = 50.0
    if len(person.commented_post_urls) >= 2:
        score += 30.0

    best_comment = max(person.comments, key=len) if person.comments else ""
    low_effort = {"interested", "i am interested", "i'm interested", "#cfbr", "cfbr", "++"}
    if len(best_comment.split()) >= 6 and best_comment.lower().strip(".!") not in low_effort:
        score += 20.0

    return min(100.0, score)


def rank_commenters(phrase: str, commenters: List[RawCommenter]) -> List[RankedCommenter]:
    """
    STAGE 4 & 5: Full Hybrid AI Ranking Pipeline
    Relevance Score = (0.40 * Embedding Score) + (0.50 * LLM Score) + (0.10 * Engagement Score)
    """
    if not commenters:
        return []

    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key.startswith("gsk_") and not groq_key:
        groq_key = gemini_key

    # 1. Build text representation for each commenter and compute Vector Embeddings
    commenter_texts = [
        f"Role & Headline: {c.headline or c.current_role}. "
        f"Organisation: {c.organisation}. "
        f"Comment on {phrase}: {c.comments[0][:250] if c.comments else ''}"
        for c in commenters
    ]
    all_vectors, emb_mode = fetch_embeddings(
        [IDEAL_TARGET_PERSONA] + commenter_texts,
        gemini_key=gemini_key,
    )
    target_vector = all_vectors[0]
    person_vectors = all_vectors[1:]

    # 2. Run LLM structured classification in batches of 6 (keeps Groq output fast & reliable)
    llm_results: Dict[str, dict] = {}
    batch_size = 6
    for i in range(0, len(commenters), batch_size):
        batch = commenters[i : i + batch_size]
        try:
            batch_map = classify_commenters_batch(
                phrase,
                batch,
                groq_key=groq_key,
                gemini_key=gemini_key,
            )
            llm_results.update(batch_map)
        except Exception as batch_err:
            # Never crash the whole pipeline if one LLM batch fails; fall back to embedding score
            print(f"[Warning] LLM batch {i // batch_size + 1} fallback: {batch_err}")

    # 3. Combine scores & build RankedCommenter objects
    ranked: List[RankedCommenter] = []
    for person, vec in zip(commenters, person_vectors):
        raw_sim = cosine_similarity(target_vector, vec)
        emb_score = similarity_to_100_scale(raw_sim, mode=emb_mode)

        info = llm_results.get(person.profile_url, {})
        llm_score = float(info.get("llm_score", emb_score))
        eng_score = compute_engagement_score(person)

        final_score = round(
            (0.40 * emb_score) + (0.50 * llm_score) + (0.10 * eng_score),
            1,
        )

        ranked.append(
            RankedCommenter(
                name=person.name,
                profile_url=person.profile_url,
                current_role=info.get("current_role") or person.current_role or "Not specified",
                organisation=info.get("organisation") or person.organisation or "Not specified",
                location=info.get("location") or person.location or "Not specified",
                school_ecosystem_indicators=info.get("school_ecosystem_indicators", []),
                embedding_score=emb_score,
                llm_score=round(llm_score, 1),
                relevance_score=final_score,
                explanation=info.get(
                    "explanation",
                    "Evaluated based on semantic profile similarity to K-12 school ecosystem roles.",
                ),
                commented_post_urls=person.commented_post_urls,
                sample_comment=person.comments[0][:180] if person.comments else "",
                all_comments=person.comments,
            )
        )

    # Sort highest Relevance Score first!
    ranked.sort(key=lambda x: x.relevance_score, reverse=True)
    return ranked


# ==========================================
# Quick Terminal Test (Test Vector Embeddings + LLM!)
# ==========================================
if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "quick"
    phrase = "K12 B2B Sales"

    if mode == "live":
        from commenter_extractor import extract_commenters_from_posts
        from post_finder import find_linkedin_posts

        print(f'\n[Live Full Test] Finding posts & commenters for "{phrase}"...')
        posts = find_linkedin_posts(phrase, limit=5)
        raw_people = extract_commenters_from_posts(posts, max_comments_per_post=15)
    else:
        print("\n[Quick AI Test] Testing Vector Embeddings + Groq LLM Ranking on 7 real extracted profiles...")
        _, raw_people = load_labelled_demo_dataset()

    ranked_people = rank_commenters(phrase, raw_people)

    print("\n================ RANKED SCHOOL ECOSYSTEM INFLUENCERS ================\n")
    for rank_idx, p in enumerate(ranked_people, start=1):
        print(f"#{rank_idx} {p.name} — Score: {p.relevance_score}/100 (Emb: {p.embedding_score} | LLM: {p.llm_score})")
        print(f"   Role & Org : {p.current_role} @ {p.organisation} ({p.location})")
        print(f"   Indicators : {', '.join(p.school_ecosystem_indicators) if p.school_ecosystem_indicators else 'None'}")
        print(f"   Why Match  : {p.explanation}")
        print(f"   Profile    : {p.profile_url}")
        print("-" * 70)
