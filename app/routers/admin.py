import json

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import (
    ParseSession,
    ParseSource,
    Product,
    ProductSource,
    ProductStatus,
    UpdateProposal,
)
from app.security import (
    SESSION_COOKIE,
    check_credentials,
    make_session_token,
    require_admin,
)
from app.services import parsing, products as products_service, recognition
from app.services.ingredients import fuzzy_match
from app.services.products import composition_text
from app.templating import templates

router = APIRouter(prefix="/admin")


def _ctx(request: Request, **extra) -> dict:
    return {"request": request, **extra}


# --- Аутентификация ---------------------------------------------------------


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request):
    return templates.TemplateResponse(request, "admin/login.html", _ctx(request, error=""))


@router.post("/login")
def login(request: Request, username: str = Form(...), password: str = Form(...)):
    if not check_credentials(username, password):
        return templates.TemplateResponse(
            request,
            "admin/login.html", _ctx(request, error="Неверный логин или пароль"), status_code=401
        )
    response = RedirectResponse(url="/admin", status_code=303)
    response.set_cookie(SESSION_COOKIE, make_session_token(), httponly=True, samesite="lax")
    return response


@router.post("/logout")
def logout():
    response = RedirectResponse(url="/admin/login", status_code=303)
    response.delete_cookie(SESSION_COOKIE)
    return response


# --- Средства: список, поиск, CRUD ------------------------------------------


@router.get("", response_class=HTMLResponse)
def products_list(
    request: Request,
    q: str = "",
    category: str = "",
    db: Session = Depends(get_db),
):
    if redirect := require_admin(request):
        return redirect
    products = products_service.search_products(db, query=q, category=category)
    pending_count = len(products_service.moderation_queue(db))
    categories = sorted({p.category for p in db.scalars(select(Product)) if p.category})
    return templates.TemplateResponse(
        request,
        "admin/products.html",
        _ctx(
            request,
            products=products,
            q=q,
            category=category,
            categories=categories,
            pending_count=pending_count,
            composition_text=composition_text,
        ),
    )


@router.get("/products/new", response_class=HTMLResponse)
def product_new_form(request: Request):
    if redirect := require_admin(request):
        return redirect
    return templates.TemplateResponse(
        request,
        "admin/product_form.html",
        _ctx(request, product=None, prefill={}, warning="", duplicate=None),
    )


@router.post("/products/new")
def product_create(
    request: Request,
    name: str = Form(...),
    brand: str = Form(""),
    manufacturer: str = Form(""),
    category: str = Form(""),
    purpose: str = Form(""),
    skin_types: str = Form(""),
    description: str = Form(""),
    composition: str = Form(""),
    image_url: str = Form(""),
    source_file: str = Form(""),
    force: str = Form(""),
    db: Session = Depends(get_db),
):
    if redirect := require_admin(request):
        return redirect
    duplicate = products_service.find_duplicate(db, brand, name)
    if duplicate and not force:
        prefill = {
            "name": name,
            "brand": brand,
            "manufacturer": manufacturer,
            "category": category,
            "purpose": purpose,
            "skin_types": skin_types,
            "description": description,
            "composition": composition,
            "image_url": image_url,
            "source_file": source_file,
        }
        return templates.TemplateResponse(
            request,
            "admin/product_form.html",
            _ctx(request, product=None, prefill=prefill, warning="", duplicate=duplicate),
        )
    source = ProductSource.BROCHURE if source_file else ProductSource.MANUAL
    status = ProductStatus.PUBLISHED
    products_service.create_product(
        db,
        name=name,
        brand=brand,
        manufacturer=manufacturer,
        category=category,
        purpose=purpose,
        skin_types=skin_types,
        description=description,
        composition=composition,
        image_url=image_url,
        source=source,
        source_file=source_file,
        status=status,
    )
    db.commit()
    return RedirectResponse(url="/admin", status_code=303)


