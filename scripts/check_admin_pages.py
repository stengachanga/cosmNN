"""Быстрая проверка страниц админки после изменений (логин из настроек)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402

from app.config import settings  # noqa: E402

client = httpx.Client(base_url="http://127.0.0.1:8000", timeout=30)
r = client.post(
    "/admin/login",
    data={"username": settings.admin_username, "password": settings.admin_password},
)
print("login:", r.status_code)
for path in ("/admin", "/admin/moderation", "/admin/parsing", "/admin/recognition"):
    r = client.get(path)
    marker = ""
    if path == "/admin/moderation":
        marker = " | фото в карточках: " + str(r.text.count("product-thumb-lg"))
    if path == "/admin":
        marker = " | миниатюры: " + str(r.text.count("product-thumb"))
    print(path, r.status_code, marker)
