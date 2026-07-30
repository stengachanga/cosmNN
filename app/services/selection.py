"""Подбор средств по компонентам: включаемые (AND), исключаемые, фильтры."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Product, ProductIngredient, ProductStatus


def select_products(
    db: Session,
    *,
    include_ids: list[int],
    exclude_ids: list[int],
    skin_type: str = "",
    category: str = "",
) -> list[Product]:
    stmt = select(Product).where(Product.status == ProductStatus.PUBLISHED)

    # Все желаемые компоненты обязаны присутствовать (AND)
    for ingredient_id in include_ids:
        stmt = stmt.where(
            Product.id.in_(
                select(ProductIngredient.product_id).where(
                    ProductIngredient.ingredient_id == ingredient_id
                )
            )
        )

    # Ни один исключаемый компонент не должен присутствовать
    if exclude_ids:
        stmt = stmt.where(
            Product.id.not_in(
                select(ProductIngredient.product_id).where(
                    ProductIngredient.ingredient_id.in_(exclude_ids)
                )
            )
        )

    if skin_type:
        stmt = stmt.where(func.lower(Product.skin_types).like(f"%{skin_type.lower()}%"))
    if category:
        stmt = stmt.where(Product.category == category)

    return list(db.scalars(stmt.order_by(Product.brand, Product.name)))
