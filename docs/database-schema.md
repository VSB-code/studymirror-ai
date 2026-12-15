# Database Schema

The backend uses SQLAlchemy 2 async models with PostgreSQL and the pgvector extension. IDs are integer primary keys. Apply schema changes with `alembic upgrade head` from the `backend/` directory. Application startup does not mutate the database schema.

## Tables

- `users` stores account names, normalized unique email addresses, bcrypt password hashes, preferred session length, daily study hours, and explanation style.
- `documents`, `topics`, and `chunks` store uploaded-document metadata, extracted topics, page-based content, and nullable embeddings (`vector(768)`). Deleting a document cascades to its topics and chunks.
- `conversations` and `messages` store document-scoped study sessions, message content, and optional citation JSON.
- `quizzes`, `questions`, `quiz_attempts`, and `answers` store generated quizzes and student results.
- `learning_progress` tracks per-user topic accuracy and weakness state. A unique constraint prevents duplicate rows for a user and topic.
- `revision_plans` and `revision_plan_items` store exam schedules, study durations, priorities, focus chunk IDs, and completion state.

## Indexes

- `ix_chunks_embedding_hnsw` uses HNSW with cosine distance for vector retrieval.
- `ix_chunks_content_gin` indexes English full-text search over chunk content.

The initial Alembic revision creates a fresh schema or adopts the earlier `create_all` schema by adding the new preference fields and constraints. It is intentionally irreversible because it may be applied to a database with existing student data. Future schema changes should use new, explicit revisions.
