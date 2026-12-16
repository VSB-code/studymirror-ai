"""Allow nullable document_id on conversations and add message status.

Revision ID: 0002_chat_status
Revises: 0001_initial_schema
Create Date: 2024-12-15 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0002_chat_status"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Make conversations.document_id nullable for general (non-PDF) chats
    op.alter_column(
        "conversations",
        "document_id",
        existing_type=sa.Integer(),
        nullable=True,
    )
    
    # Add status column to messages for tracking interrupted/failed streams
    op.add_column(
        "messages",
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="completed",
        ),
    )


def downgrade() -> None:
    op.drop_column("messages", "status")
    op.alter_column(
        "conversations",
        "document_id",
        existing_type=sa.Integer(),
        nullable=False,
    )