@router.get("/products/{product_id}", response_class=HTMLResponse)
def product_edit_form(request: Request, product_id: int, db: Session = Depends(get_db)):
    if redirect := require_admin(request):
        return redirect
    product = db.get(Product, product_id)
    if not product:
        return RedirectResponse(url="/admin", status_code=303)
    return templates.TemplateResponse(
        request,
        "admin/product_form.html",
        _ctx(
            request,
            product=product,
            prefill={},
            warning="",
            duplicate=None,
            composition=composition_text(product),
        ),
    )


@router.post("/products/{product_id}")
def product_update(
    request: Request,
    product_id: int,
    name: str = Form(...),
    brand: str = Form(""),
    manufacturer: str = Form(""),
    category: str = Form(""),
    purpose: str = Form(""),
    skin_types: str = Form(""),
    description: str = Form(""),
    composition: str = Form(""),
    image_url: str = Form(""),
    db: Session = Depends(get_db),
):
    if redirect := require_admin(request):
        return redirect
    product = db.get(Product, product_id)
    if product:
        products_service.update_product_fields(
            db,
            product,
            name=name,
            brand=brand,
            manufacturer=manufacturer,
            category=category,
            purpose=purpose,
            skin_types=skin_types,
            description=description,
            composition=composition,
        )
        product.image_url = image_url
        db.commit()
    return RedirectResponse(url="/admin", status_code=303)


@router.post("/products/{product_id}/delete")
def product_delete(request: Request, product_id: int, db: Session = Depends(get_db)):
    if redirect := require_admin(request):
        return redirect
    product = db.get(Product, product_id)
    if product:
        db.delete(product)
        db.commit()
    return RedirectResponse(url="/admin", status_code=303)


# --- Очередь модерации -------------------------------------------------------


@router.get("/moderation", response_class=HTMLResponse)
def moderation(request: Request, db: Session = Depends(get_db)):
    if redirect := require_admin(request):
        return redirect
    queue = products_service.moderation_queue(db)
    proposals = list(db.scalars(select(UpdateProposal).order_by(UpdateProposal.created_at)))
    proposal_diffs = []
    for pr in proposals:
        current = {
            "name": pr.product.name,
            "brand": pr.product.brand,
            "category": pr.product.category,
            "description": pr.product.description,
            "composition": composition_text(pr.product),
        }
        diff = {
            field: {"current": current.get(field, ""), "proposed": value}
            for field, value in pr.data.items()
            if field in current and value and value != current.get(field, "")
        }
        proposal_diffs.append({"proposal": pr, "diff": diff})
    return templates.TemplateResponse(
        request,
        "admin/moderation.html",
        _ctx(
            request,
            queue=queue,
            proposal_diffs=proposal_diffs,
            composition_text=composition_text,
        ),
    )


@router.post("/moderation/{product_id}/approve")
def approve(request: Request, product_id: int, db: Session = Depends(get_db)):
    if redirect := require_admin(request):
        return redirect
    product = db.get(Product, product_id)
    if product:
        product.status = ProductStatus.PUBLISHED
        db.commit()
    return RedirectResponse(url="/admin/moderation", status_code=303)


@router.post("/moderation/{product_id}/reject")
def reject(request: Request, product_id: int, db: Session = Depends(get_db)):
    if redirect := require_admin(request):
        return redirect
    product = db.get(Product, product_id)
    if product:
        product.status = ProductStatus.REJECTED
        db.commit()
    return RedirectResponse(url="/admin/moderation", status_code=303)


