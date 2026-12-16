"""Track the embedding profile used for each chunk vector.

Revision ID: 0003_embedding_profile
Revises: 0002_chat_status
Create Date: 2026-12-16
"""

from alembic import op
import sqlalchemy as sa


revision = "0003_embedding_profile"
down_revision = "0002_chat_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing vectors are intentionally left unclassified. The reindex command
    # refreshes them before they are admitted to profile-filtered vector search.
    op.add_column(
        "chunks",
        sa.Column("embedding_profile", sa.String(length=128), nullable=True),
    )
    op.create_index(
        "ix_chunks_document_embedding_profile",
        "chunks",
        ["document_id", "embedding_profile"],
    )


def downgrade() -> None:
    op.drop_index("ix_chunks_document_embedding_profile", table_name="chunks")
    op.drop_column("chunks", "embedding_profile")
