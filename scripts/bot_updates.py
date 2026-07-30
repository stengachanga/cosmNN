"""Показывает chat_id всех, кто писал боту (для проверки DOCTOR_CHAT_ID)."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.bot.bot import create_bot  # noqa: E402
from app.config import settings  # noqa: E402


async def main() -> None:
    bot = create_bot()
    updates = await bot.get_updates(timeout=1)
    print(f"updates: {len(updates)}")
    seen = {}
    for u in updates:
        msg = u.message or (u.callback_query.message if u.callback_query else None)
        user = (u.message.from_user if u.message else None) or (
            u.callback_query.from_user if u.callback_query else None
        )
        if msg and user:
            seen[user.id] = f"@{user.username}" if user.username else user.full_name
    for chat_id, who in seen.items():
        print(f"  chat_id: {chat_id}  ({who})")
    print(f"в .env DOCTOR_CHAT_ID: {settings.doctor_chat_id}")
    await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
