from fastapi import FastAPI, Form, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from datetime import datetime, time, timedelta
from pathlib import Path
from urllib.parse import quote_plus
import hmac
import os
import re
import secrets
import sqlite3

app = FastAPI(title="Restaurant Booking System")
DB_NAME = os.getenv("DB_PATH", "restaurant.db")
RESTAURANT_NAME = "Jogja Ayam Gepuk"
LOGO_PATH = Path(os.getenv("LOGO_PATH", "static/logo.jpg"))

HQ_PHONE_DISPLAY = "014-3112942"
HQ_PHONE_TEL = "0143112942"
HQ_WHATSAPP_URL = "https://wa.me/60143112942"
HQ_INSTAGRAM_URL = "https://www.instagram.com/ayamgepukjogjahq?dmpr=Z28wbnlmaGtmNDJw"
HQ_TIKTOK_URL = "https://www.tiktok.com/@jogjaayamgepukhq?_r=1&_t=ZS-9CR5r5wpPZC"

UNIFIED_HOURS = "11:30 AM – 9:15 PM (Daily)"
ENABLE_ADMIN_ROUTES = os.getenv("ENABLE_ADMIN_ROUTES", "1").strip().lower() in ("1", "true", "yes")

BRANCHES = [
    {
        "key": "bandar-seri-putra",
        "code": "BSP",
        "label": "Bandar Seri Putra, Kajang",
        "state": "Selangor",
        "address": "D1, 16-2, Jalan Seri Putra 1/2, Bandar Seri Putra, 43000 Kajang, Selangor",
        "hours": UNIFIED_HOURS,
        "phone_display": "+60 10-254 2432",
        "phone_tel": "+60102542432",
        "whatsapp_url": "https://wa.me/60102542432",
        "query": "Restoran Jogja Ayam Gepuk Bandar Seri Putra Kajang",
        "lat": 2.8837,
        "lng": 101.7924,
    },
    {
        "key": "prima-saujana",
        "code": "PSK",
        "label": "Prima Saujana, Kajang",
        "state": "Selangor",
        "address": "Prima Saujana, Kajang, Selangor",
        "hours": UNIFIED_HOURS,
        "phone_display": "+60 14-633 7412",
        "phone_tel": "+60146337412",
        "whatsapp_url": "https://wa.me/60146337412",
        "query": "Restoran Jogja Ayam Gepuk Prima Saujana Kajang",
        "lat": 3.0033,
        "lng": 101.8012,
    },
    {
        "key": "bandar-baru-bangi",
        "code": "BBB",
        "label": "Bandar Baru Bangi (Seksyen 7)",
        "state": "Selangor",
        "address": "Seksyen 7, Bandar Baru Bangi, Selangor",
        "hours": UNIFIED_HOURS,
        "phone_display": "+60 11-2078 4878",
        "phone_tel": "+601120784878",
        "whatsapp_url": "https://wa.me/601120784878",
        "query": "Restoran Jogja Ayam Gepuk Bandar Baru Bangi Seksyen 7",
        "lat": 2.9665,
        "lng": 101.7745,
    },
    {
        "key": "shah-alam-sek-7",
        "code": "SA",
        "label": "Shah Alam (Seksyen 7)",
        "state": "Selangor",
        "address": "Seksyen 7, Shah Alam, Selangor",
        "hours": UNIFIED_HOURS,
        "phone_display": "+60 11-1670 4285",
        "phone_tel": "+601116704285",
        "whatsapp_url": "https://wa.me/601116704285",
        "query": "Restoran Jogja Ayam Gepuk Shah Alam Seksyen 7",
        "lat": 3.0668,
        "lng": 101.4906,
    },
    {
        "key": "wangsa-maju",
        "code": "WM",
        "label": "Wangsa Maju (Seksyen 5)",
        "state": "Kuala Lumpur",
        "address": "76 G, Jalan Wangsa Delima 6, Seksyen 5, Wangsa Maju, 53300 Kuala Lumpur",
        "hours": UNIFIED_HOURS,
        "phone_display": "+60 11-3613 3873",
        "phone_tel": "+601136133873",
        "whatsapp_url": "https://wa.me/601136133873",
        "query": "Ayam Gepuk Jogja Wangsa Maju Kuala Lumpur",
        "lat": 3.1972,
        "lng": 101.7419,
    },
    {
        "key": "lakefields-sg-besi",
        "code": "SB",
        "label": "Lakefields, Sungai Besi",
        "state": "Kuala Lumpur",
        "address": "Lakefields, Sungai Besi, 57000 Kuala Lumpur",
        "hours": UNIFIED_HOURS,
        "phone_display": "+60 11-1586 0353",
        "phone_tel": "+601115860353",
        "whatsapp_url": "https://wa.me/601115860353",
        "query": "Restoran Jogja Ayam Gepuk Lakefields Sungai Besi",
        "lat": 3.0581,
        "lng": 101.7097,
    },
]
BRANCH_MAP = {b["key"]: b for b in BRANCHES}
BRANCH_LABELS = {b["key"]: b["label"] for b in BRANCHES}
DEFAULT_BRANCH = BRANCHES[0]["key"]

ADMIN_PIN = os.getenv("ADMIN_PIN", "1234")
ADMIN_PATH = "/" + (os.getenv("ADMIN_PATH", "jogja-staff-9x4k2").strip("/") or "jogja-staff-9x4k2")
ADMIN_COOKIE_NAME = "admin_session"
CUSTOMER_COOKIE_NAME = "customer_booking"
OPEN_TIME = time(11, 30)
LAST_BOOKING_TIME = time(20, 30)
MIN_LEAD_MINUTES = 60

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

