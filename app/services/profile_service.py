import logging
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.user import User
from app.services import llm_service

logger = logging.getLogger(__name__)


async def get_or_create_user(db: AsyncSession, telegram_id: int, username: str = None, first_name: str = None) -> User:
    result = await db.execute(select(User).where(User.telegram_id == telegram_id))
    user = result.scalar_one_or_none()

    if not user:
        user = User(
            telegram_id=telegram_id,
            username=username,
            first_name=first_name,
            profile={
                "skills": {},
                "projects": [],
                "experience": [],
                "education": [],
                "certifications": [],
                "target_roles": [],
                "summary": "",
                "meta": {"last_updated": datetime.utcnow().isoformat()},
            },
            conversation_state={},
        )
        db.add(user)
        await db.flush()
        logger.info(f"Created new user: {telegram_id}")

    return user


async def update_profile_from_text(db: AsyncSession, user: User, text: str) -> dict:
    """Extract and merge profile updates from natural language."""
    current_profile = user.profile or {}
    updates = await llm_service.extract_profile_update(text, current_profile)

    if not updates:
        return {"updated": False}

    profile = dict(current_profile)

    # Merge skills
    if "skills_to_add" in updates:
        if "skills" not in profile:
            profile["skills"] = {}
        for skill, data in updates["skills_to_add"].items():
            profile["skills"][skill] = data

    # Merge projects
    if "projects_to_add" in updates:
        if "projects" not in profile:
            profile["projects"] = []
        profile["projects"].extend(updates["projects_to_add"])

    # Merge experience
    if "experience_to_add" in updates:
        if "experience" not in profile:
            profile["experience"] = []
        profile["experience"].extend(updates["experience_to_add"])

    # Update summary
    if "summary" in updates and updates["summary"]:
        profile["summary"] = updates["summary"]

    profile["meta"] = {"last_updated": datetime.utcnow().isoformat()}
    user.profile = profile
    await db.flush()

    return {"updated": True, "changes": updates}


async def get_profile_summary(user: User) -> str:
    """Return a human-readable profile summary."""
    profile = user.profile or {}

    skills = profile.get("skills", {})
    projects = profile.get("projects", [])
    experience = profile.get("experience", [])

    lines = ["📋 *Your Profile*\n"]

    if skills:
        skill_list = ", ".join(list(skills.keys())[:10])
        lines.append(f"🛠 *Skills:* {skill_list}")

    if experience:
        lines.append(f"\n💼 *Experience:* {len(experience)} role(s)")
        for exp in experience[:3]:
            lines.append(f"  • {exp.get('role', '?')} @ {exp.get('company', '?')}")

    if projects:
        lines.append(f"\n🚀 *Projects:* {len(projects)}")
        for proj in projects[:3]:
            lines.append(f"  • {proj.get('name', 'Unnamed')}")

    meta = profile.get("meta", {})
    if meta.get("last_updated"):
        lines.append(f"\n🕐 Last updated: {meta['last_updated'][:10]}")

    if len(lines) == 1:
        lines.append("No profile data yet. Use /build\\_profile to get started!")

    return "\n".join(lines)


async def process_onboarding_answer(db: AsyncSession, user: User, answer: str) -> tuple[str, bool]:
    """
    Process an answer during onboarding.
    Returns (next_question_or_completion_message, is_complete)
    """
    step = user.onboarding_step or 0

    # Save the answer by updating profile
    await update_profile_from_text(db, user, answer)

    next_q = await llm_service.get_next_profile_question(user.profile, step + 1)
    user.onboarding_step = step + 1

    if next_q is None:
        user.onboarding_complete = True
        await db.flush()
        return (
            "✅ Profile complete! You're ready to use /apply with a job link.",
            True,
        )

    await db.flush()
    return (next_q, False)
