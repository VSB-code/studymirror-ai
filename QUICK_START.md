# StudyMirror-AI - Quick Start Guide 🚀

## Prerequisites

- Python 3.11+
- PostgreSQL 15+
- Node.js 18+ (for frontend, later)
- Google Gemini API Key

---

## Backend Setup (5 minutes)

### 1. Install Dependencies

```bash
cd backend
python -m venv venv

# Windows
venv\Scripts\activate

# macOS/Linux
source venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure Environment

Create `backend/.env`:

```env
# Database
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/studymirror

# Gemini API
GEMINI_API_KEY=your-gemini-api-key

# JWT
JWT_SECRET=replace-with-a-long-random-secret

# Frontend origin
CORS_ORIGINS=http://localhost:3000
```

### 3. Create Database

```bash
# Start PostgreSQL (varies by OS)
# Then create database:

psql -U postgres
CREATE DATABASE studymirror;
\q
```

### 4. Initialize Database Schema

```bash
# Run the versioned schema migration
alembic upgrade head
```

### 5. Seed Demo Data ⚡

```bash
python -m app.scripts.seed_demo
```

Run this only on a development or demo database, after migrations.

**Expected Output:**
```
Seeded demo account successfully! Login: demo@studymirror.ai / DemoPass123!
```

### 6. Start Backend Server

```bash
uvicorn app.main:app --reload
```

**Server running at:** `http://localhost:8000`  
**Swagger UI:** `http://localhost:8000/docs`

---

## Verify Installation ✅

### Option 1: Automated Verification

```bash
python verify_phase5_6.py
```

This script checks that expected Phase 5/6 files and router registrations exist. It does not connect to the database or verify the live API; use the Swagger steps below for runtime checks.

### Option 2: Manual Testing in Swagger UI

1. **Open Swagger UI**: `http://localhost:8000/docs`

2. **Login**:
   - Endpoint: `POST /api/v1/auth/login`
   - Body:
     ```json
     {
       "email": "demo@studymirror.ai",
       "password": "DemoPass123!"
     }
     ```
   - Copy the `access_token` from response

3. **Authorize**:
   - Click "Authorize" button (top right)
   - Paste token in format: `Bearer <your_token>`
   - Click "Authorize"

4. **Test Key Features**:

   **A. Get Documents**:
   ```
   GET /api/v1/documents
   ```
   Should return 1 document: "CS301 DBMS Lecture Notes"

   **B. Get Weakness Analytics**:
   ```
   GET /api/v1/analytics/weaknesses
   ```
   Should show 4 topics with weaknesses identified

   **C. Get Sprint Plan**:
   ```
   GET /api/v1/revision/sprint/{doc_id}
   ```
   Should show 3-day exam prep plan

   **D. Chat with Document**:
   ```
   GET /api/v1/chat/document/{doc_id}
   POST /api/v1/chat/{conversation_id}/message
   Body: {"content": "What is BCNF?"}
   ```
   Should return grounded answer with citations

   **E. Generate New Quiz**:
   ```
   POST /api/v1/quiz/generate/{doc_id}?num_questions=5
   ```
   Should generate 5 new questions

---

## Demo Account Details 👤

```
Email: demo@studymirror.ai
Password: DemoPass123!
```

### Pre-Loaded Data:
- **1 Document**: CS301 DBMS Lecture Notes (56 pages, fully indexed)
- **4 Topics**: Normalization, Transactions, B+ Trees, SQL Joins
- **7 Chunks**: With real 768-dim embeddings (Hybrid RAG ready)
- **1 Quiz**: Pre-graded showing weak topics
- **1 Chat**: Existing Q&A conversation
- **1 Sprint Plan**: 3-day exam schedule

### Learning Progress:
| Topic | Accuracy | Status |
|-------|----------|--------|
| Normalization & FDs | 33.3% | 🔴 WEAK |
| Transactions & ACID | 50.0% | 🔴 WEAK |
| B+ Tree Indexing | 100.0% | 🟢 STRONG |
| SQL Joins & Optimization | 0.0% | ⚪ UNTESTED |

---

## Available API Endpoints 📡

### Authentication
- `POST /api/v1/auth/register` - Register new user
- `POST /api/v1/auth/login` - Login and get JWT token

### Documents
- `POST /api/v1/documents/upload` - Upload PDF
- `GET /api/v1/documents` - List user's documents
- `GET /api/v1/documents/{id}` - Get document details
- `DELETE /api/v1/documents/{id}` - Delete document

### Chat (RAG)
- `POST /api/v1/chat/document/{id}` - Create conversation
- `GET /api/v1/chat/document/{id}` - List conversations
- `POST /api/v1/chat/{conv_id}/message` - Send message
- `GET /api/v1/chat/{conv_id}/history` - Get chat history

