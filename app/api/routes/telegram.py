import logging
from fastapi import APIRouter, Request, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.services import profile_service, resume_service, voice_service
from app.utils import telegram as tg

router = APIRouter()
logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
#  HELP TEXT
# ─────────────────────────────────────────────
HELP_TEXT = """🤖 *AI Career Assistant*

*Commands:*
/start — Welcome & onboarding
/build\_profile — Build your developer profile
/apply — Generate a tailored resume from a job link
/track — View all your job applications
/update — Add new skills or experience
/profile — View your current profile
/details `[id]` — View details of a specific job
/status `[id]` `[status]` — Update job status
/help — Show this message

*Natural language also works!*
Just send messages like:
• "I built a FastAPI project with Redis"
• "Show jobs applied last week"
• "Update my Python skills to level 9"

*Voice messages supported! 🎙*
"""

ONBOARDING_INTRO = """👋 Welcome to your *AI Career Assistant*!

I'm going to help you:
✅ Build a smart developer profile
✅ Generate tailored resumes from job links
✅ Track all your applications

Let's start by building your profile. I'll ask you a few questions.

*Question 1:*
What programming languages and technologies do you know best?
_(e.g. Python, TypeScript, React, AWS, Docker)_
"""


# ─────────────────────────────────────────────
#  WEBHOOK ENTRY POINT
# ─────────────────────────────────────────────
@router.post("/telegram")
async def telegram_webhook(request: Request, db: AsyncSession = Depends(get_db)):
    try:
        data = await request.json()
        logger.debug(f"Incoming update: {data}")
    except Exception:
        return {"ok": True}

    # Handle messages
    if "message" in data:
        await handle_message(data["message"], db)

    # Handle callback queries (inline buttons)
    elif "callback_query" in data:
        await handle_callback(data["callback_query"], db)

    return {"ok": True}


# ─────────────────────────────────────────────
#  MESSAGE HANDLER
# ─────────────────────────────────────────────
async def handle_message(message: dict, db: AsyncSession):
    chat_id = message["chat"]["id"]
    user_data = message.get("from", {})
    telegram_id = user_data.get("id", chat_id)
    username = user_data.get("username")
    first_name = user_data.get("first_name", "there")

    # Get or create user
    user = await profile_service.get_or_create_user(
        db, telegram_id, username=username, first_name=first_name
    )

    # ── Voice message ──────────────────────────
    if "voice" in message:
        await tg.typing_action(chat_id)
        try:
            file_info = await tg.get_file_info(message["voice"]["file_id"])
            file_path = file_info["result"]["file_path"]
            text = await voice_service.transcribe_telegram_voice(file_path)
            await tg.send_message(chat_id, f"🎙 *Heard:* _{text}_\n\nProcessing...")
        except Exception as e:
            await tg.send_message(chat_id, "❌ Couldn't transcribe audio. Please type instead.")
            return
    else:
        text = message.get("text", "").strip()

    if not text:
        return

    # ── Commands ────────────────────────────────
    if text.startswith("/"):
        await handle_command(text, chat_id, user, db, first_name)
    else:
        await handle_natural_language(text, chat_id, user, db)