@router.post("/proposals/{proposal_id}/apply")
def apply_proposal(request: Request, proposal_id: int, db: Session = Depends(get_db)):
    if redirect := require_admin(request):
        return redirect
    proposal = db.get(UpdateProposal, proposal_id)
    if proposal:
        product = proposal.product
        data = proposal.data
        products_service.update_product_fields(
            db,
            product,
            name=data.get("name") or product.name,
            brand=data.get("brand") or product.brand,
            manufacturer=product.manufacturer,
            category=data.get("category") or product.category,
            purpose=product.purpose,
            skin_types=product.skin_types,
            description=data.get("description") or product.description,
            composition=data.get("composition") or composition_text(product),
        )
        if data.get("source_url"):
            product.source_url = data["source_url"]
        if data.get("image_url"):
            product.image_url = data["image_url"]
        db.delete(proposal)
        db.commit()
    return RedirectResponse(url="/admin/moderation", status_code=303)


@router.post("/proposals/{proposal_id}/dismiss")
def dismiss_proposal(request: Request, proposal_id: int, db: Session = Depends(get_db)):
    if redirect := require_admin(request):
        return redirect
    proposal = db.get(UpdateProposal, proposal_id)
    if proposal:
        db.delete(proposal)
        db.commit()
    return RedirectResponse(url="/admin/moderation", status_code=303)


# --- Парсинг: источники, сеансы, добавление по URL ---------------------------


@router.get("/parsing", response_class=HTMLResponse)
def parsing_page(request: Request, db: Session = Depends(get_db)):
    if redirect := require_admin(request):
        return redirect
    sources = list(db.scalars(select(ParseSource).order_by(ParseSource.name)))
    sessions = list(
        db.scalars(select(ParseSession).order_by(ParseSession.started_at.desc()).limit(20))
    )
    return templates.TemplateResponse(
        request,
        "admin/parsing.html", _ctx(request, sources=sources, sessions=sessions, error="")
    )


@router.post("/parsing/sources")
def add_source(
    request: Request,
    name: str = Form(...),
    base_url: str = Form(...),
    config_json: str = Form("{}"),
    db: Session = Depends(get_db),
):
    if redirect := require_admin(request):
        return redirect
    try:
        config = json.loads(config_json or "{}")
    except json.JSONDecodeError:
        config = {}
    db.add(ParseSource(name=name, base_url=base_url, config=config))
    db.commit()
    return RedirectResponse(url="/admin/parsing", status_code=303)


@router.post("/parsing/sources/{source_id}/delete")
def delete_source(request: Request, source_id: int, db: Session = Depends(get_db)):
    if redirect := require_admin(request):
        return redirect
    source = db.get(ParseSource, source_id)
    if source:
        db.delete(source)
        db.commit()
    return RedirectResponse(url="/admin/parsing", status_code=303)


@router.post("/parsing/sources/{source_id}/run")
def run_parsing(request: Request, source_id: int, db: Session = Depends(get_db)):
    if redirect := require_admin(request):
        return redirect
    source = db.get(ParseSource, source_id)
    if source:
        parsing.start_session(db, source)
    return RedirectResponse(url="/admin/parsing", status_code=303)


@router.post("/parsing/sessions/{session_id}/stop")
def stop_parsing(request: Request, session_id: int, db: Session = Depends(get_db)):
    if redirect := require_admin(request):
        return redirect
    session = db.get(ParseSession, session_id)
    if session:
        session.stop_requested = True
        db.commit()
    return RedirectResponse(url="/admin/parsing", status_code=303)


@router.get("/parsing/sessions/{session_id}", response_class=HTMLResponse)
def session_report(request: Request, session_id: int, db: Session = Depends(get_db)):
    if redirect := require_admin(request):
        return redirect
    session = db.get(ParseSession, session_id)
    if not session:
        return RedirectResponse(url="/admin/parsing", status_code=303)
    return templates.TemplateResponse(request, "admin/parse_report.html", _ctx(request, session=session))


