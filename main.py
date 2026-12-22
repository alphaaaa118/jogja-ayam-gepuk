from fastapi import FastAPI, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from datetime import datetime, time, timedelta
from urllib.parse import quote_plus
import hmac
import os
import re
import secrets
import sqlite3

app = FastAPI(title="Restaurant Booking System")
DB_NAME = "restaurant.db"
RESTAURANT_NAME = "Jogja Ayam Gepuk"

HQ_PHONE_DISPLAY = "014-3112942"
HQ_PHONE_TEL = "0143112942"
HQ_WHATSAPP_URL = "https://wa.me/60143112942"
HQ_INSTAGRAM_URL = "https://www.instagram.com/ayamgepukjogjahq?dmpr=Z28wbnlmaGtmNDJw"
HQ_TIKTOK_URL = "https://www.tiktok.com/@jogjaayamgepukhq?_r=1&_t=ZS-9CR5r5wpPZC"

BRANCHES = [
    {
        "key": "bandar-seri-putra",
        "label": "Bandar Seri Putra, Kajang",
        "state": "Selangor",
        "address": "D1, 16-2, Jalan Seri Putra 1/2, Bandar Seri Putra, 43000 Kajang, Selangor",
        "hours": "11:30 AM – 9:15 PM (Daily)",
        "phone": "+60 10-254 2432",
        "wa": "60102542432",
        "query": "Restoran Jogja Ayam Gepuk Bandar Seri Putra Kajang",
        "lat": 2.8837,
        "lng": 101.7924,
    },
    {
        "key": "prima-saujana",
        "label": "Prima Saujana, Kajang",
        "state": "Selangor",
        "address": "Prima Saujana, Kajang, Selangor",
        "hours": "11:30 AM – 9:15 PM (Daily)",
        "phone": "+60 14-633 7412",
        "wa": "60146337412",
        "query": "Restoran Jogja Ayam Gepuk Prima Saujana Kajang",
        "lat": 3.0033,
        "lng": 101.8012,
    },
    {
        "key": "bandar-baru-bangi",
        "label": "Bandar Baru Bangi (Seksyen 7)",
        "state": "Selangor",
        "address": "Seksyen 7, Bandar Baru Bangi, Selangor",
        "hours": "11:30 AM – 9:15 PM (Daily)",
        "phone": "+60 11-2078 4878",
        "wa": "601120784878",
        "query": "Restoran Jogja Ayam Gepuk Bandar Baru Bangi Seksyen 7",
        "lat": 2.9665,
        "lng": 101.7745,
    },
    {
        "key": "shah-alam-sek-7",
        "label": "Shah Alam (Seksyen 7)",
        "state": "Selangor",
        "address": "Seksyen 7, Shah Alam, Selangor",
        "hours": "11:30 AM – 9:15 PM (Daily)",
        "phone": "+60 11-1670 4285",
        "wa": "601116704285",
        "query": "Restoran Jogja Ayam Gepuk Shah Alam Seksyen 7",
        "lat": 3.0668,
        "lng": 101.4906,
    },
    {
        "key": "wangsa-maju",
        "label": "Wangsa Maju (Seksyen 5)",
        "state": "Kuala Lumpur",
        "address": "76 G, Jalan Wangsa Delima 6, Seksyen 5, Wangsa Maju, 53300 Kuala Lumpur",
        "hours": "11:30 AM – 9:15 PM (Daily)",
        "phone": "+60 11-3613 3873",
        "wa": "601136133873",
        "query": "Ayam Gepuk Jogja Wangsa Maju Kuala Lumpur",
        "lat": 3.1972,
        "lng": 101.7419,
    },
    {
        "key": "lakefields-sg-besi",
        "label": "Lakefields, Sungai Besi",
        "state": "Kuala Lumpur",
        "address": "Lakefields, Sungai Besi, 57000 Kuala Lumpur",
        "hours": "11:30 AM – 9:15 PM (Daily)",
        "phone": "+60 11-1586 0353",
        "wa": "601115860353",
        "query": "Restoran Jogja Ayam Gepuk Lakefields Sungai Besi",
        "lat": 3.0581,
        "lng": 101.7097,
    },
]
BRANCH_MAP = {b["key"]: b for b in BRANCHES}
BRANCH_LABELS = {b["key"]: b["label"] for b in BRANCHES}
DEFAULT_BRANCH = BRANCHES[0]["key"]

