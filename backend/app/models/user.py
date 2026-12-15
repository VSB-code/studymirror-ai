from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, Float, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "preferred_session_minutes IN (25, 30, 45)",
            name="ck_users_preferred_session_minutes",
        ),
        CheckConstraint(
            "default_daily_hours >= 0.5 AND default_daily_hours <= 12.0",
            name="ck_users_default_daily_hours",
        ),
        CheckConstraint(
            "explanation_style IN ('standard', 'simplified')",
            name="ck_users_explanation_style",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    preferred_session_minutes: Mapped[int] = mapped_column(
        Integer, default=30, server_default=text("30"), nullable=False
    )
    default_daily_hours: Mapped[float] = mapped_column(
        Float, default=2.0, server_default=text("2.0"), nullable=False
    )
    explanation_style: Mapped[str] = mapped_column(
        String(20), default="standard", server_default=text("'standard'"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    documents: Mapped[list["Document"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    quiz_attempts: Mapped[list["QuizAttempt"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    progress_records: Mapped[list["LearningProgress"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    revision_plans: Mapped[list["RevisionPlan"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