### Quiz
- `POST /api/v1/quiz/generate/{doc_id}` - Generate quiz (3-10 questions)
- `GET /api/v1/quiz/document/{doc_id}` - List quizzes
- `GET /api/v1/quiz/{quiz_id}` - Get quiz details
- `POST /api/v1/quiz/attempt` - Submit & grade attempt

### Analytics
- `GET /api/v1/analytics/weaknesses` - Get weakness analysis

### Revision (Sprint Planner)
- `POST /api/v1/revision/sprint` - Generate sprint plan
- `GET /api/v1/revision/sprint/{doc_id}` - Get latest plan
- `PATCH /api/v1/revision/items/{item_id}/toggle` - Toggle completion

---

## Troubleshooting 🔧

### Database Connection Error
```bash
# Check PostgreSQL is running
# Windows: Check Services
# macOS: brew services list
# Linux: systemctl status postgresql

# Verify DATABASE_URL in .env matches your setup
```

### Gemini API Error
```bash
# Verify API key in .env:
GEMINI_API_KEY=AIza...

# Test API key:
curl -H "Content-Type: application/json" \
  -d '{"contents":[{"parts":[{"text":"Hello"}]}]}' \
  "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash-exp:generateContent?key=YOUR_KEY"
```

### "Demo user already exists"
```bash
# The seed script is idempotent. To re-seed:
psql -U postgres -d studymirror -c "DELETE FROM users WHERE email = 'demo@studymirror.ai';"
python -m app.scripts.seed_demo
```

### Import Errors
```bash
# Ensure virtual environment is activated:
# Windows
venv\Scripts\activate

# macOS/Linux
source venv/bin/activate

# Reinstall dependencies if needed:
pip install -r requirements.txt
```

### Port 8000 Already in Use
```bash
# Kill existing process (Windows):
netstat -ano | findstr :8000
taskkill /PID <process_id> /F

# Or use different port:
uvicorn app.main:app --reload --port 8001
```

---

## Development Workflow 💻

### 1. Make Changes
Edit files in `backend/app/`

### 2. Test Locally
```bash
# Run verification
python verify_phase5_6.py

# Start server with auto-reload
uvicorn app.main:app --reload
```

### 3. Test in Swagger
Navigate to `http://localhost:8000/docs`

### 4. Add Database Migration (if schema changed)
```bash
alembic revision --autogenerate -m "Description"
alembic upgrade head
```

---

## Production Deployment 🚀

### Environment Variables
Set these values in the backend deployment environment:
```env
DATABASE_URL=postgresql+asyncpg://prod_user:secure_pass@prod_host:5432/studymirror
JWT_SECRET=replace-with-a-long-random-secret
CORS_ORIGINS=https://your-frontend-domain.example
GEMINI_API_KEY=your-gemini-api-key
```

The root `render.yaml` configures the FastAPI service and applies migrations during its build. For Vercel, use `frontend/` as the project root and set `NEXT_PUBLIC_API_URL` to the deployed API URL plus `/api/v1`. See the Deployment section in `README.md` for the full order.

### Security Checklist
- [ ] Change default JWT secret
- [ ] Use strong database password
- [ ] Enable HTTPS
- [ ] Set up CORS properly
- [ ] Rate limit API endpoints
- [ ] Enable request logging
- [ ] Set up monitoring

---

## Next Steps 📚

### Backend Complete ✅
- [x] Authentication & Authorization
- [x] Document Upload & Processing
- [x] RAG Chat with Citations
- [x] Quiz Generation & Grading
- [x] Weakness Detection
- [x] Sprint Planner

### Frontend (Next Phase)
- [ ] Build Next.js UI
- [ ] Connect to backend APIs
- [ ] Implement real-time updates
- [ ] Add charts & visualizations
- [ ] Mobile responsive design

### Documentation
- [x] API documentation (Swagger)
- [x] Quick start guide
- [x] Phase 5 & 6 README
- [ ] Architecture diagrams
- [ ] Database schema docs

---

## Support & Resources 📖

- **Swagger UI**: `http://localhost:8000/docs`
- **Phase 5 & 6 Details**: `backend/PHASE5_6_README.md`
- **Complete Implementation**: `PHASE5_6_COMPLETE.md`
- **Verification Script**: `backend/verify_phase5_6.py`

---

## Success! 🎉

If you can:
1. ✅ Login as `demo@studymirror.ai`
2. ✅ See weakness analytics showing 2 weak topics
3. ✅ View 3-day sprint plan
4. ✅ Generate new quiz questions
5. ✅ Chat with document and get citations

**You're all set! The backend is fully functional.** 🚀

---

**Happy coding!** If you encounter any issues, check the troubleshooting section or review the detailed docs in `backend/PHASE5_6_README.md`.