# ─────────────────────────────────────────────
#  COMMAND DISPATCHER
# ─────────────────────────────────────────────
async def handle_command(text: str, chat_id: int, user, db: AsyncSession, first_name: str):
    parts = text.split()
    command = parts[0].lower().split("@")[0]  # strip bot username if present

    if command == "/start":
        await tg.send_message(
            chat_id,
            f"Hi {first_name}! 👋\n\n" + ONBOARDING_INTRO,
        )
        user.onboarding_step = 0
        user.onboarding_complete = False
        await db.flush()

    elif command == "/help":
        await tg.send_message(chat_id, HELP_TEXT)

    elif command == "/build_profile":
        await tg.send_message(
            chat_id,
            "Let's build your profile! I'll ask you a few questions.\n\n"
            "*Question 1:*\nWhat programming languages and technologies do you know best?",
        )
        user.onboarding_step = 0
        user.onboarding_complete = False
        await db.flush()

    elif command == "/profile":
        await tg.typing_action(chat_id)
        summary = await profile_service.get_profile_summary(user)
        await tg.send_message(chat_id, summary)

    elif command == "/apply":
        if len(parts) < 2:
            await tg.send_message(
                chat_id,
                "📎 *Paste a job link or job description:*\n\n"
                "Usage:\n"
                "`/apply https://jobs.example.com/software-engineer`\n\n"
                "Or paste the full JD text after /apply",
            )
        else:
            job_input = " ".join(parts[1:])
            await tg.typing_action(chat_id)
            await tg.send_message(chat_id, "⏳ Analyzing job and generating resume...")
            try:
                job = await resume_service.generate_resume_for_job(db, user, job_input)
                await send_resume_result(chat_id, job)
            except ValueError as e:
                await tg.send_message(chat_id, f"⚠️ {str(e)}")
            except Exception as e:
                logger.error(f"Resume generation error: {e}", exc_info=True)
                await tg.send_message(chat_id, "❌ Something went wrong. Please try again.")

    elif command == "/track":
        await tg.typing_action(chat_id)
        jobs = await resume_service.get_jobs_for_user(db, user.telegram_id)
        msg = resume_service.format_jobs_list(jobs)
        await tg.send_message(chat_id, msg)

    elif command == "/details":
        if len(parts) < 2:
            await tg.send_message(chat_id, "Usage: `/details [job_id]`")
        else:
            try:
                job_id = int(parts[1])
                job = await resume_service.get_job_by_id(db, job_id, user.telegram_id)
                if not job:
                    await tg.send_message(chat_id, f"❌ Job #{job_id} not found.")
                else:
                    await send_job_details(chat_id, job)
            except ValueError:
                await tg.send_message(chat_id, "❌ Invalid job ID.")

    elif command == "/status":
        if len(parts) < 3:
            await tg.send_message(
                chat_id,
                "Usage: `/status [id] [status]`\n\n"
                "Valid statuses: applied, interviewing, offer, rejected, withdrawn, saved",
            )
        else:
            try:
                job_id = int(parts[1])
                new_status = parts[2].lower()
                job = await resume_service.get_job_by_id(db, job_id, user.telegram_id)
                if not job:
                    await tg.send_message(chat_id, f"❌ Job #{job_id} not found.")
                else:
                    job = await resume_service.update_job_status(db, job, new_status)
                    await tg.send_message(
                        chat_id,
                        f"✅ Job #{job_id} status updated to *{job.status.value}*",
                    )
            except ValueError as e:
                await tg.send_message(chat_id, f"⚠️ {e}")

    elif command == "/update":
        await tg.send_message(
            chat_id,
            "📝 Tell me what's new! You can say things like:\n\n"
            "• \"I just finished a React dashboard project\"\n"
            "• \"Started an internship at Stripe as a backend engineer\"\n"
            "• \"Got AWS Solutions Architect certified\"\n\n"
            "Just type it naturally!",
        )
        user.conversation_state = {"mode": "update"}
        await db.flush()

    else:
        await tg.send_message(chat_id, f"Unknown command. Use /help to see available commands.")


