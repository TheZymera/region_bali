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


def get_programming_scores() -> list[str]:
    req = urllib.request.Request(
        URL,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) "
                "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 "
                "Mobile/15E148 Safari/604.1"
            )
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        charset = resp.headers.get_content_charset()
        raw_html = resp.read()

    soup = BeautifulSoup(raw_html, "html.parser", from_encoding=charset)
    for tr in soup.find_all("tr"):
        cells = [
            " ".join(td.get_text(" ", strip=True).split())
            for td in tr.find_all(["td", "th"])
        ]
        if cells and "программирование" in cells[0].lower():
            return cells[1:]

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
