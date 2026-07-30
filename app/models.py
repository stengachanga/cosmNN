import enum
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ProductSource(str, enum.Enum):
    MANUAL = "manual"
    PARSING = "parsing"
    BROCHURE = "brochure"


class ProductStatus(str, enum.Enum):
    PUBLISHED = "published"
    PENDING = "pending"
    REJECTED = "rejected"


class Ingredient(Base):
    __tablename__ = "ingredients"

    id: Mapped[int] = mapped_column(primary_key=True)
    inci_name: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)

    synonyms: Mapped[list["IngredientSynonym"]] = relationship(
        back_populates="ingredient", cascade="all, delete-orphan"
    )


class IngredientSynonym(Base):
    __tablename__ = "ingredient_synonyms"
    __table_args__ = (UniqueConstraint("ingredient_id", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id"))
    name: Mapped[str] = mapped_column(String(255), index=True)

    ingredient: Mapped[Ingredient] = relationship(back_populates="synonyms")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    brand: Mapped[str] = mapped_column(String(255), default="")
    manufacturer: Mapped[str] = mapped_column(String(255), default="")
    category: Mapped[str] = mapped_column(String(100), default="")
    purpose: Mapped[str] = mapped_column(Text, default="")
    skin_types: Mapped[str] = mapped_column(String(255), default="")  # через запятую
    description: Mapped[str] = mapped_column(Text, default="")
    # Ключ дедупликации: нормализованные бренд + название
    norm_key: Mapped[str] = mapped_column(String(512), index=True)
    source: Mapped[ProductSource] = mapped_column(Enum(ProductSource), default=ProductSource.MANUAL)
    source_url: Mapped[str] = mapped_column(String(1000), default="")
    # Файл брошюры/фото, из которого распознана карточка (для сверки при модерации)
    source_file: Mapped[str] = mapped_column(String(500), default="")
    # Фото средства (URL с сайта производителя или из каталога)
    image_url: Mapped[str] = mapped_column(String(1000), default="")
    status: Mapped[ProductStatus] = mapped_column(Enum(ProductStatus), default=ProductStatus.PENDING)
    moderation_note: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    ingredients: Mapped[list["ProductIngredient"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductIngredient.position",
    )


class ProductIngredient(Base):
    __tablename__ = "product_ingredients"
    __table_args__ = (UniqueConstraint("product_id", "ingredient_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id"))
    position: Mapped[int] = mapped_column(Integer, default=0)

    product: Mapped[Product] = relationship(back_populates="ingredients")
    ingredient: Mapped[Ingredient] = relationship()


class UpdateProposal(Base):
    """Предложение обновить существующую карточку данными из парсинга/распознавания."""

    __tablename__ = "update_proposals"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    data: Mapped[dict] = mapped_column(JSON)
    source_url: Mapped[str] = mapped_column(String(1000), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    product: Mapped[Product] = relationship()


class ParseSource(Base):
    __tablename__ = "parse_sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    base_url: Mapped[str] = mapped_column(String(1000))
    # Конфигурация извлечения: CSS-селекторы без изменения кода
    # {"product_link": "...", "name": "...", "brand": "...",
    #  "ingredients": "...", "description": "...", "category": "..."}
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ParseSessionStatus(str, enum.Enum):
    RUNNING = "running"
    FINISHED = "finished"
    STOPPED = "stopped"
    FAILED = "failed"


class ParseSession(Base):
    __tablename__ = "parse_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("parse_sources.id"))
    status: Mapped[ParseSessionStatus] = mapped_column(
        Enum(ParseSessionStatus), default=ParseSessionStatus.RUNNING
    )
    pages_processed: Mapped[int] = mapped_column(Integer, default=0)
    products_created: Mapped[int] = mapped_column(Integer, default=0)
    duplicates_found: Mapped[int] = mapped_column(Integer, default=0)
    errors_count: Mapped[int] = mapped_column(Integer, default=0)
    log: Mapped[str] = mapped_column(Text, default="")
    stop_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    source: Mapped[ParseSource] = relationship()
