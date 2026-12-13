# Telegram-бот «Список дел» для Bothost. Только стандартный Python.
# ВНИМАНИЕ: здесь токен и пароль, репозиторий должен быть приватным.
import json
import os
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

BOT_TOKEN = os.getenv("BOT_TOKEN") or "8354719198:AAG3ZYYPnsYpoG_sRCYsBSJiApxr_VrsPAU"
KEY = "cfb57f2ac3b90e88fc9f432967c3a450"
PORT = int(os.getenv("PORT") or 3000)
DATA_DIR = os.getenv("DATA_DIR") or ("/app/data" if os.path.isdir("/app/data") else ".")
PATH = os.path.join(DATA_DIR, "todo.json")

try:
    with open(PATH, encoding="utf-8") as f:
        state = json.load(f)
except FileNotFoundError:
    state = {"owner": None, "tasks": []}


def api(method, **data):
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{BOT_TOKEN}/{method}",
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as res:
        return json.load(res)["result"]


def task_list():
    if not state["tasks"]:
        return "Дел нет 🎉"
    return "\n".join(f"{i}. {t}" for i, t in enumerate(state["tasks"], 1))


def handle(text):
    if text.startswith("/start"):
        return "Напиши дело, и я добавлю его.\n/list — список\n/done 2 — убрать дело №2\n/clear — очистить всё"
    if text == "/list":
        return task_list()
    if text == "/clear":
        state["tasks"] = []
        return "Список очищен"
    if text.startswith("/done"):
        n = text[5:].strip()
        if not n.isdecimal() or not 1 <= int(n) <= len(state["tasks"]):
            return "Напиши номер, например: /done 1"
        removed = state["tasks"].pop(int(n) - 1)
        return f"Готово: {removed}\n\n{task_list()}"
    if text.startswith("/"):
        return "Не знаю такую команду"
    state["tasks"].append(text[:200])
    return "Добавил!\n\n" + task_list()


def process(message):
    text = (message.get("text") or "").strip()
    chat = message["chat"]["id"]
    if not text:
        return
    # Первый, кто напишет /start, становится владельцем
    if state["owner"] is None and text.startswith("/start"):
        state["owner"] = chat
    if chat != state["owner"]:
        return
    reply = handle(text)
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    api("sendMessage", chat_id=chat, text=reply)


class Widget(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        code, body = 200, "Бот работает"
        if url.path == "/tasks":
            if parse_qs(url.query).get("key") == [KEY]:
                body = json.dumps(state["tasks"], ensure_ascii=False)
            else:
                code, body = 403, "Нет доступа"
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *args):
        pass  # не пишем пароль в логи


def main():
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Widget)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    offset = 0
    ready = False
    while True:
        try:
            if not ready:
                api("deleteWebhook")
                ready = True
                print("Бот запущен, порт", PORT, flush=True)
            for update in api("getUpdates", offset=offset, timeout=30):
                offset = update["update_id"] + 1
                if "message" in update:
                    process(update["message"])
        except Exception as e:
            print("Ошибка:", type(e).__name__, getattr(e, "code", ""), flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
