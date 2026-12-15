"""Create the StudyMirror schema and adopt legacy create_all databases.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-15
"""

from alembic import op
from app.core.config import settings


revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def _ensure_user_preferences() -> None:
    # IF NOT EXISTS makes the initial baseline safe for both fresh databases
    # and databases created earlier by SQLAlchemy create_all.
    op.execute(
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS "
        "preferred_session_minutes INTEGER NOT NULL DEFAULT 30"
    )
    op.execute(
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS "
        "default_daily_hours FLOAT NOT NULL DEFAULT 2.0"
    )
    op.execute(
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS "
        "explanation_style VARCHAR(20) NOT NULL DEFAULT 'standard'"
    )

    constraints = (
        (
            "ck_users_preferred_session_minutes",
            "preferred_session_minutes IN (25, 30, 45)",
        ),
        (
            "ck_users_default_daily_hours",
            "default_daily_hours >= 0.5 AND default_daily_hours <= 12.0",
        ),
        (
            "ck_users_explanation_style",
            "explanation_style IN ('standard', 'simplified')",
        ),
    )
    for name, condition in constraints:
        op.execute(
            f"DO $$ BEGIN IF NOT EXISTS ("
            f"SELECT 1 FROM pg_constraint WHERE conname = '{name}' "
            "AND conrelid = 'users'::regclass) THEN "
            f"ALTER TABLE users ADD CONSTRAINT {name} CHECK ({condition}); "
            "END IF; END $$"
        )


