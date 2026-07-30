# Сайт врача-косметолога Таболиной А. А. (Нижний Новгород)

Сайт с приёмом на дому: заявки через Telegram-бота, база косметологических средств
с подбором по компонентам (INCI), парсинг сайтов производителей и распознавание
брошюр/каталогов (фото и PDF).

Персональные данные пациентов **не хранятся**: заявка передаётся врачу личным
сообщением в Telegram, в базе данных — только средства, их состав и назначение.

## Стек

- Python 3.11+, FastAPI, Jinja2 (SSR), SQLAlchemy 2 + Alembic
- SQLite для разработки, PostgreSQL для продакшена (`DATABASE_URL`)
- aiogram 3 (Telegram-бот, webhook или polling)
- httpx + BeautifulSoup (парсинг), pdfplumber + Tesseract OCR (распознавание)

## Быстрый старт

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env   # заполните значения
.venv\Scripts\python scripts\seed.py          # справочник INCI и демо-средства
.venv\Scripts\uvicorn app.main:app --reload   # http://127.0.0.1:8000
```

Админка: `http://127.0.0.1:8000/admin` (логин/пароль из `.env`).

### Telegram-бот

1. Создайте бота у [@BotFather](https://t.me/BotFather), запишите токен в `BOT_TOKEN`
   и username в `BOT_USERNAME`.
2. Узнайте свой chat_id (например, через @userinfobot) и запишите в `DOCTOR_CHAT_ID` —
   туда будут приходить заявки.
3. Локально: `.venv\Scripts\python scripts\run_bot_polling.py` (long polling).
   В проде: задайте `PUBLIC_BASE_URL` — приложение само установит webhook
   `/telegram/webhook` при старте.

### OCR (распознавание фото и сканов)

Установите [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) с языками
`rus` и `eng`; при нестандартном пути укажите `TESSERACT_CMD` в `.env`.
PDF с текстовым слоем распознаются без Tesseract.

## Миграции

Для разработки схема создаётся автоматически при старте. Для продакшена:

```powershell
.venv\Scripts\alembic revision --autogenerate -m "init schema"
.venv\Scripts\alembic upgrade head
```

## Структура

- `app/main.py` — приложение FastAPI, webhook бота
- `app/routers/` — публичные страницы, API подбора, админка
- `app/services/` — база средств, подбор, парсинг, распознавание
- `app/bot/` — Telegram-бот заявок (состояние только в памяти)
- `app/services_catalog.py` — услуги по косметологии лица (сайт + бот)
- `scripts/seed.py` — стартовый справочник INCI и демо-средства
- `openspec/` — спецификация проекта (OpenSpec)

## Деплой

См. [DEPLOY.md](DEPLOY.md): сервер, HTTPS, webhook бота, резервное копирование БД.
