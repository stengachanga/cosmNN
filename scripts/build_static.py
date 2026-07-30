"""Сборка статической версии публичного сайта для GitHub Pages в папку docs/.

Что делает:
- рендерит публичные страницы с работающего локального сервера (127.0.0.1:8000);
- переписывает корневые ссылки/пути под базовый путь проекта на Pages (/cosmNN);
- копирует статику и подменяет selection.js на клиентскую фильтрацию;
- выгружает опубликованные средства и справочник компонентов в JSON.

Админка, API и Telegram-webhook на Pages не публикуются — это серверные части.

Использование: .venv\\Scripts\\python scripts\\build_static.py
"""

import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models import Ingredient, Product, ProductStatus  # noqa: E402
from app.services.products import composition_text  # noqa: E402
from app.services_catalog import SERVICES  # noqa: E402

SERVER = "http://127.0.0.1:8000"
BASE_PATH = "/cosmNN"  # project pages: https://<user>.github.io/cosmNN/
ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

PAGES = (
    ["/", "/uslugi", "/podbor", "/privacy", "/disclaimer"]
    + [f"/uslugi/{s.slug}" for s in SERVICES]
)


def rewrite_urls(html: str) -> str:
    """Корневые href/src/action → с префиксом BASE_PATH."""
    return re.sub(
        r'((?:href|src|action|content)=")/(?!/)',
        rf"\g<1>{BASE_PATH}/",
        html,
    )


def out_file(url_path: str) -> Path:
    if url_path == "/":
        return DOCS / "index.html"
    return DOCS / url_path.strip("/") / "index.html"


def export_data() -> None:
    db = SessionLocal()
    try:
        data_dir = DOCS / "data"
        data_dir.mkdir(parents=True, exist_ok=True)

        ingredients = []
        for ing in db.query(Ingredient).order_by(Ingredient.inci_name):
            synonyms = [s.name for s in ing.synonyms]
            label = f"{ing.inci_name} ({synonyms[0]})" if synonyms else ing.inci_name
            ingredients.append(
                {"id": ing.id, "label": label, "terms": [ing.inci_name.lower()] + [s.lower() for s in synonyms]}
            )
        (data_dir / "ingredients.json").write_text(
            json.dumps(ingredients, ensure_ascii=False), encoding="utf-8"
        )

        products = []
        for p in (
            db.query(Product)
            .filter(Product.status == ProductStatus.PUBLISHED)
            .order_by(Product.brand, Product.name)
        ):
            products.append(
                {
                    "id": p.id,
                    "name": p.name,
                    "brand": p.brand,
                    "category": p.category,
                    "purpose": p.purpose,
                    "skin_types": p.skin_types,
                    "image_url": p.image_url,
                    "composition": composition_text(p),
                    "ingredient_ids": [pi.ingredient_id for pi in p.ingredients],
                }
            )
        (data_dir / "products.json").write_text(
            json.dumps(products, ensure_ascii=False), encoding="utf-8"
        )
        print(f"data: {len(ingredients)} компонентов, {len(products)} опубликованных средств")
    finally:
        db.close()


