# Telegram-бот «Для двоих» для Bothost. Только стандартный Python.
# ВНИМАНИЕ: здесь токен, репозиторий должен быть приватным.
import json
import os
import secrets
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

BOT_TOKEN = os.getenv("BOT_TOKEN") or "8354719198:AAG3ZYYPnsYpoG_sRCYsBSJiApxr_VrsPAU"
DOMAIN = "bot-1797146474-4399-distiidistiii.bothost.tech"
PORT = int(os.getenv("PORT") or 3000)
DATA_DIR = os.getenv("DATA_DIR") or ("/app/data" if os.path.isdir("/app/data") else ".")
PATH = os.path.join(DATA_DIR, "duo.json")

try:
    with open(PATH, encoding="utf-8") as f:
        state = json.load(f)
except FileNotFoundError:
    state = {"users": {}, "code": secrets.token_hex(3)}

def api(method, **data):
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{BOT_TOKEN}/{method}",
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as res:
        return json.load(res)["result"]


def save():
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)


def send(chat, text):
    try:
        api("sendMessage", chat_id=int(chat), text=text)
    except Exception as e:
        print("Не отправилось:", type(e).__name__, flush=True)


def partner(uid):
    return next((k for k in state["users"] if k != uid), None)


HELP = ("Пиши сообщение, и оно появится на виджете друга.\n"
        "/mood 😎 — настроение\n/link — ссылка для твоего виджета\n/leave — выйти из пары")


def process(message):
    text = (message.get("text") or "").strip()
    uid = str(message["chat"]["id"])
    if not text:
        return
    users = state["users"]
    parts = text.split(maxsplit=1)
    cmd, arg = parts[0], parts[1] if len(parts) > 1 else ""

    if uid not in users:
        # Первый заходит сам, второй только по коду приглашения
        first = not users and cmd == "/start"
        second = len(users) == 1 and cmd == "/join" and arg == state["code"]
        if not (first or second):
            if cmd == "/start":
                send(uid, "Чтобы войти в пару, напиши /join КОД")
            return
        users[uid] = {"name": message["chat"].get("first_name", "Друг")[:20],
                      "mood": "🙂", "text": "", "time": 0, "key": secrets.token_hex(16)}
        save()
        if first:
            send(uid, HELP + "\n\nПусть друг напишет боту:\n/join " + state["code"])
        else:
            send(uid, "Вы в паре!\n\n" + HELP)
            send(partner(uid), users[uid]["name"] + " теперь с тобой в паре 🎉")
        return

    me, other = users[uid], partner(uid)
    if cmd in ("/start", "/help"):
        send(uid, HELP + ("" if other else "\n\nКод для друга: /join " + state["code"]))
    elif cmd == "/link":
        send(uid, f"https://{DOMAIN}/duo?key={me['key']}")
    elif cmd == "/leave":
        del users[uid]
        state["code"] = secrets.token_hex(3)
        save()
        send(uid, "Ты вышел из пары")
        if other:
            send(other, "Друг вышел из пары. Новый код: /join " + state["code"])
    elif cmd == "/mood":
        if not arg:
            send(uid, "Например: /mood 😴")
            return
        me["mood"] = arg[:4]
        me["time"] = int(time.time())
        save()
        send(uid, "Настроение обновлено")
        if other:
            send(other, f"{me['name']}: настроение {me['mood']}")
    elif text.startswith("/"):
        send(uid, "Не знаю такую команду")
    else:
        me["text"] = text[:120]
        me["time"] = int(time.time())
        save()
        if other:
            send(other, f"{me['name']}: {me['text']}")
        send(uid, "Отправлено 💌" if other else "Сохранил. Друг увидит, когда войдёт в пару")


class Widget(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        code, body = 200, "Бот работает"
        if url.path == "/duo":
            key = parse_qs(url.query).get("key", [""])[0]
            users = dict(state["users"])
            uid = next((k for k, u in users.items() if u["key"] == key), None)
            if uid:
                other = next((u for k, u in users.items() if k != uid), None)
                friend = other and {f: other[f] for f in ("name", "mood", "text", "time")}
                body = json.dumps({"friend": friend, "mine": users[uid]["mood"]}, ensure_ascii=False)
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
