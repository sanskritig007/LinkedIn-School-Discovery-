import csv
import io
import warnings
from typing import List

warnings.filterwarnings("ignore", message=".*urllib3 v2 only supports OpenSSL.*")

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from ai_ranker import rank_commenters
from commenter_extractor import extract_commenters_from_posts, load_labelled_demo_dataset
from post_finder import build_posts_from_manual_urls, find_linkedin_posts
from schemas import DiscoveryResponse, LinkedInPost, RawCommenter, SearchRequest

app = FastAPI(
    title="EDXSO LinkedIn School Influencer Discovery API",
    description="6-Stage AI pipeline: Phrase -> 5 Posts -> Commenters -> Embeddings + LLM Ranking -> Export",
    version="1.0.0",
)

# Allow React frontend (localhost:5173 or deployed URL) to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def run_discovery_pipeline(request: SearchRequest) -> DiscoveryResponse:
    """
    Runs all 6 stages of the EDXSO discovery workflow in order:
    1. Phrase Input
    2. Post Discovery (5 LinkedIn posts)
    3. Commenter Extraction & Deduplication
    4. AI Analysis & 5. Hybrid Ranking
    6. Structured Results
    """
    phrase = request.phrase.strip() or "K12 B2B Sales"
    mode = request.mode.strip().lower()

    posts: List[LinkedInPost] = []
    commenters: List[RawCommenter] = []
    data_source = ""

    if mode == "demo":
        posts, commenters = load_labelled_demo_dataset()
        data_source = "Labelled Offline Test Dataset (Demo Mode)"
    elif mode == "manual_urls":
        if not request.manual_post_urls:
            raise ValueError("Please provide at least 1 LinkedIn post URL for manual_urls mode.")
        posts = build_posts_from_manual_urls(request.manual_post_urls, limit=5)
        commenters = extract_commenters_from_posts(posts, max_comments_per_post=25)
        data_source = "User-Supplied Post URLs + Live Apify Comments"
    else:
        # Default 'auto' mode: 100% Live Serper Post Search + Live Apify Comment Extraction
        posts = find_linkedin_posts(phrase, limit=5)
        if not posts:
            raise ValueError(f'No LinkedIn posts found for phrase "{phrase}".')
        commenters = extract_commenters_from_posts(posts, max_comments_per_post=25)
        data_source = "Live Serper Search + Live Apify Comments"

    ranked = rank_commenters(phrase, commenters)

    return DiscoveryResponse(
        phrase=phrase,
        data_source=data_source,
        posts=posts,
        total_unique_commenters=len(ranked),
        ranked_commenters=ranked,
    )


def build_csv_bytes(result: DiscoveryResponse) -> io.BytesIO:
    """Convert DiscoveryResponse into a downloadable CSV with post-to-commenter traceability."""
    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Rank",
        "Name",
        "LinkedIn Profile URL",
        "Relevance Score",
        "Embedding Score",
        "LLM Score",
        "Current Role",
        "Organisation",
        "Location",
        "School Ecosystem Indicators",
        "AI Explanation",
        "Commented Post URLs (Traceability)",
        "Sample Comment",
        "Search Phrase",
        "Data Source",
    ])

    for idx, person in enumerate(result.ranked_commenters, start=1):
        writer.writerow([
            idx,
            person.name,
            person.profile_url,
            person.relevance_score,
            person.embedding_score,
            person.llm_score,
            person.current_role,
            person.organisation,
            person.location,
            " | ".join(person.school_ecosystem_indicators),
            person.explanation,
            " | ".join(person.commented_post_urls),
            person.sample_comment,
            result.phrase,
            result.data_source,
        ])

    byte_stream = io.BytesIO(output.getvalue().encode("utf-8-sig"))
    byte_stream.seek(0)
    return byte_stream


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "EDXSO School Influencer Discovery API"}


@app.post("/api/discover", response_model=DiscoveryResponse)
def discover_influencers(request: SearchRequest):
    """Run the full 6-stage discovery pipeline and return JSON results."""
    try:
        return run_discovery_pipeline(request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Pipeline error: {str(exc)}")


@app.post("/api/export/csv")
def export_results_csv(result: DiscoveryResponse):
    """Export ranked results to a clean CSV file with post-to-commenter traceability."""
    csv_stream = build_csv_bytes(result)
    safe_name = result.phrase.lower().replace(" ", "_")[:30] or "results"
    headers = {
        "Content-Disposition": f'attachment; filename="edxso_{safe_name}_influencers.csv"'
    }
    return StreamingResponse(csv_stream, media_type="text/csv", headers=headers)
