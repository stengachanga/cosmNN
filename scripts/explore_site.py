"""Разведка структуры сайта-источника перед настройкой парсинга.

Использование: .venv\\Scripts\\python scripts\\explore_site.py <url> [--links | --page]
"""

import sys
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)


def main() -> None:
    url = sys.argv[1]
    mode = sys.argv[2] if len(sys.argv) > 2 else "--links"
    r = httpx.get(url, headers={"User-Agent": UA}, timeout=30, follow_redirects=True)
    print("status:", r.status_code, "| final url:", r.url)
    soup = BeautifulSoup(r.text, "html.parser")

    if mode == "--links":
        seen = {}
        for a in soup.find_all("a", href=True):
            full = urljoin(str(r.url), a["href"]).split("#")[0]
            if full.startswith("http") and "cosmetika.ru" in full and full not in seen:
                seen[full] = a.get_text(" ", strip=True)[:60]
        print(f"links: {len(seen)}")
        for u, text in list(seen.items())[:80]:
            print(f"  {u}  |  {text}")
    else:
        print("title:", soup.title.get_text(strip=True) if soup.title else "-")
        h1 = soup.find("h1")
        print("h1:", h1.get_text(" ", strip=True) if h1 else "-", "| class:", h1.get("class") if h1 else "-")
        for meta in soup.find_all("meta", property=True):
            if meta["property"] in ("og:image", "og:type", "og:title"):
                print(meta["property"], "=", meta.get("content", "")[:120])
        text = soup.get_text("\n", strip=True)
        idx = text.lower().find("состав")
        if idx >= 0:
            print("--- фрагмент вокруг «Состав» ---")
            print(text[idx: idx + 400])
        # интересные блоки
        for sel in ("[itemprop]", ".product", "[class*=product]"):
            nodes = soup.select(sel)
            if nodes:
                classes = {}
                for n in nodes[:60]:
                    key = f"{n.name}.{'.'.join(n.get('class', [])[:2])} itemprop={n.get('itemprop')}"
                    classes[key] = classes.get(key, 0) + 1
                print(f"--- {sel}: {len(nodes)} nodes ---")
                for k, v in list(classes.items())[:25]:
                    print(f"  {v:3d}  {k}")


if __name__ == "__main__":
    main()
