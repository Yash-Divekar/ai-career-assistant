import os
import logging
import tempfile
import httpx
from app.core.config import settings
from app.services import llm_service

logger = logging.getLogger(__name__)


async def download_telegram_file(file_path: str) -> bytes:
    """Download a file from Telegram servers."""
    url = f"https://api.telegram.org/file/bot{settings.TELEGRAM_BOT_TOKEN}/{file_path}"
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(url)
        response.raise_for_status()
        return response.content


async def transcribe_telegram_voice(file_path: str) -> str:
    """
    Download a Telegram voice message and transcribe with Whisper.
    file_path: the path returned by Telegram's getFile API
    """
    audio_bytes = await download_telegram_file(file_path)

    with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        text = await llm_service.transcribe_voice(tmp_path)
        logger.info(f"Transcribed voice: {text[:100]}...")
        return text
    finally:
        os.unlink(tmp_path)
