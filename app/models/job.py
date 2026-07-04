from datetime import datetime
from sqlalchemy import BigInteger, String, Text, DateTime, JSON, ForeignKey, Enum
from sqlalchemy.orm import Mapped, mapped_column
import enum
from app.core.database import Base


class JobStatus(str, enum.Enum):
    APPLIED = "applied"
    INTERVIEWING = "interviewing"
    OFFER = "offer"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    SAVED = "saved"


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, index=True)

    # Job info
    job_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    job_description_raw: Mapped[str | None] = mapped_column(Text, nullable=True)
    company: Mapped[str | None] = mapped_column(String(200), nullable=True)
    role: Mapped[str | None] = mapped_column(String(200), nullable=True)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)

    # Extracted requirements
    requirements: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # {"required_skills": [...], "nice_to_have": [...], "years_exp": "...", "keywords": [...]}

    # Generated resume
    resume_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    resume_pdf_path: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Match analysis
    match_score: Mapped[int | None] = mapped_column(nullable=True)  # 0-100
    skills_used: Mapped[list | None] = mapped_column(JSON, nullable=True)

    # Tracking
    status: Mapped[JobStatus] = mapped_column(
        Enum(JobStatus), default=JobStatus.APPLIED
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    applied_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    def __repr__(self):
        return f"<Job id={self.id} company={self.company} role={self.role} status={self.status}>"