ADMIN_PIN = os.getenv("ADMIN_PIN", "1234")          # <-- Change in Render env vars
ADMIN_COOKIE_NAME = "admin_session"
CUSTOMER_COOKIE_NAME = "customer_booking"
OPEN_TIME = time(11, 30)
LAST_BOOKING_TIME = time(20, 30)
MIN_LEAD_MINUTES = 60

# 1. Setup Database & Default Tables per Branch
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS tables (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            branch TEXT NOT NULL DEFAULT 'bandar-seri-putra',
            table_number INTEGER NOT NULL,
            capacity INTEGER NOT NULL,
            UNIQUE(branch, table_number)
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            branch TEXT NOT NULL DEFAULT 'bandar-seri-putra',
            customer_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            party_size INTEGER NOT NULL,
            booking_date TEXT NOT NULL,
            booking_time TEXT NOT NULL,
            table_number INTEGER NOT NULL,
            booking_token TEXT
        )
    ''')

    table_cols = [row[1] for row in cursor.execute("PRAGMA table_info(tables)").fetchall()]
    if "branch" not in table_cols:
        cursor.execute(f"ALTER TABLE tables ADD COLUMN branch TEXT NOT NULL DEFAULT '{DEFAULT_BRANCH}'")

    booking_cols = [row[1] for row in cursor.execute("PRAGMA table_info(bookings)").fetchall()]
    if "branch" not in booking_cols:
        cursor.execute(f"ALTER TABLE bookings ADD COLUMN branch TEXT NOT NULL DEFAULT '{DEFAULT_BRANCH}'")
    if "booking_token" not in booking_cols:
        cursor.execute("ALTER TABLE bookings ADD COLUMN booking_token TEXT")

    sample_tables = [(1, 2), (2, 2), (3, 4), (4, 4), (5, 6)]
    for b in BRANCHES:
        branch_key = b["key"]
        existing_count = cursor.execute(
            "SELECT COUNT(*) FROM tables WHERE branch = ?",
            (branch_key,)
        ).fetchone()[0]
        if existing_count == 0:
            cursor.executemany(
                "INSERT OR IGNORE INTO tables (branch, table_number, capacity) VALUES (?, ?, ?)",
                [(branch_key, num, cap) for num, cap in sample_tables]
            )

    conn.commit()
    conn.close()

init_db()

def normalize_branch(branch: str) -> str:
    cleaned = (branch or "").strip().lower()
    return cleaned if cleaned in BRANCH_MAP else DEFAULT_BRANCH

def map_links(branch_key: str) -> dict:
    info = BRANCH_MAP.get(branch_key, BRANCH_MAP[DEFAULT_BRANCH])
    q = quote_plus(info["query"])
    return {
        "google": f"https://www.google.com/maps/search/?api=1&query={q}",
        "waze": f"https://waze.com/ul?q={q}&navigate=yes",
        "apple": f"https://maps.apple.com/?q={q}",
    }

def directions_dropdown_html(branch_key: str) -> str:
    links = map_links(branch_key)
    return (
        f'<div class="dir-wrap">'
        f'<button type="button" class="dir-toggle" onclick="toggleDir(this)">📍 Directions ▾</button>'
        f'<div class="dir-menu">'
        f'<a href="{links["google"]}" target="_blank" rel="noopener">Google Maps</a>'
        f'<a href="{links["apple"]}" target="_blank" rel="noopener">Apple Maps</a>'
        f'<a href="{links["waze"]}" target="_blank" rel="noopener">Waze</a>'
        f'</div>'
        f'</div>'
    )

SHARED_NAV_CSS = """
:root {
    --bg: #0c0909;
    --card: #171212;
    --card-border: #382220;
    --text: #fff5f2;
    --muted: #e2c4bc;
    --subtle: #b6948c;
    --input-bg: #221919;
    --input-border: #4a2d2a;
    --accent: #e11d2a;
    --accent-hover: #c81421;
    --accent-orange: #ff6b1a;
    --soft-bg: #2b1714;
    --soft-text: #ff9452;
    --soft-border: #5c2b22;
    --divider: #2c1b19;
    --details-bg: #201615;
    --success-bg: #2c1812;
    --success-text: #ffa666;
    --topbar-bg: #070505;
    --topbar-btn: #1d1312;
    --topbar-border: #4b2420;
}
:root[data-theme="dark"] {
    --bg: #111113;
    --card: #1c1c1f;
    --card-border: #2e2e34;
    --text: #f2f2f7;
    --muted: #d1d1d6;
    --subtle: #aeaeb2;
    --input-bg: #28282d;
    --input-border: #3d3d45;
    --accent: #e11d2a;
    --accent-hover: #c81421;
    --accent-orange: #ff6b1a;
    --soft-bg: #1f2937;
    --soft-text: #93c5fd;
    --soft-border: #374151;
    --divider: #2b2b30;
    --details-bg: #242429;
    --success-bg: #143528;
    --success-text: #8ce9b5;
    --topbar-bg: #09090b;
    --topbar-btn: #1f1f23;
    --topbar-border: #323238;
}
:root[data-theme="light"] {
    --bg: #f9f9fb;
    --card: #ffffff;
    --card-border: #e5e5ea;
    --text: #1c1c1e;
    --muted: #555555;
    --subtle: #6e6e73;
    --input-bg: #ffffff;
    --input-border: #cccccc;
    --accent: #d91c24;
    --accent-hover: #b8141b;
    --accent-orange: #f97316;
    --soft-bg: #fff3eb;
    --soft-text: #c2410c;
    --soft-border: #fed7aa;
    --divider: #f2f2f7;
    --details-bg: #f8f9fa;
    --success-bg: #dcfce7;
    --success-text: #166534;
    --topbar-bg: #1c1c1e;
    --topbar-btn: #2c2c2e;
    --topbar-border: #3a3a3c;
}
@media (prefers-color-scheme: light) {
    :root:not([data-theme]) {
        --bg: #f9f9fb;
        --card: #ffffff;
        --card-border: #e5e5ea;
        --text: #1c1c1e;
        --muted: #555555;
        --subtle: #6e6e73;
        --input-bg: #ffffff;
        --input-border: #cccccc;
        --accent: #d91c24;
        --accent-hover: #b8141b;
        --accent-orange: #f97316;
        --soft-bg: #fff3eb;
        --soft-text: #c2410c;
        --soft-border: #fed7aa;
        --divider: #f2f2f7;
        --details-bg: #f8f9fa;
        --success-bg: #dcfce7;
        --success-text: #166534;
        --topbar-bg: #1c1c1e;
        --topbar-btn: #2c2c2e;
        --topbar-border: #3a3a3c;
    }
}
body { background: var(--bg); color: var(--text); }
.topbar { display: flex; justify-content: space-between; align-items: center; background: linear-gradient(135deg, var(--topbar-bg) 0%, #2a0d0b 100%); color: white; padding: 14px 16px; border-radius: 12px; border: 1px solid var(--topbar-border); margin-bottom: 16px; position: relative; gap: 10px; }
.topbar-left { display: flex; align-items: center; gap: 10px; min-width: 0; }
.back-chip { display: inline-flex; align-items: center; gap: 4px; background: var(--topbar-btn); color: #ff9452; text-decoration: none; font-size: 13px; font-weight: 700; padding: 7px 11px; border-radius: 8px; border: 1px solid var(--topbar-border); white-space: nowrap; }
.topbar-title h1 { margin: 0; font-size: 19px; color: white; }
.topbar-title p { margin: 2px 0 0; font-size: 12px; color: #ffb38a; }
.menu-btn { background: var(--topbar-btn); border: 1px solid var(--topbar-border); color: #ff9452; font-size: 20px; line-height: 1; padding: 6px 10px; border-radius: 8px; cursor: pointer; width: auto; margin: 0; }
.menu-drawer { display: none; position: absolute; right: 12px; top: 58px; background: var(--card); border: 1px solid var(--card-border); border-radius: 10px; box-shadow: 0 8px 24px rgba(0,0,0,0.35); min-width: 195px; z-index: 50; overflow: hidden; }
.menu-drawer.open { display: block; }
.menu-drawer a { display: block; padding: 12px 14px; color: var(--text); text-decoration: none; font-size: 14px; font-weight: 600; border-bottom: 1px solid var(--divider); }
.theme-row { padding: 10px 14px; border-top: 1px solid var(--divider); }
.theme-row label { display: block; font-size: 11px; font-weight: 700; color: var(--subtle); margin-bottom: 6px; text-transform: uppercase; letter-spacing: 0.04em; }
.theme-row select { width: 100%; padding: 7px 8px; border-radius: 8px; border: 1px solid var(--input-border); background: var(--input-bg); color: var(--text); font-size: 13px; }
.dir-wrap { position: relative; }
.dir-toggle { width: 100%; padding: 9px 10px; margin: 0; border-radius: 8px; border: 1px solid var(--soft-border); background: var(--soft-bg); color: var(--soft-text); font-size: 13px; font-weight: 700; cursor: pointer; }
.dir-menu { display: none; margin-top: 6px; border: 1px solid var(--card-border); border-radius: 8px; overflow: hidden; background: var(--card); }
.dir-menu.open { display: block; }
.dir-menu a { display: block; padding: 9px 12px; text-decoration: none; font-size: 13px; font-weight: 600; color: var(--text); border-bottom: 1px solid var(--divider); }
.dir-menu a:last-child { border-bottom: none; }
"""

THEME_HEAD_JS = """
<script>
(function() {
    try {
        const saved = localStorage.getItem('theme_pref');
        if (saved === 'light' || saved === 'dark') {
            document.documentElement.setAttribute('data-theme', saved);
        }
    } catch (e) {}
})();
</script>
"""

SHARED_NAV_JS = """
<script>
function setTheme(pref) {
    try {
        if (pref === 'brand') localStorage.removeItem('theme_pref');
        else localStorage.setItem('theme_pref', pref);
    } catch (e) {}
    if (pref === 'light' || pref === 'dark') {
        document.documentElement.setAttribute('data-theme', pref);
    } else {
        document.documentElement.removeAttribute('data-theme');
    }
}
(function() {
    const sel = document.getElementById('theme-select');
    if (sel) {
        try { sel.value = localStorage.getItem('theme_pref') || 'brand'; } catch (e) {}
        sel.addEventListener('change', () => setTheme(sel.value));
    }
})();
function toggleMenu() {
    const drawer = document.getElementById('nav-drawer');
    if (drawer) drawer.classList.toggle('open');
}
function toggleDir(btn) {
    const menu = btn.nextElementSibling;
    if (!menu) return;
    const isOpen = menu.classList.contains('open');
    document.querySelectorAll('.dir-menu.open').forEach((m) => m.classList.remove('open'));
    if (!isOpen) menu.classList.add('open');
}
document.addEventListener('click', (e) => {
    if (!e.target.closest('.menu-btn') && !e.target.closest('.menu-drawer')) {
        const drawer = document.getElementById('nav-drawer');
        if (drawer) drawer.classList.remove('open');
    }
    if (!e.target.closest('.dir-wrap')) {
        document.querySelectorAll('.dir-menu.open').forEach((m) => m.classList.remove('open'));
    }
});
</script>
"""

def topbar_html(subtitle: str, back_href: str | None = None, back_label: str = "← Back") -> str:
    back_html = f'<a class="back-chip" href="{back_href}">{back_label}</a>' if back_href else ""
    return f"""
    <div class="topbar">
        <div class="topbar-left">
            {back_html}
            <div class="topbar-title">
                <h1>{RESTAURANT_NAME}</h1>
                <p>{subtitle}</p>
            </div>
        </div>
        <button type="button" class="menu-btn" aria-label="Open menu" onclick="toggleMenu()">☰</button>
        <div id="nav-drawer" class="menu-drawer">
            <a href="/?new=1">🏠 Home</a>
            <a href="/contact">📞 Contact Us</a>
            <a href="/admin">🔒 Admin Login</a>
            <div class="theme-row">
                <label for="theme-select">Appearance</label>
                <select id="theme-select">
                    <option value="brand">Default</option>
                    <option value="system">Follow Device</option>
                    <option value="light">Light Mode</option>
                    <option value="dark">Dark Mode</option>
                </select>
            </div>
        </div>
    </div>
    """

# Per-session nonce stored in memory so admin locks immediately on close/leave
ACTIVE_ADMIN_NONCES: set[str] = set()

def is_admin_authenticated(request: Request) -> bool:
    nonce = request.cookies.get(ADMIN_COOKIE_NAME, "").strip()
    return bool(nonce) and nonce in ACTIVE_ADMIN_NONCES

def get_customer_booking(request: Request):
    token = request.cookies.get(CUSTOMER_COOKIE_NAME, "").strip()
    if not token:
        return None
    conn = sqlite3.connect(DB_NAME, timeout=10)
    try:
        conn.row_factory = sqlite3.Row
        return conn.execute(
            "SELECT * FROM bookings WHERE booking_token = ?",
            (token,)
        ).fetchone()
    finally:
        conn.close()

def time_until_booking(date_str: str, time_str: str) -> str:
    try:
        booking_dt = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
        now = datetime.now()
        diff = booking_dt - now
        total_seconds = int(diff.total_seconds())
        if total_seconds <= 0:
            return "See you at the restaurant!"
        days = total_seconds // 86400
        hours = (total_seconds % 86400) // 3600
        minutes = (total_seconds % 3600) // 60
        parts = []
        if days > 0:
            parts.append(f"{days} day{'s' if days != 1 else ''}")
        if hours > 0:
            parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
        if minutes > 0 or not parts:
            parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
        return "See you in " + ", ".join(parts)
    except Exception:
        return "Scheduled"

def countdown_script(date_str: str, time_str: str, element_id: str = "live-countdown") -> str:
    return f"""
    <script>
        (function() {{
            const target = new Date("{date_str}T{time_str}:00").getTime();
            const el = document.getElementById("{element_id}");
            if (!el || Number.isNaN(target)) return;
            function tick() {{
                const diff = target - Date.now();
                if (diff <= 0) {{
                    el.textContent = "⏳ See you at the restaurant!";
                    return;
                }}
                const totalSec = Math.floor(diff / 1000);
                const d = Math.floor(totalSec / 86400);
                const h = Math.floor((totalSec % 86400) / 3600);
                const m = Math.floor((totalSec % 3600) / 60);
                const s = totalSec % 60;
                const parts = [];
                if (d > 0) parts.push(`${{d}}d`);
                if (h > 0 || d > 0) parts.push(`${{h}}h`);
                parts.push(`${{m}}m`);
                parts.push(`${{s}}s`);
                el.textContent = "⏳ See you in " + parts.join(" ");
            }}
            tick();
            setInterval(tick, 1000);
        }})();
    </script>
    """

def format_12h(time_str: str) -> str:
    try:
        return datetime.strptime(time_str, "%H:%M").strftime("%I:%M %p").lstrip("0")
    except ValueError:
        return time_str

PHONE_PATTERN = r"(?:011-?\d{8}|01[02-9]-?\d{7})"

def normalize_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone)
    if digits.startswith("60"):
        digits = "0" + digits[2:]
    return digits

def is_valid_phone(phone: str) -> bool:
    return bool(re.fullmatch(PHONE_PATTERN, phone.strip()))

def is_within_hours(time_str: str) -> bool:
    try:
        parsed = datetime.strptime(time_str, "%H:%M").time()
        return OPEN_TIME <= parsed <= LAST_BOOKING_TIME
    except ValueError:
        return False

def is_not_past_date(date_str: str) -> bool:
    try:
        parsed_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        return parsed_date >= datetime.now().date()
    except ValueError:
        return False

def is_valid_lead_time(date_str: str, time_str: str) -> bool:
    try:
        parsed_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        now = datetime.now()
        if parsed_date > now.date():
            return True
        if parsed_date < now.date():
            return False
        booking_dt = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
        earliest_dt = now + timedelta(minutes=MIN_LEAD_MINUTES)
        return booking_dt >= earliest_dt
    except ValueError:
        return False

def error_card(title: str, message: str, back_url: str = "/") -> HTMLResponse:
    return HTMLResponse(f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        {THEME_HEAD_JS}
        <title>{title}</title>
        <style>
            {SHARED_NAV_CSS}
            body {{ font-family: -apple-system, sans-serif; max-width: 500px; margin: 40px auto; padding: 20px; text-align: center; }}
            .box {{ background: var(--card); border: 1px solid var(--accent); padding: 24px; border-radius: 12px; }}
            a {{ display: inline-block; margin-top: 20px; padding: 12px 24px; background: var(--accent); color: white; text-decoration: none; border-radius: 8px; font-weight: bold; }}
        </style>
    </head>
    <body>
        <div class="box">
            <h2>{title}</h2>
            <p>{message}</p>
            <a href="{back_url}">Go Back</a>
        </div>
    </body>
    </html>
    """)

def manage_booking_page(booking, notice: str = "") -> HTMLResponse:
    branch_key = normalize_branch(booking["branch"])
    branch_info = BRANCH_MAP[branch_key]
    countdown_text = time_until_booking(booking["booking_date"], booking["booking_time"])
    notice_html = f'<div class="notice">{notice}</div>' if notice else ""
    today_str = datetime.now().strftime("%Y-%m-%d")
    min_date_attr = today_str if booking["booking_date"] >= today_str else booking["booking_date"]
    return HTMLResponse(f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        {THEME_HEAD_JS}
        <title>Your Reservation — {RESTAURANT_NAME}</title>
        <style>
            body {{ font-family: -apple-system, sans-serif; max-width: 500px; margin: 20px auto; padding: 15px; }}
            {SHARED_NAV_CSS}
            .card {{ background: var(--card); border: 1px solid var(--card-border); padding: 20px; border-radius: 14px; box-shadow: 0 4px 12px rgba(0,0,0,0.2); }}
            .badge {{ display: inline-block; background: var(--success-bg); color: var(--success-text); padding: 6px 14px; border-radius: 20px; font-weight: bold; font-size: 13px; margin-bottom: 10px; }}
            .notice {{ background: var(--soft-bg); color: var(--soft-text); padding: 10px 12px; border-radius: 8px; font-size: 14px; margin-bottom: 14px; text-align: center; }}
            .countdown {{ background: var(--soft-bg); color: var(--soft-text); border: 1px solid var(--soft-border); padding: 12px; border-radius: 10px; font-size: 16px; font-weight: bold; margin: 14px 0; text-align: center; }}
            .details {{ background: var(--details-bg); padding: 14px; border-radius: 10px; line-height: 1.8; font-size: 15px; margin-bottom: 12px; }}
            label {{ font-size: 13px; font-weight: 600; color: var(--muted); display: block; margin-top: 10px; }}
            input, button[type="submit"] {{ width: 100%; padding: 12px; margin: 4px 0 8px; box-sizing: border-box; font-size: 16px; border-radius: 8px; border: 1px solid var(--input-border); background: var(--input-bg); color: var(--text); }}
            input[type="date"], input[type="time"] {{ display: block; width: 100%; min-width: 0; max-width: 100%; min-height: 46px; -webkit-appearance: none; appearance: none; }}
            .field-error {{ color: #ff6b4a; font-size: 13px; margin: -2px 0 6px; min-height: 16px; }}
            .input-error {{ border-color: var(--accent); }}
            .save-btn {{ background: var(--accent) !important; color: white !important; border: none !important; font-weight: bold; margin-top: 10px; cursor: pointer; }}
            .cancel-btn {{ background: #7f1d1d !important; color: #fecaca !important; border: 1px solid #b91c1c !important; font-weight: bold; margin-top: 8px; cursor: pointer; }}
        </style>
    </head>
    <body>
        {topbar_html(f"{branch_info['label']} · Active Reservation", back_href="/?new=1", back_label="← Home")}
        <div class="card">
            <div class="badge">✅ Reserved</div>
            <h3 style="margin:4px 0 8px;">{booking['customer_name']}</h3>
            {notice_html}
            <div id="live-countdown" class="countdown">⏳ {countdown_text}</div>
            <div class="details">
                <b>Branch:</b> {branch_info['label']}<br>
                <b>Date:</b> {booking['booking_date']}<br>
                <b>Time:</b> {format_12h(booking['booking_time'])}<br>
                <b>Party Size:</b> {booking['party_size']} guests<br>
                <b>Contact:</b> {booking['phone']}
            </div>
            {directions_dropdown_html(branch_key)}
            <form id="edit-form" method="post" action="/booking/edit" style="margin-top:12px;">
                <label>Change Date</label>
                <input id="edit_date" name="booking_date" type="date" min="{min_date_attr}" value="{booking['booking_date']}" required>
                <p id="edit-date-error" class="field-error"></p>
                <label>Change Time</label>
                <input id="edit_time" name="booking_time" type="time" min="11:30" max="20:30" value="{booking['booking_time']}" title="Reservations are available from 11:30 AM to 8:30 PM" required>
                <p id="edit-time-error" class="field-error"></p>
                <button type="submit" class="save-btn">Save Date / Time Changes</button>
            </form>
            <form method="post" action="/booking/cancel" onsubmit="return confirm('Are you sure you want to cancel your reservation? This cannot be undone.');">
                <button type="submit" class="cancel-btn">Cancel Reservation</button>
            </form>
        </div>
        {SHARED_NAV_JS}
        {countdown_script(booking['booking_date'], booking['booking_time'])}
        <script>
            const pad = (n) => String(n).padStart(2, '0
