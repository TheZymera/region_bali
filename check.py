import json
import os
import re
import urllib.request
from pathlib import Path
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

URL = "https://vos.olimpiada.ru/2027/region/pre"
BOT_TOKEN = os.environ["TG_BOT_TOKEN"]
CHAT_ID = os.environ["TG_CHAT_ID"]
STATE_FILE = Path("last_state.txt")


def send_telegram(text: str) -> None:
    api_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    data = json.dumps({"chat_id": CHAT_ID, "text": text}).encode("utf-8")
    req = urllib.request.Request(
        api_url,
        data=data,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        resp.read()


def normalize_text(text: str) -> str:
    return " ".join(text.replace("\u00ad", "").replace("\xa0", " ").split())


def load_rendered_frames() -> list[tuple[str, str]]:
    frames_html: list[tuple[str, str]] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36"
                ),
                locale="ru-RU",
                viewport={"width": 1280, "height": 900},
            )
            page = context.new_page()
            page.goto(URL, wait_until="domcontentloaded", timeout=45000)
            try:
                page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass
            page.wait_for_timeout(3000)

            for frame in page.frames:
                try:
                    frames_html.append((frame.url, frame.content()))
                except Exception as exc:
                    print(f"Не удалось прочитать frame {frame.url}: {exc}")
        finally:
            browser.close()
    return frames_html


def extract_scores_from_html(html: str) -> list[str] | None:
    soup = BeautifulSoup(html, "html.parser")

    # 1. Обычная HTML-таблица (<table> / <tr>)
    for tr in soup.find_all("tr"):
        if tr.find("tr") is not None:
            continue
        if tr.find_parent(["nav", "header", "footer"]) is not None:
            continue
        cells = [
            normalize_text(cell.get_text(" ", strip=True))
            for cell in tr.find_all(["td", "th"], recursive=False)
        ]
        if len(cells) < 2:
            cells = [
                normalize_text(cell.get_text(" ", strip=True))
                for cell in tr.find_all(["td", "th"])
            ]
        for i, cell in enumerate(cells):
            lower = cell.lower()
            if "программирование" in lower and len(cell) < 120 and i + 1 < len(cells):
                rest = cells[i + 1 :]
                joined = " ".join(rest).lower()
                if "робототехника" not in joined and "математика" not in joined:
                    return rest

    # 2. Таблица, свёрстанная через <div> / <li> / <section>
    for el in soup.find_all(["div", "li", "section"]):
        if el.find_parent(["nav", "header", "footer"]) is not None:
            continue
        children = [c for c in el.find_all(recursive=False) if getattr(c, "name", None)]
        if not (3 <= len(children) <= 10):
            continue
        cells = [normalize_text(c.get_text(" ", strip=True)) for c in children]
        first = cells[0].lower()
        rest = cells[1:]
        if "программирование" not in first or len(first) >= 120 or "робототехника" in first:
            continue
        if not all(re.fullmatch(r"[\d\s.,–—-]*", c) for c in rest):
            continue
        container = el.parent.parent if (el.parent and el.parent.parent) else el.parent
        container_text = normalize_text(container.get_text(" ", strip=True)).lower() if container else ""
        if "робототехника" in container_text and any(ch.isdigit() for ch in container_text):
            return rest

    return None


def print_diagnostics(frames_html: list[tuple[str, str]]) -> None:
    print(f"Всего фреймов: {len(frames_html)}")
    for idx, (url, html) in enumerate(frames_html):
        soup = BeautifulSoup(html, "html.parser")
        tr_count = len(soup.find_all("tr"))
        iframes = [tag.get("src", "") for tag in soup.find_all("iframe")]
        print(f"Frame[{idx}] URL: {url} | len={len(html)} | <tr>={tr_count}")
        if iframes:
            print(f"  iframes: {iframes}")

        for word in ("программирование", "робототехника"):
            matches = list(re.finditer(word, html, flags=re.IGNORECASE))
            print(f"  Совпадений «{word}»: {len(matches)}")
            for m in matches[-2:]:
                snippet = html[max(0, m.start() - 80) : min(len(html), m.end() + 250)]
                print("   HTML:", " ".join(snippet.split()))


def main() -> None:
    frames_html = load_rendered_frames()

    for url, html in frames_html:
        scores = extract_scores_from_html(html)
        if scores is not None:
            print(f"Найдено во фрейме: {url}")
            print("Текущие ячейки:", scores)

            has_digits = any(re.search(r"\d", cell) for cell in scores)
            current_state = " | ".join(c if c else "—" for c in scores)
            prev_state = STATE_FILE.read_text(encoding="utf-8").strip() if STATE_FILE.exists() else ""

            if has_digits and current_state != prev_state:
                send_telegram(
                    "Появились или обновились баллы по программированию!\n"
                    f"Строка в таблице: {current_state}\n"
                    f"{URL}"
                )
                STATE_FILE.write_text(current_state, encoding="utf-8")
                print("Уведомление отправлено.")
            elif not has_digits:
                send_telegram("Тест: мониторинг работает")
                print("Баллов пока нет.")
            else:
                print("Новых изменений нет.")
            return

    print_diagnostics(frames_html)
    raise RuntimeError("Строка «Программирование» не найдена")


if __name__ == "__main__":
    main()
