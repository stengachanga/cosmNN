"""Парсинг сайтов производителей: конфигурируемые источники, robots.txt,
rate limiting, дедупликация, очередь модерации, журнал сеанса.

Конфигурация источника (JSON, без изменения кода):
  product_url_pattern  — regex: какие URL считаются страницами средств (обязателен
                         для точного отбора; без него берутся все ссылки страницы)
  category_url_pattern — regex: страницы каталога, которые нужно обойти в поисках
                         ссылок на средства (двухуровневый обход)
  max_pages            — лимит страниц средств за сеанс (по умолчанию 30)
  name, brand, ingredients, description, category — CSS-селекторы полей
  image                — CSS-селектор картинки средства (берётся src)
  brand_static, category_static — фиксированные значения для всего источника
"""

import re
import threading
import time
import urllib.robotparser
from datetime import datetime
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import (
    ParseSession,
    ParseSessionStatus,
    ParseSource,
    ProductSource,
    ProductStatus,
)
from app.services import products as products_service

USER_AGENT = "CosmetologSiteBot/1.0 (+catalog import for internal reference)"
REQUEST_DELAY_SECONDS = 1.0  # ≤1 запроса в секунду на источник
FAILURE_RATE_THRESHOLD = 0.5  # >50% ошибок = сбой источника (вероятно, сменилась вёрстка)
DEFAULT_MAX_PAGES = 30
MAX_CATEGORY_PAGES = 15


