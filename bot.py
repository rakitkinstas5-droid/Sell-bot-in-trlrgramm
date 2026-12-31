"""
Telegram bot для Mini App (продажа/создание ботов).
Запуск:
  1) Запусти backend mini app: python server.py
  2) Пробрось HTTPS (например cloudflared/ngrok) на http://localhost:8080
  3) Укажи WEBAPP_URL ниже или в переменной окружения
  4) python bot.py
"""
from __future__ import annotations

import json
import os
import time
import uuid
from urllib import request, parse, error

BOT_TOKEN = os.getenv("BOT_TOKEN", "9091139925:AAH3x5XXiyiNJKrru2Y7PQ5LlXV3pT7qOsc")
# ВАЖНО: Telegram Mini App требует HTTPS URL.
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://example.com")  # замени на свой https адрес
SUPPORT = "@userfaysel"

API = f"https://api.telegram.org/bot{BOT_TOKEN}"


def api_call(method: str, data: dict | None = None, timeout: int = 60):
    payload = json.dumps(data or {}).encode()
    req = request.Request(f"{API}/{method}", data=payload, headers={"Content-Type": "application/json"})
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except error.HTTPError as e:
        return {"ok": False, "description": e.read().decode(errors="ignore")}
    except Exception as e:
        return {"ok": False, "description": str(e)}


def send_message(chat_id, text, reply_markup=None):
    data = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if reply_markup:
        data["reply_markup"] = reply_markup
    return api_call("sendMessage", data)


def answer_callback(callback_query_id, text=""):
    return api_call("answerCallbackQuery", {"callback_query_id": callback_query_id, "text": text})


def main_keyboard():
    return {
        "inline_keyboard": [
            [{"text": "🚀 Открыть Mini App", "web_app": {"url": WEBAPP_URL}}],
            [{"text": "🛍 Магазин / Заказать", "callback_data": "open_info"}],
            [{"text": "💬 Тех. поддержка", "url": f"https://t.me/{SUPPORT.lstrip('@')}"}],
        ]
    }


def handle_update(update: dict):
    if "callback_query" in update:
        cq = update["callback_query"]
        chat_id = cq["message"]["chat"]["id"]
        data = cq.get("data", "")
        answer_callback(cq["id"])
        if data == "open_info":
            send_message(chat_id,
                         "Откройте Mini App кнопкой выше.\n\n"
                         "В приложении есть:\n"
                         "• Магазин ботов\n"
                         "• Заказ бота\n"
                         "• Отзывы\n"
                         "• Профиль\n"
                         "• Монеты (покупка через @userfaysel)\n"
                         "• Тех. поддержка: @userfaysel",
                         reply_markup=main_keyboard())
        return

    msg = update.get("message")
    if not msg:
        return
    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()

    if text.startswith("/start"):
        send_message(
            chat_id,
            "👋 Добро пожаловать в <b>Bot Studio</b>!\n\n"
            "Здесь вы можете заказать бота, посмотреть магазин готовых ботов, оставить отзыв и управлять профилем.\n\n"
            "Нажмите кнопку ниже, чтобы открыть Mini App.",
            reply_markup=main_keyboard(),
        )
    elif text.startswith("/support"):
        send_message(chat_id, f"Тех. поддержка: {SUPPORT}")
    elif text.startswith("/id"):
        send_message(chat_id, f"Ваш Telegram ID: <code>{msg['from']['id']}</code>")
    else:
        send_message(chat_id, "Нажмите /start, чтобы открыть Mini App.", reply_markup=main_keyboard())


def main():
    print("Bot started")
    offset = None
    while True:
        try:
            params = {"timeout": 30}
            if offset is not None:
                params["offset"] = offset
            url = f"{API}/getUpdates?{parse.urlencode(params)}"
            req = request.Request(url)
            with request.urlopen(req, timeout=40) as resp:
                data = json.loads(resp.read().decode())
            if not data.get("ok"):
                time.sleep(2)
                continue
            for upd in data.get("result", []):
                offset = upd["update_id"] + 1
                try:
                    handle_update(upd)
                except Exception as e:
                    print("update error:", e)
        except KeyboardInterrupt:
            break
        except Exception as e:
            print("polling error:", e)
            time.sleep(3)


if __name__ == "__main__":
    main()
