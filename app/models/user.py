from datetime import datetime
from sqlalchemy import BigInteger, String, Text, DateTime, JSON
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    username: Mapped[str | None] = mapped_column(String(100), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Profile data stored as JSON for flexibility
    profile: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
    # {
    #   "skills": {"Python": {"level": 8, "context": "..."}},
    #   "projects": [{"name": "...", "description": "...", "tech": [...]}],
    #   "experience": [{"role": "...", "company": "...", "duration": "...", "bullets": [...]}],
    #   "education": [...],
    #   "certifications": [...],
    #   "meta": {"last_updated": "..."}
    # }

    # Onboarding state
    onboarding_complete: Mapped[bool] = mapped_column(default=False)
    onboarding_step: Mapped[int] = mapped_column(default=0)

    # Conversation state for multi-turn flows
    conversation_state: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    def __repr__(self):
        return f"<User telegram_id={self.telegram_id} username={self.username}>"
