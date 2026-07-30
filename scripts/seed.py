"""Первичное наполнение базы: стартовый справочник INCI-компонентов
с русскими синонимами и несколько демонстрационных средств.

Использование: .venv\\Scripts\\python scripts\\seed.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models import Ingredient, IngredientSynonym, ProductStatus  # noqa: E402
from app.services.ingredients import find_ingredient  # noqa: E402
from app.services.products import create_product, find_duplicate  # noqa: E402

# INCI-имя -> русские синонимы
INCI_STARTER: dict[str, list[str]] = {
    "Aqua": ["вода"],
    "Glycerin": ["глицерин"],
    "Hyaluronic Acid": ["гиалуроновая кислота", "гиалуронат"],
    "Sodium Hyaluronate": ["гиалуронат натрия"],
    "Niacinamide": ["ниацинамид", "витамин B3"],
    "Retinol": ["ретинол", "витамин A"],
    "Ascorbic Acid": ["аскорбиновая кислота", "витамин C"],
    "Tocopherol": ["токоферол", "витамин E"],
    "Panthenol": ["пантенол", "провитамин B5"],
    "Salicylic Acid": ["салициловая кислота", "BHA"],
    "Glycolic Acid": ["гликолевая кислота"],
    "Lactic Acid": ["молочная кислота"],
    "Mandelic Acid": ["миндальная кислота"],
    "Azelaic Acid": ["азелаиновая кислота"],
    "Ceramide NP": ["церамид NP", "церамиды"],
    "Squalane": ["сквалан"],
    "Urea": ["мочевина"],
    "Allantoin": ["аллантоин"],
    "Zinc PCA": ["цинк PCA"],
    "Centella Asiatica Extract": ["центелла азиатская", "экстракт центеллы"],
    "Aloe Barbadensis Leaf Juice": ["сок алоэ", "алоэ вера"],
    "Chamomilla Recutita Extract": ["экстракт ромашки"],
    "Peptides": ["пептиды"],
    "Collagen": ["коллаген"],
    "Caffeine": ["кофеин"],
    "Titanium Dioxide": ["диоксид титана"],
    "Zinc Oxide": ["оксид цинка"],
    "Parfum": ["отдушка", "парфюмерная композиция", "fragrance"],
    "Alcohol Denat.": ["денатурированный спирт"],
    "Phenoxyethanol": ["феноксиэтанол"],
    "Butylene Glycol": ["бутиленгликоль"],
    "Dimethicone": ["диметикон"],
    "Cetearyl Alcohol": ["цетеариловый спирт"],
    "Shea Butter": ["масло ши", "карите", "Butyrospermum Parkii Butter"],
    "Jojoba Oil": ["масло жожоба", "Simmondsia Chinensis Seed Oil"],
}

# Демо-средства, чтобы подбор работал сразу после установки
DEMO_PRODUCTS = [
    {
        "name": "Увлажняющая сыворотка с гиалуроновой кислотой",
        "brand": "DemoLab",
        "category": "увлажнение",
        "purpose": "Интенсивное увлажнение обезвоженной кожи",
        "skin_types": "сухая, нормальная, чувствительная",
        "composition": "Aqua, Glycerin, Sodium Hyaluronate, Panthenol, Allantoin, Phenoxyethanol",
        "description": "Лёгкая сыворотка для ежедневного увлажнения.",
    },
    {
        "name": "Себорегулирующий тоник с ниацинамидом",
        "brand": "DemoLab",
        "category": "очищение",
        "purpose": "Сужение пор и контроль жирного блеска",
        "skin_types": "жирная, комбинированная",
        "composition": "Aqua, Niacinamide, Zinc PCA, Salicylic Acid, Butylene Glycol, Phenoxyethanol",
        "description": "Тоник для кожи, склонной к воспалениям.",
    },
    {
        "name": "Восстанавливающий крем с церамидами",
        "brand": "DemoCare",
        "category": "питание",
        "purpose": "Восстановление защитного барьера кожи",
        "skin_types": "сухая, чувствительная",
        "composition": "Aqua, Ceramide NP, Squalane, Shea Butter, Cetearyl Alcohol, Tocopherol, Phenoxyethanol",
        "description": "Плотный крем для повреждённого барьера, без отдушек.",
    },
]


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        added_ing = 0
        for inci, synonyms in INCI_STARTER.items():
            if find_ingredient(db, inci):
                continue
            ingredient = Ingredient(inci_name=inci, needs_review=False)
            ingredient.synonyms = [IngredientSynonym(name=s) for s in synonyms]
            db.add(ingredient)
            added_ing += 1
        db.commit()

        added_prod = 0
        for data in DEMO_PRODUCTS:
            if find_duplicate(db, data["brand"], data["name"]):
                continue
            create_product(db, **data, status=ProductStatus.PUBLISHED)
            added_prod += 1
        db.commit()
        print(f"Добавлено компонентов: {added_ing}, демо-средств: {added_prod}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
