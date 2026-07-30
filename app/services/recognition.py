"""Распознавание препаратов, брошюр и каталогов: PDF (текстовый слой),
OCR для фото/сканов, структурирование в черновые карточки."""

import io
import re
from pathlib import Path

from app.config import settings

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".pdf"}

# Маркеры начала состава в тексте брошюры
_COMPOSITION_MARKERS = re.compile(
    r"(?:состав|ingredients|inci)\s*[:\-]", re.IGNORECASE
)
# Маркеры назначения
_PURPOSE_MARKERS = re.compile(
    r"(?:назначение|применение|для чего|purpose)\s*[:\-]", re.IGNORECASE
)


class RecognitionError(Exception):
    """Файл не удалось распознать (нечитаемый, неподдерживаемый и т.п.)."""


def validate_upload(filename: str, size: int) -> None:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise RecognitionError(
            f"Формат «{ext or 'без расширения'}» не поддерживается. "
            "Загрузите JPEG, PNG или PDF."
        )
    if size > settings.max_upload_bytes:
        raise RecognitionError("Файл больше 20 МБ. Загрузите файл меньшего размера.")


def _ocr_image(image_bytes: bytes) -> str:
    from PIL import Image
    import pytesseract

    if settings.tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
    image = Image.open(io.BytesIO(image_bytes))
    try:
        return pytesseract.image_to_string(image, lang="rus+eng")
    except pytesseract.TesseractNotFoundError as exc:
        raise RecognitionError(
            "Tesseract OCR не установлен. Установите его и задайте TESSERACT_CMD в .env."
        ) from exc


def extract_text(file_bytes: bytes, filename: str) -> str:
    """PDF с текстовым слоем — напрямую; фото и сканы — через OCR (rus+eng)."""
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        import pdfplumber

        pages_text: list[str] = []
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                pages_text.append(page.extract_text() or "")
        text = "\n\n".join(pages_text).strip()
        if text:
            return text
        # Текстового слоя нет — прогоняем страницы через OCR
        ocr_parts: list[str] = []
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                image = page.to_image(resolution=200).original
                buf = io.BytesIO()
                image.save(buf, format="PNG")
                ocr_parts.append(_ocr_image(buf.getvalue()))
        return "\n\n".join(ocr_parts).strip()
    return _ocr_image(file_bytes).strip()


def structure_products(text: str) -> list[dict]:
    """Выделяет из текста черновые карточки: название, бренд, назначение, состав.

    Одна брошюра может описывать несколько средств: блоки разделяются по
    маркерам состава — каждый блок с составом трактуется как одно средство.
    """
    if not text or len(text.strip()) < 20:
        raise RecognitionError(
            "Не удалось извлечь читаемый текст. Загрузите файл лучшего качества."
        )

    markers = list(_COMPOSITION_MARKERS.finditer(text))
    if not markers:
        # Состав не найден: одна карточка без состава, название — первая осмысленная строка
        return [_build_draft(text, composition="")]

    drafts: list[dict] = []
    block_start = 0
    for i, marker in enumerate(markers):
        block_end = markers[i + 1].start() if i + 1 < len(markers) else len(text)
        header = text[block_start:marker.start()]
        composition_chunk = text[marker.end():block_end]
        # Состав заканчивается на пустой строке или конце блока
        composition = re.split(r"\n\s*\n", composition_chunk.strip(), maxsplit=1)[0]
        composition = " ".join(composition.split())
        drafts.append(_build_draft(header, composition=composition))
        block_start = block_end
    return drafts


def _first_meaningful_line(chunk: str) -> str:
    for line in chunk.splitlines():
        line = line.strip()
        if len(line) >= 3 and not line.isdigit():
            return line[:255]
    return ""


def _build_draft(header: str, composition: str) -> dict:
    name = _first_meaningful_line(header)
    purpose = ""
    purpose_match = _PURPOSE_MARKERS.search(header)
    if purpose_match:
        tail = header[purpose_match.end():]
        purpose = " ".join(tail.strip().splitlines()[0].split()) if tail.strip() else ""
    # Бренд эвристикой: строка ПЕРЕД названием, если она короткая и в верхнем регистре
    brand = ""
    lines = [line.strip() for line in header.splitlines() if line.strip()]
    if name in lines:
        idx = lines.index(name)
        if idx > 0 and len(lines[idx - 1]) <= 40 and lines[idx - 1].isupper():
            brand = lines[idx - 1].title()
    return {
        "name": name or "Нераспознанное средство",
        "brand": brand,
        "purpose": purpose,
        "composition": composition,
    }


def save_upload(file_bytes: bytes, filename: str) -> str:
    """Сохраняет исходный файл для визуальной сверки при модерации; возвращает имя."""
    import uuid

    ext = Path(filename).suffix.lower()
    stored_name = f"{uuid.uuid4().hex}{ext}"
    (settings.uploads_dir / stored_name).write_bytes(file_bytes)
    return stored_name
