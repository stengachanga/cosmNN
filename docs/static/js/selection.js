// Статическая версия подбора для GitHub Pages:
// автодополнение и фильтрация выполняются в браузере по данным из /data/*.json.

const BASE = "/cosmNN";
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
      del.textContent = "\u00d7";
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
    empty.textContent = "\u041f\u043e \u0437\u0430\u0434\u0430\u043d\u043d\u044b\u043c \u0443\u0441\u043b\u043e\u0432\u0438\u044f\u043c \u043d\u0438\u0447\u0435\u0433\u043e \u043d\u0435 \u043d\u0430\u0439\u0434\u0435\u043d\u043e. \u041f\u043e\u043f\u0440\u043e\u0431\u0443\u0439\u0442\u0435 \u0443\u0431\u0440\u0430\u0442\u044c \u0447\u0430\u0441\u0442\u044c \u043a\u043e\u043c\u043f\u043e\u043d\u0435\u043d\u0442\u043e\u0432 \u0438\u043b\u0438 \u0444\u0438\u043b\u044c\u0442\u0440\u043e\u0432.";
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
    brand.textContent = [p.brand, p.category, p.skin_types].filter(Boolean).join(" \u00b7 ");
    const title = document.createElement("h3");
    title.textContent = p.name;
    const purpose = document.createElement("p");
    purpose.textContent = p.purpose;
    const comp = document.createElement("p");
    comp.className = "result-brand";
    comp.textContent = "\u0421\u043e\u0441\u0442\u0430\u0432: " + p.composition;
    body.append(brand, title, purpose, comp);
    results.appendChild(card);
  });
});
