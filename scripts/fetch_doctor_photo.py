"""Скачивает фото врача со страницы ПроДокторов в app/static/images/doctor.jpg."""

import re
import sys
from pathlib import Path

import httpx

PAGE = "https://prodoctorov.ru/nnovgorod/vrach/972996-tabolina/"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
OUT = Path(__file__).resolve().parent.parent / "app" / "static" / "images" / "doctor.jpg"


def main() -> None:
    r = httpx.get(PAGE, headers={"User-Agent": UA}, timeout=30, follow_redirects=True)
    print("page status:", r.status_code)
    candidates = re.findall(
        r'https://prodoctorov\.ru/media/photo/[^\s"\']+\.(?:jpg|jpeg|png|webp)', r.text
    )
    # og:image как запасной вариант
    og = re.search(r'property="og:image"\s+content="([^"]+)"', r.text)
    if og:
        candidates.insert(0, og.group(1))
    seen = list(dict.fromkeys(candidates))
    print("candidates:")
    for c in seen[:10]:
        print(" ", c)
    if not seen:
        sys.exit("Фото не найдено на странице")

    url = seen[0]
    img = httpx.get(url, headers={"User-Agent": UA, "Referer": PAGE}, timeout=30)
    img.raise_for_status()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(img.content)
    print(f"saved: {OUT} ({len(img.content)} bytes) from {url}")


if __name__ == "__main__":
    main()
