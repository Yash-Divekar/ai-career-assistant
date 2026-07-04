import json
import logging
import google.generativeai as genai
from app.core.config import settings

logger = logging.getLogger(__name__)

genai.configure(api_key=settings.GEMINI_API_KEY)
model = genai.GenerativeModel(settings.GEMINI_MODEL)


async def chat(system_prompt: str, user_message: str, json_mode: bool = False, max_tokens: int = 1500) -> str:
    try:
        prompt = f"{system_prompt}\n\n{user_message}"
        if json_mode:
            prompt += "\n\nRespond ONLY with valid JSON. No markdown, no backticks, no explanation."
        response = model.generate_content(
            prompt,
            generation_config=genai.GenerationConfig(max_output_tokens=max_tokens)
        )
        return response.text.strip()
    except Exception as e:
        logger.error(f"Gemini call failed: {e}")
        raise


async def extract_job_requirements(job_description: str) -> dict:
    system = """You are a job description parser. Extract structured data.
Return ONLY valid JSON with this exact structure:
{
  "company": "company name or null",
  "role": "job title",
  "location": "location or Remote",
  "required_skills": ["skill1", "skill2"],
  "nice_to_have": ["skill1"],
  "years_experience": "X+ years or entry-level",
  "keywords": ["keyword1"],
  "summary": "2-sentence summary of the role"
}"""
    result = await chat(system, job_description, json_mode=True, max_tokens=800)
    try:
        clean = result.replace("```json", "").replace("```", "").strip()
        return json.loads(clean)
    except json.JSONDecodeError:
        logger.error(f"Failed to parse job requirements JSON: {result}")
        return {}


async def generate_resume_text(profile: dict, job_requirements: dict, job_description: str) -> str:
    system = """You are an expert resume writer. Create a tailored, ATS-optimized resume.
Format as clean markdown. Be specific, use numbers where possible. Keep it to 1 page worth of content.
Sections: Summary, Skills, Experience, Projects, Education (if available)."""
    user_msg = f"""
CANDIDATE PROFILE:
{json.dumps(profile, indent=2)}

JOB REQUIREMENTS:
{json.dumps(job_requirements, indent=2)}

FULL JOB DESCRIPTION:
{job_description[:2000]}

Generate a tailored resume that highlights the most relevant experience and skills for this specific role.
"""
    return await chat(system, user_msg, max_tokens=2000)


async def extract_profile_update(user_input: str, existing_profile: dict) -> dict:
    system = """You are a career profile builder. Extract structured information from user input.
Return ONLY valid JSON with this structure (include only fields mentioned):
{
  "skills_to_add": {"SkillName": {"level": 1-10, "context": "how they used it"}},
  "projects_to_add": [{"name": "...", "description": "...", "tech": ["..."]}],
  "experience_to_add": [{"role": "...", "company": "...", "duration": "...", "bullets": ["..."]}],
  "summary": "brief summary update if mentioned"
}
If nothing relevant, return {}"""
    user_msg = f"""
EXISTING PROFILE:
{json.dumps(existing_profile, indent=2)}

USER SAID:
{user_input}

Extract any new professional information to add to the profile.
"""
    result = await chat(system, user_msg, json_mode=True, max_tokens=800)
    try:
        clean = result.replace("```json", "").replace("```", "").strip()
        return json.loads(clean)
    except json.JSONDecodeError:
        return {}


async def get_next_profile_question(profile: dict, step: int) -> str:
    QUESTIONS = [
        "What programming languages and technologies do you know best? (e.g. Python, React, AWS)",
        "Tell me about your most impressive project. What did you build and what was your role?",
        "Do you have any work experience or internships? Describe your most recent role.",
        "What's your education background? (degree, field, institution)",
        "Any certifications, courses, or notable achievements worth highlighting?",
        "What type of roles are you targeting? (e.g. Backend Engineer, ML Engineer, Full Stack)",
    ]
    if step < len(QUESTIONS):
        return QUESTIONS[step]
    return None


async def transcribe_voice(audio_file_path: str) -> str:
    """
    Gemini supports audio natively. Upload and transcribe.
    """
    try:
        audio_file = genai.upload_file(audio_file_path)
        response = model.generate_content([
            "Transcribe this audio message exactly as spoken. Return only the transcribed text, nothing else.",
            audio_file
        ])
        return response.text.strip()
    except Exception as e:
        logger.error(f"Gemini audio transcription failed: {e}")
        raise