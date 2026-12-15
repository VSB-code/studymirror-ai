# Phase 5 & 6 Implementation Guide

## Phase 5: Quiz + Weakness Engine + Analytics ✅

### Features Implemented:
- **Quiz Generation**: Gemini-powered MCQ generation with balanced topic sampling
- **Quiz Attempts**: Grading with real-time accuracy tracking per topic
- **Weakness Detection**: Automatic flagging of topics below 60% accuracy
- **Analytics Dashboard**: Complete weakness analytics with topic progress tracking
- **Adaptive Weak-Topic Drill**: `weak_only=true` restricts generated quizzes to currently weak topics
- **Exam Readiness**: tested accuracy is averaged across every topic; untested topics contribute zero

### Key Files:
- `app/schemas/quiz.py` - Quiz schemas (lightweight for Gemini structured output)
- `app/schemas/learning.py` - Analytics and learning progress schemas
- `app/services/quiz_service.py` - Quiz generation and attempt submission
- `app/learning/weakness_engine.py` - Rolling accuracy calculation and weakness flagging
- `app/services/analytics_service.py` - Weakness analytics aggregation
- `app/api/v1/quiz.py` - Quiz endpoints
- `app/api/v1/analytics.py` - Analytics endpoints

### API Endpoints:
```
POST   /api/v1/quiz/generate/{doc_id}      - Generate quiz with 3-10 questions
       ?weak_only=true                     - Restrict quiz to weak topics
GET    /api/v1/quiz/document/{doc_id}      - List all quizzes for document
GET    /api/v1/quiz/{quiz_id}              - Get quiz details
POST   /api/v1/quiz/attempt                - Submit quiz attempt & get graded results
GET    /api/v1/analytics/weaknesses        - Get weakness analytics (all or by document)
```

---

## Phase 6: Exam Sprint Planner ✅

### Features Implemented:
- **Sprint Plan Generation**: Creates day-by-day revision schedule prioritizing weak topics
- **Smart Scheduling**: Preference-based 25, 30, or 45-minute slots with spaced repetition
- **Focus Chunks**: Each slot includes specific chunk IDs and page numbers
- **Progress Tracking**: Toggle completion status for individual study items
- **Personalized Sessions**: Profile session length and daily study time control the plan

### Key Files:
- `app/learning/revision_planner.py` - Sprint plan generation algorithm
- `app/services/revision_service.py` - Sprint CRUD operations
- `app/api/v1/revision.py` - Revision/sprint endpoints

### API Endpoints:
```
POST   /api/v1/revision/sprint             - Generate new sprint plan
GET    /api/v1/revision/sprint/{doc_id}    - Get latest sprint plan for document
PATCH  /api/v1/revision/items/{item_id}/toggle - Toggle item completion
```

---

## Demo Seed Script 🌱

### Quick Start:
```bash
cd backend
python -m app.scripts.seed_demo
```

Run `alembic upgrade head` first. Use this seed only on a development or demo database.

### What It Creates:
- **Demo User**: `demo@studymirror.ai` / `DemoPass123!`
- **Document**: "CS301 DBMS Lecture Notes" (56 pages, fully indexed)
- **Topics**: 4 topics with real 768-dim embeddings
  - Normalization & Functional Dependencies
  - Transactions & ACID Properties
  - B+ Tree Indexing
  - SQL Joins & Query Optimization
- **Chunks**: 7 chunks with real embeddings (Hybrid RAG ready)
- **Chat History**: 1 conversation with grounded Q&A
- **Quiz**: Pre-graded diagnostic quiz with:
  - Normalization: 33.3% accuracy (WEAK)
  - Transactions: 50.0% accuracy (WEAK)
  - B+ Tree: 100.0% accuracy (STRONG)
  - SQL Joins: Untested
- **Sprint Plan**: Auto-generated 3-day exam prep schedule

---

## Verification Checklist ✅

### 1. Seed Demo Data:
```bash
cd backend
alembic upgrade head
source .venv/bin/activate  # or venv\Scripts\activate on Windows
python -m app.scripts.seed_demo
```

Expected output:
```
Seeded demo account successfully! Login: demo@studymirror.ai / DemoPass123!
```

### 2. Start Backend:
```bash
uvicorn app.main:app --reload
```

