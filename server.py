"""
Mini App backend + static server.
Запуск: python server.py
Откроет http://localhost:8080
"""
from __future__ import annotations

import json
import os
import sqlite3
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Поддержка обоих вариантов: webapp/index.html или index.html рядом с server.py
WEB = ROOT / "webapp" if (ROOT / "webapp" / "index.html").is_file() else ROOT
DB_PATH = ROOT / "data.db"
ADMIN_PASSWORD = "5506"
ADMIN_INTERNAL_ID = 777
ADMIN_USERNAME = "userfaysel"


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db()
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        tg_id TEXT PRIMARY KEY,
        internal_id INTEGER UNIQUE,
        name TEXT,
        username TEXT,
        avatar TEXT,
        coins INTEGER DEFAULT 0,
        is_admin INTEGER DEFAULT 0
    )""")
    cur.execute("""
    CREATE TABLE IF NOT EXISTS reviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tg_id TEXT,
        name TEXT,
        avatar TEXT,
        text TEXT,
        rating INTEGER DEFAULT 5,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    cur.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tg_id TEXT,
        internal_id INTEGER,
        name TEXT,
        text TEXT,
        status TEXT DEFAULT 'new',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    cur.execute("""
    CREATE TABLE IF NOT EXISTS shop_bots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        description TEXT,
        price TEXT,
        photo TEXT,
        active INTEGER DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    conn.commit()
    # ensure admin user exists
    cur.execute("SELECT tg_id FROM users WHERE internal_id=?", (ADMIN_INTERNAL_ID,))
    if not cur.fetchone():
        cur.execute("INSERT OR IGNORE INTO users(tg_id, internal_id, name, username, avatar, coins, is_admin) VALUES(?,?,?,?,?,?,?)",
                    ("admin_777", ADMIN_INTERNAL_ID, "Faysel", ADMIN_USERNAME, "", 9999, 1))
        conn.commit()
    conn.close()


def get_or_create_user(tg_id: str, name: str = "", username: str = "", avatar: str = ""):
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE tg_id=?", (tg_id,))
    row = cur.fetchone()
    if row:
        # update basic info if provided
        if name or username or avatar:
            cur.execute("UPDATE users SET name=COALESCE(NULLIF(?,''),name), username=COALESCE(NULLIF(?,''),username), avatar=COALESCE(NULLIF(?,''),avatar) WHERE tg_id=?",
                        (name, username, avatar, tg_id))
            conn.commit()
            cur.execute("SELECT * FROM users WHERE tg_id=?", (tg_id,))
            row = cur.fetchone()
        conn.close()
        return dict(row)

    # assign internal id (admin reserved 777)
    cur.execute("SELECT MAX(internal_id) FROM users WHERE internal_id != ?", (ADMIN_INTERNAL_ID,))
    mx = cur.fetchone()[0]
    next_id = (mx or 1000) + 1
    if next_id == ADMIN_INTERNAL_ID:
        next_id += 1
    is_admin = 1 if (username.lower() == ADMIN_USERNAME.lower() or str(tg_id) == "admin_777") else 0
    if is_admin:
        next_id = ADMIN_INTERNAL_ID
    cur.execute("INSERT INTO users(tg_id, internal_id, name, username, avatar, coins, is_admin) VALUES(?,?,?,?,?,?,?)",
                (tg_id, next_id, name or f"User{next_id}", username, avatar, 0, is_admin))
    conn.commit()
    cur.execute("SELECT * FROM users WHERE tg_id=?", (tg_id,))
    row = dict(cur.fetchone())
    conn.close()
    return row


def json_response(handler: BaseHTTPRequestHandler, data, status=200):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.end_headers()
    handler.wfile.write(body)


def read_json(handler: BaseHTTPRequestHandler):
    length = int(handler.headers.get("Content-Length", 0))
    raw = handler.rfile.read(length) if length else b"{}"
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return {}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(fmt % args)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/api/me":
            tg_id = (qs.get("tg_id") or [""])[0]
            name = (qs.get("name") or [""])[0]
            username = (qs.get("username") or [""])[0]
            avatar = (qs.get("avatar") or [""])[0]
            if not tg_id:
                return json_response(self, {"error": "tg_id required"}, 400)
            user = get_or_create_user(tg_id, name, username, avatar)
            return json_response(self, {"user": user, "admin_internal_id": ADMIN_INTERNAL_ID})

        if path == "/api/reviews":
            conn = db()
            rows = conn.execute("SELECT * FROM reviews ORDER BY id DESC LIMIT 100").fetchall()
            conn.close()
            return json_response(self, {"reviews": [dict(r) for r in rows]})

        if path == "/api/shop":
            conn = db()
            rows = conn.execute("SELECT * FROM shop_bots WHERE active=1 ORDER BY id DESC LIMIT 100").fetchall()
            conn.close()
            return json_response(self, {"items": [dict(r) for r in rows]})

        if path == "/api/orders":
            tg_id = (qs.get("tg_id") or [""])[0]
            is_admin = (qs.get("admin") or ["0"])[0] == "1"
            conn = db()
            if is_admin:
                rows = conn.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 200").fetchall()
            else:
                rows = conn.execute("SELECT * FROM orders WHERE tg_id=? ORDER BY id DESC LIMIT 100", (tg_id,)).fetchall()
            conn.close()
            return json_response(self, {"orders": [dict(r) for r in rows]})

        # static files
        if path == "/":
            path = "/index.html"
        file_path = (WEB / path.lstrip("/")).resolve()
        if not str(file_path).startswith(str(WEB.resolve())) or not file_path.is_file():
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not found")
            return
        ctype = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".svg": "image/svg+xml",
            ".json": "application/json",
        }.get(file_path.suffix.lower(), "application/octet-stream")
        data = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        body = read_json(self)

        if path == "/api/reviews":
            tg_id = str(body.get("tg_id", "")).strip()
            text = str(body.get("text", "")).strip()
            rating = int(body.get("rating", 5))
            rating = max(1, min(5, rating))
            if not tg_id or not text:
                return json_response(self, {"error": "tg_id and text required"}, 400)
            conn = db()
            user = conn.execute("SELECT * FROM users WHERE tg_id=?", (tg_id,)).fetchone()
            name = (user["name"] if user else "User")
            avatar = (user["avatar"] if user else "")
            conn.execute("INSERT INTO reviews(tg_id,name,avatar,text,rating) VALUES(?,?,?,?,?)",
                         (tg_id, name, avatar, text, rating))
            conn.commit()
            conn.close()
            return json_response(self, {"ok": True})

        if path == "/api/orders":
            tg_id = str(body.get("tg_id", "")).strip()
            text = str(body.get("text", "")).strip()
            if not tg_id or not text:
                return json_response(self, {"error": "tg_id and text required"}, 400)
            conn = db()
            user = conn.execute("SELECT * FROM users WHERE tg_id=?", (tg_id,)).fetchone()
            if not user:
                conn.close()
                return json_response(self, {"error": "user not found"}, 404)
            conn.execute("INSERT INTO orders(tg_id,internal_id,name,text,status) VALUES(?,?,?,?,?)",
                         (tg_id, user["internal_id"], user["name"], text, "new"))
            conn.commit()
            conn.close()
            return json_response(self, {"ok": True, "delivered_to": ADMIN_INTERNAL_ID})

        if path == "/api/admin/login":
            password = str(body.get("password", ""))
            if password == ADMIN_PASSWORD:
                return json_response(self, {"ok": True, "admin_internal_id": ADMIN_INTERNAL_ID})
            return json_response(self, {"ok": False, "error": "Неверный пароль"}, 403)

        if path == "/api/shop":
            # admin action
            password = str(body.get("password", ""))
            if password != ADMIN_PASSWORD:
                return json_response(self, {"error": "forbidden"}, 403)
            title = str(body.get("title", "")).strip()
            description = str(body.get("description", "")).strip()
            price = str(body.get("price", "")).strip()
            photo = str(body.get("photo", "")).strip()
            if not title:
                return json_response(self, {"error": "title required"}, 400)
            conn = db()
            conn.execute("INSERT INTO shop_bots(title,description,price,photo,active) VALUES(?,?,?,?,1)",
                         (title, description, price, photo))
            conn.commit()
            conn.close()
            return json_response(self, {"ok": True})

        if path == "/api/shop/delete":
            password = str(body.get("password", ""))
            if password != ADMIN_PASSWORD:
                return json_response(self, {"error": "forbidden"}, 403)
            item_id = int(body.get("id", 0))
            conn = db()
            conn.execute("UPDATE shop_bots SET active=0 WHERE id=?", (item_id,))
            conn.commit()
            conn.close()
            return json_response(self, {"ok": True})

        if path == "/api/shop/update":
            password = str(body.get("password", ""))
            if password != ADMIN_PASSWORD:
                return json_response(self, {"error": "forbidden"}, 403)
            item_id = int(body.get("id", 0))
            title = str(body.get("title", "")).strip()
            description = str(body.get("description", "")).strip()
            price = str(body.get("price", "")).strip()
            photo = str(body.get("photo", "")).strip()
            conn = db()
            conn.execute("UPDATE shop_bots SET title=?,description=?,price=?,photo=? WHERE id=?",
                         (title, description, price, photo, item_id))
            conn.commit()
            conn.close()
            return json_response(self, {"ok": True})

        if path == "/api/orders/status":
            password = str(body.get("password", ""))
            if password != ADMIN_PASSWORD:
                return json_response(self, {"error": "forbidden"}, 403)
            order_id = int(body.get("id", 0))
            status = str(body.get("status", "new"))
            conn = db()
            conn.execute("UPDATE orders SET status=? WHERE id=?", (status, order_id))
            conn.commit()
            conn.close()
            return json_response(self, {"ok": True})

        return json_response(self, {"error": "not found"}, 404)


def main():
    init_db()
    port = int(os.getenv("PORT", "8080"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"Mini app running on http://localhost:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
