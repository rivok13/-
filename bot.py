# Telegram-бот «Секретарь» для Bothost. Только стандартный Python.
# Токен берётся из настроек хостинга (BOT_TOKEN), в коде его нет.
import ast
import json
import operator
import os
import time
import urllib.request
from datetime import datetime, timedelta, timezone

BOT_TOKEN = os.getenv("BOT_TOKEN")
DATA_DIR = os.getenv("DATA_DIR") or ("/app/data" if os.path.isdir("/app/data") else ".")
PATH = os.path.join(DATA_DIR, "secretary.json")
TZ = timezone(timedelta(hours=3))  # Москва; поменяй 3 на свой сдвиг

try:
    with open(PATH, encoding="utf-8") as f:
        state = json.load(f)
except FileNotFoundError:
    state = {"owner": None, "busy": "", "replied": {}}

HELP = ("/busy на тренировке — включить автоответчик\n/free — выключить\n\n"
        "В личных чатах:\n.время\n.калк 25*4")
OPS = {ast.Add: operator.add, ast.Sub: operator.sub,
       ast.Mult: operator.mul, ast.Div: operator.truediv}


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


def calc(expr):
    def run(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            return OPS[type(n.op)](run(n.left), run(n.right))
        raise ValueError
    try:
        return f"{expr} = {run(ast.parse(expr[:50], mode='eval').body):g}"
    except Exception:
        return None


def command(message):
    """Команды в чате с самим ботом"""
    uid = message["chat"]["id"]
    text = (message.get("text") or "").strip()
    if state["owner"] is None and text == "/start":
        state["owner"] = uid
    if uid != state["owner"]:
        return
    if text == "/free":
        state["busy"] = ""
        answer = "Автоответчик выключен"
    elif text.startswith("/busy"):
        state["busy"] = text[5:].strip()[:200] or "занят"
        state["replied"] = {}
        answer = "Автоответчик включён: " + state["busy"]
    else:
        answer = HELP
    save()
    api("sendMessage", chat_id=uid, text=answer)


def business(message):
    """Сообщения в личных чатах подключённого аккаунта"""
    cid = message["business_connection_id"]
    link = api("getBusinessConnection", business_connection_id=cid)
    if link["user"]["id"] != state["owner"] or not link.get("is_enabled"):
        return
    if not (link.get("rights") or {}).get("can_reply"):
        return
    if "sender_business_bot" in message:
        return
    chat = message["chat"]["id"]
    text = (message.get("text") or "").strip()
    sender = message.get("from", {})
    if sender.get("id") == state["owner"]:
        new = None
        if text == ".время":
            new = "Сейчас " + datetime.now(TZ).strftime("%H:%M")
        elif text.startswith(".калк "):
            new = calc(text[6:].strip())
        if new:
            api("editMessageText", business_connection_id=cid, chat_id=chat,
                message_id=message["message_id"], text=new)
    elif state["busy"] and not sender.get("is_bot"):
        # Не чаще раза в час на один чат
        if time.time() - state["replied"].get(str(chat), 0) < 3600:
            return
        api("sendMessage", business_connection_id=cid, chat_id=chat,
            text="🤖 Автоответ: " + state["busy"])
        state["replied"][str(chat)] = time.time()
        save()


def main():
    if not BOT_TOKEN:
        raise SystemExit("Нет BOT_TOKEN: впиши токен в настройках бота на Bothost")
    offset = 0
    ready = False
    while True:
        try:
            if not ready:
                api("deleteWebhook")
                ready = True
                print("Секретарь запущен", flush=True)
            updates = api("getUpdates", offset=offset, timeout=30,
                          allowed_updates=["message", "business_connection", "business_message"])
            for u in updates:
                offset = u["update_id"] + 1
                try:
                    if "message" in u:
                        command(u["message"])
                    elif "business_message" in u:
                        business(u["business_message"])
                except Exception as e:
                    print("Ошибка:", type(e).__name__, getattr(e, "code", ""), flush=True)
        except Exception as e:
            print("Ошибка сети:", type(e).__name__, getattr(e, "code", ""), flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
