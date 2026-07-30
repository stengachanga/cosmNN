import re


def normalize_text(value: str) -> str:
    """Нормализация для дедупликации: нижний регистр, буква ё → е, без пунктуации."""
    value = value.lower().replace("ё", "е")
    value = re.sub(r"[^a-zа-я0-9]+", " ", value)
    return " ".join(value.split())


def product_norm_key(brand: str, name: str) -> str:
    return f"{normalize_text(brand)}|{normalize_text(name)}"


def split_ingredients(raw: str) -> list[str]:
    """Разбивает строку состава на компоненты (разделители: запятая, точка с запятой, •)."""
    parts = re.split(r"[,;•·|]", raw)
    return [p.strip(" .\n\t") for p in parts if p.strip(" .\n\t")]
