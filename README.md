# EDXSO LinkedIn School Influencer Discovery Tool

An AI-powered application that starts from a search topic phrase (e.g. `"K12 B2B Sales"`), discovers 5 recent LinkedIn posts, extracts and deduplicates everyone who commented on them, and ranks those commenters by relevance to EDXSO's school-ecosystem outreach using **Vector Embeddings + LLM Classification**.

> **Live App:** [linked-in-school-discovery.vercel.app](https://linked-in-school-discovery.vercel.app/)  
> **Demo Video:** [Watch Walkthrough on Google Drive](https://drive.google.com/file/d/1I3RGry4Bn62ZfSLEpSgc6vJ9YrsRnnwF/view?usp=sharing)

---

## 6-Stage Workflow

1. **Phrase Input** — Enter any topic phrase via Web UI or CLI (or supply LinkedIn post URLs directly).
2. **Post Discovery** (`backend/post_finder.py`) — Finds 5 recent public LinkedIn posts via Serper Google Search API (`site:linkedin.com/posts`) with URL-decoded activity timestamps.
3. **Commenter Extraction & Deduplication** (`backend/commenter_extractor.py`) — Extracts public commenters across all 5 posts via Apify's compliant no-cookie actor (`harvestapi~linkedin-post-comments`), deduplicates people across posts, preserves post-to-commenter traceability, and redacts personal emails/phones.
4. **AI Analysis** (`backend/ai_ranker.py`) — Evaluates professional context, refines Role/Organisation/Location, and assigns School-Ecosystem Indicators (`School Consultant`, `Former Principal`, `School Director / Owner`, `Trustee`, `Edu-Entrepreneur`, `Multi-School Network`).
5. **Hybrid Ranking** (`backend/ai_ranker.py`) — Scores every commenter using:
   - **40%** Vector Embedding Cosine Similarity (`gemini-embedding-001` or pure-Python 4-gram TF-IDF)
   - **50%** LLM Context Classification (`openai/gpt-oss-120b` via Groq or `gemini-2.5-flash`)
   - **10%** Engagement Quality Bonus (multi-post engagement & thoughtful comments)
6. **Results & Export** (`backend/main.py`, `backend/cli.py`, `frontend/`) — Interactive React + Tailwind dashboard + 1-click **CSV & JSON** export with full post-to-commenter traceability.

---

## Project Structure

```text
├── backend/
│   ├── schemas.py               # Pydantic data models for all 6 stages
│   ├── post_finder.py           # Stage 2: Phrase -> 5 LinkedIn posts
│   ├── commenter_extractor.py   # Stage 3: Posts -> Unique commenters + PII redaction
│   ├── ai_ranker.py             # Stage 4 & 5: Embeddings + LLM hybrid ranking
│   ├── main.py                  # FastAPI server (/api/discover, /api/export/csv)
│   ├── cli.py                   # Terminal CLI runner + JSON/CSV exporter
│   ├── sample_data.json         # Clearly-labelled offline demo dataset
│   ├── requirements.txt
│   └── .env.example
├── frontend/                    # React + Vite + Tailwind CSS dashboard
├── TECHNICAL_NOTE.md            # Architecture, data compliance, ranking logic & limitations
└── README.md
```

---

## Local Setup

### 1. Backend Setup (Python 3.9+)

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env` and add your keys:
- `SERPER_API_KEY` (free at [serper.dev](https://serper.dev))
- `APIFY_API_TOKEN` (free at [console.apify.com](https://console.apify.com/settings/integrations))
- `GROQ_API_KEY` (free at [console.groq.com/keys](https://console.groq.com/keys)) *or* `GEMINI_API_KEY` (`AIza...` from Google AI Studio)

Start the FastAPI backend:
```bash
./venv/bin/uvicorn main:app --reload --port 8000
```

### 2. Frontend Setup (Node.js 18+)

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** in your browser.

---

## CLI Usage

Run the full live pipeline from the terminal and save CSV/JSON to `exports/`:
```bash
./backend/venv/bin/python backend/cli.py "K12 B2B Sales"
```

Run using the clearly-labelled offline demo dataset (no Serper/Apify calls):
```bash
./backend/venv/bin/python backend/cli.py "K12 B2B Sales" --mode demo
```

Run on specific user-supplied LinkedIn post URLs:
```bash
./backend/venv/bin/python backend/cli.py "K12 B2B Sales" --mode manual_urls --urls "https://www.linkedin.com/posts/..."
```