### 3. Test in Swagger UI (`http://localhost:8000/docs`):

#### Login & Authorize:
1. POST `/api/v1/auth/login`
   - Body: `{"email": "demo@studymirror.ai", "password": "DemoPass123!"}`
2. Click "Authorize" button (top right)
3. Paste the JWT token from login response

#### Verify Analytics:
1. GET `/api/v1/analytics/weaknesses`
   - Should show 4 topics:
     - Normalization (33.3%, weak)
     - Transactions (50.0%, weak)
     - B+ Tree (100.0%, strong)
     - SQL Joins (0.0%, untested)

#### Verify Sprint Plan:
1. GET `/api/v1/documents` (get the document ID)
2. GET `/api/v1/revision/sprint/{doc_id}`
   - Should show 3-day plan
   - Day 1 starts with weak topics (Normalization, Transactions)
   - Each item shows `focus_pages` and `focus_chunk_ids`

#### Test Live Quiz Generation:
1. POST `/api/v1/quiz/generate/{doc_id}?num_questions=5`
2. POST `/api/v1/quiz/attempt`
   - Body:
   ```json
   {
     "quiz_id": <quiz_id>,
     "answers": [
       {"question_id": 1, "selected_answer": "A"},
       {"question_id": 2, "selected_answer": "B"},
       ...
     ]
   }
   ```
3. Verify response includes:
   - `graded_questions` with explanations
   - `weak_topics` automatically identified
   - Updated accuracy scores

#### Test Live Chat (Phase 4 Hybrid RAG):
1. GET `/api/v1/chat/document/{doc_id}` (get conversation ID)
2. POST `/api/v1/chat/{conversation_id}/message`
   - Body: `{"content": "Explain the ACID properties"}`
3. Verify response includes:
   - Grounded answer with page citations
   - `citations` array with chunk snippets

---

## Design Highlights 🎯

### 1. Lightweight Gemini Schemas:
- No `min_length`/`max_length` constraints to avoid schema-size errors
- Validation done in Python after generation
- Faster structured output from Gemini

### 2. ORM-Consistent Progress Updates:
- Load and mutate `LearningProgress` rows within transaction
- No raw SQL `on_conflict_do_update()` to avoid stale state
- Prevents identity-map conflicts

### 3. Balanced Chunk Sampling:
- Round-robin selection across topics
- Every quiz diagnoses multiple topics (not just page 1)
- Improves weakness detection accuracy

### 4. Sprint Plan Algorithm:
- **Pass 1**: All weak topics immediately (Day 1)
- **Pass 2**: Unseen + strong topics (syllabus coverage)
- **Pass 3+**: Spaced repetition (favoring weak topics)
- Result: Efficient exam prep with prioritized reinforcement

---

## Troubleshooting 🔧

### "Demo user already exists":
The seed script is idempotent. If user exists, it skips seeding.
To re-seed:
```sql
-- Connect to PostgreSQL
DELETE FROM users WHERE email = 'demo@studymirror.ai';
```

### "Document is not ready for quizzing":
Ensure document status is "ready" (not "processing" or "failed")

### Empty quiz questions:
Check Gemini API key in `.env` file:
```
GEMINI_API_KEY=your_key_here
```

### No sprint plan found:
Generate one first:
```
POST /api/v1/revision/sprint
{
  "document_id": 1,
  "exam_date": "2026-12-18",
  "daily_hours": 2.0
}
```

---

## Current Project Status

The dashboard, quiz flow, weakness analytics, settings, and sprint planner are integrated in the Next.js frontend. Quiz submission refreshes the current sprint when one exists. Apply `alembic upgrade head` before starting the backend; then seed and verify against a development database. Production deployment still requires connecting the repository and configuring Render and Vercel environment variables.

---

## Success Metrics 📊

✅ **Phase 5 Complete:**
- Quiz generation with Gemini structured output
- Real-time weakness detection (<60% threshold)
- Rolling accuracy per topic
- Complete analytics API

✅ **Phase 6 Complete:**
- Intelligent sprint plan generation
- Spaced repetition scheduling
- Focus chunk/page recommendations
- Progress tracking

✅ **Demo Ready:**
- Idempotent seed script (run after migrations)
- Judge-ready account with realistic data
- Live Hybrid RAG with real embeddings
- Complete end-to-end flow testable in Swagger
