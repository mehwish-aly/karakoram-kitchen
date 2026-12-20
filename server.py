#!/usr/bin/env python3
"""
Karakoram Kitchen — Production-Style Full-Stack Online Food Ordering Server.
Uses only Python standard library modules (http.server, sqlite3, hashlib, hmac, secrets, json).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"
UPLOAD_DIR = STATIC_DIR / "uploads"
DB_PATH = DATA_DIR / "karakoram_kitchen.db"

SESSION_COOKIE = "kk_session"
SESSION_DAYS = 7
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
PASSWORD_ITERATIONS = 210_000

ORDER_STATUSES = [
    "Pending",
    "Confirmed",
    "Preparing",
    "Out for Delivery",
    "Delivered",
    "Cancelled",
]

PAYMENT_METHODS = [
    "Cash on Delivery",
    "Bank Transfer / Raast",
    "Card on Delivery",
]

SPICE_LEVELS = ["None", "Mild", "Medium", "Hot"]

DB_LOCK = threading.RLock()

ALLOWED_IMAGE_SIGNATURES = (
    (b"\xff\xd8\xff", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", ".png"),
    (b"GIF87a", ".gif"),
    (b"GIF89a", ".gif"),
    (b"RIFF", ".webp"),
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def hash_password(password: str, salt: str | None = None) -> str:
    if salt is None:
        salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), PASSWORD_ITERATIONS
    )
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iterations_s, salt, digest_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iterations_s)
        computed = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations
        ).hex()
        return hmac.compare_digest(computed, digest_hex)
    except Exception:
        return False


def slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9\s-]", "", text).strip().lower()
    s = re.sub(r"[\s_-]+", "-", s)
    return s or f"item-{secrets.token_hex(3)}"


def validate_email(email: str) -> bool:
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$", email.strip()))


def validate_phone(phone: str) -> bool:
    digits = re.sub(r"\D", "", phone)
    return 9 <= len(digits) <= 15


def get_conn() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_db() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with DB_LOCK:
        conn = get_conn()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    phone TEXT NOT NULL DEFAULT '',
                    address TEXT NOT NULL DEFAULT '',
                    city TEXT NOT NULL DEFAULT 'Islamabad',
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'customer' CHECK(role IN ('customer', 'admin')),
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    slug TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL DEFAULT '',
                    display_order INTEGER NOT NULL DEFAULT 0,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    slug TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL,
                    price INTEGER NOT NULL CHECK(price >= 0),
                    image_url TEXT NOT NULL,
                    prep_time_mins INTEGER NOT NULL DEFAULT 25,
                    spice_level TEXT NOT NULL DEFAULT 'Medium',
                    is_vegetarian INTEGER NOT NULL DEFAULT 0,
                    is_featured INTEGER NOT NULL DEFAULT 0,
                    is_available INTEGER NOT NULL DEFAULT 1,
                    serving_size TEXT NOT NULL DEFAULT '1 Serving',
                    calories_label TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE RESTRICT
                );

                CREATE TABLE IF NOT EXISTS cart_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    quantity INTEGER NOT NULL CHECK(quantity >= 1 AND quantity <= 50),
                    notes TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL,
                    UNIQUE(user_id, product_id),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_number TEXT NOT NULL UNIQUE,
                    user_id INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'Pending',
                    fulfillment_type TEXT NOT NULL DEFAULT 'delivery' CHECK(fulfillment_type IN ('delivery', 'pickup')),
                    payment_method TEXT NOT NULL DEFAULT 'Cash on Delivery',
                    customer_name TEXT NOT NULL,
                    customer_email TEXT NOT NULL,
                    customer_phone TEXT NOT NULL,
                    delivery_address TEXT NOT NULL,
                    delivery_city TEXT NOT NULL,
                    special_notes TEXT NOT NULL DEFAULT '',
                    subtotal INTEGER NOT NULL,
                    delivery_fee INTEGER NOT NULL,
                    total_amount INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT
                );

                CREATE TABLE IF NOT EXISTS order_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL,
                    product_id INTEGER,
                    product_name TEXT NOT NULL,
                    product_image TEXT NOT NULL,
                    unit_price INTEGER NOT NULL,
                    quantity INTEGER NOT NULL,
                    line_total INTEGER NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
                    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            seed_defaults(conn)
            conn.commit()
        finally:
            conn.close()


def seed_defaults(conn: sqlite3.Connection) -> None:
    now = utc_now_iso()

    # Default restaurant settings
    default_settings = {
        "restaurant_name": "Karakoram Kitchen",
        "tagline": "Authentic Flavors of Gilgit-Baltistan & the Northern Peaks",
        "phone": "+92 51 844 2910",
        "email": "orders@karakoramkitchen.pk",
        "address": "House 14, Street 6, F-7/2, Islamabad",
        "opening_hours": "Mon – Sun: 12:00 PM – 11:30 PM",
        "delivery_fee": "250",
        "free_delivery_threshold": "3500",
        "currency": "PKR",
        "estimated_delivery_mins": "35–50",
    }
    for k, v in default_settings.items():
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v)
        )

    # Ensure admin account exists (credentials customizable via env vars)
    admin_email = os.environ.get("KK_ADMIN_EMAIL", "admin@karakoramkitchen.pk").strip().lower()
    admin_password = os.environ.get("KK_ADMIN_PASSWORD", "Karakoram@2026")
    existing_admin = conn.execute(
        "SELECT id FROM users WHERE role = 'admin' LIMIT 1"
    ).fetchone()
    if not existing_admin:
        conn.execute(
            """
            INSERT INTO users (full_name, email, phone, address, city, password_hash, role, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 'admin', 1, ?, ?)
            """,
            (
                "Karakoram Kitchen Manager",
                admin_email,
                "+92 51 844 2910",
                "House 14, Street 6, F-7/2",
                "Islamabad",
                hash_password(admin_password),
                now,
                now,
            ),
        )

    # Seed authentic Karakoram Kitchen categories & dishes only if empty
    cat_count = conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
    if cat_count == 0:
        categories = [
            ("Signature Mains", "signature-mains", "Hand-crafted heritage dishes from the high valleys of Hunza, Gilgit & Skardu.", 1),
            ("Slow-Cooked & Breads", "slow-cooked-breads", "Traditional sprouted-wheat breads drizzled with apricot oil and overnight simmered stews.", 2),
            ("Iron-Wok Karahi", "iron-wok-karahi", "High-flame seasoned iron wok karahis seared with fresh tomatoes, ginger & rock salt.", 3),
            ("Clay-Pot Specialties", "clay-pot-specialties", "Slow-steamed royal meats sealed in authentic earthen handi pots.", 4),
        ]
        cat_ids: dict[str, int] = {}
        for name, slug, desc, order in categories:
            cur = conn.execute(
                """
                INSERT INTO categories (name, slug, description, display_order, is_active, created_at)
                VALUES (?, ?, ?, ?, 1, ?)
                """,
                (name, slug, desc, order, now),
            )
            cat_ids[slug] = int(cur.lastrowid)

        products = [
            (
                cat_ids["signature-mains"],
                "Mamtu (Hunza Steamed Dumplings)",
                "mamtu-hunza-steamed-dumplings",
                "Hand-pleated mountain dumplings filled with spiced minced beef, caramelized onions & coarse black pepper, steamed over savory broth and served with roasted tomato-garlic chutney.",
                950,
                "/static/images/dish-mamtu.jpg",
                25,
                "Mild",
                0,
                1,
                "8 Pieces",
            ),
            (
                cat_ids["signature-mains"],
                "Chapshuro (Karakoram Meat Pie)",
                "chapshuro-karakoram-meat-pie",
                "Golden crisp skillet-baked whole-wheat flatbread stuffed with seasoned minced beef, fresh coriander, green chilies & Himalayan wild cumin, served with green herb chutney.",
                1100,
                "/static/images/dish-chapshuro.jpg",
                22,
                "Medium",
                0,
                1,
                "1 Large Pie (Serves 2)",
            ),
            (
                cat_ids["slow-cooked-breads"],
                "Diram Fitti with Apricot Oil",
                "diram-fitti-apricot-oil",
                "Traditional Hunza sprouted-wheat flatbread naturally sweet and earthy, finished generously with warm organic apricot kernel oil, crushed toasted walnuts & sun-dried apricots.",
                780,
                "/static/images/dish-diram-fitti.jpg",
                18,
                "None",
                1,
                1,
                "3 Warm Flatbreads",
            ),
            (
                cat_ids["slow-cooked-breads"],
                "Harissa (Slow-Cooked Wheat & Beef)",
                "harissa-slow-cooked-wheat-beef",
                "Overnight slow-simmered cracked wheat and tender shredded beef whisked to a silky finish, topped with sizzling desi ghee, crispy fried onions, green chili & ginger threads.",
                1250,
                "/static/images/dish-harissa.jpg",
                15,
                "Mild",
                0,
                1,
                "1 Bowl (400g)",
            ),
            (
                cat_ids["iron-wok-karahi"],
                "Charsi Chicken Karahi",
                "charsi-chicken-karahi",
                "Northern-style bone-in chicken seared over roaring flame in a hammered iron karahi with blistered tomatoes, roasted garlic, coarse pink salt, cracked pepper & fresh coriander.",
                2150,
                "/static/images/dish-charsi-chicken-karahi.jpg",
                28,
                "Medium",
                0,
                1,
                "Half Kg (Serves 2–3)",
            ),
            (
                cat_ids["clay-pot-specialties"],
                "Balochistani Dum Pukht Lamb",
                "balochistani-dum-pukht-lamb",
                "Succulent lamb shank sealed in an earthen clay handi with golden baby potatoes, whole roasted garlic bulbs, sweet onions & black peppercorns, slow-steamed in its own juices.",
                3600,
                "/static/images/dish-dum-pukht.jpg",
                40,
                "Mild",
                0,
                1,
                "Serves 3–4",
            ),
        ]

        for (
            category_id,
            name,
            slug,
            desc,
            price,
            image_url,
            prep_mins,
            spice,
            is_veg,
            is_feat,
            serving,
        ) in products:
            conn.execute(
                """
                INSERT INTO products (
                    category_id, name, slug, description, price, image_url,
                    prep_time_mins, spice_level, is_vegetarian, is_featured,
                    is_available, serving_size, calories_label, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, '', ?, ?)
                """,
                (
                    category_id,
                    name,
                    slug,
                    desc,
                    price,
                    image_url,
                    prep_mins,
                    spice,
                    is_veg,
                    is_feat,
                    serving,
                    now,
                    now,
                ),
            )


def get_settings_dict(conn: sqlite3.Connection) -> dict[str, Any]:
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    data = {r["key"]: r["value"] for r in rows}
    data["delivery_fee_num"] = int(data.get("delivery_fee", "250") or 250)
    data["free_delivery_threshold_num"] = int(
        data.get("free_delivery_threshold", "3500") or 3500
    )
    return data


def public_user(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "email": row["email"],
        "phone": row["phone"],
        "address": row["address"],
        "city": row["city"],
        "role": row["role"],
        "is_active": bool(row["is_active"]),
        "created_at": row["created_at"],
    }


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(conn: sqlite3.Connection, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=SESSION_DAYS)
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
        (hash_session_token(token), user_id, expires.isoformat(), now.isoformat()),
    )
    return token


def cleanup_expired_sessions(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM sessions WHERE expires_at < ?", (utc_now_iso(),))


def get_cart_payload(conn: sqlite3.Connection, user_id: int) -> dict[str, Any]:
    rows = conn.execute(
        """
        SELECT c.id, c.product_id, c.quantity, c.notes,
               p.name, p.slug, p.price, p.image_url, p.is_available,
               p.serving_size, p.prep_time_mins, p.spice_level,
               cat.name AS category_name
        FROM cart_items c
        JOIN products p ON p.id = c.product_id
        JOIN categories cat ON cat.id = p.category_id
        WHERE c.user_id = ?
        ORDER BY c.updated_at DESC
        """,
        (user_id,),
    ).fetchall()
    settings = get_settings_dict(conn)
    items = []
    subtotal = 0
    item_count = 0
    for r in rows:
        line_total = r["price"] * r["quantity"]
        subtotal += line_total
        item_count += r["quantity"]
        items.append(
            {
                "id": r["id"],
                "product_id": r["product_id"],
                "name": r["name"],
                "slug": r["slug"],
                "price": r["price"],
                "image_url": r["image_url"],
                "is_available": bool(r["is_available"]),
                "serving_size": r["serving_size"],
                "prep_time_mins": r["prep_time_mins"],
                "spice_level": r["spice_level"],
                "category_name": r["category_name"],
                "quantity": r["quantity"],
                "notes": r["notes"],
                "line_total": line_total,
            }
        )
    delivery_fee = (
        0
        if subtotal == 0 or subtotal >= settings["free_delivery_threshold_num"]
        else settings["delivery_fee_num"]
    )
    return {
        "items": items,
        "item_count": item_count,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "free_delivery_threshold": settings["free_delivery_threshold_num"],
        "total": subtotal + delivery_fee,
    }


def serialize_order(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    items = conn.execute(
        """
        SELECT id, product_id, product_name, product_image, unit_price, quantity, line_total, notes
        FROM order_items WHERE order_id = ? ORDER BY id ASC
        """,
        (row["id"],),
    ).fetchall()
    return {
        "id": row["id"],
        "order_number": row["order_number"],
        "user_id": row["user_id"],
        "status": row["status"],
        "fulfillment_type": row["fulfillment_type"],
        "payment_method": row["payment_method"],
        "customer_name": row["customer_name"],
        "customer_email": row["customer_email"],
        "customer_phone": row["customer_phone"],
        "delivery_address": row["delivery_address"],
        "delivery_city": row["delivery_city"],
        "special_notes": row["special_notes"],
        "subtotal": row["subtotal"],
        "delivery_fee": row["delivery_fee"],
        "total_amount": row["total_amount"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "items": [dict(i) for i in items],
    }


def detect_image_ext(data: bytes) -> str | None:
    for sig, ext in ALLOWED_IMAGE_SIGNATURES:
        if data.startswith(sig):
            if ext == ".webp" and data[8:12] != b"WEBP":
                continue
            return ext
    return None


def safe_int(val: Any, default: int = 0) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def generate_order_number(conn: sqlite3.Connection) -> str:
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    prefix = f"KK-{today}-"
    row = conn.execute(
        "SELECT COUNT(*) FROM orders WHERE order_number LIKE ?", (f"{prefix}%",)
    ).fetchone()
    seq = int(row[0]) + 1
    while True:
        candidate = f"{prefix}{seq:04d}"
        exists = conn.execute(
            "SELECT 1 FROM orders WHERE order_number = ?", (candidate,)
        ).fetchone()
        if not exists:
            return candidate
        seq += 1


class KarakoramHandler(BaseHTTPRequestHandler):
    server_version = "KarakoramKitchen/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        sys.stdout.write(
            f"[{datetime.now().strftime('%H:%M:%S')}] {self.address_string()} - {format % args}\n"
        )

    # ---------- Response Helpers ----------

    def send_security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")

    def send_json(
        self,
        payload: dict[str, Any] | list[Any],
        status: int = 200,
        headers: dict[str, str] | None = None,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_security_headers()
        if headers:
            for k, v in headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, message: str, status: int = 400, field: str | None = None) -> None:
        payload: dict[str, Any] = {"ok": False, "error": message}
        if field:
            payload["field"] = field
        self.send_json(payload, status=status)

    def send_html_file(self, filename: str) -> None:
        path = (TEMPLATES_DIR / filename).resolve()
        if not path.is_file() or TEMPLATES_DIR.resolve() not in path.parents:
            self.send_error_json("Page not found", 404)
            return
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.send_security_headers()
        self.end_headers()
        self.wfile.write(data)

    def send_static_file(self, rel_path: str) -> None:
        clean = unquote(rel_path).lstrip("/").replace("\\", "/")
        if ".." in clean.split("/"):
            self.send_error_json("Forbidden", 403)
            return
        target = (STATIC_DIR / clean).resolve()
        if STATIC_DIR.resolve() not in target.parents or not target.is_file():
            self.send_error_json("File not found", 404)
            return
        ctype, _ = mimetypes.guess_type(str(target))
        if not ctype:
            ctype = "application/octet-stream"
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if clean.startswith(("images/", "uploads/")):
            self.send_header("Cache-Control", "public, max-age=86400")
        else:
            self.send_header("Cache-Control", "no-cache")
        self.send_security_headers()
        self.end_headers()
        self.wfile.write(data)

    # ---------- Request Helpers ----------

    def read_json_body(self) -> dict[str, Any] | None:
        length = safe_int(self.headers.get("Content-Length"), 0)
        if length < 0 or length > MAX_UPLOAD_BYTES + 1024 * 1024:
            return None
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def get_session_token(self) -> str | None:
        auth = self.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            return auth[7:].strip() or None
        cookie_header = self.headers.get("Cookie", "")
        if cookie_header:
            c = SimpleCookie()
            try:
                c.load(cookie_header)
                if SESSION_COOKIE in c:
                    return c[SESSION_COOKIE].value
            except Exception:
                return None
        return None

    def get_current_user(self, conn: sqlite3.Connection) -> sqlite3.Row | None:
        token = self.get_session_token()
        if not token:
            return None
        token_h = hash_session_token(token)
        row = conn.execute(
            """
            SELECT u.* FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ? AND s.expires_at > ? AND u.is_active = 1
            """,
            (token_h, utc_now_iso()),
        ).fetchone()
        return row

    def make_cookie_header(self, token: str, clear: bool = False) -> str:
        if clear:
            return f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
        max_age = SESSION_DAYS * 86400
        return f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}"

    def require_user(self, conn: sqlite3.Connection) -> sqlite3.Row | None:
        user = self.get_current_user(conn)
        if not user:
            self.send_error_json("Please sign in to continue.", 401)
            return None
        return user

    def require_admin(self, conn: sqlite3.Connection) -> sqlite3.Row | None:
        user = self.require_user(conn)
        if not user:
            return None
        if user["role"] != "admin":
            self.send_error_json("Administrator access required.", 403)
            return None
        return user

    # ---------- HTTP Method Dispatch ----------

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        qs = parse_qs(parsed.query)

        if path.startswith("/static/"):
            self.send_static_file(path[len("/static/") :])
            return

        # HTML page routes
        page_routes = {
            "/": "index.html",
            "/menu": "menu.html",
            "/login": "auth.html",
            "/register": "auth.html",
            "/cart": "cart.html",
            "/checkout": "checkout.html",
            "/orders": "orders.html",
            "/profile": "orders.html",
            "/admin": "admin.html",
        }
        if path in page_routes:
            self.send_html_file(page_routes[path])
            return

        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return

        # API routes
        if path.startswith("/api/"):
            self.handle_api_get(path, qs)
            return

        self.send_error_json("Not found", 404)

    def do_POST(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"
        if path.startswith("/api/"):
            self.handle_api_post(path)
            return
        self.send_error_json("Not found", 404)

    def do_PUT(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"
        if path.startswith("/api/"):
            self.handle_api_put(path)
            return
        self.send_error_json("Not found", 404)

    def do_PATCH(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"
        if path.startswith("/api/"):
            self.handle_api_put(path)
            return
        self.send_error_json("Not found", 404)

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"
        if path.startswith("/api/"):
            self.handle_api_delete(path)
            return
        self.send_error_json("Not found", 404)

    # ---------- API GET ----------

    def handle_api_get(self, path: str, qs: dict[str, list[str]]) -> None:
        with DB_LOCK:
            conn = get_conn()
            try:
                if path == "/api/settings":
                    self.send_json({"ok": True, "settings": get_settings_dict(conn)})
                    return

                if path == "/api/auth/me":
                    user = self.get_current_user(conn)
                    if not user:
                        self.send_json({"ok": True, "user": None, "cart_count": 0})
                        return
                    count = conn.execute(
                        "SELECT COALESCE(SUM(quantity), 0) FROM cart_items WHERE user_id = ?",
                        (user["id"],),
                    ).fetchone()[0]
                    self.send_json(
                        {"ok": True, "user": public_user(user), "cart_count": int(count)}
                    )
                    return

                if path == "/api/categories":
                    rows = conn.execute(
                        """
                        SELECT c.*, COUNT(p.id) AS product_count
                        FROM categories c
                        LEFT JOIN products p ON p.category_id = c.id AND p.is_available = 1
                        WHERE c.is_active = 1
                        GROUP BY c.id
                        ORDER BY c.display_order ASC, c.name ASC
                        """
                    ).fetchall()
                    self.send_json(
                        {"ok": True, "categories": [dict(r) for r in rows]}
                    )
                    return

                if path == "/api/products":
                    category_slug = (qs.get("category", [""])[0] or "").strip()
                    search = (qs.get("search", [""])[0] or "").strip()
                    spice = (qs.get("spice", [""])[0] or "").strip()
                    veg = qs.get("vegetarian", [""])[0]
                    featured = qs.get("featured", [""])[0]
                    sort = qs.get("sort", ["featured"])[0]

                    where = ["p.is_available = 1", "c.is_active = 1"]
                    params: list[Any] = []
                    if category_slug and category_slug != "all":
                        where.append("c.slug = ?")
                        params.append(category_slug)
                    if search:
                        where.append("(p.name LIKE ? OR p.description LIKE ? OR c.name LIKE ?)")
                        like = f"%{search}%"
                        params.extend([like, like, like])
                    if spice and spice in SPICE_LEVELS:
                        where.append("p.spice_level = ?")
                        params.append(spice)
                    if veg in ("1", "true", "yes"):
                        where.append("p.is_vegetarian = 1")
                    if featured in ("1", "true", "yes"):
                        where.append("p.is_featured = 1")

                    order_map = {
                        "featured": "p.is_featured DESC, c.display_order ASC, p.name ASC",
                        "price_asc": "p.price ASC, p.name ASC",
                        "price_desc": "p.price DESC, p.name ASC",
                        "name_asc": "p.name ASC",
                    }
                    order_sql = order_map.get(sort, order_map["featured"])
                    rows = conn.execute(
                        f"""
                        SELECT p.*, c.name AS category_name, c.slug AS category_slug
                        FROM products p
                        JOIN categories c ON c.id = p.category_id
                        WHERE {' AND '.join(where)}
                        ORDER BY {order_sql}
                        """,
                        params,
                    ).fetchall()
                    self.send_json(
                        {"ok": True, "products": [dict(r) for r in rows]}
                    )
                    return

                m = re.match(r"^/api/products/(\d+)$", path)
                if m:
                    pid = int(m.group(1))
                    row = conn.execute(
                        """
                        SELECT p.*, c.name AS category_name, c.slug AS category_slug
                        FROM products p
                        JOIN categories c ON c.id = p.category_id
                        WHERE p.id = ?
                        """,
                        (pid,),
                    ).fetchone()
                    if not row:
                        self.send_error_json("Dish not found.", 404)
                        return
                    self.send_json({"ok": True, "product": dict(row)})
                    return

                if path == "/api/cart":
                    user = self.require_user(conn)
                    if not user:
                        return
                    self.send_json({"ok": True, "cart": get_cart_payload(conn, user["id"])})
                    return

                if path == "/api/orders":
                    user = self.require_user(conn)
                    if not user:
                        return
                    rows = conn.execute(
                        "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC",
                        (user["id"],),
                    ).fetchall()
                    self.send_json(
                        {
                            "ok": True,
                            "orders": [serialize_order(conn, r) for r in rows],
                        }
                    )
                    return

                m = re.match(r"^/api/orders/([^/]+)$", path)
                if m:
                    user = self.require_user(conn)
                    if not user:
                        return
                    ident = m.group(1)
                    if ident.isdigit():
                        row = conn.execute(
                            "SELECT * FROM orders WHERE id = ?", (int(ident),)
                        ).fetchone()
                    else:
                        row = conn.execute(
                            "SELECT * FROM orders WHERE order_number = ?", (ident,)
                        ).fetchone()
                    if not row:
                        self.send_error_json("Order not found.", 404)
                        return
                    if row["user_id"] != user["id"] and user["role"] != "admin":
                        self.send_error_json("Forbidden.", 403)
                        return
                    self.send_json({"ok": True, "order": serialize_order(conn, row)})
                    return

                # ---------- ADMIN GET ROUTES ----------

                if path == "/api/admin/overview":
                    if not self.require_admin(conn):
                        return
                    revenue = conn.execute(
                        "SELECT COALESCE(SUM(total_amount), 0) FROM orders WHERE status != 'Cancelled'"
                    ).fetchone()[0]
                    total_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
                    pending_orders = conn.execute(
                        "SELECT COUNT(*) FROM orders WHERE status IN ('Pending', 'Confirmed', 'Preparing')"
                    ).fetchone()[0]
                    active_products = conn.execute(
                        "SELECT COUNT(*) FROM products WHERE is_available = 1"
                    ).fetchone()[0]
                    total_products = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
                    total_categories = conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
                    total_customers = conn.execute(
                        "SELECT COUNT(*) FROM users WHERE role = 'customer'"
                    ).fetchone()[0]

                    status_rows = conn.execute(
                        "SELECT status, COUNT(*) AS cnt FROM orders GROUP BY status"
                    ).fetchall()
                    status_counts = {s: 0 for s in ORDER_STATUSES}
                    for r in status_rows:
                        status_counts[r["status"]] = int(r["cnt"])

                    cat_revenue_rows = conn.execute(
                        """
                        SELECT c.name AS category,
                               COUNT(DISTINCT p.id) AS dish_count,
                               COALESCE(SUM(CASE WHEN o.status != 'Cancelled' THEN oi.line_total ELSE 0 END), 0) AS revenue
                        FROM categories c
                        LEFT JOIN products p ON p.category_id = c.id
                        LEFT JOIN order_items oi ON oi.product_id = p.id
                        LEFT JOIN orders o ON o.id = oi.order_id
                        GROUP BY c.id
                        ORDER BY c.display_order ASC
                        """
                    ).fetchall()

                    recent_orders_rows = conn.execute(
                        "SELECT * FROM orders ORDER BY created_at DESC LIMIT 8"
                    ).fetchall()

                    top_dishes_rows = conn.execute(
                        """
                        SELECT oi.product_name,
                               oi.product_image,
                               SUM(oi.quantity) AS units_sold,
                               SUM(oi.line_total) AS total_sales
                        FROM order_items oi
                        JOIN orders o ON o.id = oi.order_id
                        WHERE o.status != 'Cancelled'
                        GROUP BY oi.product_name, oi.product_image
                        ORDER BY units_sold DESC
                        LIMIT 5
                        """
                    ).fetchall()

                    unavailable_rows = conn.execute(
                        """
                        SELECT p.id, p.name, c.name AS category_name, p.image_url
                        FROM products p
                        JOIN categories c ON c.id = p.category_id
                        WHERE p.is_available = 0
                        ORDER BY p.updated_at DESC
                        """
                    ).fetchall()

                    self.send_json(
                        {
                            "ok": True,
                            "metrics": {
                                "revenue": int(revenue),
                                "total_orders": int(total_orders),
                                "active_orders": int(pending_orders),
                                "active_products": int(active_products),
                                "total_products": int(total_products),
                                "total_categories": int(total_categories),
                                "total_customers": int(total_customers),
                            },
                            "status_counts": status_counts,
                            "category_breakdown": [dict(r) for r in cat_revenue_rows],
                            "recent_orders": [
                                serialize_order(conn, r) for r in recent_orders_rows
                            ],
                            "top_dishes": [dict(r) for r in top_dishes_rows],
                            "unavailable_products": [dict(r) for r in unavailable_rows],
                        }
                    )
                    return

                if path == "/api/admin/products":
                    if not self.require_admin(conn):
                        return
                    rows = conn.execute(
                        """
                        SELECT p.*, c.name AS category_name, c.slug AS category_slug
                        FROM products p
                        JOIN categories c ON c.id = p.category_id
                        ORDER BY c.display_order ASC, p.id DESC
                        """
                    ).fetchall()
                    self.send_json({"ok": True, "products": [dict(r) for r in rows]})
                    return

                if path == "/api/admin/categories":
                    if not self.require_admin(conn):
                        return
                    rows = conn.execute(
                        """
                        SELECT c.*, COUNT(p.id) AS product_count
                        FROM categories c
                        LEFT JOIN products p ON p.category_id = c.id
                        GROUP BY c.id
                        ORDER BY c.display_order ASC, c.name ASC
                        """
                    ).fetchall()
                    self.send_json({"ok": True, "categories": [dict(r) for r in rows]})
                    return

                if path == "/api/admin/customers":
                    if not self.require_admin(conn):
                        return
                    rows = conn.execute(
                        """
                        SELECT u.id, u.full_name, u.email, u.phone, u.address, u.city,
                               u.role, u.is_active, u.created_at,
                               COUNT(DISTINCT o.id) AS order_count,
                               COALESCE(SUM(CASE WHEN o.status != 'Cancelled' THEN o.total_amount ELSE 0 END), 0) AS total_spent,
                               MAX(o.created_at) AS last_order_at
                        FROM users u
                        LEFT JOIN orders o ON o.user_id = u.id
                        WHERE u.role = 'customer'
                        GROUP BY u.id
                        ORDER BY u.created_at DESC
                        """
                    ).fetchall()
                    customers = []
                    for r in rows:
                        d = dict(r)
                        d["is_active"] = bool(d["is_active"])
                        customers.append(d)
                    self.send_json({"ok": True, "customers": customers})
                    return

                m = re.match(r"^/api/admin/customers/(\d+)/orders$", path)
                if m:
                    if not self.require_admin(conn):
                        return
                    cid = int(m.group(1))
                    rows = conn.execute(
                        "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC",
                        (cid,),
                    ).fetchall()
                    self.send_json(
                        {"ok": True, "orders": [serialize_order(conn, r) for r in rows]}
                    )
                    return

                if path == "/api/admin/orders":
                    if not self.require_admin(conn):
                        return
                    status_filter = (qs.get("status", [""])[0] or "").strip()
                    search = (qs.get("search", [""])[0] or "").strip()
                    where = []
                    params: list[Any] = []
                    if status_filter and status_filter != "All":
                        where.append("status = ?")
                        params.append(status_filter)
                    if search:
                        like = f"%{search}%"
                        where.append(
                            "(order_number LIKE ? OR customer_name LIKE ? OR customer_email LIKE ? OR customer_phone LIKE ?)"
                        )
                        params.extend([like, like, like, like])
                    where_sql = f"WHERE {' AND '.join(where)}" if where else ""
                    rows = conn.execute(
                        f"SELECT * FROM orders {where_sql} ORDER BY created_at DESC",
                        params,
                    ).fetchall()
                    self.send_json(
                        {"ok": True, "orders": [serialize_order(conn, r) for r in rows]}
                    )
                    return

                self.send_error_json("Endpoint not found.", 404)
            finally:
                conn.close()

    # ---------- API POST ----------

    def handle_api_post(self, path: str) -> None:
        data = self.read_json_body()
        if data is None:
            self.send_error_json("Invalid JSON request body.", 400)
            return

        with DB_LOCK:
            conn = get_conn()
            try:
                cleanup_expired_sessions(conn)

                if path == "/api/auth/register":
                    full_name = str(data.get("full_name", "")).strip()
                    email = str(data.get("email", "")).strip().lower()
                    phone = str(data.get("phone", "")).strip()
                    address = str(data.get("address", "")).strip()
                    city = str(data.get("city", "Islamabad")).strip() or "Islamabad"
                    password = str(data.get("password", ""))
                    confirm_password = str(data.get("confirm_password", ""))

                    if len(full_name) < 2:
                        self.send_error_json("Please enter your full name (at least 2 characters).", 400, "full_name")
                        return
                    if not validate_email(email):
                        self.send_error_json("Please enter a valid email address.", 400, "email")
                        return
                    if not validate_phone(phone):
                        self.send_error_json("Please enter a valid phone number (9–15 digits).", 400, "phone")
                        return
                    if len(address) < 6:
                        self.send_error_json("Please enter your complete delivery address.", 400, "address")
                        return
                    if len(password) < 8:
                        self.send_error_json("Password must be at least 8 characters long.", 400, "password")
                        return
                    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
                        self.send_error_json("Password must include both letters and numbers.", 400, "password")
                        return
                    if password != confirm_password:
                        self.send_error_json("Passwords do not match.", 400, "confirm_password")
                        return

                    exists = conn.execute(
                        "SELECT id FROM users WHERE email = ?", (email,)
                    ).fetchone()
                    if exists:
                        self.send_error_json("An account with this email already exists.", 409, "email")
                        return

                    now = utc_now_iso()
                    cur = conn.execute(
                        """
                        INSERT INTO users (full_name, email, phone, address, city, password_hash, role, is_active, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, 'customer', 1, ?, ?)
                        """,
                        (full_name, email, phone, address, city, hash_password(password), now, now),
                    )
                    user_id = int(cur.lastrowid)
                    token = create_session(conn, user_id)
                    user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
                    conn.commit()
                    self.send_json(
                        {"ok": True, "user": public_user(user_row), "message": "Account created successfully."},
                        status=201,
                        headers={"Set-Cookie": self.make_cookie_header(token)},
                    )
                    return

                if path == "/api/auth/login":
                    email = str(data.get("email", "")).strip().lower()
                    password = str(data.get("password", ""))
                    if not email or not password:
                        self.send_error_json("Please enter both your email and password.", 400)
                        return
                    user_row = conn.execute(
                        "SELECT * FROM users WHERE email = ?", (email,)
                    ).fetchone()
                    if not user_row or not verify_password(password, user_row["password_hash"]):
                        self.send_error_json("Invalid email or password.", 401)
                        return
                    if not user_row["is_active"]:
                        self.send_error_json("This account has been deactivated. Please contact the restaurant.", 403)
                        return
                    token = create_session(conn, user_row["id"])
                    conn.commit()
                    self.send_json(
                        {"ok": True, "user": public_user(user_row)},
                        headers={"Set-Cookie": self.make_cookie_header(token)},
                    )
                    return

                if path == "/api/auth/logout":
                    token = self.get_session_token()
                    if token:
                        conn.execute(
                            "DELETE FROM sessions WHERE token_hash = ?",
                            (hash_session_token(token),),
                        )
                        conn.commit()
                    self.send_json(
                        {"ok": True},
                        headers={"Set-Cookie": self.make_cookie_header("", clear=True)},
                    )
                    return

                if path == "/api/cart":
                    user = self.require_user(conn)
                    if not user:
                        return
                    product_id = safe_int(data.get("product_id"), 0)
                    qty = max(1, min(50, safe_int(data.get("quantity"), 1)))
                    notes = str(data.get("notes", "")).strip()[:240]
                    prod = conn.execute(
                        "SELECT id, is_available FROM products WHERE id = ?", (product_id,)
                    ).fetchone()
                    if not prod or not prod["is_available"]:
                        self.send_error_json("This dish is currently unavailable.", 404)
                        return
                    existing = conn.execute(
                        "SELECT id, quantity, notes FROM cart_items WHERE user_id = ? AND product_id = ?",
                        (user["id"], product_id),
                    ).fetchone()
                    now = utc_now_iso()
                    if existing:
                        new_qty = min(50, existing["quantity"] + qty)
                        new_notes = notes if notes else existing["notes"]
                        conn.execute(
                            "UPDATE cart_items SET quantity = ?, notes = ?, updated_at = ? WHERE id = ?",
                            (new_qty, new_notes, now, existing["id"]),
                        )
                    else:
                        conn.execute(
                            "INSERT INTO cart_items (user_id, product_id, quantity, notes, updated_at) VALUES (?, ?, ?, ?, ?)",
                            (user["id"], product_id, qty, notes, now),
                        )
                    conn.commit()
                    self.send_json({"ok": True, "cart": get_cart_payload(conn, user["id"])})
                    return

                if path == "/api/cart/merge":
                    user = self.require_user(conn)
                    if not user:
                        return
                    items = data.get("items", [])
                    if isinstance(items, list):
                        now = utc_now_iso()
                        for entry in items[:40]:
                            if not isinstance(entry, dict):
                                continue
                            pid = safe_int(entry.get("product_id"), 0)
                            qty = max(1, min(50, safe_int(entry.get("quantity"), 1)))
                            notes = str(entry.get("notes", "")).strip()[:240]
                            prod = conn.execute(
                                "SELECT id FROM products WHERE id = ? AND is_available = 1",
                                (pid,),
                            ).fetchone()
                            if not prod:
                                continue
                            existing = conn.execute(
                                "SELECT id, quantity FROM cart_items WHERE user_id = ? AND product_id = ?",
                                (user["id"], pid),
                            ).fetchone()
                            if existing:
                                conn.execute(
                                    "UPDATE cart_items SET quantity = ?, updated_at = ? WHERE id = ?",
                                    (min(50, existing["quantity"] + qty), now, existing["id"]),
                                )
                            else:
                                conn.execute(
                                    "INSERT INTO cart_items (user_id, product_id, quantity, notes, updated_at) VALUES (?, ?, ?, ?, ?)",
                                    (user["id"], pid, qty, notes, now),
                                )
                        conn.commit()
                    self.send_json({"ok": True, "cart": get_cart_payload(conn, user["id"])})
                    return

                if path == "/api/orders":
                    user = self.require_user(conn)
                    if not user:
                        return
                    cart = get_cart_payload(conn, user["id"])
                    if not cart["items"]:
                        self.send_error_json("Your cart is empty. Add dishes before placing an order.", 400)
                        return
                    unavailable = [i["name"] for i in cart["items"] if not i["is_available"]]
                    if unavailable:
                        self.send_error_json(
                            f"Remove unavailable dishes before ordering: {', '.join(unavailable)}", 400
                        )
                        return

                    fulfillment = str(data.get("fulfillment_type", "delivery")).lower()
                    if fulfillment not in ("delivery", "pickup"):
                        fulfillment = "delivery"
                    payment = str(data.get("payment_method", "Cash on Delivery")).strip()
                    if payment not in PAYMENT_METHODS:
                        self.send_error_json("Please choose a valid payment method.", 400)
                        return

                    customer_name = str(data.get("customer_name", user["full_name"])).strip()
                    customer_phone = str(data.get("customer_phone", user["phone"])).strip()
                    delivery_address = str(data.get("delivery_address", user["address"])).strip()
                    delivery_city = str(data.get("delivery_city", user["city"])).strip() or "Islamabad"
                    special_notes = str(data.get("special_notes", "")).strip()[:500]

                    if len(customer_name) < 2:
                        self.send_error_json("Recipient name is required.", 400, "customer_name")
                        return
                    if not validate_phone(customer_phone):
                        self.send_error_json("Please provide a valid contact phone number.", 400, "customer_phone")
                        return
                    if fulfillment == "delivery" and len(delivery_address) < 6:
                        self.send_error_json("Please provide your full delivery address.", 400, "delivery_address")
                        return
                    if fulfillment == "pickup":
                        settings = get_settings_dict(conn)
                        delivery_address = f"Pickup — {settings.get('address', 'Karakoram Kitchen')}"
                        delivery_fee = 0
                    else:
                        delivery_fee = cart["delivery_fee"]

                    subtotal = cart["subtotal"]
                    total_amount = subtotal + delivery_fee
                    order_number = generate_order_number(conn)
                    now = utc_now_iso()

                    cur = conn.execute(
                        """
                        INSERT INTO orders (
                            order_number, user_id, status, fulfillment_type, payment_method,
                            customer_name, customer_email, customer_phone,
                            delivery_address, delivery_city, special_notes,
                            subtotal, delivery_fee, total_amount, created_at, updated_at
                        )
                        VALUES (?, ?, 'Pending', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            order_number,
                            user["id"],
                            fulfillment,
                            payment,
                            customer_name,
                            user["email"],
                            customer_phone,
                            delivery_address,
                            delivery_city,
                            special_notes,
                            subtotal,
                            delivery_fee,
                            total_amount,
                            now,
                            now,
                        ),
                    )
                    order_id = int(cur.lastrowid)
                    for item in cart["items"]:
                        conn.execute(
                            """
                            INSERT INTO order_items (
                                order_id, product_id, product_name, product_image,
                                unit_price, quantity, line_total, notes
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                order_id,
                                item["product_id"],
                                item["name"],
                                item["image_url"],
                                item["price"],
                                item["quantity"],
                                item["line_total"],
                                item["notes"],
                            ),
                        )

                    conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user["id"],))
                    order_row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
                    conn.commit()
                    self.send_json(
                        {"ok": True, "order": serialize_order(conn, order_row)},
                        status=201,
                    )
                    return

                # ---------- ADMIN POST ROUTES ----------

                if path == "/api/admin/upload":
                    if not self.require_admin(conn):
                        return
                    data_url = str(data.get("data_url", "")).strip()
                    if not data_url.startswith("data:image/") or ";base64," not in data_url:
                        self.send_error_json("Please select a valid image file (JPG, PNG, WEBP, or GIF).", 400)
                        return
                    _, b64 = data_url.split(";base64,", 1)
                    try:
                        raw_bytes = base64.b64decode(b64, validate=True)
                    except Exception:
                        self.send_error_json("Could not decode the uploaded image.", 400)
                        return
                    if len(raw_bytes) > MAX_UPLOAD_BYTES:
                        self.send_error_json("Image must be smaller than 5 MB.", 400)
                        return
                    ext = detect_image_ext(raw_bytes)
                    if not ext:
                        self.send_error_json("Unsupported image format. Use JPG, PNG, WEBP, or GIF.", 400)
                        return
                    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
                    fname = f"dish-{int(time.time())}-{secrets.token_hex(4)}{ext}"
                    (UPLOAD_DIR / fname).write_bytes(raw_bytes)
                    self.send_json({"ok": True, "url": f"/static/uploads/{fname}"}, status=201)
                    return

                if path == "/api/admin/categories":
                    if not self.require_admin(conn):
                        return
                    name = str(data.get("name", "")).strip()
                    desc = str(data.get("description", "")).strip()
                    display_order = safe_int(data.get("display_order"), 10)
                    is_active = 1 if data.get("is_active", True) else 0
                    if len(name) < 2:
                        self.send_error_json("Category name must be at least 2 characters.", 400)
                        return
                    slug = slugify(name)
                    exists = conn.execute(
                        "SELECT id FROM categories WHERE name = ? OR slug = ?", (name, slug)
                    ).fetchone()
                    if exists:
                        self.send_error_json("A category with that name already exists.", 409)
                        return
                    cur = conn.execute(
                        """
                        INSERT INTO categories (name, slug, description, display_order, is_active, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (name, slug, desc, display_order, is_active, utc_now_iso()),
                    )
                    row = conn.execute("SELECT * FROM categories WHERE id = ?", (cur.lastrowid,)).fetchone()
                    conn.commit()
                    self.send_json({"ok": True, "category": dict(row)}, status=201)
                    return

                if path == "/api/admin/products":
                    if not self.require_admin(conn):
                        return
                    name = str(data.get("name", "")).strip()
                    category_id = safe_int(data.get("category_id"), 0)
                    description = str(data.get("description", "")).strip()
                    price = safe_int(data.get("price"), -1)
                    image_url = str(data.get("image_url", "")).strip()
                    prep_time = max(5, min(180, safe_int(data.get("prep_time_mins"), 25)))
                    spice = str(data.get("spice_level", "Medium")).strip()
                    if spice not in SPICE_LEVELS:
                        spice = "Medium"
                    serving_size = str(data.get("serving_size", "1 Serving")).strip() or "1 Serving"
                    is_veg = 1 if data.get("is_vegetarian") else 0
                    is_feat = 1 if data.get("is_featured") else 0
                    is_avail = 1 if data.get("is_available", True) else 0

                    if len(name) < 2:
                        self.send_error_json("Dish name is required.", 400)
                        return
                    if not conn.execute("SELECT id FROM categories WHERE id = ?", (category_id,)).fetchone():
                        self.send_error_json("Please select a valid category.", 400)
                        return
                    if len(description) < 10:
                        self.send_error_json("Please enter a concise dish description (at least 10 characters).", 400)
                        return
                    if price < 0:
                        self.send_error_json("Please enter a valid price in PKR.", 400)
                        return
                    if not image_url or not (image_url.startswith("/static/") or image_url.startswith("https://") or image_url.startswith("http://")):
                        self.send_error_json("Please upload or provide a valid dish photo.", 400)
                        return

                    base_slug = slugify(name)
                    slug = base_slug
                    n = 2
                    while conn.execute("SELECT id FROM products WHERE slug = ?", (slug,)).fetchone():
                        slug = f"{base_slug}-{n}"
                        n += 1

                    now = utc_now_iso()
                    cur = conn.execute(
                        """
                        INSERT INTO products (
                            category_id, name, slug, description, price, image_url,
                            prep_time_mins, spice_level, is_vegetarian, is_featured,
                            is_available, serving_size, calories_label, created_at, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?)
                        """,
                        (
                            category_id, name, slug, description, price, image_url,
                            prep_time, spice, is_veg, is_feat, is_avail, serving_size, now, now
                        ),
                    )
                    row = conn.execute(
                        """
                        SELECT p.*, c.name AS category_name, c.slug AS category_slug
                        FROM products p JOIN categories c ON c.id = p.category_id
                        WHERE p.id = ?
                        """,
                        (cur.lastrowid,),
                    ).fetchone()
                    conn.commit()
                    self.send_json({"ok": True, "product": dict(row)}, status=201)
                    return

                self.send_error_json("Endpoint not found.", 404)
            finally:
                conn.close()

    # ---------- API PUT / PATCH ----------

    def handle_api_put(self, path: str) -> None:
        data = self.read_json_body()
        if data is None:
            self.send_error_json("Invalid JSON request body.", 400)
            return

        with DB_LOCK:
            conn = get_conn()
            try:
                if path == "/api/auth/profile":
                    user = self.require_user(conn)
                    if not user:
                        return
                    full_name = str(data.get("full_name", user["full_name"])).strip()
                    phone = str(data.get("phone", user["phone"])).strip()
                    address = str(data.get("address", user["address"])).strip()
                    city = str(data.get("city", user["city"])).strip() or "Islamabad"
                    if len(full_name) < 2:
                        self.send_error_json("Full name must be at least 2 characters.", 400)
                        return
                    if not validate_phone(phone):
                        self.send_error_json("Please enter a valid phone number.", 400)
                        return
                    conn.execute(
                        """
                        UPDATE users SET full_name = ?, phone = ?, address = ?, city = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (full_name, phone, address, city, utc_now_iso(), user["id"]),
                    )
                    updated = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
                    conn.commit()
                    self.send_json({"ok": True, "user": public_user(updated)})
                    return

                if path == "/api/auth/password":
                    user = self.require_user(conn)
                    if not user:
                        return
                    current_pw = str(data.get("current_password", ""))
                    new_pw = str(data.get("new_password", ""))
                    confirm_pw = str(data.get("confirm_password", ""))
                    if not verify_password(current_pw, user["password_hash"]):
                        self.send_error_json("Current password is incorrect.", 400)
                        return
                    if len(new_pw) < 8 or not re.search(r"[A-Za-z]", new_pw) or not re.search(r"\d", new_pw):
                        self.send_error_json("New password must be 8+ characters with letters and numbers.", 400)
                        return
                    if new_pw != confirm_pw:
                        self.send_error_json("New passwords do not match.", 400)
                        return
                    conn.execute(
                        "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
                        (hash_password(new_pw), utc_now_iso(), user["id"]),
                    )
                    conn.commit()
                    self.send_json({"ok": True, "message": "Password updated successfully."})
                    return

                m = re.match(r"^/api/cart/(\d+)$", path)
                if m:
                    user = self.require_user(conn)
                    if not user:
                        return
                    item_id = int(m.group(1))
                    row = conn.execute(
                        "SELECT id FROM cart_items WHERE id = ? AND user_id = ?",
                        (item_id, user["id"]),
                    ).fetchone()
                    if not row:
                        self.send_error_json("Cart item not found.", 404)
                        return
                    if "quantity" in data:
                        qty = safe_int(data.get("quantity"), 1)
                        if qty <= 0:
                            conn.execute("DELETE FROM cart_items WHERE id = ?", (item_id,))
                        else:
                            notes = str(data.get("notes", "")).strip()[:240]
                            if "notes" in data:
                                conn.execute(
                                    "UPDATE cart_items SET quantity = ?, notes = ?, updated_at = ? WHERE id = ?",
                                    (min(50, qty), notes, utc_now_iso(), item_id),
                                )
                            else:
                                conn.execute(
                                    "UPDATE cart_items SET quantity = ?, updated_at = ? WHERE id = ?",
                                    (min(50, qty), utc_now_iso(), item_id),
                                )
                    elif "notes" in data:
                        notes = str(data.get("notes", "")).strip()[:240]
                        conn.execute(
                            "UPDATE cart_items SET notes = ?, updated_at = ? WHERE id = ?",
                            (notes, utc_now_iso(), item_id),
                        )
                    conn.commit()
                    self.send_json({"ok": True, "cart": get_cart_payload(conn, user["id"])})
                    return

                # ---------- ADMIN PUT ROUTES ----------

                m = re.match(r"^/api/admin/categories/(\d+)$", path)
                if m:
                    if not self.require_admin(conn):
                        return
                    cid = int(m.group(1))
                    existing = conn.execute("SELECT * FROM categories WHERE id = ?", (cid,)).fetchone()
                    if not existing:
                        self.send_error_json("Category not found.", 404)
                        return
                    name = str(data.get("name", existing["name"])).strip()
                    desc = str(data.get("description", existing["description"])).strip()
                    display_order = safe_int(data.get("display_order", existing["display_order"]), existing["display_order"])
                    is_active = 1 if data.get("is_active", bool(existing["is_active"])) else 0
                    if len(name) < 2:
                        self.send_error_json("Category name must be at least 2 characters.", 400)
                        return
                    slug = slugify(name)
                    conflict = conn.execute(
                        "SELECT id FROM categories WHERE (name = ? OR slug = ?) AND id != ?",
                        (name, slug, cid),
                    ).fetchone()
                    if conflict:
                        self.send_error_json("Another category already uses this name.", 409)
                        return
                    conn.execute(
                        "UPDATE categories SET name = ?, slug = ?, description = ?, display_order = ?, is_active = ? WHERE id = ?",
                        (name, slug, desc, display_order, is_active, cid),
                    )
                    updated = conn.execute("SELECT * FROM categories WHERE id = ?", (cid,)).fetchone()
                    conn.commit()
                    self.send_json({"ok": True, "category": dict(updated)})
                    return

                m = re.match(r"^/api/admin/products/(\d+)$", path)
                if m:
                    if not self.require_admin(conn):
                        return
                    pid = int(m.group(1))
                    existing = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
                    if not existing:
                        self.send_error_json("Dish not found.", 404)
                        return
                    name = str(data.get("name", existing["name"])).strip()
                    category_id = safe_int(data.get("category_id", existing["category_id"]), existing["category_id"])
                    description = str(data.get("description", existing["description"])).strip()
                    price = safe_int(data.get("price", existing["price"]), existing["price"])
                    image_url = str(data.get("image_url", existing["image_url"])).strip()
                    prep_time = max(5, min(180, safe_int(data.get("prep_time_mins", existing["prep_time_mins"]), 25)))
                    spice = str(data.get("spice_level", existing["spice_level"])).strip()
                    if spice not in SPICE_LEVELS:
                        spice = existing["spice_level"]
                    serving_size = str(data.get("serving_size", existing["serving_size"])).strip() or "1 Serving"
                    is_veg = 1 if data.get("is_vegetarian", bool(existing["is_vegetarian"])) else 0
                    is_feat = 1 if data.get("is_featured", bool(existing["is_featured"])) else 0
                    is_avail = 1 if data.get("is_available", bool(existing["is_available"])) else 0

                    if len(name) < 2:
                        self.send_error_json("Dish name is required.", 400)
                        return
                    if price < 0:
                        self.send_error_json("Price must be zero or greater.", 400)
                        return
                    if not conn.execute("SELECT id FROM categories WHERE id = ?", (category_id,)).fetchone():
                        self.send_error_json("Invalid category selected.", 400)
                        return

                    conn.execute(
                        """
                        UPDATE products
                        SET category_id = ?, name = ?, description = ?, price = ?, image_url = ?,
                            prep_time_mins = ?, spice_level = ?, is_vegetarian = ?, is_featured = ?,
                            is_available = ?, serving_size = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            category_id, name, description, price, image_url,
                            prep_time, spice, is_veg, is_feat, is_avail,
                            serving_size, utc_now_iso(), pid
                        ),
                    )
                    updated = conn.execute(
                        """
                        SELECT p.*, c.name AS category_name, c.slug AS category_slug
                        FROM products p JOIN categories c ON c.id = p.category_id
                        WHERE p.id = ?
                        """,
                        (pid,),
                    ).fetchone()
                    conn.commit()
                    self.send_json({"ok": True, "product": dict(updated)})
                    return

                m = re.match(r"^/api/admin/orders/(\d+)/status$", path)
                if m:
                    if not self.require_admin(conn):
                        return
                    oid = int(m.group(1))
                    new_status = str(data.get("status", "")).strip()
                    if new_status not in ORDER_STATUSES:
                        self.send_error_json("Invalid order status.", 400)
                        return
                    existing = conn.execute("SELECT id FROM orders WHERE id = ?", (oid,)).fetchone()
                    if not existing:
                        self.send_error_json("Order not found.", 404)
                        return
                    conn.execute(
                        "UPDATE orders SET status = ?, updated_at = ? WHERE id = ?",
                        (new_status, utc_now_iso(), oid),
                    )
                    updated = conn.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone()
                    conn.commit()
                    self.send_json({"ok": True, "order": serialize_order(conn, updated)})
                    return

                m = re.match(r"^/api/admin/customers/(\d+)/status$", path)
                if m:
                    if not self.require_admin(conn):
                        return
                    cid = int(m.group(1))
                    existing = conn.execute(
                        "SELECT id FROM users WHERE id = ? AND role = 'customer'", (cid,)
                    ).fetchone()
                    if not existing:
                        self.send_error_json("Customer not found.", 404)
                        return
                    is_active = 1 if data.get("is_active") else 0
                    conn.execute(
                        "UPDATE users SET is_active = ?, updated_at = ? WHERE id = ?",
                        (is_active, utc_now_iso(), cid),
                    )
                    if not is_active:
                        conn.execute("DELETE FROM sessions WHERE user_id = ?", (cid,))
                    conn.commit()
                    self.send_json({"ok": True, "is_active": bool(is_active)})
                    return

                if path == "/api/admin/settings":
                    if not self.require_admin(conn):
                        return
                    allowed_keys = {
                        "restaurant_name",
                        "tagline",
                        "phone",
                        "email",
                        "address",
                        "opening_hours",
                        "delivery_fee",
                        "free_delivery_threshold",
                        "estimated_delivery_mins",
                    }
                    for k, v in data.items():
                        if k in allowed_keys:
                            conn.execute(
                                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                                (k, str(v).strip()),
                            )
                    conn.commit()
                    self.send_json({"ok": True, "settings": get_settings_dict(conn)})
                    return

                self.send_error_json("Endpoint not found.", 404)
            finally:
                conn.close()

    # ---------- API DELETE ----------

    def handle_api_delete(self, path: str) -> None:
        with DB_LOCK:
            conn = get_conn()
            try:
                if path == "/api/cart":
                    user = self.require_user(conn)
                    if not user:
                        return
                    conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user["id"],))
                    conn.commit()
                    self.send_json({"ok": True, "cart": get_cart_payload(conn, user["id"])})
                    return

                m = re.match(r"^/api/cart/(\d+)$", path)
                if m:
                    user = self.require_user(conn)
                    if not user:
                        return
                    item_id = int(m.group(1))
                    conn.execute(
                        "DELETE FROM cart_items WHERE id = ? AND user_id = ?",
                        (item_id, user["id"]),
                    )
                    conn.commit()
                    self.send_json({"ok": True, "cart": get_cart_payload(conn, user["id"])})
                    return

                m = re.match(r"^/api/admin/products/(\d+)$", path)
                if m:
                    if not self.require_admin(conn):
                        return
                    pid = int(m.group(1))
                    cur = conn.execute("DELETE FROM products WHERE id = ?", (pid,))
                    if cur.rowcount == 0:
                        self.send_error_json("Dish not found.", 404)
                        return
                    conn.commit()
                    self.send_json({"ok": True})
                    return

                m = re.match(r"^/api/admin/categories/(\d+)$", path)
                if m:
                    if not self.require_admin(conn):
                        return
                    cid = int(m.group(1))
                    in_use = conn.execute(
                        "SELECT COUNT(*) FROM products WHERE category_id = ?", (cid,)
                    ).fetchone()[0]
                    if in_use > 0:
                        self.send_error_json(
                            f"Cannot delete category while {in_use} dish(es) belong to it. Move or delete those dishes first.",
                            409,
                        )
                        return
                    cur = conn.execute("DELETE FROM categories WHERE id = ?", (cid,))
                    if cur.rowcount == 0:
                        self.send_error_json("Category not found.", 404)
                        return
                    conn.commit()
                    self.send_json({"ok": True})
                    return

                self.send_error_json("Endpoint not found.", 404)
            finally:
                conn.close()


def run_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    init_db()
    server = ThreadingHTTPServer((host, port), KarakoramHandler)
    url = f"http://{host}:{port}"
    print("=" * 60)
    print("  Karakoram Kitchen — Online Food Ordering Platform")
    print("=" * 60)
    print(f"  Storefront:      {url}")
    print(f"  Food Menu:       {url}/menu")
    print(f"  Sign In:         {url}/login")
    print(f"  Admin Dashboard: {url}/admin")
    print(f"  Database:        {DB_PATH}")
    print("=" * 60)
    print("  Press Ctrl+C to stop the server.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Karakoram Kitchen server...")
        server.server_close()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "127.0.0.1")
    run_server(host=host, port=port)
