"""Детальный разбор страницы товара prof.cosmetika.ru: состав и картинка."""

import re
import sys

import httpx
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"

url = sys.argv[1]
r = httpx.get(url, headers={"User-Agent": UA}, timeout=30, follow_redirects=True)
soup = BeautifulSoup(r.text, "html.parser")

print("== h1 ==")
h1 = soup.find("h1")
print(h1.get_text(" ", strip=True) if h1 else "-")

print("\n== заголовки/табы с «Состав» ==")
for node in soup.find_all(string=re.compile(r"состав", re.I)):
    parent = node.parent
    print(f"<{parent.name} class={parent.get('class')}> {node.strip()[:80]}")

print("\n== кандидаты на блок состава ==")
for node in soup.find_all(string=re.compile(r"Aqua|Water|Glycerin", re.I)):
    parent = node.parent
    chain = []
    p = parent
    for _ in range(4):
        if p is None:
            break
        chain.append(f"{p.name}.{'.'.join(p.get('class', []))}")
        p = p.parent
    print(" > ".join(chain))
    print("   text:", node.strip()[:200])
    print()

print("== крупные img ==")
for img in soup.find_all("img", src=True)[:40]:
    src = img["src"]
    if "upload" in src or "iblock" in src:
        print(f"  {src}  class={img.get('class')} alt={(img.get('alt') or '')[:40]}")
