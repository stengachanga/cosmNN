"""Живой тест бота: проверка токена (getMe) и отправка тестовой заявки врачу.

Использование: .venv\\Scripts\\python scripts\\test_bot.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.bot.bot import create_bot  # noqa: E402
from app.config import settings  # noqa: E402


async def main() -> None:
    bot = create_bot()
    if not bot:
        raise SystemExit("BOT_TOKEN не задан")
    me = await bot.get_me()
    print(f"getMe OK: @{me.username} (id {me.id})")
    if settings.bot_username and settings.bot_username.lstrip("@") != me.username:
        print(f"ВНИМАНИЕ: BOT_USERNAME в .env ({settings.bot_username}) != @{me.username}")

    if not settings.doctor_chat_id:
        raise SystemExit("DOCTOR_CHAT_ID не задан")
    msg = await bot.send_message(
        settings.doctor_chat_id,
        "Тестовая заявка (проверка интеграции)\n\n"
        "Услуга: <b>Биоревитализация</b>\n"
        "Удобное время: <b>в будни после 18:00</b>\n"
        "Район выезда: <b>Советский район</b>\n\n"
        "Если вы видите это сообщение — пересылка заявок врачу работает.",
        parse_mode="HTML",
    )
    print(f"Сообщение врачу отправлено (message_id {msg.message_id})")
    await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