@app.get("/logo")
def serve_logo():
    candidates = [
        LOGO_PATH,
        Path("static/logo.png"),
        Path("static/logo.webp"),
        Path("logo.jpg"),
        Path("logo.png"),
    ]
    for path in candidates:
        if path.is_file():
            ext = path.suffix.lower()
            media_type = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
            return FileResponse(path, media_type=media_type)
    return Response(status_code=404)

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
    --phone-color: #60a5fa;
    --divider: #2c1b19;
    --details-bg: #201615;
    --success-bg: #2c1812;
    --success-text: #ffa666;
    --topbar-bg: #070505;
    --topbar-grad-end: #2a0d0b;
    --topbar-sub: #ffb38a;
    --topbar-btn: #1d1312;
    --topbar-border: #4b2420;
}
:root[data-theme="shoplot"] {
    --bg: #f4ebe1;
    --card: #fffaf4;
    --card-border: #dec6b0;
    --text: #2a1c17;
    --muted: #5c4338;
    --subtle: #826557;
    --input-bg: #fdf6ee;
    --input-border: #cfa98a;
    --accent: #b84a27;
    --accent-hover: #9c3b1d;
    --accent-orange: #d97736;
    --soft-bg: #f8e4d4;
    --soft-text: #9a391b;
    --soft-border: #e5b797;
    --phone-color: #1d4ed8;
    --divider: #ead8c7;
    --details-bg: #f6ece1;
    --success-bg: #e3f1e6;
    --success-text: #1f5c34;
    --topbar-bg: #3b2319;
    --topbar-grad-end: #7c3821;
    --topbar-sub: #f6d5bc;
    --topbar-btn: #2a1811;
    --topbar-border: #9e5a3b;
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
    --phone-color: #60a5fa;
    --divider: #2b2b30;
    --details-bg: #242429;
    --success-bg: #143528;
    --success-text: #8ce9b5;
    --topbar-bg: #09090b;
    --topbar-grad-end: #27272a;
    --topbar-sub: #d4d4d8;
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
    --phone-color: #2563eb;
    --divider: #f2f2f7;
    --details-bg: #f8f9fa;
    --success-bg: #dcfce7;
    --success-text: #166534;
    --topbar-bg: #1c1c1e;
    --topbar-grad-end: #3f3f46;
    --topbar-sub: #e4e4e7;
    --topbar-btn: #2c2c2e;
    --topbar-border: #3a3a3c;
}
@media (prefers-color-scheme: light) {
    :root[data-theme="system"] {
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
        --phone-color: #2563eb;
        --divider: #f2f2f7;
        --details-bg: #f8f9fa;
        --success-bg: #dcfce7;
        --success-text: #166534;
        --topbar-bg: #1c1c1e;
        --topbar-grad-end: #3f3f46;
        --topbar-sub: #e4e4e7;
        --topbar-btn: #2c2c2e;
        --topbar-border: #3a3a3c;
    }
}
@media (prefers-color-scheme: dark) {
    :root[data-theme="system"] {
        --bg: #0f172a;
        --card: #1e293b;
        --card-border: #334155;
        --text: #f8fafc;
        --muted: #cbd5e1;
        --subtle: #94a3b8;
        --input-bg: #0f172a;
        --input-border: #475569;
        --accent: #e11d2a;
        --accent-hover: #c81421;
        --accent-orange: #ff6b1a;
        --soft-bg: #172554;
        --soft-text: #93c5fd;
        --soft-border: #1d4ed8;
        --phone-color: #60a5fa;
        --divider: #334155;
        --details-bg: #162032;
        --success-bg: #143528;
        --success-text: #8ce9b5;
        --topbar-bg: #020617;
        --topbar-grad-end: #1e3a8a;
        --topbar-sub: #bfdbfe;
        --topbar-btn: #1e293b;
        --topbar-border: #334155;
    }
}
body { background: var(--bg); color: var(--text); box-sizing: border-box; }
.page-shell { width: 100%; max-width: 520px; margin: 20px auto; padding: 0 15px; box-sizing: border-box; }
@media (min-width: 640px) {
    .page-shell.wide-tablet { max-width: 820px; }
}
@media (min-width: 1024px) {
    .page-shell.wide-desktop { max-width: 1120px; }
}
.topbar { display: flex; justify-content: space-between; align-items: center; background: linear-gradient(135deg, var(--topbar-bg) 0%, var(--topbar-grad-end) 100%); color: white; padding: 14px 16px; border-radius: 12px; border: 1px solid var(--topbar-border); margin-bottom: 16px; position: relative; gap: 10px; }
.topbar-left { display: flex; align-items: center; gap: 10px; min-width: 0; }
.back-chip { display: inline-flex; align-items: center; gap: 4px; background: var(--topbar-btn); color: #ff9452; text-decoration: none; font-size: 13px; font-weight: 700; padding: 7px 11px; border-radius: 8px; border: 1px solid var(--topbar-border); white-space: nowrap; }
.topbar-title { display: inline-flex; align-items: center; gap: 10px; min-width: 0; }
.topbar-logo { width: 42px; height: 42px; object-fit: cover; border-radius: 10px; background: #ffffff; padding: 2px; border: 1px solid rgba(255,255,255,0.28); flex-shrink: 0; }
.topbar-title-text { min-width: 0; }
.topbar-title h1 { margin: 0; font-size: 19px; line-height: 1.2; color: white; }
.topbar-title p { margin: 3px 0 0; font-size: 12px; color: var(--topbar-sub); }
@media (min-width: 640px) {
    .topbar { display: grid; grid-template-columns: auto 1fr auto; align-items: center; padding: 18px 20px; }
    .topbar-left { display: contents; }
    .back-chip { grid-column: 1; justify-self: start; }
    .topbar-title { grid-column: 1 / -1; justify-self: center; text-align: center; pointer-events: none; gap: 12px; }
    .topbar-logo { width: 52px; height: 52px; }
    .topbar-title h1 { font-size: 24px; }
    .topbar-title p { font-size: 13px; }
    .menu-btn { grid-column: 3; justify-self: end; z-index: 2; }
}
@media (min-width: 1024px) {
    .topbar-logo { width: 58px; height: 58px; }
    .topbar-title h1 { font-size: 26px; }
}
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
<link rel="icon" href="/logo">
<script>
(function() {
    try {
        const saved = localStorage.getItem('theme_pref');
        if (saved === 'shoplot' || saved === 'light' || saved === 'dark' || saved === 'system') {
            document.documentElement.setAttribute('data-theme', saved);
        } else {
            document.documentElement.removeAttribute('data-theme');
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
    if (pref === 'shoplot' || pref === 'light' || pref === 'dark' || pref === 'system') {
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

def topbar_html(
    subtitle: str,
    back_href: str | None = None,
    back_label: str = "← Back",
    show_menu: bool = True,
    show_home_link: bool = True,
) -> str:
    back_html = f'<a class="back-chip" href="{back_href}">{back_label}</a>' if back_href else ""
    menu_html = ""
    if show_menu:
        home_link = '<a href="/?new=1">🏠 Home</a>' if show_home_link else ""
        menu_html = f"""
        <button type="button" class="menu-btn" aria-label="Open menu" onclick="toggleMenu()">☰</button>
        <div id="nav-drawer" class="menu-drawer">
            {home_link}
            <a href="/contact">📞 Contact Us</a>
            <div class="theme-row">
                <label for="theme-select">Appearance</label>
                <select id="theme-select">
                    <option value="brand">Default</option>
                    <option value="shoplot">Javanese Shoplot</option>
                    <option value="system">Follow Device</option>
                    <option value="light">Light Mode</option>
                    <option value="dark">Dark Mode</option>
                </select>
            </div>
        </div>
        """
    return f"""
    <div class="topbar">
        <div class="topbar-left">
            {back_html}
            <div class="topbar-title">
                <img class="topbar-logo" src="/logo" alt="{RESTAURANT_NAME} logo" onerror="this.style.display='none'">
                <div class="topbar-title-text">
                    <h1>{RESTAURANT_NAME}</h1>
                    <p>{subtitle}</p>
                </div>
            </div>
        </div>
        {menu_html}
    </div>
    """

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
                    el.textContent = "See you at the restaurant!";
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
                el.textContent = "See you in " + parts.join(" ");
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
            body {{ font-family: -apple-system, sans-serif; text-align: center; }}
            .box {{ background: var(--card); border: 1px solid var(--accent); padding: 24px; border-radius: 12px; }}
            a {{ display: inline-block; margin-top: 20px; padding: 12px 24px; background: var(--accent); color: white; text-decoration: none; border-radius: 8px; font-weight: bold; }}
        </style>
    </head>
    <body>
        <div class="page-shell">
            <div class="box">
                <h2>{title}</h2>
                <p>{message}</p>
                <a href="{back_url}">Go Back</a>
            </div>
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
            body {{ font-family: -apple-system, sans-serif; }}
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
            @media (min-width: 640px) {{
                .edit-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
            }}
        </style>
    </head>
    <body>
        <div class="page-shell wide-tablet">
            {topbar_html(f"{branch_info['label']} · Active Reservation", back_href="/?new=1", back_label="← Home")}
            <div class="card">
                <div class="badge">✅ Reserved</div>
                <h3 style="margin:4px 0 8px;">{booking['customer_name']}</h3>
                {notice_html}
                <div id="live-countdown" class="countdown">{countdown_text}</div>
                <div class="details">
                    <b>Branch:</b> {branch_info['label']}<br>
                    <b>Date:</b> {booking['booking_date']}<br>
                    <b>Time:</b> {format_12h(booking['booking_time'])}<br>
                    <b>Party Size:</b> {booking['party_size']} guests<br>
                    <b>Contact:</b> {booking['phone']}
                </div>
                {directions_dropdown_html(branch_key)}
                <form id="edit-form" method="post" action="/booking/edit" style="margin-top:12px;">
                    <div class="edit-grid">
                        <div>
                            <label>Change Date</label>
                            <input id="edit_date" name="booking_date" type="date" min="{min_date_attr}" value="{booking['booking_date']}" required>
                            <p id="edit-date-error" class="field-error"></p>
                        </div>
                        <div>
                            <label>Change Time</label>
                            <input id="edit_time" name="booking_time" type="time" min="11:30" max="20:30" value="{booking['booking_time']}" title="Reservations are available from 11:30 AM to 8:30 PM" required>
                            <p id="edit-time-error" class="field-error"></p>
                        </div>
                    </div>
                    <button type="submit" class="save-btn">Save Date / Time Changes</button>
                </form>
                <form method="post" action="/booking/cancel" onsubmit="return confirm('Are you sure you want to cancel your reservation? This cannot be undone.');">
                    <button type="submit" class="cancel-btn">Cancel Reservation</button>
                </form>
            </div>
        </div>
        {SHARED_NAV_JS}
        {countdown_script(booking['booking_date'], booking['booking_time'])}
        <script>
            const pad = (n) => String(n).padStart(2, '0');
            const editForm = document.getElementById('edit-form');
            const editDate = document.getElementById('edit_date');
            const editTime = document.getElementById('edit_time');
            const editDateError = document.getElementById('edit-date-error');
            const editTimeError = document.getElementById('edit-time-error');

            function getNowParts() {{
                const now = new Date();
                const today = `${{now.getFullYear()}}-${{pad(now.getMonth() + 1)}}-${{pad(now.getDate())}}`;
                const earliest = new Date(now.getTime() + 60 * 60 * 1000);
                const minTime = `${{pad(earliest.getHours())}}:${{pad(earliest.getMinutes())}}`;
                return {{ today, minTime, earliestDate: `${{earliest.getFullYear()}}-${{pad(earliest.getMonth() + 1)}}-${{pad(earliest.getDate())}}` }};
            }}
            function validateEditDate() {{
                const {{ today }} = getNowParts();
                editDate.min = today;
                const val = editDate.value;
                if (!val) {{ editDateError.textContent = ''; editDate.classList.remove('input-error'); return false; }}
                if (val < today) {{ editDateError.textContent = 'Past dates are not allowed. Choose today or later.'; editDate.classList.add('input-error'); return false; }}
                editDateError.textContent = ''; editDate.classList.remove('input-error'); return true;
            }}
            function validateEditTime() {{
                const {{ today, minTime, earliestDate }} = getNowParts();
                const val = editTime.value;
                if (!val) {{ editTimeError.textContent = ''; editTime.classList.remove('input-error'); return false; }}
                if (val < '11:30') {{ editTimeError.textContent = 'Restaurant opens at 11:30 AM. Please choose 11:30 AM or later.'; editTime.classList.add('input-error'); return false; }}
                if (val > '20:30') {{ editTimeError.textContent = 'Last reservation is at 8:30 PM.'; editTime.classList.add('input-error'); return false; }}
                if (editDate.value === today && (earliestDate > today || val < minTime)) {{
                    editTimeError.textContent = 'Reservations must be at least 1 hour from now so we can prepare your table.';
                    editTime.classList.add('input-error'); return false;
                }}
                editTimeError.textContent = ''; editTime.classList.remove('input-error'); return true;
            }}
            editDate.addEventListener('input', () => {{ validateEditDate(); validateEditTime(); }});
            editDate.addEventListener('change', () => {{ validateEditDate(); validateEditTime(); }});
            editDate.addEventListener('blur', () => {{ validateEditDate(); validateEditTime(); }});
            editTime.addEventListener('input', validateEditTime);
            editTime.addEventListener('change', validateEditTime);
            editTime.addEventListener('blur', validateEditTime);
            editForm.addEventListener('submit', (e) => {{
                if (!validateEditDate() || !validateEditTime()) e.preventDefault();
            }});
        </script>
    </body>
    </html>
    """)

def login_page(error: bool = False) -> HTMLResponse:
    error_msg = "<p style='color:#ff6b4a;'>❌ Incorrect PIN</p>" if error else ""
    return HTMLResponse(f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        {THEME_HEAD_JS}
        <title>Staff Login — {RESTAURANT_NAME}</title>
        <style>
            {SHARED_NAV_CSS}
            body {{ font-family: -apple-system, sans-serif; text-align: center; }}
            .box {{ background: var(--card); padding: 24px; border-radius: 12px; border: 1px solid var(--card-border); max-width: 420px; margin: 40px auto; }}
            input, button {{ width: 100%; padding: 12px; margin: 8px 0; box-sizing: border-box; font-size: 18px; border-radius: 8px; border: 1px solid var(--input-border); background: var(--input-bg); color: var(--text); text-align: center; }}
            button {{ background: var(--accent); color: white; border: none; font-weight: bold; cursor: pointer; }}
        </style>
    </head>
    <body>
        <div class="page-shell">
            <div class="box">
                <h2>🔒 Owner Dashboard</h2>
                <p style="color:var(--muted);">Enter your staff PIN to view reservations.</p>
                {error_msg}
                <form method="post" action="{ADMIN_PATH}" autocomplete="off">
                    <input type="password" name="pin" placeholder="PIN" required>
                    <button type="submit">Unlock Bookings</button>
                </form>
            </div>
        </div>
    </body>
    </html>
    """)

@app.get("/", response_class=HTMLResponse)
def home(request: Request, new: int = 0):
    if not new:
        existing = get_customer_booking(request)
        if existing:
            return manage_booking_page(existing)

    branch_cards = "".join([
        f"""
        <div class="branch-card" data-name="{b['label'].lower()}" data-state="{b['state'].lower()}" data-lat="{b['lat']}" data-lng="{b['lng']}" data-order="{idx}">
            <div class="branch-top">
                <div>
                    <span class="state-pill">{b['state']}</span>
                    <h3>{b['label']}</h3>
                    <p class="addr">{b['address']}</p>
                    <p class="hours">🕒 {b['hours']}</p>
                    <p class="dist-label" style="display:none;"></p>
                </div>
            </div>
            <div class="card-actions">
                <a class="reserve-btn" href="/book/{b['key']}">Reserve Table →</a>
                {directions_dropdown_html(b['key'])}
            </div>
        </div>
        """
        for idx, b in enumerate(BRANCHES)
    ])

    return HTMLResponse(f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        {THEME_HEAD_JS}
        <title>{RESTAURANT_NAME} — Choose a Branch</title>
        <style>
            body {{ font-family: -apple-system, sans-serif; }}
            {SHARED_NAV_CSS}
            .sort-bar {{ display: flex; justify-content: flex-end; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }}
            .sort-bar label {{ font-size: 13px; font-weight: 600; color: var(--muted); }}
            .sort-bar select {{ padding: 8px 12px; border-radius: 8px; border: 1px solid var(--input-border); background: var(--input-bg); font-size: 14px; color: var(--text); width: auto; min-width: 190px; }}
            #sort-status {{ font-size: 12px; color: var(--subtle); margin: -4px 0 10px; min-height: 16px; text-align: left; }}
            #branch-list {{ display: grid; grid-template-columns: 1fr; gap: 12px; }}
            @media (min-width: 640px) {{
                #branch-list {{ grid-template-columns: repeat(2, 1fr); }}
            }}
            @media (min-width: 1024px) {{
                #branch-list {{ grid-template-columns: repeat(3, 1fr); }}
            }}
            .branch-card {{ background: var(--card); padding: 16px; border-radius: 12px; border: 1px solid var(--card-border); display: flex; flex-direction: column; justify-content: space-between; }}
            .state-pill {{ display: inline-block; font-size: 11px; font-weight: 700; color: var(--soft-text); background: var(--soft-bg); border: 1px solid var(--soft-border); padding: 2px 8px; border-radius: 999px; margin-bottom: 6px; }}
            .branch-card h3 {{ margin: 0; font-size: 17px; color: var(--text); }}
            .addr {{ margin: 5px 0 0; font-size: 13px; color: var(--muted); }}
            .hours {{ margin: 4px 0 0; font-size: 12px; color: var(--subtle); }}
            .dist-label {{ margin: 6px 0 0; font-size: 12px; font-weight: 700; color: var(--accent-orange); }}
            .card-actions {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 12px; align-items: start; }}
            .reserve-btn {{ display: block; text-align: center; background: linear-gradient(135deg, var(--accent) 0%, var(--accent-orange) 100%); color: white; text-decoration: none; padding: 9px 10px; border-radius: 8px; font-weight: bold; font-size: 13px; }}
        </style>
    </head>
    <body>
        <div class="page-shell wide-tablet wide-desktop">
            {topbar_html("Select a branch to reserve a table", show_home_link=False)}
            <div class="sort-bar">
                <label for="sort-select">Sort branches by:</label>
                <select id="sort-select">
                    <option value="closest" selected>Closest to You</option>
                    <option value="alpha">Alphabetical (A–Z)</option>
                    <option value="state">By State</option>
                </select>
            </div>
            <p id="sort-status"></p>
            <div id="branch-list">
                {branch_cards}
            </div>
        </div>
        {SHARED_NAV_JS}
        <script>
            const listEl = document.getElementById('branch-list');
            const sortSelect = document.getElementById('sort-select');
            const statusEl = document.getElementById('sort-status');
            function haversineKm(lat1, lon1, lat2, lon2) {{
                const R = 6371;
                const dLat = (lat2 - lat1) * Math.PI / 180;
                const dLon = (lon2 - lon1) * Math.PI / 180;
                const a = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
                          Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) *
                          Math.sin(dLon / 2) * Math.sin(dLon / 2);
                return R * (2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a)));
            }}
            function applySort(mode) {{
                const cards = Array.from(listEl.querySelectorAll('.branch-card'));
                if (mode === 'state') {{
                    statusEl.textContent = '';
                    cards.forEach((c) => {{ const d = c.querySelector('.dist-label'); if (d) d.style.display = 'none'; }});
                    cards.sort((a, b) => a.dataset.state.localeCompare(b.dataset.state) || Number(a.dataset.order) - Number(b.dataset.order));
                    cards.forEach((c) => listEl.appendChild(c));
                }} else if (mode === 'alpha') {{
                    statusEl.textContent = '';
                    cards.sort((a, b) => a.dataset.name.localeCompare(b.dataset.name));
                    cards.forEach((c) => listEl.appendChild(c));
                }} else if (mode === 'closest') {{
                    if (!navigator.geolocation) {{ statusEl.textContent = 'Location is not supported by this browser.'; return; }}
                    statusEl.textContent = 'Finding closest branch…';
                    navigator.geolocation.getCurrentPosition(
                        (pos) => {{
                            const uLat = pos.coords.latitude, uLng = pos.coords.longitude;
                            cards.forEach((c) => {{
                                const km = haversineKm(uLat, uLng, Number(c.dataset.lat), Number(c.dataset.lng));
                                c.dataset.dist = String(km);
                                const d = c.querySelector('.dist-label');
                                if (d) {{ d.textContent = `~${{km.toFixed(1)}} km away`; d.style.display = 'block'; }}
                            }});
                            cards.sort((a, b) => Number(a.dataset.dist) - Number(b.dataset.dist));
                            cards.forEach((c) => listEl.appendChild(c));
                            statusEl.textContent = 'Sorted by closest branch (approximate distance).';
                        }},
                        () => {{ statusEl.textContent = 'Location permission denied. Showing order by state.'; }}
                    );
                }}
            }}
            sortSelect.addEventListener('change', () => applySort(sortSelect.value));
            applySort('closest');
        </script>
    </body>
    </html>
    """)

@app.get("/contact", response_class=HTMLResponse)
def contact_page():
    branch_rows = "".join([
        f"""
        <div class="c-card">
            <h3>{b['label']} <span class="code-pill">{b['code']}</span></h3>
            <p class="addr">{b['address']}</p>
            <p class="hours">🕒 {b['hours']}</p>
            <p class="phone-line">📱 {b['phone_display']}</p>
            <div class="branch-contact-actions">
                <a class="c-btn" href="{b['whatsapp_url']}" target="_blank" rel="noopener">WhatsApp</a>
                <a class="c-btn" href="tel:{b['phone_tel']}">Call</a>
            </div>
            {directions_dropdown_html(b['key'])}
        </div>
        """
        for b in BRANCHES
    ])
    return HTMLResponse(f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        {THEME_HEAD_JS}
        <title>Contact Us — {RESTAURANT_NAME}</title>
        <style>
            body {{ font-family: -apple-system, sans-serif; }}
            {SHARED_NAV_CSS}
            .box, .c-card {{ background: var(--card); padding: 16px; border-radius: 12px; border: 1px solid var(--card-border); margin-bottom: 12px; }}
            .branch-grid {{ display: grid; grid-template-columns: 1fr; gap: 12px; }}
            @media (min-width: 640px) {{
                .branch-grid {{ grid-template-columns: repeat(2, 1fr); }}
            }}
            @media (min-width: 1024px) {{
                .branch-grid {{ grid-template-columns: repeat(3, 1fr); }}
            }}
            .c-card {{ margin-bottom: 0; display: flex; flex-direction: column; justify-content: space-between; }}
            .c-card h3 {{ margin: 0 0 4px; font-size: 16px; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }}
            .code-pill {{ font-size: 11px; font-weight: 700; color: var(--soft-text); background: var(--soft-bg); border: 1px solid var(--soft-border); padding: 2px 7px; border-radius: 999px; }}
            .addr {{ margin: 0; font-size: 13px; color: var(--muted); }}
            .hours {{ margin: 4px 0 0; font-size: 12px; color: var(--subtle); }}
            .phone-line, .phone-line a {{ margin: 6px 0 10px; font-size: 13px; font-weight: 600; color: var(--phone-color) !important; -webkit-text-fill-color: var(--phone-color); }}
            .contact-actions, .branch-contact-actions {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 8px; }}
            .contact-actions {{ margin-top: 12px; margin-bottom: 0; }}
            @media (min-width: 1024px) {{
                .contact-actions {{ grid-template-columns: repeat(4, 1fr); }}
            }}
            .c-btn {{ display: block; text-align: center; padding: 10px 8px; border-radius: 8px; text-decoration: none; font-size: 13px; font-weight: 700; background: var(--soft-bg); color: var(--soft-text); border: 1px solid var(--soft-border); }}
        </style>
    </head>
    <body>
        <div class="page-shell wide-tablet wide-desktop">
            {topbar_html("Contact Us", back_href="/?new=1", back_label="← Home", show_menu=False)}
            <div class="box">
                <h3 style="margin-top:0;">📞 {RESTAURANT_NAME} HQ</h3>
                <p style="font-size:14px; color:var(--muted); line-height:1.6; margin:0;">
                    Questions, pickup orders, or large group bookings? Reach our HQ directly:
                </p>
                <div class="contact-actions">
                    <a class="c-btn" href="{HQ_WHATSAPP_URL}" target="_blank" rel="noopener">WhatsApp HQ</a>
                    <a class="c-btn" href="tel:{HQ_PHONE_TEL}">Call {HQ_PHONE_DISPLAY}</a>
                    <a class="c-btn" href="{HQ_INSTAGRAM_URL}" target="_blank" rel="noopener">Instagram</a>
                    <a class="c-btn" href="{HQ_TIKTOK_URL}" target="_blank" rel="noopener">TikTok</a>
                </div>
            </div>
            <div class="branch-grid">
                {branch_rows}
            </div>
        </div>
        {SHARED_NAV_JS}
    </body>
    </html>
    """)

@app.get("/book/{branch_key}", response_class=HTMLResponse)
def book_branch(branch_key: str):
    key = normalize_branch(branch_key)
    info = BRANCH_MAP[key]

    return HTMLResponse(f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        {THEME_HEAD_JS}
        <title>Reserve — {RESTAURANT_NAME} ({info['label']})</title>
        <style>
            body {{ font-family: -apple-system, sans-serif; }}
            {SHARED_NAV_CSS}
            .form-box {{ background: var(--card); padding: 18px; border-radius: 12px; border: 1px solid var(--card-border); }}
            .meta {{ font-size: 13px; color: var(--muted); margin: 4px 0 12px; }}
            label {{ font-size: 13px; font-weight: 600; color: var(--muted); display: block; margin-top: 10px; }}
            input, button[type="submit"] {{ width: 100%; padding: 12px; margin: 4px 0 8px; box-sizing: border-box; font-size: 16px; border-radius: 8px; border: 1px solid var(--input-border); background: var(--input-bg); color: var(--text); }}
            input[type="date"], input[type="time"] {{ display: block; width: 100%; min-width: 0; max-width: 100%; min-height: 46px; -webkit-appearance: none; appearance: none; }}
            .field-error {{ color: #ff6b4a; font-size: 13px; margin: -2px 0 6px; min-height: 16px; }}
            .input-error {{ border-color: var(--accent); }}
            button[type="submit"] {{ background: linear-gradient(135deg, var(--accent) 0%, var(--accent-orange) 100%); color: white; border: none; font-weight: bold; margin-top: 14px; cursor: pointer; }}
            @media (min-width: 640px) {{
                .form-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
                .form-grid .span-2 {{ grid-column: span 2; }}
            }}
        </style>
    </head>
    <body>
        <div class="page-shell wide-tablet">
            {topbar_html(f"{info['label']} Branch", back_href="/?new=1", back_label="← Home")}
            <div class="form-box">
                <h3 style="margin:0;">🍽️ Reserve at {info['label']}</h3>
                <p class="meta">{info['address']}<br>🕒 {info['hours']}</p>
                {directions_dropdown_html(key)}
                <form id="booking-form" action="/reserve" method="post" style="margin-top:10px;">
                    <input type="hidden" name="branch" value="{key}">
                    <div class="form-grid">
                        <div>
                            <label>Full Name</label>
                            <input id="customer_name" name="customer_name" placeholder="e.g. Ali bin Ahmad" required>
                        </div>
                        <div>
                            <label>Phone Number</label>
                            <input id="phone" name="phone" type="tel" inputmode="tel" maxlength="12" pattern="(011-?[0-9]{{8}}|01[02-9]-?[0-9]{{7}})" title="Enter a valid Malaysian mobile number (e.g. 012-3456789 or 011-23456789)" placeholder="e.g. 012-3456789" required>
                            <p id="phone-error" class="field-error"></p>
                        </div>
                        <div>
                            <label>Party Size (1–6 guests)</label>
                            <input id="party_size" name="party_size" type="number" inputmode="numeric" pattern="[1-6]" min="1" max="6" step="1" value="1" required>
                        </div>
                        <div>
                            <label>Reservation Date</label>
                            <input id="booking_date" name="booking_date" type="date" required>
                            <p id="date-error" class="field-error"></p>
                        </div>
                        <div class="span-2">
                            <label>Reservation Time</label>
                            <input id="booking_time" name="booking_time" type="time" min="11:30" max="20:30" title="Reservations are available from 11:30 AM to 8:30 PM" required>
                            <p id="time-error" class="field-error"></p>
                        </div>
                    </div>
                    <p id="form-error" class="field-error"></p>
                    <button type="submit">Reserve at {info['label']}</button>
                </form>
            </div>
        </div>
        {SHARED_NAV_JS}
        <script>
            const pad = (n) => String(n).padStart(2, '0');
            const form = document.getElementById('booking-form');
            const nameInput = document.getElementById('customer_name');
            const dateInput = document.getElementById('booking_date');
            const timeInput = document.getElementById('booking_time');
            const sizeInput = document.getElementById('party_size');
            const phoneInput = document.getElementById('phone');
            const phoneError = document.getElementById('phone-error');
            const dateError = document.getElementById('date-error');
            const timeError = document.getElementById('time-error');
            const formError = document.getElementById('form-error');
            const phoneRegex = /^(011-?[0-9]{{8}}|01[02-9]-?[0-9]{{7}})$/;

            const enterOrder = [nameInput, phoneInput, sizeInput, dateInput, timeInput];
            enterOrder.forEach((el, idx) => {{
                el.addEventListener('keydown', (e) => {{
                    if (e.key === 'Enter' && idx < enterOrder.length - 1) {{
                        e.preventDefault();
                        const next = enterOrder[idx + 1];
                        next.focus();
                        if (typeof next.showPicker === 'function' && (next.type === 'date' || next.type === 'time')) {{
                            try {{ next.showPicker(); }} catch (_) {{}}
                        }}
                    }}
                }});
            }});

            function getNowParts() {{
                const now = new Date();
                const today = `${{now.getFullYear()}}-${{pad(now.getMonth() + 1)}}-${{pad(now.getDate())}}`;
                const tomorrowDate = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
                const tomorrow = `${{tomorrowDate.getFullYear()}}-${{pad(tomorrowDate.getMonth() + 1)}}-${{pad(tomorrowDate.getDate())}}`;
                const currentHM = `${{pad(now.getHours())}}:${{pad(now.getMinutes())}}`;
                const afterLastBooking = currentHM > '20:30';
                const earliest = new Date(now.getTime() + 60 * 60 * 1000);
                const minTime = `${{pad(earliest.getHours())}}:${{pad(earliest.getMinutes())}}`;
                return {{
                    today,
                    tomorrow,
                    afterLastBooking,
                    minTime,
                    earliestDate: `${{earliest.getFullYear()}}-${{pad(earliest.getMonth() + 1)}}-${{pad(earliest.getDate())}}`
                }};
            }}
            const initParts = getNowParts();
            dateInput.min = initParts.today;
            if (!dateInput.value) {{
                dateInput.value = initParts.afterLastBooking ? initParts.tomorrow : initParts.today;
            }}
            if (!timeInput.value) {{
                if (initParts.afterLastBooking) {{
                    timeInput.value = '11:30';
                }} else {{
                    const candidate = initParts.earliestDate > initParts.today ? '20:30' : initParts.minTime;
                    timeInput.value = candidate < '11:30' ? '11:30' : (candidate > '20:30' ? '20:30' : candidate);
                }}
            }}
            sizeInput.addEventListener('keydown', (e) => {{ if (['e', 'E', '+', '-', '.'].includes(e.key)) e.preventDefault(); }});
            sizeInput.addEventListener('input', () => {{
                let digits = sizeInput.value.replace(/[^0-9]/g, '');
                if (digits === '') {{ sizeInput.value = ''; return; }}
                sizeInput.value = String(Math.min(6, Math.max(1, parseInt(digits, 10))));
            }});
            function validatePhone() {{
                const val = phoneInput.value.trim();
                if (!val) {{ phoneError.textContent = ''; phoneInput.classList.remove('input-error'); return false; }}
                if (!phoneRegex.test(val)) {{ phoneError.textContent = 'Please use phone number format (e.g. 012-3456789).'; phoneInput.classList.add('input-error'); return false; }}
                phoneError.textContent = ''; phoneInput.classList.remove('input-error'); return true;
            }}
            function validateDate() {{
                const {{ today }} = getNowParts();
                dateInput.min = today;
                const val = dateInput.value;
                if (!val) {{ dateError.textContent = ''; dateInput.classList.remove('input-error'); return false; }}
                if (val < today) {{ dateError.textContent = 'Past dates are not allowed. Choose today or later.'; dateInput.classList.add('input-error'); return false; }}
                dateError.textContent = ''; dateInput.classList.remove('input-error'); return true;
            }}
            function validateTime() {{
                const {{ today, minTime, earliestDate }} = getNowParts();
                const val = timeInput.value;
                if (!val) {{ timeError.textContent = ''; timeInput.classList.remove('input-error'); return false; }}
                if (val < '11:30') {{ timeError.textContent = 'Restaurant opens at 11:30 AM. Please choose 11:30 AM or later.'; timeInput.classList.add('input-error'); return false; }}
                if (val > '20:30') {{ timeError.textContent = 'Last reservation is at 8:30 PM.'; timeInput.classList.add('input-error'); return false; }}
                if (dateInput.value === today && (earliestDate > today || val < minTime)) {{
                    timeError.textContent = 'Reservations must be at least 1 hour from now so we can prepare your table.';
                    timeInput.classList.add('input-error'); return false;
                }}
                timeError.textContent = ''; timeInput.classList.remove('input-error'); return true;
            }}
            phoneInput.addEventListener('input', () => {{
                phoneInput.value = phoneInput.value.replace(/[^0-9-]/g, '');
                formError.textContent = '';
                if (phoneRegex.test(phoneInput.value.trim())) {{ phoneError.textContent = ''; phoneInput.classList.remove('input-error'); }}
            }});
            phoneInput.addEventListener('blur', validatePhone);
            dateInput.addEventListener('input', () => {{ formError.textContent = ''; validateDate(); validateTime(); }});
            dateInput.addEventListener('change', () => {{ validateDate(); validateTime(); }});
            dateInput.addEventListener('blur', () => {{ validateDate(); validateTime(); }});
            timeInput.addEventListener('input', () => {{ formError.textContent = ''; validateTime(); }});
            timeInput.addEventListener('change', validateTime);
            timeInput.addEventListener('blur', validateTime);
            form.addEventListener('submit', (e) => {{
                formError.textContent = '';
                if (!validatePhone()) {{ formError.textContent = 'Please fix the phone number before reserving.'; e.preventDefault(); return; }}
                if (!validateDate()) {{ formError.textContent = 'Please choose today or a future date.'; e.preventDefault(); return; }}
                if (!validateTime()) {{ formError.textContent = 'Please choose a reservation time at least 1 hour from now.'; e.preventDefault(); }}
            }});
        </script>
    </body>
    </html>
    """)

@app.get("/reserve")
def reserve_get(branch: str = ""):
    key = normalize_branch(branch) if branch else ""
    return RedirectResponse(url=f"/book/{key}" if key else "/", status_code=303)

@app.post("/reserve", response_class=HTMLResponse)
def reserve_table(
    branch: str = Form(default=DEFAULT_BRANCH),
    customer_name: str = Form(...),
    phone: str = Form(...),
    party_size: int = Form(...),
    booking_date: str = Form(...),
    booking_time: str = Form(...)
):
    branch_key = normalize_branch(branch)
    branch_name = BRANCH_LABELS[branch_key]

    if not is_not_past_date(booking_date):
        return error_card("❌ Invalid Date", "Reservations can only be made for <b>today or a future date</b>.", f"/book/{branch_key}")
    if not is_within_hours(booking_time):
        return error_card("❌ Outside Reservation Hours", "Reservations are available from <b>11:30 AM</b> to <b>8:30 PM</b>.", f"/book/{branch_key}")
    if not is_valid_lead_time(booking_date, booking_time):
        return error_card("❌ Too Soon", "Reservations must be at least <b>1 hour from now</b> so we can prepare your table.", f"/book/{branch_key}")
    if party_size < 1 or party_size > 6:
        return error_card("❌ Invalid Party Size", "Reservations are only available for <b>1 to 6 guests</b>.", f"/book/{branch_key}")
    if not is_valid_phone(phone):
        return error_card("❌ Invalid Phone Number", "Please enter a valid mobile number (e.g. <b>012-3456789</b> or <b>011-23456789</b>).", f"/book/{branch_key}")

    clean_phone = normalize_phone(phone)
    booking_token = secrets.token_urlsafe(24)

    conn = sqlite3.connect(DB_NAME, timeout=10)
    try:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT table_number FROM tables
            WHERE branch = ? AND capacity >= ?
            AND table_number NOT IN (
                SELECT table_number FROM bookings
                WHERE branch = ? AND booking_date = ? AND booking_time = ?
            )
            ORDER BY capacity ASC LIMIT 1
        ''', (branch_key, party_size, branch_key, booking_date, booking_time))
        available_table = cursor.fetchone()
        if not available_table:
            return error_card(
                f"❌ Sorry, {customer_name}",
                f"No tables are available at <b>{branch_name}</b> for <b>{party_size} guests</b> on <b>{booking_date}</b> at <b>{format_12h(booking_time)}</b>.",
                f"/book/{branch_key}"
            )
        table_num = available_table[0]
        cursor.execute('''
            INSERT INTO bookings (branch, customer_name, phone, party_size, booking_date, booking_time, table_number, booking_token)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (branch_key, customer_name, clean_phone, party_size, booking_date, booking_time, table_num, booking_token))
        conn.commit()
    finally:
        conn.close()

    countdown_text = time_until_booking(booking_date, booking_time)
    response = HTMLResponse(f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        {THEME_HEAD_JS}
        <title>Reservation Confirmed — {RESTAURANT_NAME}</title>
        <style>
            body {{ font-family: -apple-system, sans-serif; }}
            {SHARED_NAV_CSS}
            .confirm-card {{ background: var(--card); border: 1px solid var(--card-border); padding: 24px; border-radius: 14px; text-align: center; box-shadow: 0 4px 12px rgba(0,0,0,0.2); }}
            .badge {{ display: inline-block; background: var(--success-bg); color: var(--success-text); padding: 6px 14px; border-radius: 20px; font-weight: bold; font-size: 14px; margin-bottom: 10px; }}
            .countdown {{ background: var(--soft-bg); color: var(--soft-text); border: 1px solid var(--soft-border); padding: 14px; border-radius: 10px; font-size: 18px; font-weight: bold; margin: 18px 0; }}
            .details {{ text-align: left; background: var(--details-bg); padding: 14px; border-radius: 10px; line-height: 1.8; font-size: 15px; margin-bottom: 12px; }}
            a.btn {{ display: block; margin-top: 14px; padding: 12px; background: linear-gradient(135deg, var(--accent) 0%, var(--accent-orange) 100%); color: white; text-decoration: none; border-radius: 8px; font-weight: bold; }}
        </style>
    </head>
    <body>
        <div class="page-shell wide-tablet">
            {topbar_html("Reservation Confirmed", back_href="/?new=1", back_label="← Home")}
            <div class="confirm-card">
                <div class="badge">✅ Confirmed</div>
                <h2>Thank you, {customer_name}!</h2>
                <p style="color:var(--muted);">Your reservation at <b>{RESTAURANT_NAME} ({branch_name})</b> is locked in.</p>
                <div id="live-countdown" class="countdown">{countdown_text}</div>
                <div class="details">
                    <b>Branch:</b> {branch_name}<br>
                    <b>Date:</b> {booking_date}<br>
                    <b>Time:</b> {format_12h(booking_time)}<br>
                    <b>Party Size:</b> {party_size} guests<br>
                    <b>Contact:</b> {clean_phone}
                </div>
                {directions_dropdown_html(branch_key)}
                <a href="/" class="btn">View / Manage My Reservation</a>
            </div>
        </div>
        {SHARED_NAV_JS}
        {countdown_script(booking_date, booking_time)}
    </body>
    </html>
    """)
    response.set_cookie(
        key=CUSTOMER_COOKIE_NAME,
        value=booking_token,
        httponly=True,
        samesite="lax",
        path="/",
        max_age=60 * 60 * 24 * 14,
    )
    return response

@app.post("/booking/edit", response_class=HTMLResponse)
def edit_booking(
    request: Request,
    booking_date: str = Form(...),
    booking_time: str = Form(...)
):
    booking = get_customer_booking(request)
    if not booking:
        return RedirectResponse(url="/", status_code=303)
    if not is_not_past_date(booking_date):
        return error_card("❌ Invalid Date", "Reservations can only be updated to <b>today or a future date</b>.")
    if not is_within_hours(booking_time):
        return error_card("❌ Outside Reservation Hours", "Reservations are available from <b>11:30 AM</b> to <b>8:30 PM</b>.")
    if not is_valid_lead_time(booking_date, booking_time):
        return error_card("❌ Too Soon", "Reservations must be at least <b>1 hour from now</b> so we can prepare your table.")

    branch_key = normalize_branch(booking["branch"])
    conn = sqlite3.connect(DB_NAME, timeout=10)
    try:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute('''
            SELECT table_number FROM tables
            WHERE branch = ? AND capacity >= ?
            AND table_number NOT IN (
                SELECT table_number FROM bookings
                WHERE branch = ? AND booking_date = ? AND booking_time = ? AND id != ?
            )
            ORDER BY capacity ASC LIMIT 1
        ''', (branch_key, booking["party_size"], branch_key, booking_date, booking_time, booking["id"]))
        available_table = cursor.fetchone()
        if not available_table:
            return error_card(
                "❌ Time Unavailable",
                f"No tables are available at <b>{BRANCH_LABELS.get(branch_key, branch_key.title())}</b> for <b>{booking['party_size']} guests</b> on <b>{booking_date}</b> at <b>{format_12h(booking_time)}</b>."
            )
        new_table = available_table[0]
        cursor.execute('''
            UPDATE bookings
            SET booking_date = ?, booking_time = ?, table_number = ?
            WHERE id = ?
        ''', (booking_date, booking_time, new_table, booking["id"]))
        conn.commit()
        updated = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking["id"],)).fetchone()
    finally:
        conn.close()

    return manage_booking_page(updated, notice="Reservation updated.")

@app.post("/booking/cancel")
def cancel_booking(request: Request):
    token = request.cookies.get(CUSTOMER_COOKIE_NAME, "").strip()
    if token:
        conn = sqlite3.connect(DB_NAME, timeout=10)
        try:
            conn.execute("DELETE FROM bookings WHERE booking_token = ?", (token,))
            conn.commit()
        finally:
            conn.close()
    response = RedirectResponse(url="/", status_code=303)
    response.delete_cookie(key=CUSTOMER_COOKIE_NAME, path="/")
    return response

if ENABLE_ADMIN_ROUTES:
    @app.get(ADMIN_PATH, response_class=HTMLResponse)
    def admin_panel(request: Request, branch: str = Query(default="all")):
        if not is_admin_authenticated(request):
            return login_page(error=False)

        branch_filter = branch.strip().lower()
        if branch_filter not in ("all", *BRANCH_LABELS.keys()):
            branch_filter = "all"

        conn = sqlite3.connect(DB_NAME, timeout=10)
        try:
            conn.row_factory = sqlite3.Row
            if branch_filter == "all":
                bookings = conn.execute(
                    "SELECT * FROM bookings ORDER BY booking_date, booking_time, branch"
                ).fetchall()
            else:
                bookings = conn.execute(
                    "SELECT * FROM bookings WHERE branch = ? ORDER BY booking_date, booking_time",
                    (branch_filter,)
                ).fetchall()
        finally:
            conn.close()

        total_guests = sum(b["party_size"] for b in bookings)
        all_active = "active" if branch_filter == "all" else ""
        filter_links = [
            f'<a class="chip {all_active}" href="{ADMIN_PATH}?branch=all">All</a>'
        ] + [
            f'<a class="chip {"active" if branch_filter == b["key"] else ""}" href="{ADMIN_PATH}?branch={b["key"]}">{b["label"]}</a>'
            for b in BRANCHES
        ]

        cards = "".join([
            f"""
            <div class="card">
                <div class="card-header">
                    <b>{b['customer_name']}</b> <span class="pax">({b['party_size']} pax)</span>
                </div>
                <span class="tag">{BRANCH_LABELS.get(b['branch'], b['branch'].title())} · Table #{b['table_number']}</span>
                <div class="card-info">
                    📅 {b['booking_date']} at {format_12h(b['booking_time'])}<br>
                    📞 <a href="tel:{normalize_phone(b['phone'])}">{b['phone']}</a>
                </div>
                <form method="post" action="{ADMIN_PATH}/delete" class="card-form">
                    <input type="hidden" name="booking_id" value="{b['id']}">
                    <button type="submit" class="del-btn">Cancel / Clear Table</button>
                </form>
            </div>
            """ for b in bookings
        ]) or "<p class='empty'>No active bookings right now.</p>"

        return HTMLResponse(f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta name="viewport" content="width=device-width, initial-scale=1">
            <meta http-equiv="Cache-Control" content="no-store, no-cache, must-revalidate">
            {THEME_HEAD_JS}
            <title>Owner Dashboard — {RESTAURANT_NAME}</title>
            <style>
                {SHARED_NAV_CSS}
                body {{ font-family: -apple-system, sans-serif; }}
                .top {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; gap: 10px; flex-wrap: wrap; }}
                .top h3 {{ margin: 0; font-size: 20px; }}
                .refresh-note {{ font-size: 13px; color: var(--subtle); }}
                .filters {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 18px; }}
                .chip {{ padding: 7px 14px; border-radius: 999px; background: var(--card); border: 1px solid var(--card-border); color: var(--text); text-decoration: none; font-size: 13px; font-weight: 600; }}
                .chip.active {{ background: var(--accent); color: white; border-color: var(--accent); }}
                .grid {{ display: grid; grid-template-columns: 1fr; gap: 14px; }}
                @media (min-width: 640px) {{
                    .grid {{ grid-template-columns: repeat(2, 1fr); }}
                }}
                @media (min-width: 1024px) {{
                    .grid {{ grid-template-columns: repeat(3, 1fr); }}
                }}
                .card {{ background: var(--card); border: 1px solid var(--card-border); padding: 16px; border-radius: 12px; display: flex; flex-direction: column; gap: 8px; }}
                .card-header {{ font-size: 16px; }}
                .pax {{ color: var(--muted); font-size: 14px; }}
                .tag {{ align-self: flex-start; background: var(--soft-bg); color: var(--soft-text); padding: 4px 10px; border-radius: 12px; font-weight: bold; font-size: 12px; }}
                .card-info {{ font-size: 14px; line-height: 1.7; color: var(--text); }}
                .card-info a, .card-info a[href^="tel:"] {{ color: var(--phone-color) !important; -webkit-text-fill-color: var(--phone-color); text-decoration: none; font-weight: 600; }}
                .card-form {{ margin-top: auto; padding-top: 6px; }}
                .del-btn {{ background: #7f1d1d; color: #fecaca; border: 1px solid #b91c1c; padding: 9px 12px; border-radius: 8px; font-size: 14px; font-weight: bold; width: 100%; cursor: pointer; }}
                .empty {{ color: var(--muted); }}
            </style>
        </head>
        <body>
            <div class="page-shell wide-tablet wide-desktop">
                <div class="top">
                    <h3>📋 {len(bookings)} Reservations · {total_guests} Guests</h3>
                    <span class="refresh-note">Auto-refreshes every 30s</span>
                </div>
                <div class="filters">{"".join(filter_links)}</div>
                <div class="grid">{cards}</div>
            </div>
            <script>
                let submittedDelete = false;
                let isReloading = false;

                document.querySelectorAll('form[action="{ADMIN_PATH}/delete"]').forEach((form) => {{
                    form.addEventListener('submit', () => {{ submittedDelete = true; }});
                }});

                setTimeout(() => {{
                    isReloading = true;
                    window.location.reload();
                }}, 30000);

                function lockNow() {{
                    if (submittedDelete || isReloading) return;
                    if (navigator.sendBeacon) {{
                        navigator.sendBeacon('{ADMIN_PATH}/logout');
                    }} else {{
                        fetch('{ADMIN_PATH}/logout', {{ method: 'POST', keepalive: true }});
                    }}
                }}
                window.addEventListener('pagehide', lockNow);
                window.addEventListener('pageshow', (e) => {{
                    if (e.persisted) window.location.reload();
                }});
            </script>
        </body>
        </html>
        """)

    @app.post(ADMIN_PATH, response_class=HTMLResponse)
    def admin_login(request: Request, pin: str = Form(...)):
        if not hmac.compare_digest(pin, ADMIN_PIN):
            return login_page(error=True)

        nonce = secrets.token_urlsafe(24)
        ACTIVE_ADMIN_NONCES.add(nonce)
        response = RedirectResponse(url=ADMIN_PATH, status_code=303)
        response.set_cookie(
            key=ADMIN_COOKIE_NAME,
            value=nonce,
            httponly=True,
            samesite="lax",
            path=ADMIN_PATH,
        )
        return response

    @app.api_route(f"{ADMIN_PATH}/logout", methods=["GET", "POST"])
    def admin_logout(request: Request):
        nonce = request.cookies.get(ADMIN_COOKIE_NAME, "").strip()
        ACTIVE_ADMIN_NONCES.discard(nonce)
        response = RedirectResponse(url=ADMIN_PATH, status_code=303)
        response.delete_cookie(key=ADMIN_COOKIE_NAME, path=ADMIN_PATH)
        return response

    @app.get(f"{ADMIN_PATH}/delete")
    def delete_booking_get():
        return RedirectResponse(url=ADMIN_PATH, status_code=303)

    @app.post(f"{ADMIN_PATH}/delete")
    def delete_booking(request: Request, booking_id: int = Form(...)):
        if not is_admin_authenticated(request):
            return RedirectResponse(url=ADMIN_PATH, status_code=303)

        conn = sqlite3.connect(DB_NAME, timeout=10)
        try:
            conn.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
            conn.commit()
        finally:
            conn.close()

        return RedirectResponse(url=ADMIN_PATH, status_code=303)