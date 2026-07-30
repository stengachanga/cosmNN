from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.bot.bot import create_bot, create_dispatcher
from app.config import settings
from app.database import Base, engine
from app.routers import admin, api, public

bot = create_bot()
dispatcher = create_dispatcher() if bot else None


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Для разработки; в проде схема управляется Alembic-миграциями
    Base.metadata.create_all(bind=engine)
    if bot and settings.public_base_url:
        await bot.set_webhook(f"{settings.public_base_url}/telegram/webhook")
    yield
    if bot:
        await bot.session.close()


app = FastAPI(title="Косметолог Таболина А. А.", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "static")), name="static")

app.include_router(public.router)
app.include_router(api.router)
app.include_router(admin.router)


@app.post("/telegram/webhook")
async def telegram_webhook(request: Request):
    if not bot or not dispatcher:
        return JSONResponse({"ok": False}, status_code=503)
    from aiogram.types import Update

    update = Update.model_validate(await request.json())
    await dispatcher.feed_update(bot, update)
    return {"ok": True}
