import logging
import httpx
from app.core.config import settings

logger = logging.getLogger(__name__)
TELEGRAM_API = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}"


async def send_message(
    chat_id: int,
    text: str,
    parse_mode: str = "Markdown",
    reply_markup: dict = None,
) -> dict:
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": parse_mode,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup

    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(f"{TELEGRAM_API}/sendMessage", json=payload)
        data = resp.json()
        if not data.get("ok"):
            logger.error(f"Telegram sendMessage failed: {data}")
        return data


async def send_document(chat_id: int, file_bytes: bytes, filename: str, caption: str = "") -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{TELEGRAM_API}/sendDocument",
            data={"chat_id": chat_id, "caption": caption, "parse_mode": "Markdown"},
            files={"document": (filename, file_bytes, "text/plain")},
        )
        return resp.json()


async def get_file_info(file_id: str) -> dict:
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(f"{TELEGRAM_API}/getFile", params={"file_id": file_id})
        return resp.json()


async def set_webhook(webhook_url: str) -> dict:
    url = f"{webhook_url}/webhook/telegram"
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(
            f"{TELEGRAM_API}/setWebhook",
            json={"url": url, "allowed_updates": ["message", "callback_query"]},
        )
        data = resp.json()
        logger.info(f"Webhook set result: {data}")
        return data


async def typing_action(chat_id: int):
    """Send typing indicator."""
    async with httpx.AsyncClient(timeout=5) as client:
        await client.post(
            f"{TELEGRAM_API}/sendChatAction",
            json={"chat_id": chat_id, "action": "typing"},
        )
