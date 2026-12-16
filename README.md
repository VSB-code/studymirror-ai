# StudyMirror AI

StudyMirror AI is a learning platform project with a Next.js frontend and a FastAPI backend. This repository includes the backend foundation for PostgreSQL/pgvector, authentication, document and learning data models, and API scaffolding.

## Backend setup

Start the local PostgreSQL 16 database with pgvector from the repository root:

```powershell
docker compose up -d db
```

Create the backend environment and install its dependencies:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

On macOS or Linux, activate the environment with `source .venv/bin/activate` and create `.env` with `cp .env.example .env` only when it does not already exist.

For the local Compose database, set `DATABASE_URL` in `backend/.env` to:

```env
DATABASE_URL=postgresql+asyncpg://postgres:password@localhost:5432/studymirror
```

Keep any existing `.env` values you rely on and point `DATABASE_URL` at the database you intend to use. Set `JWT_SECRET` to a private random value before deployment. Gemini is the default generation and embedding provider. You can add `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `MISTRAL_API_KEY`, `GROQ_API_KEY`, and `OPENROUTER_API_KEY` to enable generation fallbacks; leave unused keys blank. Provider keys stay in the backend environment. If a configured fallback is used, the retrieved PDF excerpts and question are sent to that provider too. Embedding vectors are tagged with a profile made from the model, dimensions, and `EMBEDDING_PROFILE_VERSION`; stale or unversioned vectors are excluded from vector search until reindexed.

The generation provider order is controlled by `AI_PRIMARY_PROVIDER` and the comma-separated `AI_FALLBACK_PROVIDERS`. `AI_PROVIDER_TIMEOUT_SECONDS`, `AI_ORCHESTRATION_TIMEOUT_SECONDS`, `LLM_TIMEOUT_SECONDS`, and `LLM_MAX_ATTEMPTS` bound retries and failover. Chat responses include the provider, model, and token counts when available.

Topic weakness classification is controlled by `WEAKNESS_ACCURACY_THRESHOLD` (default `60`) and `WEAKNESS_MIN_ATTEMPTS` (default `2`). Topics with no answers are `untested`; topics below the attempt minimum are `needs_review` and are excluded from weak-topic drills.

Apply the versioned schema before starting the API or seeding demo data:

```powershell
alembic upgrade head
python -m app.scripts.seed_demo
```

After upgrading a database that already contains document chunks, rebuild its unversioned vectors with `python -m app.scripts.reindex_embeddings`. This explicitly calls the configured Gemini embedding model and consumes embedding quota. It updates vectors in batches without deleting documents or chunks. Increment `EMBEDDING_PROFILE_VERSION` if the embedding input formatting changes.

Alembic uses the async PostgreSQL URL from `backend/.env`, creates the `vector` extension, and adopts databases created by the earlier `create_all` bootstrap. The initial baseline migration is intentionally irreversible because it may be stamped onto a database that already contains student data. Do not run the demo seed against a database containing data you need to preserve; it adds the demo account and sample course material.

Run the API from the `backend` directory:

```powershell
python -m uvicorn app.main:app --reload
```

The API is available at `http://localhost:8000`; interactive documentation is at `http://localhost:8000/docs`.

## Implemented backend routes

- `GET /health`: service health response.
- `GET /health/ready`: database, pgvector, Gemini embedding-key, and configured generation-provider status; it reports provider names only, never credentials.
- `POST /api/v1/auth/register`: create an account and return a bearer token.
- `POST /api/v1/auth/login`: authenticate and return a bearer token.
- `GET /api/v1/auth/me` and `PATCH /api/v1/auth/me/preferences`: read and update study pace, daily hours, and explanation style.
- `POST /api/v1/documents/upload`: accept a PDF up to 25 MB and queue indexing.
- `GET /api/v1/documents`: list the signed-in user's documents.
- `GET /api/v1/documents/{id}` and `/topics`: retrieve document status and extracted topics.
- `DELETE /api/v1/documents/{id}`: delete a document and its dependent data.
- `POST /api/v1/chat/ask`: ask a question about a ready document and receive grounded citations.
- `GET /api/v1/chat/history/{document_id}`: retrieve the latest conversation for that document.
- `/api/v1/quiz/*`: generate, take, and review quizzes; set `weak_only=true` on quiz generation to drill only topics meeting the configured weakness threshold.
- `GET /api/v1/analytics/weaknesses`: view topic statuses, tested-topic mastery, and topic coverage.
- `GET /api/v1/analytics/activity/weekly`: view real quiz attempts, average score, and daily counts for the past seven UTC dates.
- `/api/v1/revision/sprint*`: build and track a personalized revision schedule.

Submitting a quiz updates mastery and, when a current sprint exists for that PDF, automatically creates a new latest schedule using the updated weak topics and the student’s current study preferences.

The API no longer creates tables on startup. Run `alembic upgrade head` whenever installing or updating the backend schema.

For backend tests, run `python -m pip install -r requirements-dev.txt` and then `python -m pytest` from `backend`. For frontend checks, run `npm.cmd run build` and `npm.cmd run lint` from `frontend` in PowerShell.

## Deployment

The root `render.yaml` defines the FastAPI service. Connect this repository to Render as a Blueprint and provide `DATABASE_URL`, `GEMINI_API_KEY`, and `CORS_ORIGINS` when prompted. Add any fallback provider keys in the Render backend environment if you want those fallbacks active. The build applies Alembic migrations before the service starts; `JWT_SECRET` is generated by Render. Set `CORS_ORIGINS` to the exact deployed frontend origin.

The optional `python -m app.scripts.seed_demo` script creates a separate sample workspace with preset notes, quiz answers, and progress. Use it only with a disposable demo database; it is not a substitute for a real upload-to-quiz demonstration. For a real workflow demo, create an account and upload a text-selectable 6–10 page DBMS or Computer Networks PDF through the application.

For Vercel, import the repository with the project root set to `frontend`. Next.js is detected automatically. Set `NEXT_PUBLIC_API_URL` to the Render API URL ending in `/api/v1`, then deploy. Once Vercel gives the frontend its public URL, set that origin in the Render `CORS_ORIGINS` value and redeploy the API.

Keep `.env` files and deployment secrets out of commits. The checked-in `backend/.env.example` contains placeholders only.

PDF extraction currently requires selectable text. Scanned PDFs need OCR before they can be indexed. Upload processing uses an in-process background task, so queued work is lost if the backend process stops before the task finishes.

## Frontend setup

```powershell
cd frontend
npm install
npm run dev
```

The frontend runs at `http://localhost:3000`.

If needed, create `frontend/.env.local` from `frontend/.env.example` and point `NEXT_PUBLIC_API_URL` at the backend API.

## Project structure

- `backend/`: FastAPI app, SQLAlchemy models, database setup, and API routes.
- `frontend/`: Next.js application.
- `storage/`: local file storage area.
- `docs/`: architecture, API, and database notes.
