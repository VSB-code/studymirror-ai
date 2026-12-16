-- Fresh-database reference schema for StudyMirror-AI.
-- Keep this aligned with app/models and the final Alembic schema.
-- For normal setup and upgrades, use `alembic upgrade head` instead of running
-- this file. EMBEDDING_DIM is currently 768 in app/core/config.py.

BEGIN;

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(255) NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    preferred_session_minutes INTEGER NOT NULL DEFAULT 30,
    default_daily_hours FLOAT NOT NULL DEFAULT 2.0,
    explanation_style VARCHAR(20) NOT NULL DEFAULT 'standard',
    created_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT ck_users_preferred_session_minutes
        CHECK (preferred_session_minutes IN (25, 30, 45)),
    CONSTRAINT ck_users_default_daily_hours
        CHECK (default_daily_hours >= 0.5 AND default_daily_hours <= 12.0),
    CONSTRAINT ck_users_explanation_style
        CHECK (explanation_style IN ('standard', 'simplified'))
);

CREATE TABLE documents (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    filename VARCHAR(255) NOT NULL,
    page_count INTEGER NOT NULL,
    chunk_count INTEGER NOT NULL,
    status VARCHAR(32) NOT NULL,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE topics (
    id SERIAL PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    name VARCHAR(200) NOT NULL,
    summary TEXT
);

CREATE TABLE chunks (
    id SERIAL PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
    page_number INTEGER NOT NULL,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    embedding VECTOR(768),
    embedding_profile VARCHAR(128)
);

CREATE TABLE conversations (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    document_id INTEGER REFERENCES documents(id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE messages (
    id SERIAL PRIMARY KEY,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL,
    content TEXT NOT NULL,
    citations JSON,
    status VARCHAR(20) NOT NULL DEFAULT 'completed',
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE quizzes (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE questions (
    id SERIAL PRIMARY KEY,
    quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
    topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
    prompt TEXT NOT NULL,
    options JSON NOT NULL,
    correct_answer VARCHAR(10) NOT NULL,
    explanation TEXT NOT NULL,
    source_page INTEGER
);

CREATE TABLE quiz_attempts (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
    score FLOAT NOT NULL,
    total_questions INTEGER NOT NULL,
    correct_count INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE answers (
    id SERIAL PRIMARY KEY,
    attempt_id INTEGER NOT NULL REFERENCES quiz_attempts(id) ON DELETE CASCADE,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
    selected_answer VARCHAR(10) NOT NULL,
    is_correct BOOLEAN NOT NULL
);

CREATE TABLE learning_progress (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    topic_id INTEGER NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    total_attempts INTEGER NOT NULL,
    correct_attempts INTEGER NOT NULL,
    accuracy FLOAT NOT NULL,
    is_weak BOOLEAN NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT uq_user_topic_progress UNIQUE (user_id, topic_id)
);

CREATE TABLE revision_plans (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    exam_date DATE NOT NULL,
    daily_hours FLOAT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE revision_plan_items (
    id SERIAL PRIMARY KEY,
    plan_id INTEGER NOT NULL REFERENCES revision_plans(id) ON DELETE CASCADE,
    topic_id INTEGER NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    day_number INTEGER NOT NULL,
    scheduled_date DATE NOT NULL,
    duration_minutes INTEGER NOT NULL,
    priority VARCHAR(20) NOT NULL,
    focus_chunk_ids JSON NOT NULL,
    completed BOOLEAN NOT NULL
);

CREATE UNIQUE INDEX ix_users_email ON users (email);
CREATE INDEX ix_users_id ON users (id);
CREATE INDEX ix_documents_id ON documents (id);
CREATE INDEX ix_documents_user_id ON documents (user_id);
CREATE INDEX ix_topics_id ON topics (id);
CREATE INDEX ix_topics_document_id ON topics (document_id);
CREATE INDEX ix_chunks_id ON chunks (id);
CREATE INDEX ix_chunks_document_id ON chunks (document_id);
CREATE INDEX ix_chunks_topic_id ON chunks (topic_id);
CREATE INDEX ix_chunks_embedding_hnsw
    ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX ix_chunks_document_embedding_profile
    ON chunks (document_id, embedding_profile);
CREATE INDEX ix_chunks_content_gin
    ON chunks USING gin (to_tsvector('english', content));
CREATE INDEX ix_conversations_id ON conversations (id);
CREATE INDEX ix_conversations_user_id ON conversations (user_id);
CREATE INDEX ix_conversations_document_id ON conversations (document_id);
CREATE INDEX ix_messages_id ON messages (id);
CREATE INDEX ix_messages_conversation_id ON messages (conversation_id);
CREATE INDEX ix_quizzes_id ON quizzes (id);
CREATE INDEX ix_quizzes_user_id ON quizzes (user_id);
CREATE INDEX ix_quizzes_document_id ON quizzes (document_id);
CREATE INDEX ix_questions_id ON questions (id);
CREATE INDEX ix_questions_quiz_id ON questions (quiz_id);
CREATE INDEX ix_questions_topic_id ON questions (topic_id);
CREATE INDEX ix_quiz_attempts_id ON quiz_attempts (id);
CREATE INDEX ix_quiz_attempts_user_id ON quiz_attempts (user_id);
CREATE INDEX ix_quiz_attempts_quiz_id ON quiz_attempts (quiz_id);
CREATE INDEX ix_answers_id ON answers (id);
CREATE INDEX ix_answers_attempt_id ON answers (attempt_id);
CREATE INDEX ix_answers_question_id ON answers (question_id);
CREATE INDEX ix_answers_topic_id ON answers (topic_id);
CREATE INDEX ix_learning_progress_id ON learning_progress (id);
CREATE INDEX ix_learning_progress_user_id ON learning_progress (user_id);
CREATE INDEX ix_learning_progress_document_id ON learning_progress (document_id);
CREATE INDEX ix_learning_progress_topic_id ON learning_progress (topic_id);
CREATE INDEX ix_revision_plans_id ON revision_plans (id);
CREATE INDEX ix_revision_plans_user_id ON revision_plans (user_id);
CREATE INDEX ix_revision_plans_document_id ON revision_plans (document_id);
CREATE INDEX ix_revision_plan_items_id ON revision_plan_items (id);
CREATE INDEX ix_revision_plan_items_plan_id ON revision_plan_items (plan_id);
CREATE INDEX ix_revision_plan_items_topic_id ON revision_plan_items (topic_id);

COMMIT;
