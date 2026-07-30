"""Разовое обслуживание: колонка image_url, чистка мусора от старого парсинга,
регистрация источника prof.cosmetika.ru с корректной конфигурацией."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import inspect, text  # noqa: E402

from app.database import SessionLocal, engine  # noqa: E402
from app.models import ParseSession, ParseSource, Product, ProductSource, UpdateProposal  # noqa: E402


def main() -> None:
    # 1) Колонка image_url (SQLite: create_all не меняет существующие таблицы)
    columns = {c["name"] for c in inspect(engine).get_columns("products")}
    if "image_url" not in columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE products ADD COLUMN image_url VARCHAR(1000) NOT NULL DEFAULT ''"))
        print("Колонка image_url добавлена")
    else:
        print("Колонка image_url уже есть")

    db = SessionLocal()
    try:
        # 2) Мусор от старого парсинга: все продукты source=parsing + предложения + сеансы
        junk = db.query(Product).filter(Product.source == ProductSource.PARSING).all()
        for p in junk:
            db.query(UpdateProposal).filter(UpdateProposal.product_id == p.id).delete()
            db.delete(p)
        removed_proposals = db.query(UpdateProposal).delete()
        removed_sessions = db.query(ParseSession).delete()
        print(f"Удалено средств из парсинга: {len(junk)}, предложений: {removed_proposals}, сеансов: {removed_sessions}")

        # 3) Источник prof.cosmetika.ru
        existing = db.query(ParseSource).filter(ParseSource.base_url.like("%prof.cosmetika.ru%")).first()
        config = {
            "product_url_pattern": r"^https://prof\.cosmetika\.ru/shop/[^/]+/[^/]+/[^/]+/$",
            "category_url_pattern": r"^https://prof\.cosmetika\.ru/shop/[^/]+/[^/]+/$",
            "max_pages": 15,
            "name": "h1",
            "brand_static": "PREMIUM",
            "description": "p.det_preview_text",
            "image": 'img[src*="resize_cache/iblock"]',
        }
        if existing:
            existing.config = config
            print(f"Источник обновлён: #{existing.id} {existing.name}")
        else:
            source = ParseSource(
                name="PREMIUM (prof.cosmetika.ru)",
                base_url="https://prof.cosmetika.ru/",
                config=config,
            )
            db.add(source)
            db.flush()
            print(f"Источник создан: #{source.id} {source.name}")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
