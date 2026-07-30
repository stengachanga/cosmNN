"""Прогон сценариев спецификации против запущенного dev-сервера (127.0.0.1:8000).

Использование: .venv\\Scripts\\python scripts\\manual_check.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402

BASE = "http://127.0.0.1:8000"
PASSED: list[str] = []
FAILED: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASSED if condition else FAILED).append(f"{name}{' — ' + detail if detail and not condition else ''}")


def main() -> None:
    client = httpx.Client(base_url=BASE, follow_redirects=False, timeout=30)

    # --- doctor-landing ---
    r = client.get("/")
    check("Главная: ФИО врача", "Таболина Александра Андреевна" in r.text)
    check("Главная: формат «приём на дому»", "приём на дому" in r.text.lower() or "на дому" in r.text)
    check("Главная: JSON-LD Physician", '"@type": "Physician"' in r.text and "Нижний Новгород" in r.text)
    check("Главная: образование ПИМУ", "Приволжский исследовательский" in r.text)
    check("Главная: ссылка на ПроДокторов", "prodoctorov.ru" in r.text)

    r = client.get("/uslugi/biorevitalizaciya")
    check(
        "Услуга: подробное описание",
        all(w in r.text for w in ["Что входит", "Показания", "Ожидаемый результат", "Длительность"]),
    )
    check("Услуга: кнопка записи", "Записаться" in r.text)

    r = client.get("/privacy")
    check("Приватность: данные пациентов не хранятся", "не сохраняются" in r.text or "не хранит" in r.text)

    # --- админка: аутентификация ---
    r = client.get("/admin")
    check("Админка: без сессии — редирект на вход", r.status_code == 303)
    r = client.post("/admin/login", data={"username": "admin", "password": "wrong"})
    check("Админка: неверный пароль отклонён", r.status_code == 401)
    r = client.post("/admin/login", data={"username": "admin", "password": "admin"})
    check("Админка: вход выполнен", r.status_code == 303 and "admin_session" in r.headers.get("set-cookie", ""))

    # --- product-database: CRUD, дедупликация, поиск ---
    r = client.post(
        "/admin/products/new",
        data={
            "name": "Тестовый крем",
            "brand": "TestBrand",
            "category": "увлажнение",
            "skin_types": "сухая",
            "purpose": "Тест",
            "composition": "Aqua, Niacinamide, Parfum",
            "description": "",
            "source_file": "",
            "force": "",
        },
    )
    check("CRUD: создание средства", r.status_code == 303)

    r = client.post(
        "/admin/products/new",
        data={
            "name": "тестовый КРЕМ",  # другой регистр — та же нормализация
            "brand": "TestBrand",
            "category": "", "skin_types": "", "purpose": "", "composition": "",
            "description": "", "source_file": "", "force": "",
        },
    )
    check("Дедупликация: предложено объединение", r.status_code == 200 and "уже есть" in r.text)

    r = client.get("/admin", params={"q": "Niacinamide"})
    check("Поиск по компоненту в админке", "Тестовый крем" in r.text)

    # --- product-selection ---
    ids = {i["inci_name"]: i["id"] for i in client.get("/api/ingredients", params={"q": "niacinamide"}).json()}
    niacinamide = ids.get("Niacinamide")
    parfum = client.get("/api/ingredients", params={"q": "отдушка"}).json()
    parfum_id = parfum[0]["id"] if parfum else None
    check("Автодополнение по русскому синониму", parfum_id is not None)

    data = client.get("/api/selection", params={"include": str(niacinamide)}).json()
    names = [p["name"] for p in data["products"]]
    check("Подбор: включаемый компонент", "Тестовый крем" in names and "Себорегулирующий тоник с ниацинамидом" in names)

    data = client.get("/api/selection", params={"include": str(niacinamide), "exclude": str(parfum_id)}).json()
    names = [p["name"] for p in data["products"]]
    check("Подбор: исключение аллергена", "Тестовый крем" not in names and "Себорегулирующий тоник с ниацинамидом" in names)

    data = client.get("/api/selection", params={"include": str(niacinamide), "skin_type": "жирная"}).json()
    check("Подбор: фильтр по типу кожи", all("жирная" in p["skin_types"] for p in data["products"]) and data["count"] > 0)

    data = client.get("/api/selection", params={"include": "999999"}).json()
    check("Подбор: пустой результат", data["count"] == 0)

    # --- модерация ---
    from app.database import SessionLocal
    from app.models import ProductStatus, ProductSource
    from app.services.products import create_product, search_products

    db = SessionLocal()
    pending = create_product(
        db, name="Средство из парсинга", brand="ParseBrand",
        composition="Aqua, Glycerin", source=ProductSource.PARSING,
        status=ProductStatus.PENDING,
    )
    db.commit()
    pending_id = pending.id
    db.close()

    r = client.get("/admin/moderation")
    check("Модерация: средство в очереди", "Средство из парсинга" in r.text)
    data = client.get("/api/selection", params={"include": "", "exclude": ""}).json()
    check("Модерация: pending не в выдаче", "Средство из парсинга" not in [p["name"] for p in data["products"]])

    r = client.post(f"/admin/moderation/{pending_id}/approve")
    data = client.get("/api/selection").json()
    check("Модерация: после одобрения — в выдаче", "Средство из парсинга" in [p["name"] for p in data["products"]])

    # --- распознавание (структурирование текста, без OCR) ---
    from app.services.recognition import structure_products, RecognitionError

    text = (
        "DEMOBRAND\nКрем ночной восстанавливающий\nНазначение: питание кожи\n"
        "Состав: Aqua, Glycerin, Niacinamlde, Squalane\n\n"
        "DEMOBRAND\nТоник утренний\nСостав: Aqua, Panthenol\n"
    )
    drafts = structure_products(text)
    check("Распознавание: несколько средств из одной брошюры", len(drafts) == 2)
    check("Распознавание: извлечён состав", "Niacinamlde" in drafts[0]["composition"])

    try:
        structure_products("ab")
        check("Распознавание: нечитаемый текст отклонён", False)
    except RecognitionError:
        check("Распознавание: нечитаемый текст отклонён", True)

    from app.services.ingredients import fuzzy_match
    db = SessionLocal()
    match = fuzzy_match(db, "Niacinamlde")
    check("Fuzzy-match опечатки OCR", match is not None and match.inci_name == "Niacinamide")

    # --- отсутствие данных пациентов в БД ---
    from sqlalchemy import inspect
    from app.database import engine
    tables = set(inspect(engine).get_table_names())
    patient_like = {t for t in tables if any(w in t for w in ("patient", "booking", "appointment", "client", "user"))}
    check("В БД нет таблиц с данными пациентов", not patient_like, str(patient_like))

    # --- бот собирается без ошибок ---
    from app.bot.bot import create_dispatcher
    check("Бот: диспетчер создаётся (FSM в памяти)", create_dispatcher() is not None)

    # --- уборка тестовых данных ---
    db = SessionLocal()
    for name in ("Тестовый крем", "Средство из парсинга"):
        for p in search_products(db, query=name):
            if p.name.lower() == name.lower():
                db.delete(p)
    db.commit()
    db.close()

    print(f"\nПройдено: {len(PASSED)}")
    for p in PASSED:
        print(f"  [OK] {p}")
    if FAILED:
        print(f"\nПровалено: {len(FAILED)}")
        for f in FAILED:
            print(f"  [FAIL] {f}")
        sys.exit(1)


if __name__ == "__main__":
    main()
