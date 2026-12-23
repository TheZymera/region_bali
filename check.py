import gzip
import json
import os
import re
import urllib.request
from pathlib import Path
from bs4 import BeautifulSoup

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


def decode_html(raw_html: bytes, header_charset: str | None) -> str:
    if header_charset and header_charset.lower() not in {"iso-8859-1", "latin-1", "latin1"}:
        try:
            return raw_html.decode(header_charset)
        except (LookupError, UnicodeDecodeError):
            pass
    try:
        return raw_html.decode("utf-8")
    except UnicodeDecodeError:
        return raw_html.decode("windows-1251", errors="replace")


def get_programming_scores() -> list[str]:
    req = urllib.request.Request(
        URL,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) "
                "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 "
                "Mobile/15E148 Safari/604.1"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        status = resp.status
        final_url = resp.geturl()
        content_type = resp.headers.get("Content-Type", "")
        content_encoding = resp.headers.get("Content-Encoding", "").lower()
        header_charset = resp.headers.get_content_charset()
        raw_html = resp.read()

    if content_encoding == "gzip":
        raw_html = gzip.decompress(raw_html)

    html = decode_html(raw_html, header_charset)
    soup = BeautifulSoup(html, "html.parser")
    rows = soup.find_all("tr")

    for tr in rows:
        cells = [
            normalize_text(td.get_text(" ", strip=True))
            for td in tr.find_all(["td", "th"])
        ]
        for i, cell in enumerate(cells):
            if "программирование" in cell.lower() and i + 1 < len(cells):
                return cells[i + 1 :]

    title = normalize_text(soup.title.get_text()) if soup.title else "(нет title)"
    print(f"HTTP: {status} | URL: {final_url}")
    print(f"Content-Type: {content_type} | Encoding: {content_encoding or 'plain'}")
    print(f"Длина HTML: {len(html)} | Title: {title}")
    print(f"Найдено <tr>: {len(rows)}")

    shown = 0
    for tr in rows:
        cells = [
            normalize_text(td.get_text(" ", strip=True))
            for td in tr.find_all(["td", "th"])
        ]
        if any(cells):
            print("ROW:", cells)
            shown += 1
            if shown >= 15:
                break

    page_text = normalize_text(soup.get_text(" ", strip=True))
    print("Фрагмент текста:", page_text[:800])

    if len(page_text) < 200:
        print("Фрагмент сырого HTML:", html[:800])

    raise RuntimeError("Строка «Программирование» не найдена в таблице")


def main() -> None:
    scores = get_programming_scores()
    print("Текущие ячейки:", scores)

    has_digits = any(re.search(r"\d", cell) for cell in scores)
    current_state = " | ".join(scores)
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
        print("Баллов пока нет.")
    else:
        print("Новых изменений нет.")


if __name__ == "__main__":
    main()
