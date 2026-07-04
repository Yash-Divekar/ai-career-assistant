"""
Run this once after deploying to register the webhook with Telegram.

Usage:
    python scripts/set_webhook.py
"""
import asyncio
import httpx
import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
WEBHOOK_URL = os.getenv("TELEGRAM_WEBHOOK_URL")


async def main():
    if not BOT_TOKEN:
        print("❌ TELEGRAM_BOT_TOKEN not set in .env")
        return
    if not WEBHOOK_URL:
        print("❌ TELEGRAM_WEBHOOK_URL not set in .env")
        return

    webhook_endpoint = f"{WEBHOOK_URL}/webhook/telegram"
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/setWebhook"

    async with httpx.AsyncClient() as client:
        response = await client.post(
            url,
            json={
                "url": webhook_endpoint,
                "allowed_updates": ["message", "callback_query"],
            },
        )
        data = response.json()

    if data.get("ok"):
        print(f"✅ Webhook set successfully!")
        print(f"   URL: {webhook_endpoint}")
    else:
        print(f"❌ Failed to set webhook: {data}")


if __name__ == "__main__":
    asyncio.run(main())
