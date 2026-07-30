import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    database_url: str = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'cosmetolog.db'}")
    secret_key: str = os.getenv("SECRET_KEY", "dev-secret-not-for-production")
    admin_username: str = os.getenv("ADMIN_USERNAME", "admin")
    admin_password: str = os.getenv("ADMIN_PASSWORD", "admin")

    bot_token: str = os.getenv("BOT_TOKEN", "")
    bot_username: str = os.getenv("BOT_USERNAME", "")
    doctor_chat_id: str = os.getenv("DOCTOR_CHAT_ID", "")
    public_base_url: str = os.getenv("PUBLIC_BASE_URL", "")

    tesseract_cmd: str = os.getenv("TESSERACT_CMD", "")

    uploads_dir: Path = BASE_DIR / "uploads"
    max_upload_bytes: int = 20 * 1024 * 1024  # 20 МБ по спецификации


settings = Settings()
settings.uploads_dir.mkdir(exist_ok=True)