@router.post("/parsing/single-url")
def parse_single(
    request: Request,
    source_id: int = Form(...),
    url: str = Form(...),
    db: Session = Depends(get_db),
):
    if redirect := require_admin(request):
        return redirect
    source = db.get(ParseSource, source_id)
    error = ""
    if source:
        try:
            parsing.parse_single_url(db, source, url)
        except Exception as exc:  # noqa: BLE001 — показываем причину врачу
            error = str(exc)
    if error:
        sources = list(db.scalars(select(ParseSource).order_by(ParseSource.name)))
        sessions = list(
            db.scalars(select(ParseSession).order_by(ParseSession.started_at.desc()).limit(20))
        )
        return templates.TemplateResponse(
            request,
            "admin/parsing.html", _ctx(request, sources=sources, sessions=sessions, error=error)
        )
    return RedirectResponse(url="/admin/moderation", status_code=303)


# --- Распознавание: каталог/брошюра и «Добавить по фото» ---------------------


@router.get("/recognition", response_class=HTMLResponse)
def recognition_page(request: Request):
    if redirect := require_admin(request):
        return redirect
    return templates.TemplateResponse(request, "admin/recognition.html", _ctx(request, error="", created=None))


@router.post("/recognition/catalog")
async def upload_catalog(
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if redirect := require_admin(request):
        return redirect
    content = await file.read()
    try:
        recognition.validate_upload(file.filename or "", len(content))
        text = recognition.extract_text(content, file.filename or "")
        drafts = recognition.structure_products(text)
    except recognition.RecognitionError as exc:
        return templates.TemplateResponse(
            request,
            "admin/recognition.html", _ctx(request, error=str(exc), created=None)
        )
    stored = recognition.save_upload(content, file.filename or "upload")
    created = []
    for draft in drafts:
        composition = _correct_composition(db, draft["composition"])
        product = products_service.create_product(
            db,
            name=draft["name"],
            brand=draft["brand"],
            purpose=draft["purpose"],
            composition=composition,
            source=ProductSource.BROCHURE,
            source_file=stored,
            status=ProductStatus.PENDING,
            moderation_note="" if composition else "Состав не распознан — заполните вручную",
        )
        created.append(product)
    db.commit()
    return templates.TemplateResponse(
        request,
        "admin/recognition.html", _ctx(request, error="", created=created)
    )


def _correct_composition(db: Session, composition: str) -> str:
    """Заменяет распознанные с опечатками компоненты ближайшими из справочника."""
    from app.normalize import split_ingredients
    from app.services.ingredients import find_ingredient

    corrected: list[str] = []
    for raw in split_ingredients(composition):
        if find_ingredient(db, raw):
            corrected.append(raw)
            continue
        match = fuzzy_match(db, raw)
        corrected.append(match.inci_name if match else raw)
    return ", ".join(corrected)


@router.post("/recognition/photo")
async def add_by_photo(
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if redirect := require_admin(request):
        return redirect
    content = await file.read()
    try:
        recognition.validate_upload(file.filename or "", len(content))
        text = recognition.extract_text(content, file.filename or "")
        drafts = recognition.structure_products(text)
    except recognition.RecognitionError as exc:
        return templates.TemplateResponse(
            request,
            "admin/recognition.html", _ctx(request, error=str(exc), created=None)
        )
    stored = recognition.save_upload(content, file.filename or "upload")
    draft = drafts[0]
    composition = _correct_composition(db, draft["composition"])
    warning = "" if composition else "Состав не распознан — введите его вручную"
    prefill = {
        "name": draft["name"],
        "brand": draft["brand"],
        "purpose": draft["purpose"],
        "composition": composition,
        "source_file": stored,
    }
    return templates.TemplateResponse(
        request,
        "admin/product_form.html",
        _ctx(request, product=None, prefill=prefill, warning=warning, duplicate=None),
    )


@router.get("/uploads/{name}")
def uploaded_file(request: Request, name: str):
    if redirect := require_admin(request):
        return redirect
    path = settings.uploads_dir / name
    if not path.is_file() or path.parent != settings.uploads_dir:
        return RedirectResponse(url="/admin", status_code=303)
    return FileResponse(path)