def _create_schema() -> None:
    statements = [
        """CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            name VARCHAR(120) NOT NULL,
            email VARCHAR(255) NOT NULL,
            hashed_password VARCHAR(255) NOT NULL,
            preferred_session_minutes INTEGER NOT NULL DEFAULT 30,
            default_daily_hours FLOAT NOT NULL DEFAULT 2.0,
            explanation_style VARCHAR(20) NOT NULL DEFAULT 'standard',
            created_at TIMESTAMPTZ NOT NULL,
            CONSTRAINT ck_users_preferred_session_minutes CHECK (preferred_session_minutes IN (25, 30, 45)),
            CONSTRAINT ck_users_default_daily_hours CHECK (default_daily_hours >= 0.5 AND default_daily_hours <= 12.0),
            CONSTRAINT ck_users_explanation_style CHECK (explanation_style IN ('standard', 'simplified'))
        )""",
        """CREATE TABLE IF NOT EXISTS documents (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title VARCHAR(255) NOT NULL,
            filename VARCHAR(255) NOT NULL,
            page_count INTEGER NOT NULL,
            chunk_count INTEGER NOT NULL,
            status VARCHAR(32) NOT NULL,
            error_message TEXT,
            created_at TIMESTAMPTZ NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS topics (
            id SERIAL PRIMARY KEY,
            document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            name VARCHAR(200) NOT NULL,
            summary TEXT
        )""",
        f"""CREATE TABLE IF NOT EXISTS chunks (
            id SERIAL PRIMARY KEY,
            document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
            page_number INTEGER NOT NULL,
            chunk_index INTEGER NOT NULL,
            content TEXT NOT NULL,
            embedding VECTOR({int(settings.EMBEDDING_DIM)})
        )""",
        """CREATE TABLE IF NOT EXISTS conversations (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            title VARCHAR(200) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS messages (
            id SERIAL PRIMARY KEY,
            conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            role VARCHAR(20) NOT NULL,
            content TEXT NOT NULL,
            citations JSON,
            created_at TIMESTAMPTZ NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS quizzes (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            title VARCHAR(200) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS questions (
            id SERIAL PRIMARY KEY,
            quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
            topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
            prompt TEXT NOT NULL,
            options JSON NOT NULL,
            correct_answer VARCHAR(10) NOT NULL,
            explanation TEXT NOT NULL,
            source_page INTEGER
        )""",
        """CREATE TABLE IF NOT EXISTS quiz_attempts (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
            score FLOAT NOT NULL,
            total_questions INTEGER NOT NULL,
            correct_count INTEGER NOT NULL,
            created_at TIMESTAMPTZ NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS answers (
            id SERIAL PRIMARY KEY,
            attempt_id INTEGER NOT NULL REFERENCES quiz_attempts(id) ON DELETE CASCADE,
            question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
            topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
            selected_answer VARCHAR(10) NOT NULL,
            is_correct BOOLEAN NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS learning_progress (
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
        )""",
        """CREATE TABLE IF NOT EXISTS revision_plans (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            exam_date DATE NOT NULL,
            daily_hours FLOAT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS revision_plan_items (
            id SERIAL PRIMARY KEY,
            plan_id INTEGER NOT NULL REFERENCES revision_plans(id) ON DELETE CASCADE,
            topic_id INTEGER NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
            day_number INTEGER NOT NULL,
            scheduled_date DATE NOT NULL,
            duration_minutes INTEGER NOT NULL,
            priority VARCHAR(20) NOT NULL,
            focus_chunk_ids JSON NOT NULL,
            completed BOOLEAN NOT NULL
        )""",
    ]
    for statement in statements:
        op.execute(statement)

    index_statements = [
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users (email)",
        "CREATE INDEX IF NOT EXISTS ix_users_id ON users (id)",
        "CREATE INDEX IF NOT EXISTS ix_documents_id ON documents (id)",
        "CREATE INDEX IF NOT EXISTS ix_documents_user_id ON documents (user_id)",
        "CREATE INDEX IF NOT EXISTS ix_topics_id ON topics (id)",
        "CREATE INDEX IF NOT EXISTS ix_topics_document_id ON topics (document_id)",
        "CREATE INDEX IF NOT EXISTS ix_chunks_id ON chunks (id)",
        "CREATE INDEX IF NOT EXISTS ix_chunks_document_id ON chunks (document_id)",
        "CREATE INDEX IF NOT EXISTS ix_chunks_topic_id ON chunks (topic_id)",
        "CREATE INDEX IF NOT EXISTS ix_conversations_id ON conversations (id)",
        "CREATE INDEX IF NOT EXISTS ix_conversations_user_id ON conversations (user_id)",
        "CREATE INDEX IF NOT EXISTS ix_conversations_document_id ON conversations (document_id)",
        "CREATE INDEX IF NOT EXISTS ix_messages_id ON messages (id)",
        "CREATE INDEX IF NOT EXISTS ix_messages_conversation_id ON messages (conversation_id)",
        "CREATE INDEX IF NOT EXISTS ix_quizzes_id ON quizzes (id)",
        "CREATE INDEX IF NOT EXISTS ix_quizzes_user_id ON quizzes (user_id)",
        "CREATE INDEX IF NOT EXISTS ix_quizzes_document_id ON quizzes (document_id)",
        "CREATE INDEX IF NOT EXISTS ix_questions_id ON questions (id)",
        "CREATE INDEX IF NOT EXISTS ix_questions_quiz_id ON questions (quiz_id)",
        "CREATE INDEX IF NOT EXISTS ix_questions_topic_id ON questions (topic_id)",
        "CREATE INDEX IF NOT EXISTS ix_quiz_attempts_id ON quiz_attempts (id)",
        "CREATE INDEX IF NOT EXISTS ix_quiz_attempts_user_id ON quiz_attempts (user_id)",
        "CREATE INDEX IF NOT EXISTS ix_quiz_attempts_quiz_id ON quiz_attempts (quiz_id)",
        "CREATE INDEX IF NOT EXISTS ix_answers_id ON answers (id)",
        "CREATE INDEX IF NOT EXISTS ix_answers_attempt_id ON answers (attempt_id)",
        "CREATE INDEX IF NOT EXISTS ix_answers_question_id ON answers (question_id)",
        "CREATE INDEX IF NOT EXISTS ix_answers_topic_id ON answers (topic_id)",
        "CREATE INDEX IF NOT EXISTS ix_learning_progress_id ON learning_progress (id)",
        "CREATE INDEX IF NOT EXISTS ix_learning_progress_user_id ON learning_progress (user_id)",
        "CREATE INDEX IF NOT EXISTS ix_learning_progress_document_id ON learning_progress (document_id)",
        "CREATE INDEX IF NOT EXISTS ix_learning_progress_topic_id ON learning_progress (topic_id)",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_user_topic_progress ON learning_progress (user_id, topic_id)",
        "CREATE INDEX IF NOT EXISTS ix_revision_plans_id ON revision_plans (id)",
        "CREATE INDEX IF NOT EXISTS ix_revision_plans_user_id ON revision_plans (user_id)",
        "CREATE INDEX IF NOT EXISTS ix_revision_plans_document_id ON revision_plans (document_id)",
        "CREATE INDEX IF NOT EXISTS ix_revision_plan_items_id ON revision_plan_items (id)",
        "CREATE INDEX IF NOT EXISTS ix_revision_plan_items_plan_id ON revision_plan_items (plan_id)",
        "CREATE INDEX IF NOT EXISTS ix_revision_plan_items_topic_id ON revision_plan_items (topic_id)",
        "CREATE INDEX IF NOT EXISTS ix_chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops)",
        "CREATE INDEX IF NOT EXISTS ix_chunks_content_gin ON chunks USING gin (to_tsvector('english', content))",
    ]
    for statement in index_statements:
        op.execute(statement)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # Older builds used metadata.create_all at application startup. Create
    # missing tables, then add the profile fields to the existing users table.
    _create_schema()
    _ensure_user_preferences()


def downgrade() -> None:
    # This baseline may be stamped onto an existing database. Automatically
    # dropping its tables here would destroy user data, so it is intentionally
    # irreversible; later schema changes should use normal reversible revisions.
    raise RuntimeError(
        "The initial schema revision cannot be downgraded because it may own pre-existing data."
    )
