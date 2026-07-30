"""Тестовый сеанс парсинга источника prof.cosmetika.ru (синхронно, с отчётом)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.models import ParseSession, ParseSource, Product, ProductSource  # noqa: E402
from app.services.parsing import run_parse_session  # noqa: E402


def main() -> None:
    db = SessionLocal()
    source = db.query(ParseSource).filter(ParseSource.base_url.like("%prof.cosmetika.ru%")).one()
    session = ParseSession(source_id=source.id)
    db.add(session)
    db.commit()
    session_id = session.id
    db.close()

    run_parse_session(session_id)

    db = SessionLocal()
    session = db.get(ParseSession, session_id)
    print("status:", session.status.value)
    print("pages:", session.pages_processed, "| created:", session.products_created,
          "| duplicates:", session.duplicates_found, "| errors:", session.errors_count)
    print("--- log ---")
    print(session.log)
    print("--- созданные средства ---")
    for p in (
        db.query(Product)
        .filter(Product.source == ProductSource.PARSING)
        .order_by(Product.id.desc())
        .limit(20)
    ):
        img = "фото есть" if p.image_url else "БЕЗ ФОТО"
        print(f"  [{p.status.value}] {p.name[:70]} | {img} | {p.source_url[:80]}")
    db.close()


if __name__ == "__main__":
    main()
