"""Запуск бота в режиме long polling для локальной разработки (без webhook).

Использование: .venv\\Scripts\\python scripts\\run_bot_polling.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aiogram import BaseMiddleware  # noqa: E402
from aiogram.types import Message  # noqa: E402

from app.bot.bot import create_bot, create_dispatcher  # noqa: E402


class ChatIdLogger(BaseMiddleware):
    """Печатает chat_id входящих сообщений — помогает настроить DOCTOR_CHAT_ID.

    Содержимое сообщений не логируется (данные пациентов не сохраняются).
    """

    async def __call__(self, handler, event: Message, data):
        user = event.from_user
        who = f"@{user.username}" if user and user.username else "(без username)"
        print(f"INCOMING chat_id={event.chat.id} from {who}", flush=True)
        return await handler(event, data)


async def main() -> None:
    bot = create_bot()
    if not bot:
        raise SystemExit("BOT_TOKEN не задан в .env — бот не может быть запущен")
    await bot.delete_webhook(drop_pending_updates=True)
    dp = create_dispatcher()
    dp.message.outer_middleware(ChatIdLogger())
    me = await bot.get_me()
    print(f"Бот @{me.username} запущен (long polling)", flush=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