# ─────────────────────────────────────────────
#  NATURAL LANGUAGE HANDLER
# ─────────────────────────────────────────────
async def handle_natural_language(text: str, chat_id: int, user, db: AsyncSession):
    state = user.conversation_state or {}
    mode = state.get("mode")

    # During onboarding
    if not user.onboarding_complete and user.onboarding_step is not None:
        await tg.typing_action(chat_id)
        next_q, is_complete = await profile_service.process_onboarding_answer(db, user, text)

        if is_complete:
            await tg.send_message(chat_id, next_q)
            await tg.send_message(
                chat_id,
                "You can now:\n"
                "• `/apply [job link]` — generate a tailored resume\n"
                "• `/profile` — view your profile\n"
                "• `/track` — view applications",
            )
        else:
            step = user.onboarding_step
            await tg.send_message(
                chat_id,
                f"✅ Got it! Saved.\n\n*Question {step + 1}:*\n{next_q}",
            )
        return

    # Profile update mode
    if mode == "update":
        await tg.typing_action(chat_id)
        result = await profile_service.update_profile_from_text(db, user, text)
        user.conversation_state = {}
        await db.flush()

        if result.get("updated"):
            await tg.send_message(
                chat_id,
                "✅ Profile updated! Use /profile to see your full profile.",
            )
        else:
            await tg.send_message(
                chat_id,
                "Hmm, I couldn't extract any profile info from that. "
                "Try being more specific, e.g. 'I built a React app with TypeScript'",
            )
        return

    # Check for job-related natural language
    text_lower = text.lower()
    if any(kw in text_lower for kw in ["apply", "job", "resume", "http"]):
        if "http" in text_lower:
            url = next((w for w in text.split() if w.startswith("http")), None)
            if url:
                await tg.typing_action(chat_id)
                await tg.send_message(chat_id, "⏳ Generating tailored resume...")
                try:
                    job = await resume_service.generate_resume_for_job(db, user, url)
                    await send_resume_result(chat_id, job)
                except Exception as e:
                    await tg.send_message(chat_id, f"❌ {str(e)}")
                return

    # Default: treat as profile update
    await tg.typing_action(chat_id)
    result = await profile_service.update_profile_from_text(db, user, text)

    if result.get("updated"):
        await tg.send_message(
            chat_id,
            "✅ Got it, I've updated your profile!\n\n"
            "Use /profile to view it, or /apply with a job link to generate a resume.",
        )
    else:
        await tg.send_message(
            chat_id,
            "I'm not sure what to do with that. Try:\n"
            "• /apply [job link] — generate resume\n"
            "• /update — add new skills/experience\n"
            "• /help — see all commands",
        )


# ─────────────────────────────────────────────
#  CALLBACK HANDLER
# ─────────────────────────────────────────────
async def handle_callback(callback: dict, db: AsyncSession):
    chat_id = callback["message"]["chat"]["id"]
    data = callback.get("data", "")
    logger.info(f"Callback: {data}")
    await tg.send_message(chat_id, f"Action received: {data}")


# ─────────────────────────────────────────────
#  FORMATTERS
# ─────────────────────────────────────────────
async def send_resume_result(chat_id: int, job):
    """Send generated resume to user."""
    company = job.company or "the company"
    role = job.role or "the role"
    score_text = f"Match Score: {job.match_score}/100\n" if job.match_score else ""

    header = (
        f"✅ *Resume Generated!*\n\n"
        f"🏢 *Company:* {company}\n"
        f"💼 *Role:* {role}\n"
        f"{score_text}"
        f"📝 *Job #{job.id}* saved to tracker\n\n"
        f"---\n"
    )

    await tg.send_message(chat_id, header)

    # Send resume in chunks if needed (Telegram 4096 char limit)
    resume = job.resume_text or ""
    chunk_size = 3500
    for i in range(0, len(resume), chunk_size):
        chunk = resume[i : i + chunk_size]
        await tg.send_message(chat_id, chunk, parse_mode="Markdown")

    await tg.send_message(
        chat_id,
        f"📊 Use `/track` to see all applications\n"
        f"📋 Use `/details {job.id}` for full details\n"
        f"🔄 Use `/status {job.id} interviewing` to update status",
    )


async def send_job_details(chat_id: int, job):
    """Send detailed job info."""
    status_emoji = {
        "applied": "📤", "interviewing": "🎯", "offer": "🎉",
        "rejected": "❌", "withdrawn": "🚫", "saved": "📌",
    }
    status = job.status.value if job.status else "applied"
    emoji = status_emoji.get(status, "📤")

    req = job.requirements or {}
    skills_needed = ", ".join(req.get("required_skills", [])[:6]) or "N/A"

    msg = (
        f"📋 *Job #{job.id} Details*\n\n"
        f"🏢 *Company:* {job.company or 'Unknown'}\n"
        f"💼 *Role:* {job.role or 'Unknown'}\n"
        f"📍 *Location:* {job.location or 'Unknown'}\n"
        f"{emoji} *Status:* {status}\n"
        f"📅 *Applied:* {job.applied_at.strftime('%B %d, %Y') if job.applied_at else '?'}\n\n"
        f"🛠 *Required Skills:* {skills_needed}\n"
    )

    if job.job_url:
        msg += f"\n🔗 [Job Link]({job.job_url})"

    msg += f"\n\n_Update with: `/status {job.id} [new_status]`_"
    await tg.send_message(chat_id, msg)
