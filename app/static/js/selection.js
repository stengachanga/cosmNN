// Страница подбора: автодополнение компонентов, чипы, запрос к API подбора.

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
      del.textContent = "×";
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
      const resp = await fetch(`/api/ingredients?q=${encodeURIComponent(q)}`);
      const items = await resp.json();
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
  const params = new URLSearchParams({
    include: includeStore.map((s) => s.id).join(","),
    exclude: excludeStore.map((s) => s.id).join(","),
    skin_type: document.getElementById("skin-type").value,
    category: document.getElementById("category").value,
  });
  const resp = await fetch(`/api/selection?${params}`);
  const data = await resp.json();
  const results = document.getElementById("results");
  results.innerHTML = "";

  if (!data.count) {
    const empty = document.createElement("div");
    empty.className = "card empty-state";
    empty.textContent = "По заданным условиям ничего не найдено. Попробуйте убрать часть компонентов или фильтров.";
    results.appendChild(empty);
    return;
  }

  data.products.forEach((p) => {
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
    brand.textContent = [p.brand, p.category, p.skin_types].filter(Boolean).join(" · ");
    const title = document.createElement("h3");
    title.textContent = p.name;
    const purpose = document.createElement("p");
    purpose.textContent = p.purpose;
    const comp = document.createElement("p");
    comp.className = "result-brand";
    comp.textContent = "Состав: " + p.composition;
    body.append(brand, title, purpose, comp);
    results.appendChild(card);
  });
});
