from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.services_catalog import SERVICES, get_service
from app.templating import templates

router = APIRouter()

DOCTOR = {
    "full_name": "Таболина Александра Андреевна",
    "specialties": "Врач-косметолог, дерматолог",
    "city": "Нижний Новгород",
    "experience_years": 5,
    "rating": "4.8",
    "prodoctorov_url": "https://prodoctorov.ru/nnovgorod/vrach/972996-tabolina/",
    "education": [
        {
            "year": 2021,
            "place": "Приволжский исследовательский медицинский университет",
            "title": "Лечебное дело",
            "kind": "Базовое образование",
        },
        {
            "year": 2025,
            "place": "Приволжский исследовательский медицинский университет",
            "title": "Дерматовенерология",
            "kind": "Ординатура",
        },
        {
            "year": 2025,
            "place": "Приволжский исследовательский медицинский университет",
            "title": "Косметология",
            "kind": "Переподготовка",
        },
    ],
    "qualifications": [
        "«Онконастороженность. Ранняя диагностика онкологических заболеваний в практике "
        "врача первичного звена», Академия постдипломного образования ФГБУ ФНКЦ ФМБА России (2022)",
        "«Современные проблемы иммунопрофилактики», ФГБУ ГНЦ ФМБЦ им. А.И. Бурназяна ФМБА России (2023)",
        "Семинар «Стратегия Step by step: взгляд на лечение АГ через призму клинических "
        "рекомендаций», Российское кардиологическое общество (2023)",
    ],
    "reviews": [
        {
            "rating": "4.8",
            "text": "Встреча прошла отлично! Как специалист Александра Андреевна вызвала у меня "
            "доверие. Приём начался вовремя, мне уделили минут 40. Доктор провела осмотр, "
            "назначила лечение — уже есть улучшения. Дала советы по дополнительному уходу.",
        },
        {
            "rating": "5.0",
            "text": "Я в восхищении от трепетного подхода, от чуткости и желания превосходно "
            "выполнить свою работу. Очень тщательно всё объясняет, развеивает страхи. "
            "Я пациентка тревожная, но врач смогла найти подход. Я ей доверяю.",
        },
        {
            "rating": "5.0",
            "text": "Обратилась с сухостью кожи вокруг глаз. Очень понравились внимательность "
            "к деталям и перфекционизм врача: кроме подбора и проведения процедур был "
            "предложен грамотный уход.",
        },
    ],
}


def booking_link(service_slug: str = "") -> str:
    if not settings.bot_username:
        return "#telegram-bot"
    start = f"booking_{service_slug}" if service_slug else "booking"
    return f"https://t.me/{settings.bot_username}?start={start}"


def _ctx(request: Request, **extra) -> dict:
    return {
        "request": request,
        "doctor": DOCTOR,
        "services": SERVICES,
        "booking_link": booking_link,
        **extra,
    }


@router.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(request, "index.html", _ctx(request))


@router.get("/uslugi", response_class=HTMLResponse)
def services_page(request: Request):
    return templates.TemplateResponse(request, "services.html", _ctx(request))


@router.get("/uslugi/{slug}", response_class=HTMLResponse)
def service_detail(request: Request, slug: str):
    service = get_service(slug)
    if not service:
        return templates.TemplateResponse(request, "404.html", _ctx(request), status_code=404)
    return templates.TemplateResponse(request, "service_detail.html", _ctx(request, service=service))


@router.get("/podbor", response_class=HTMLResponse)
def selection_page(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, "selection.html", _ctx(request))


@router.get("/privacy", response_class=HTMLResponse)
def privacy(request: Request):
    return templates.TemplateResponse(request, "privacy.html", _ctx(request))


@router.get("/disclaimer", response_class=HTMLResponse)
def disclaimer(request: Request):
    return templates.TemplateResponse(request, "disclaimer.html", _ctx(request))
