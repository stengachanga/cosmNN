from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.ingredients import suggest_ingredients
from app.services.products import composition_text
from app.services.selection import select_products

router = APIRouter(prefix="/api")


@router.get("/ingredients")
def ingredients_autocomplete(q: str = Query(""), db: Session = Depends(get_db)):
    return suggest_ingredients(db, q)


@router.get("/selection")
def selection(
    include: str = Query("", description="ID желаемых компонентов через запятую"),
    exclude: str = Query("", description="ID исключаемых компонентов через запятую"),
    skin_type: str = Query(""),
    category: str = Query(""),
    db: Session = Depends(get_db),
):
    def parse_ids(raw: str) -> list[int]:
        return [int(x) for x in raw.split(",") if x.strip().isdigit()]

    products = select_products(
        db,
        include_ids=parse_ids(include),
        exclude_ids=parse_ids(exclude),
        skin_type=skin_type,
        category=category,
    )
    return {
        "count": len(products),
        "products": [
            {
                "id": p.id,
                "name": p.name,
                "brand": p.brand,
                "category": p.category,
                "purpose": p.purpose,
                "skin_types": p.skin_types,
                "image_url": p.image_url,
                "composition": composition_text(p),
            }
            for p in products
        ],
    }
