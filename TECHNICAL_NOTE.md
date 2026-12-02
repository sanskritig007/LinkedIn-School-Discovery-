# Technical Note: EDXSO LinkedIn School Influencer Discovery Tool

## 1. Architecture Overview

The application is built as a modular, 6-stage pipeline with a FastAPI backend (`backend/`) and a React + Tailwind CSS frontend (`frontend/`):

```text
[1. Phrase Input] ("K12 B2B Sales")
        │
        ▼
[2. Post Discovery] (post_finder.py -> Serper Google Search API)
        │  Returns 5 public LinkedIn post URLs + author + decoded date + snippet
        ▼
[3. Commenter Extraction] (commenter_extractor.py -> Apify No-Cookie Actor)
        │  Extracts public commenters, deduplicates by profile URL, redacts PII
        ▼
[4. AI Analysis] (ai_ranker.py -> LLM Context Classification)
        │  Extracts Role, Org, Location, School-Ecosystem Indicators & Explanation
        ▼
[5. Hybrid Ranking] (ai_ranker.py -> 40% Embeddings + 50% LLM + 10% Engagement)
        │  Sorts profiles from highest to lowest EDXSO outreach relevance
        ▼
[6. Results & Export] (main.py / cli.py / React UI -> CSV & JSON with Traceability)
```

---

## 2. Data Retrieval Approach & Compliance

LinkedIn does **not** provide a free public API for phrase-based post search or comment extraction. To strictly respect LinkedIn's terms and the assignment's no-scraping/no-auth-bypass constraints:

1. **Post Discovery (`Serper.dev`):** Queries Google Search (`site:linkedin.com/posts "<phrase>"`) to lawfully index 5 public LinkedIn posts without logging in or automating a browser. Post dates are decoded directly from LinkedIn's 64-bit `activity-<id>` timestamp (`activity_id >> 22`).
2. **Commenter Extraction (`Apify` No-Cookie Actor):** Uses `harvestapi~linkedin-post-comments`, a compliant third-party data provider that reads **public ("Anyone")** post comments without requiring user cookies, credentials, or CAPTCHA bypassing.
3. **Alternative Compliant Modes:**
   - **`manual_urls` mode:** Allows users to supply up to 5 LinkedIn post URLs directly.
   - **`demo` mode:** Uses a clearly-labelled offline snapshot (`backend/sample_data.json`) derived from real public `"K12 B2B Sales"` posts so evaluators can test the AI pipeline without external API credits.
4. **Privacy & Data Minimization:** `redact_personal_pii()` strips any personal email addresses or phone numbers from public comments/headlines before AI processing or export. Only outreach-relevant professional fields (name, LinkedIn URL, role, org, location, and post traceability) are retained.

---

## 3. AI/ML Method & Ranking Logic

Exact keyword matching fails on LinkedIn (e.g., someone writing *"K-8 curriculum partnerships across 40 schools"* never uses the word *"Principal"*, while an unrelated *"Supply Chain Analyst"* might comment `"Interested"`). We use a **Hybrid Scoring Formula**:

$$\text{Relevance Score} = (0.40 \times \text{Embedding Score}) + (0.50 \times \text{LLM Score}) + (0.10 \times \text{Engagement Score})$$

- **Semantic Vector Embeddings (40%):** Compares each commenter's profile + comment vector against EDXSO's `IDEAL_TARGET_PERSONA` vector using Cosine Similarity. Supports `gemini-embedding-001` (when an AI Studio key is configured) or a zero-dependency pure-Python 4-gram TF-IDF vectorizer.
- **LLM Context Classification (50%):** Uses `openai/gpt-oss-120b` via Groq (with automatic `openai/gpt-oss-20b` fallback & 429 rate-limit handling) or `gemini-2.5-flash` to evaluate genuine school-ecosystem fit, assign `school_ecosystem_indicators`, and generate a 1–2 sentence explanation.
- **Engagement Bonus (10%):** Rewards commenters who engaged across multiple posts out of the 5 or left substantive comments rather than generic `"Interested"` / `"#cfbr"` replies.

---

## 4. Limitations & Path to Production

- **Public Posts Only:** Compliant no-cookie providers cannot read comments on posts restricted to *"Connections Only"* (returns 0 comments).
- **Google Search Indexing Delay:** Very recent posts (posted minutes ago) may not yet appear in Google's search index.
- **Path to Production:** In a production deployment for EDXSO, post discovery and commenter retrieval would connect to a licensed LinkedIn Marketing/Community Management partner API (or an enterprise data provider like Proxycurl/BrightData with a DPA), store leads in PostgreSQL with consent/retention timestamps (GDPR/DPDP compliant), and run extraction asynchronously via Celery/Redis workers.
