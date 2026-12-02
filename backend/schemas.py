from typing import List, Optional
from pydantic import BaseModel, Field


# ==========================================
# STAGE 1: User Input Schema
# ==========================================
class SearchRequest(BaseModel):
    """Input coming from the UI or CLI."""
    phrase: str = Field(
        default="K12 B2B Sales",
        description="Search topic phrase to discover LinkedIn posts"
    )
    mode: str = Field(
        default="auto",
        description="'auto' (Live API with fallback), 'demo' (Labelled test dataset), or 'manual_urls'"
    )
    manual_post_urls: List[str] = Field(
        default_factory=list,
        description="Optional list of 5 LinkedIn post URLs supplied directly by the user"
    )


# ==========================================
# STAGE 2: LinkedIn Post Schema
# ==========================================
class LinkedInPost(BaseModel):
    """Represents 1 discovered LinkedIn post (we fetch 5 posts total)."""
    post_url: str
    author: str
    date: str
    snippet: str


# ==========================================
# STAGE 3: Extracted & Deduplicated Commenter
# ==========================================
class RawCommenter(BaseModel):
    """
    A unique person who commented on 1 or more of the 5 posts.
    If the same person commented on multiple posts, they appear ONCE here,
    and all their post links are stored in `commented_post_urls` for traceability.
    """
    name: str
    profile_url: str
    headline: Optional[str] = ""
    current_role: Optional[str] = ""
    organisation: Optional[str] = ""
    location: Optional[str] = ""
    comments: List[str] = Field(default_factory=list)
    commented_post_urls: List[str] = Field(default_factory=list)


# ==========================================
# STAGE 4 & 5: AI Analyzed & Ranked Commenter
# ==========================================
class RankedCommenter(BaseModel):
    """Final enriched & scored profile shown in Stage 6 Results."""
    name: str
    profile_url: str
    current_role: str = "Not specified"
    organisation: str = "Not specified"
    location: str = "Not specified"
    school_ecosystem_indicators: List[str] = Field(
        default_factory=list,
        description="Tags like Consultant, Former Principal, School Director, Trustee, Edu-Entrepreneur, Multi-School Network"
    )
    embedding_score: float = Field(
        description="Semantic similarity score (0-100) using vector embeddings"
    )
    llm_score: float = Field(
        description="Contextual persona fit score (0-100) from Gemini LLM"
    )
    relevance_score: float = Field(
        description="Final combined relevance score (0-100)"
    )
    explanation: str = Field(
        description="Short, clear reason why this person is relevant for EDXSO outreach"
    )
    commented_post_urls: List[str] = Field(
        default_factory=list,
        description="Exact post URL(s) where this person commented (Post-to-Commenter Traceability)"
    )
    sample_comment: str = Field(
        default="",
        description="A short snippet of what they commented on the post"
    )
    all_comments: List[str] = Field(
        default_factory=list,
        description="All public comments written by this person across the discovered posts"
    )


# ==========================================
# STAGE 6: Complete Pipeline Response
# ==========================================
class DiscoveryResponse(BaseModel):
    """Full end-to-end output returned by the backend and exported to JSON/CSV."""
    phrase: str
    data_source: str
    posts: List[LinkedInPost]
    total_unique_commenters: int
    ranked_commenters: List[RankedCommenter]
