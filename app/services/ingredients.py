"""Справочник компонентов: INCI-имена, русские синонимы, fuzzy-подсказки."""

from difflib import get_close_matches

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Ingredient, IngredientSynonym


def find_ingredient(db: Session, raw_name: str) -> Ingredient | None:
    """Ищет компонент по INCI-имени или синониму (без учёта регистра)."""
    name = raw_name.strip()
    if not name:
        return None
    stmt = select(Ingredient).where(func.lower(Ingredient.inci_name) == name.lower())
    ingredient = db.scalars(stmt).first()
    if ingredient:
        return ingredient
    stmt = (
        select(Ingredient)
        .join(IngredientSynonym)
        .where(func.lower(IngredientSynonym.name) == name.lower())
    )
    return db.scalars(stmt).first()


def get_or_create_ingredient(db: Session, raw_name: str) -> Ingredient:
    """Возвращает компонент справочника; неизвестный создаёт со статусом «требует проверки»."""
    ingredient = find_ingredient(db, raw_name)
    if ingredient:
        return ingredient
    ingredient = Ingredient(inci_name=raw_name.strip(), needs_review=True)
    db.add(ingredient)
    db.flush()
    return ingredient


def suggest_ingredients(db: Session, query: str, limit: int = 10) -> list[dict]:
    """Автодополнение по частичному совпадению INCI-имени или синонима."""
    q = query.strip().lower()
    if not q:
        return []
    pattern = f"%{q}%"
    stmt = (
        select(Ingredient)
        .outerjoin(IngredientSynonym)
        .where(
            or_(
                func.lower(Ingredient.inci_name).like(pattern),
                func.lower(IngredientSynonym.name).like(pattern),
            )
        )
        .distinct()
        .limit(limit)
    )
    result = []
    for ing in db.scalars(stmt):
        synonyms = [s.name for s in ing.synonyms]
        label = ing.inci_name
        if synonyms:
            label = f"{ing.inci_name} ({synonyms[0]})"
        result.append({"id": ing.id, "inci_name": ing.inci_name, "label": label})
    return result


def fuzzy_match(db: Session, raw_name: str, cutoff: float = 0.75) -> Ingredient | None:
    """Ближайший компонент справочника для распознанного с опечаткой имени (OCR)."""
    names: dict[str, int] = {}
    for ing in db.scalars(select(Ingredient)):
        names[ing.inci_name.lower()] = ing.id
        for syn in ing.synonyms:
            names[syn.name.lower()] = ing.id
    matches = get_close_matches(raw_name.strip().lower(), list(names), n=1, cutoff=cutoff)
    if not matches:
        return None
    return db.get(Ingredient, names[matches[0]])
