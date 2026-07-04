import logging
import os
import re
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.job import Job, JobStatus
from app.models.user import User
from app.services import llm_service

logger = logging.getLogger(__name__)

RESUME_DIR = "resumes"
os.makedirs(RESUME_DIR, exist_ok=True)


async def fetch_job_description(url: str) -> str:
    """Fetch job description from URL. Falls back gracefully."""
    try:
        import httpx
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; CareerBot/1.0)",
        }
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()

        # Basic HTML text extraction
        text = resp.text
        # Strip HTML tags
        clean = re.sub(r"<[^>]+>", " ", text)
        clean = re.sub(r"\s+", " ", clean).strip()
        return clean[:5000]  # Limit tokens
    except Exception as e:
        logger.warning(f"Failed to fetch URL {url}: {e}")
        return ""


async def generate_resume_for_job(
    db: AsyncSession,
    user: User,
    job_input: str,  # URL or raw JD text
) -> Job:
    """
    Full pipeline: input → extract JD → match profile → generate resume → save job.
    """
    # Determine if input is URL or raw text
    is_url = job_input.startswith("http://") or job_input.startswith("https://")

    if is_url:
        jd_text = await fetch_job_description(job_input)
        if not jd_text:
            jd_text = job_input  # fallback: treat as text
    else:
        jd_text = job_input

    if not jd_text.strip():
        raise ValueError("Could not extract job description. Please paste the JD text directly.")

    # Extract requirements via LLM
    requirements = await llm_service.extract_job_requirements(jd_text)

    profile = user.profile or {}
    if not profile.get("skills") and not profile.get("experience"):
        raise ValueError(
            "Your profile is empty! Run /build_profile first so I can tailor the resume."
        )

    # Generate resume text
    resume_text = await llm_service.generate_resume_text(profile, requirements, jd_text)

    # Save job record
    job = Job(
        telegram_id=user.telegram_id,
        job_url=job_input if is_url else None,
        job_description_raw=jd_text[:3000],
        company=requirements.get("company"),
        role=requirements.get("role"),
        location=requirements.get("location"),
        requirements=requirements,
        resume_text=resume_text,
        status=JobStatus.APPLIED,
        applied_at=datetime.utcnow(),
    )
    db.add(job)
    await db.flush()

    logger.info(f"Generated resume for job {job.id}: {job.company} - {job.role}")
    return job


async def get_jobs_for_user(db: AsyncSession, telegram_id: int, limit: int = 10) -> list[Job]:
    result = await db.execute(
        select(Job)
        .where(Job.telegram_id == telegram_id)
        .order_by(Job.applied_at.desc())
        .limit(limit)
    )
    return result.scalars().all()


async def get_job_by_id(db: AsyncSession, job_id: int, telegram_id: int) -> Job | None:
    result = await db.execute(
        select(Job).where(Job.id == job_id, Job.telegram_id == telegram_id)
    )
    return result.scalar_one_or_none()


async def update_job_status(db: AsyncSession, job: Job, new_status: str) -> Job:
    try:
        job.status = JobStatus(new_status.lower())
        await db.flush()
    except ValueError:
        valid = [s.value for s in JobStatus]
        raise ValueError(f"Invalid status. Valid options: {', '.join(valid)}")
    return job


def format_jobs_list(jobs: list[Job]) -> str:
    if not jobs:
        return "No applications tracked yet. Use /apply to add one!"

    lines = ["📊 *Your Applications*\n"]
    status_emoji = {
        "applied": "📤",
        "interviewing": "🎯",
        "offer": "🎉",
        "rejected": "❌",
        "withdrawn": "🚫",
        "saved": "📌",
    }

    for job in jobs:
        emoji = status_emoji.get(job.status.value if job.status else "applied", "📤")
        company = job.company or "Unknown Company"
        role = job.role or "Unknown Role"
        date = job.applied_at.strftime("%b %d") if job.applied_at else "?"
        lines.append(f"{emoji} `[{job.id}]` *{company}* — {role} _{date}_")

    lines.append("\n_Use /details `[id]` for full info_")
    return "\n".join(lines)