def _get_robots(base_url: str) -> urllib.robotparser.RobotFileParser:
    parsed = urlparse(base_url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = urllib.robotparser.RobotFileParser()
    try:
        resp = httpx.get(robots_url, headers={"User-Agent": USER_AGENT}, timeout=15)
        rp.parse(resp.text.splitlines() if resp.status_code == 200 else [])
    except httpx.HTTPError:
        rp.parse([])
    return rp


def _select_text(soup: BeautifulSoup, selector: str) -> str:
    if not selector:
        return ""
    node = soup.select_one(selector)
    return node.get_text(" ", strip=True) if node else ""


def _select_attr(soup: BeautifulSoup, selector: str, attr: str) -> str:
    if not selector:
        return ""
    node = soup.select_one(selector)
    return node.get(attr, "") if node else ""


def _page_links(html: str, page_url: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    links: list[str] = []
    for a in soup.find_all("a", href=True):
        full = urljoin(page_url, a["href"]).split("#")[0]
        if full.startswith("http") and full not in links:
            links.append(full)
    return links


def extract_product_page(html: str, url: str, config: dict) -> dict:
    """Извлекает поля карточки со страницы средства по CSS-селекторам источника."""
    soup = BeautifulSoup(html, "html.parser")
    image = _select_attr(soup, config.get("image", ""), "src")
    if not image:
        image = _select_attr(soup, 'meta[property="og:image"]', "content")
    return {
        "name": _select_text(soup, config.get("name", "h1")),
        "brand": _select_text(soup, config.get("brand", "")) or config.get("brand_static", ""),
        "composition": _select_text(soup, config.get("ingredients", "")),
        "description": _select_text(soup, config.get("description", "")),
        "category": _select_text(soup, config.get("category", ""))
        or config.get("category_static", ""),
        "image_url": urljoin(url, image) if image else "",
        "source_url": url,
    }


def _log(db: Session, session: ParseSession, message: str) -> None:
    session.log = (session.log or "") + f"[{datetime.utcnow():%H:%M:%S}] {message}\n"
    db.commit()


def _import_extracted(db: Session, session: ParseSession, data: dict) -> None:
    """Создаёт запись в очереди модерации или предложение обновления дубликата."""
    duplicate = products_service.find_duplicate(db, data.get("brand", ""), data["name"])
    if duplicate:
        products_service.create_update_proposal(
            db, duplicate, data, source_url=data.get("source_url", "")
        )
        session.duplicates_found += 1
        _log(db, session, f"Дубликат: {data['name']} → предложение обновления #{duplicate.id}")
        return

    note = "" if data.get("composition") else "Состав отсутствует на странице источника"
    products_service.create_product(
        db,
        name=data["name"],
        brand=data.get("brand", ""),
        category=data.get("category", ""),
        description=data.get("description", ""),
        composition=data.get("composition", ""),
        image_url=data.get("image_url", ""),
        source=ProductSource.PARSING,
        source_url=data.get("source_url", ""),
        status=ProductStatus.PENDING,
        moderation_note=note,
    )
    session.products_created += 1


def _matches(pattern: str, url: str) -> bool:
    return bool(re.search(pattern, url)) if pattern else True


def collect_product_urls(
    client: httpx.Client,
    robots: urllib.robotparser.RobotFileParser,
    base_url: str,
    config: dict,
    db: Session | None = None,
    session: ParseSession | None = None,
) -> list[str]:
    """Собирает URL страниц средств: с базовой страницы и, при наличии
    category_url_pattern, со страниц каталога вторым уровнем."""
    product_pattern = config.get("product_url_pattern", "")
    category_pattern = config.get("category_url_pattern", "")

    base_resp = client.get(base_url)
    base_resp.raise_for_status()
    links = _page_links(base_resp.text, str(base_resp.url))

    product_urls = [u for u in links if u != base_url and _matches(product_pattern, u)]

    if category_pattern:
        category_urls = [u for u in links if re.search(category_pattern, u)][:MAX_CATEGORY_PAGES]
        for cat_url in category_urls:
            if session is not None and db is not None:
                db.refresh(session)
                if session.stop_requested:
                    break
            if not robots.can_fetch(USER_AGENT, cat_url):
                continue
            time.sleep(REQUEST_DELAY_SECONDS)
            try:
                resp = client.get(cat_url)
                resp.raise_for_status()
            except httpx.HTTPError:
                continue
            for u in _page_links(resp.text, str(resp.url)):
                if u != cat_url and _matches(product_pattern, u) and u not in product_urls:
                    product_urls.append(u)

    # Без явного паттерна товара отсекаем хотя бы саму категорию/базу
    if not product_pattern:
        product_urls = [u for u in product_urls if u.rstrip("/") != base_url.rstrip("/")]
    return product_urls


def parse_single_url(db: Session, source: ParseSource, url: str) -> dict:
    """Добавление одного средства по URL страницы источника (в очередь модерации)."""
    config = source.config or {}
    pattern = config.get("product_url_pattern", "")
    if pattern and not _matches(pattern, url):
        raise ValueError(
            "URL не похож на страницу средства этого источника "
            "(не подходит под product_url_pattern)"
        )
    robots = _get_robots(source.base_url)
    if not robots.can_fetch(USER_AGENT, url):
        raise ValueError("Страница запрещена в robots.txt источника")
    resp = httpx.get(url, headers={"User-Agent": USER_AGENT}, timeout=30, follow_redirects=True)
    resp.raise_for_status()
    data = extract_product_page(resp.text, url, config)
    if not data["name"]:
        raise ValueError("Не удалось извлечь название средства (проверьте конфигурацию селекторов)")

    duplicate = products_service.find_duplicate(db, data.get("brand", ""), data["name"])
    if duplicate:
        products_service.create_update_proposal(db, duplicate, data, source_url=url)
        db.commit()
        return {"duplicate": True, "name": data["name"]}

    note = "" if data.get("composition") else "Состав отсутствует на странице источника"
    products_service.create_product(
        db,
        name=data["name"],
        brand=data.get("brand", ""),
        category=data.get("category", ""),
        description=data.get("description", ""),
        composition=data.get("composition", ""),
        image_url=data.get("image_url", ""),
        source=ProductSource.PARSING,
        source_url=url,
        status=ProductStatus.PENDING,
        moderation_note=note,
    )
    db.commit()
    return {"duplicate": False, "name": data["name"]}


def run_parse_session(session_id: int) -> None:
    """Тело сеанса парсинга: выполняется в фоновом потоке."""
    db = SessionLocal()
    try:
        session = db.get(ParseSession, session_id)
        source = session.source
        config = source.config or {}
        max_pages = int(config.get("max_pages", DEFAULT_MAX_PAGES))
        robots = _get_robots(source.base_url)
        client = httpx.Client(
            headers={"User-Agent": USER_AGENT}, timeout=30, follow_redirects=True
        )

        if not robots.can_fetch(USER_AGENT, source.base_url):
            _log(db, session, "Каталог запрещён в robots.txt — сеанс прерван")
            session.status = ParseSessionStatus.FAILED
            session.finished_at = datetime.utcnow()
            db.commit()
            return

        if not config.get("product_url_pattern"):
            _log(
                db,
                session,
                "Внимание: product_url_pattern не задан — будут обработаны все ссылки "
                "страницы, включая нетоварные. Рекомендуется задать паттерн.",
            )

        urls = collect_product_urls(
            client, robots, source.base_url, config, db=db, session=session
        )
        _log(db, session, f"Найдено страниц средств: {len(urls)}")
        if len(urls) > max_pages:
            _log(db, session, f"Лимит сеанса: обрабатываем первые {max_pages} (max_pages)")
            urls = urls[:max_pages]

        for url in urls:
            db.refresh(session)
            if session.stop_requested:
                session.status = ParseSessionStatus.STOPPED
                _log(db, session, "Сеанс остановлен врачом")
                break

            if not robots.can_fetch(USER_AGENT, url):
                _log(db, session, f"Пропуск (robots.txt): {url}")
                continue

            time.sleep(REQUEST_DELAY_SECONDS)
            session.pages_processed += 1
            try:
                resp = client.get(url)
                resp.raise_for_status()
                data = extract_product_page(resp.text, url, config)
                if not data["name"]:
                    raise ValueError("не извлечено название")
                _import_extracted(db, session, data)
            except Exception as exc:  # noqa: BLE001 — ошибки страницы не роняют сеанс
                session.errors_count += 1
                _log(db, session, f"Ошибка на {url}: {exc}")
            db.commit()

        if session.status == ParseSessionStatus.RUNNING:
            failure_rate = session.errors_count / max(session.pages_processed, 1)
            if failure_rate > FAILURE_RATE_THRESHOLD:
                session.status = ParseSessionStatus.FAILED
                _log(
                    db,
                    session,
                    "Более 50% страниц с ошибками — вероятно, источник изменил вёрстку. "
                    "Обновите конфигурацию селекторов.",
                )
            else:
                session.status = ParseSessionStatus.FINISHED
        session.finished_at = datetime.utcnow()
        db.commit()
    except Exception as exc:  # noqa: BLE001 — фиксируем крах сеанса в журнале
        session = db.get(ParseSession, session_id)
        if session:
            session.status = ParseSessionStatus.FAILED
            session.finished_at = datetime.utcnow()
            _log(db, session, f"Сбой сеанса: {exc}")
            db.commit()
    finally:
        db.close()


def start_session(db: Session, source: ParseSource) -> ParseSession:
    session = ParseSession(source_id=source.id)
    db.add(session)
    db.commit()
    thread = threading.Thread(target=run_parse_session, args=(session.id,), daemon=True)
    thread.start()
    return session
