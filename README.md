# StudyMirror AI

**A closed-loop diagnostic study platform that turns dense lecture PDFs into verified page-cited answers, weak-topic diagnostics, and an automatically adapting Exam Sprint.**

[![Live App](https://img.shields.io/badge/App-Live%20Demo-blue)]([YOUR_VERCEL_URL])
[![API Docs](https://img.shields.io/badge/FastAPI-OpenAPI%20Docs-009688)](http://localhost:8000/docs)

---

## Why StudyMirror AI?

Students preparing for exams rarely lack notes—they suffer from the *illusion of competence*. Re-reading lecture PDFs hides which concepts fail under exam pressure, while standard "chat with PDF" tools answer one-off doubts without tracking mastery or guiding what to revise next.

**StudyMirror AI** connects course material, grounded Q&A, diagnostics, and revision planning into one continuous **Diagnostic Study Loop**:

1. **Upload PDFs & Topic Clustering** — Upload text-based course PDFs (up to 25 MB) for automatic chunking, versioned `pgvector` embeddings, and syllabus topic extraction.
2. **Grounded Chat (`AI Buddy`)** — Ask syllabus doubts with Hybrid Reciprocal Rank Fusion (RRF) retrieval and verified `(Page X)` citations. Switch between **Learn**, **Solve**, **Real-Life**, and **Test** modes, toggle **Simplify**, or switch languages.
3. **Diagnostic Quiz & Weakness Detection** — Generate PDF-grounded MCQs, track mastery across topics, automatically flag weak topics scoring below the configured threshold (default `<60%`), and launch **Drill weak topics only** sessions.
4. **Adaptive Exam Sprint** — Build a personalized day-by-day revision schedule targeting weak topics and source pages first. Submitting a new quiz updates mastery and automatically regenerates the latest sprint for that PDF using your updated weak topics and study preferences.

---

## Built for Diverse Learners

Every screen includes persistent accessibility and focus controls:

- **Dyslexic-friendly typography** toggle
- **Adjustable text scaling** (`A-` / `100%` / `A+`)
- **Light, Dark, and High-Contrast themes**
- **Focus mode** (distraction-free view) and **study timer**
- **Simplify** toggle and **language switcher** inside Grounded Chat

---

## System Architecture

```text
[Next.js Frontend (Vercel / localhost:3000)]
       │  REST + JWT Bearer Auth
       ▼
[FastAPI Async Backend (Render / localhost:8000)]
  ├── Document Pipeline  ──► PDF Text Extraction + Topic Clustering + Versioned Embeddings
  ├── Hybrid RAG Chat    ──► PostgreSQL/pgvector Search + Verified (Page X) Citations
  ├── Diagnostic Engine  ──► Quiz Generation + Topic Classification (untested / needs_review / weak)
  ├── Revision Engine    ──► Preference-Aware Exam Sprint (auto-updates on quiz submit)
  └── AI Provider Router ──► Gemini (Default) ──► Configurable Fallbacks (Groq, OpenRouter, OpenAI, Anthropic, Mistral)
```

### Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | Next.js, React, TypeScript, accessible Light / Dark / High-Contrast UI |
| **Backend** | Python 3.12, FastAPI, Async SQLAlchemy (`asyncpg`), Alembic |
| **Database & Search** | PostgreSQL 16 + `pgvector`, Hybrid RRF retrieval, profile-versioned vectors |
| **Auth & Security** | Bearer JWT (`PyJWT`), password hashing (`bcrypt`), explicit `CORS_ORIGINS` |
| **AI & Failover** | Google Gemini (default generation + embeddings); optional fallbacks via Groq, OpenRouter, OpenAI, Anthropic, Mistral |
| **Testing & Deploy** | `pytest`, Docker Compose (local DB), Render Blueprint (`render.yaml`), Vercel |

---

## Screenshots

| Study Command Center | Grounded Chat |
| :---: | :---: |
| ![Dashboard](docs/screenshots/dashboard.png) | ![Grounded Chat](docs/screenshots/grounded-chat.png) |

| Diagnostic Quiz & Weaknesses | Exam Sprint & Accessibility |
| :---: | :---: |
| ![Diagnostic Quiz](docs/screenshots/diagnostic-quiz.png) | ![Exam Sprint](docs/screenshots/exam-sprint.png) |

---

## Local Setup

### 1. Start PostgreSQL 16 with `pgvector`

From the repository root:

```powershell
docker compose up -d db
```

### 2. Backend Setup

Create a virtual environment, install dependencies, and initialize `backend/.env`:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

> **macOS / Linux:** Activate with `source .venv/bin/activate` and create `.env` with `cp .env.example .env` only if it does not already exist.

Set `DATABASE_URL` in `backend/.env` for the local Compose database (keep any existing values you rely on and set `JWT_SECRET` to a private random value before deployment):

```env
DATABASE_URL=postgresql+asyncpg://postgres:password@localhost:5432/studymirror
```

### 3. Apply Migrations & Run the API

The API does not create tables on startup. Apply the versioned Alembic schema before starting the server or seeding data:

```powershell
alembic upgrade head
python -m uvicorn app.main:app --reload
```

- API Base URL: `http://localhost:8000`
- Interactive OpenAPI Docs: `http://localhost:8000/docs`

> **Optional Demo Seed (Disposable DB Only):** Run `python -m app.scripts.seed_demo` only against a disposable demo database—it adds a sample account, preset notes, quiz answers, and progress. Do not run it against a database with data you need to preserve. For a live workflow demo, register an account and upload a text-selectable 6–10 page DBMS or Computer Networks PDF directly through the UI.

### 4. Frontend Setup

```powershell
cd frontend
npm install
npm run dev
```

- Frontend URL: `http://localhost:3000`
- If needed, create `frontend/.env.local` from `frontend/.env.example` and set `NEXT_PUBLIC_API_URL` (e.g., `http://localhost:8000/api/v1`).

---

## Configuration & Engineering Notes

### AI Providers, Fallbacks & Timeouts
- **Default provider:** Gemini handles both generation and embeddings by default.
- **Gemini request settings:** `google-genai` is pinned to the locally verified `2.34.0`; `GEMINI_API_VERSION` defaults to `v1beta`; chat, fast, and embedding model IDs are configurable with `GEMINI_CHAT_MODEL`, `GEMINI_FAST_MODEL`, and `GEMINI_EMBED_MODEL`. The backend logs the selected IDs and installed SDK version without logging credentials.
- **Failover providers:** Add `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `MISTRAL_API_KEY` in `backend/.env` to enable generation fallbacks (leave unused keys blank). Keys remain strictly in the backend environment; when a fallback is invoked, the retrieved PDF excerpts and user question are sent to that provider.
- **Routing & limits:** Generation order is controlled by `AI_PRIMARY_PROVIDER` and comma-separated `AI_FALLBACK_PROVIDERS`. Retries and failover are bounded by `AI_PROVIDER_TIMEOUT_SECONDS`, `AI_ORCHESTRATION_TIMEOUT_SECONDS`, `LLM_TIMEOUT_SECONDS`, and `LLM_MAX_ATTEMPTS`. Chat responses include the provider, model, and token counts when available.

### Embedding Profile Versioning & Reindexing
- Embedding vectors are tagged with a profile built from the embedding model, dimensions, and `EMBEDDING_PROFILE_VERSION`. Stale or unversioned vectors are excluded from vector search until reindexed.
- After upgrading an existing database with older chunks—or after incrementing `EMBEDDING_PROFILE_VERSION`—rebuild vectors in batches without deleting documents or chunks:
  ```powershell
  python -m app.scripts.reindex_embeddings
  ```
  *(Explicitly calls the configured Gemini embedding model and consumes embedding quota.)*

### Weakness Classification Rules
- Controlled by `WEAKNESS_ACCURACY_THRESHOLD` (default `60`) and `WEAKNESS_MIN_ATTEMPTS` (default `2`).
- Topics with zero answers are marked `untested`; topics below `WEAKNESS_MIN_ATTEMPTS` are marked `needs_review` and excluded from weak-topic drills.

### Alembic Migration Notes
- Alembic reads the async PostgreSQL URL from `backend/.env`, enables the `vector` extension, and adopts databases originally created with `create_all`.
- The initial baseline migration is intentionally irreversible because it may be stamped onto databases that already hold student data.

---

## Implemented Backend Routes

| Endpoint | Purpose |
| :--- | :--- |
| `GET /health` | Basic service liveness response |
| `GET /health/ready` | Readiness check for PostgreSQL, `pgvector`, Gemini embedding key, and configured generation providers (provider names only; never credentials) |
| `POST /api/v1/auth/register` | Create a student account and return a bearer token |
| `POST /api/v1/auth/login` | Authenticate and return a bearer token |
| `GET /api/v1/auth/me` & `PATCH /api/v1/auth/me/preferences` | Read and update study pace, daily hours, and explanation style |
| `POST /api/v1/documents/upload` | Upload a PDF (up to 25 MB) and queue indexing |
| `GET /api/v1/documents` | List the signed-in user's documents |
| `GET /api/v1/documents/{id}` & `/topics` | Retrieve document status and extracted topics |
| `DELETE /api/v1/documents/{id}` | Delete a document and its dependent data |
| `POST /api/v1/chat/ask` | Ask a question on a ready document and receive grounded citations |
| `GET /api/v1/chat/history/{document_id}` | Retrieve the latest conversation for that document |
| `/api/v1/quiz/*` | Generate, take, and review quizzes (`weak_only=true` drills only topics meeting the weakness threshold) |
| `GET /api/v1/analytics/weaknesses` | View topic statuses, tested-topic mastery, and topic coverage |
| `GET /api/v1/analytics/activity/weekly` | View quiz attempts, average score, and daily counts over the past 7 UTC dates |
| `/api/v1/revision/sprint*` | Build, retrieve, and track a personalized revision schedule |

---

## Testing & Verification

**Backend tests (`backend/`):**
```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

**Frontend build & lint (`frontend/` in PowerShell):**
```powershell
npm.cmd run build
npm.cmd run lint
```

---

## Deployment (Render + Vercel)

1. **Backend on Render:** Connect the repository as a Blueprint using the root `render.yaml`. Provide `DATABASE_URL`, `GEMINI_API_KEY`, `CORS_ORIGINS`, and any optional fallback provider keys when prompted. Render generates `JWT_SECRET` automatically and runs `alembic upgrade head` during the build before startup.
2. **Frontend on Vercel:** Import the repository with the project root set to `frontend` (Next.js is auto-detected). Set `NEXT_PUBLIC_API_URL` to your Render API URL ending in `/api/v1` and deploy.
3. **Lock CORS:** Copy the final Vercel origin into Render's `CORS_ORIGINS` environment variable and redeploy the API.
4. **Secrets hygiene:** Keep `.env` files and live keys out of commits. The checked-in `backend/.env.example` contains placeholders only.

---

## Known Limitations

- **Text-selectable PDFs only:** Scanned or image-only PDFs require OCR before indexing.
- **In-process upload queue:** Document indexing runs in an in-process background task, so queued jobs are lost if the backend process restarts before completion.

---

## Project Structure

- `backend/` — FastAPI application, SQLAlchemy models, Alembic migrations, AI router, and API routes.
- `frontend/` — Next.js web application and accessibility controls.
- `storage/` — Local uploaded file storage area.
- `docs/` — Architecture, API, database notes, and README screenshots.
