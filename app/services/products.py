"""Карточки средств: CRUD, состав, дедупликация, модерация, поиск."""

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import (
    Ingredient,
    Product,
    ProductIngredient,
    ProductSource,
    ProductStatus,
    UpdateProposal,
)
from app.normalize import product_norm_key, split_ingredients
from app.services.ingredients import get_or_create_ingredient


def find_duplicate(db: Session, brand: str, name: str, exclude_id: int | None = None) -> Product | None:
    key = product_norm_key(brand, name)
    stmt = select(Product).where(Product.norm_key == key, Product.status != ProductStatus.REJECTED)
    if exclude_id:
        stmt = stmt.where(Product.id != exclude_id)
    return db.scalars(stmt).first()


def set_composition(db: Session, product: Product, raw_composition: str) -> None:
    """Заменяет состав продукта: строка состава → упорядоченные ссылки на справочник."""
    product.ingredients.clear()
    db.flush()
    for position, raw_name in enumerate(split_ingredients(raw_composition)):
        ingredient = get_or_create_ingredient(db, raw_name)
        product.ingredients.append(
            ProductIngredient(ingredient_id=ingredient.id, position=position)
        )


def composition_text(product: Product) -> str:
    return ", ".join(pi.ingredient.inci_name for pi in product.ingredients)


def create_product(
    db: Session,
    *,
    name: str,
    brand: str = "",
    manufacturer: str = "",
    category: str = "",
    purpose: str = "",
    skin_types: str = "",
    description: str = "",
    composition: str = "",
    source: ProductSource = ProductSource.MANUAL,
    source_url: str = "",
    source_file: str = "",
    image_url: str = "",
    status: ProductStatus = ProductStatus.PENDING,
    moderation_note: str = "",
) -> Product:
    product = Product(
        name=name,
        brand=brand,
        manufacturer=manufacturer,
        category=category,
        purpose=purpose,
        skin_types=skin_types,
        description=description,
        norm_key=product_norm_key(brand, name),
        source=source,
        source_url=source_url,
        source_file=source_file,
        image_url=image_url,
        status=status,
        moderation_note=moderation_note,
    )
    db.add(product)
    db.flush()
    if composition:
        set_composition(db, product, composition)
    return product


def update_product_fields(
    db: Session,
    product: Product,
    *,
    name: str,
    brand: str,
    manufacturer: str,
    category: str,
    purpose: str,
    skin_types: str,
    description: str,
    composition: str,
) -> None:
    product.name = name
    product.brand = brand
    product.manufacturer = manufacturer
    product.category = category
    product.purpose = purpose
    product.skin_types = skin_types
    product.description = description
    product.norm_key = product_norm_key(brand, name)
    set_composition(db, product, composition)


def create_update_proposal(db: Session, product: Product, data: dict, source_url: str = "") -> UpdateProposal:
    proposal = UpdateProposal(product_id=product.id, data=data, source_url=source_url)
    db.add(proposal)
    db.flush()
    return proposal


def search_products(
    db: Session,
    *,
    query: str = "",
    category: str = "",
    status: ProductStatus | None = None,
) -> list[Product]:
    stmt = select(Product).order_by(Product.created_at.desc())
    if status:
        stmt = stmt.where(Product.status == status)
    if category:
        stmt = stmt.where(Product.category == category)
    if query:
        pattern = f"%{query.lower()}%"
        ingredient_match = (
            select(ProductIngredient.product_id)
            .join(Ingredient)
            .where(func.lower(Ingredient.inci_name).like(pattern))
        )
        stmt = stmt.where(
            or_(
                func.lower(Product.name).like(pattern),
                func.lower(Product.brand).like(pattern),
                func.lower(Product.category).like(pattern),
                Product.id.in_(ingredient_match),
            )
        )
    return list(db.scalars(stmt))


def moderation_queue(db: Session) -> list[Product]:
    stmt = (
        select(Product)
        .where(Product.status == ProductStatus.PENDING)
        .order_by(Product.created_at.asc())
    )
    return list(db.scalars(stmt))