STATIC_SELECTION_JS = """// Статическая версия подбора для GitHub Pages:
// автодополнение и фильтрация выполняются в браузере по данным из /data/*.json.

const BASE = "%BASE%";
let INGREDIENTS = [];
let PRODUCTS = [];

const ready = Promise.all([
  fetch(`${BASE}/data/ingredients.json`).then((r) => r.json()).then((d) => { INGREDIENTS = d; }),
  fetch(`${BASE}/data/products.json`).then((r) => r.json()).then((d) => { PRODUCTS = d; }),
]);

function suggestLocal(q) {
  const needle = q.toLowerCase();
  return INGREDIENTS.filter((i) => i.terms.some((t) => t.includes(needle))).slice(0, 10);
}

function setupPicker(inputId, suggestId, chipsId, store) {
  const input = document.getElementById(inputId);
  const suggest = document.getElementById(suggestId);
  const chips = document.getElementById(chipsId);
  let timer = null;

  function renderChips() {
    chips.innerHTML = "";
    store.forEach((item, i) => {
      const chip = document.createElement("span");
      chip.className = "chip";
      chip.textContent = item.label;
      const del = document.createElement("button");
      del.type = "button";
      del.textContent = "\\u00d7";
      del.onclick = () => { store.splice(i, 1); renderChips(); };
      chip.appendChild(del);
      chips.appendChild(chip);
    });
  }

  input.addEventListener("input", () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (q.length < 2) { suggest.style.display = "none"; return; }
    timer = setTimeout(async () => {
      await ready;
      const items = suggestLocal(q);
      suggest.innerHTML = "";
      items.forEach((item) => {
        const row = document.createElement("div");
        row.textContent = item.label;
        row.onclick = () => {
          if (!store.some((s) => s.id === item.id)) store.push(item);
          renderChips();
          input.value = "";
          suggest.style.display = "none";
        };
        suggest.appendChild(row);
      });
      suggest.style.display = items.length ? "block" : "none";
    }, 200);
  });

  document.addEventListener("click", (e) => {
    if (!suggest.contains(e.target) && e.target !== input) suggest.style.display = "none";
  });
}

const includeStore = [];
const excludeStore = [];
setupPicker("include-input", "include-suggest", "include-chips", includeStore);
setupPicker("exclude-input", "exclude-suggest", "exclude-chips", excludeStore);

document.getElementById("search-btn").addEventListener("click", async () => {
  await ready;
  const includeIds = includeStore.map((s) => s.id);
  const excludeIds = excludeStore.map((s) => s.id);
  const skinType = document.getElementById("skin-type").value.toLowerCase();
  const category = document.getElementById("category").value;

  const products = PRODUCTS.filter((p) => {
    if (!includeIds.every((id) => p.ingredient_ids.includes(id))) return false;
    if (excludeIds.some((id) => p.ingredient_ids.includes(id))) return false;
    if (skinType && !p.skin_types.toLowerCase().includes(skinType)) return false;
    if (category && p.category !== category) return false;
    return true;
  });

  const results = document.getElementById("results");
  results.innerHTML = "";

  if (!products.length) {
    const empty = document.createElement("div");
    empty.className = "card empty-state";
    empty.textContent = "\\u041f\\u043e \\u0437\\u0430\\u0434\\u0430\\u043d\\u043d\\u044b\\u043c \\u0443\\u0441\\u043b\\u043e\\u0432\\u0438\\u044f\\u043c \\u043d\\u0438\\u0447\\u0435\\u0433\\u043e \\u043d\\u0435 \\u043d\\u0430\\u0439\\u0434\\u0435\\u043d\\u043e. \\u041f\\u043e\\u043f\\u0440\\u043e\\u0431\\u0443\\u0439\\u0442\\u0435 \\u0443\\u0431\\u0440\\u0430\\u0442\\u044c \\u0447\\u0430\\u0441\\u0442\\u044c \\u043a\\u043e\\u043c\\u043f\\u043e\\u043d\\u0435\\u043d\\u0442\\u043e\\u0432 \\u0438\\u043b\\u0438 \\u0444\\u0438\\u043b\\u044c\\u0442\\u0440\\u043e\\u0432.";
    results.appendChild(empty);
    return;
  }

  products.forEach((p) => {
    const card = document.createElement("article");
    card.className = "card result-card" + (p.image_url ? "" : " no-image");
    if (p.image_url) {
      const img = document.createElement("img");
      img.className = "result-image";
      img.src = p.image_url;
      img.alt = p.name;
      img.loading = "lazy";
      card.appendChild(img);
    }
    const body = document.createElement("div");
    card.appendChild(body);
    const brand = document.createElement("p");
    brand.className = "result-brand";
    brand.textContent = [p.brand, p.category, p.skin_types].filter(Boolean).join(" \\u00b7 ");
    const title = document.createElement("h3");
    title.textContent = p.name;
    const purpose = document.createElement("p");
    purpose.textContent = p.purpose;
    const comp = document.createElement("p");
    comp.className = "result-brand";
    comp.textContent = "\\u0421\\u043e\\u0441\\u0442\\u0430\\u0432: " + p.composition;
    body.append(brand, title, purpose, comp);
    results.appendChild(card);
  });
});
"""


def main() -> None:
    if DOCS.exists():
        shutil.rmtree(DOCS)
    DOCS.mkdir()

    client = httpx.Client(base_url=SERVER, timeout=30)
    for url_path in PAGES:
        resp = client.get(url_path)
        resp.raise_for_status()
        target = out_file(url_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(rewrite_urls(resp.text), encoding="utf-8")
        print(f"{url_path} -> {target.relative_to(ROOT)}")

    # 404 для GitHub Pages
    resp = client.get("/nesushchestvuyushchaya-stranitsa")
    (DOCS / "404.html").write_text(rewrite_urls(resp.text), encoding="utf-8")

    shutil.copytree(ROOT / "app" / "static", DOCS / "static")
    (DOCS / "static" / "js" / "selection.js").write_text(
        STATIC_SELECTION_JS.replace("%BASE%", BASE_PATH), encoding="utf-8"
    )
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")

    export_data()
    print(f"Готово: {DOCS}")


if __name__ == "__main__":
    main()
