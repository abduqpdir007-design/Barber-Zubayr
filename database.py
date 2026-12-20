import aiosqlite
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

UZ_TZ = timezone(timedelta(hours=5))

# Zubayr akaning aniq 6 ta xizmati va narxlari (3 tilda)
OFFICIAL_SERVICES = [
    (
        "Erkaklar soch turmagi",
        "Мужская стрижка",
        "Men's Haircut",
        "200 000 so'm",
        "200 000 сум",
        "200 000 UZS",
    ),
    (
        "Kompleks (soch + soqol)",
        "Комплекс (волосы + борода)",
        "Full Combo (Hair + Beard)",
        "250 000 so'm",
        "250 000 сум",
        "250 000 UZS",
    ),
    (
        "Model soch turmagi",
        "Модельная стрижка",
        "Model Haircut",
        "250 000 so'm",
        "250 000 сум",
        "250 000 UZS",
    ),
    (
        "Soqol olish / korreksiya",
        "Стрижка бороды / коррекция",
        "Beard Trim / Shaping",
        "50 000 so'm",
        "50 000 сум",
        "50 000 UZS",
    ),
    (
        "Bolalar soch turmagi",
        "Детская стрижка",
        "Kids' Haircut",
        "100 000 so'm",
        "100 000 сум",
        "100 000 UZS",
    ),
    (
        "Okantovka",
        "Окантовка",
        "Line-Up / Edging",
        "50 000 so'm",
        "50 000 сум",
        "50 000 UZS",
    ),
]

DEFAULT_SLOTS = [
    "09:00", "10:00", "11:00", "12:00",
    "14:00", "15:00", "16:00", "17:00",
    "18:00", "19:00", "20:00",
]


def now_tashkent() -> datetime:
    return datetime.now(UZ_TZ)


class BarberDatabase:
    def __init__(self, db_path: Path):
        self.db_path = db_path

    def _connect(self) -> aiosqlite.Connection:
        return aiosqlite.connect(self.db_path, timeout=20.0)

    async def init(
        self,
        seed_admin_ids: list[int] | None = None,
        seed_usernames: list[str] | None = None,
        default_phone: str = "+998 94 649 90 85",
    ) -> None:
        async with self._connect() as db:
            await db.execute("PRAGMA journal_mode=WAL;")
            await db.execute("PRAGMA synchronous=NORMAL;")
            await db.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS admins (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT NOT NULL DEFAULT '',
                    full_name TEXT NOT NULL DEFAULT '',
                    added_at TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS allowed_admin_usernames (
                    username_lower TEXT PRIMARY KEY,
                    display_username TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS clients (
                    user_id INTEGER PRIMARY KEY,
                    full_name TEXT NOT NULL DEFAULT '',
                    username TEXT NOT NULL DEFAULT '',
                    phone TEXT NOT NULL DEFAULT '',
                    lang TEXT NOT NULL DEFAULT '',
                    joined_at TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS services_v2 (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title_uz TEXT NOT NULL,
                    title_ru TEXT NOT NULL,
                    title_en TEXT NOT NULL,
                    price_uz TEXT NOT NULL,
                    price_ru TEXT NOT NULL,
                    price_en TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS bookings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    client_id INTEGER NOT NULL,
                    client_name TEXT NOT NULL,
                    client_phone TEXT NOT NULL,
                    service_title TEXT NOT NULL DEFAULT '',
                    service_price TEXT NOT NULL DEFAULT '',
                    book_date TEXT NOT NULL,
                    book_time TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    reminded_1h INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS blocked_days (
                    book_date TEXT PRIMARY KEY,
                    reason TEXT NOT NULL DEFAULT 'Dam olish kuni'
                );
                """
            )
            # Eski clients jadvalida lang ustuni bo'lmasa qo'shamiz
            cur_cl = await db.execute("PRAGMA table_info(clients)")
            cl_cols = {r[1] for r in await cur_cl.fetchall()}
            if "lang" not in cl_cols:
                await db.execute("ALTER TABLE clients ADD COLUMN lang TEXT NOT NULL DEFAULT ''")

            # Eski bookings jadvalida service_title / service_price bo'lmasa qo'shamiz
            cur_bk = await db.execute("PRAGMA table_info(bookings)")
            bk_cols = {r[1] for r in await cur_bk.fetchall()}
            if "service_title" not in bk_cols:
                await db.execute("ALTER TABLE bookings ADD COLUMN service_title TEXT NOT NULL DEFAULT ''")
            if "service_price" not in bk_cols:
                await db.execute("ALTER TABLE bookings ADD COLUMN service_price TEXT NOT NULL DEFAULT ''")

            for uid in seed_admin_ids or []:
                if uid > 0:
                    await db.execute("INSERT OR IGNORE INTO admins (user_id) VALUES (?)", (uid,))
            for uname in seed_usernames or []:
                clean = uname.strip().lstrip("@")
                if clean:
                    await db.execute(
                        "INSERT OR REPLACE INTO allowed_admin_usernames (username_lower, display_username) VALUES (?, ?)",
                        (clean.lower(), clean),
                    )

            cur_s = await db.execute("SELECT COUNT(*) FROM services_v2")
            if (await cur_s.fetchone())[0] == 0:
                for t_uz, t_ru, t_en, p_uz, p_ru, p_en in OFFICIAL_SERVICES:
                    await db.execute(
                        """
                        INSERT INTO services_v2 (title_uz, title_ru, title_en, price_uz, price_ru, price_en)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (t_uz, t_ru, t_en, p_uz, p_ru, p_en),
                    )

            cur_p = await db.execute("SELECT value FROM settings WHERE key = 'barber_phone'")
            row_p = await cur_p.fetchone()
            if not row_p or "000 00 00" in str(row_p[0]):
                await db.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES ('barber_phone', ?)",
                    (default_phone,),
                )
            await db.commit()

    async def get_setting(self, key: str, default: str = "") -> str:
        async with self._connect() as db:
            cur = await db.execute("SELECT value FROM settings WHERE key = ?", (key,))
            row = await cur.fetchone()
            return str(row[0]) if row else default

    async def set_setting(self, key: str, value: str) -> None:
        async with self._connect() as db:
            await db.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (key, value.strip()),
            )
            await db.commit()

    async def register_admin(self, user_id: int, username: str = "", full_name: str = "") -> None:
        clean_u = username.strip().lstrip("@")
        async with self._connect() as db:
            await db.execute(
                """
                INSERT INTO admins (user_id, username, full_name)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username = CASE WHEN excluded.username != '' THEN excluded.username ELSE admins.username END,
                    full_name = CASE WHEN excluded.full_name != '' THEN excluded.full_name ELSE admins.full_name END
                """,
                (user_id, clean_u, full_name.strip()),
            )
            if clean_u:
                await db.execute(
                    "INSERT OR REPLACE INTO allowed_admin_usernames (username_lower, display_username) VALUES (?, ?)",
                    (clean_u.lower(), clean_u),
                )
            await db.commit()

    async def add_allowed_admin_username(self, username: str) -> None:
        clean = username.strip().lstrip("@")
        if not clean:
            return
        async with self._connect() as db:
            await db.execute(
                "INSERT OR REPLACE INTO allowed_admin_usernames (username_lower, display_username) VALUES (?, ?)",
                (clean.lower(), clean),
            )
            await db.commit()

    async def is_admin(self, user_id: int, username: str = "") -> bool:
        clean_u = username.strip().lstrip("@").lower()
        async with self._connect() as db:
            cur = await db.execute("SELECT 1 FROM admins WHERE user_id = ? LIMIT 1", (user_id,))
            if await cur.fetchone():
                return True
            if clean_u:
                cur2 = await db.execute(
                    "SELECT 1 FROM allowed_admin_usernames WHERE username_lower = ? LIMIT 1",
                    (clean_u,),
                )
                if await cur2.fetchone():
                    return True
            return False

    async def get_all_admin_ids(self) -> list[int]:
        async with self._connect() as db:
            cur = await db.execute("SELECT user_id FROM admins WHERE user_id > 0")
            return [int(r[0]) for r in await cur.fetchall()]

    # ---------- Client & Language ----------
    async def upsert_client(self, user_id: int, full_name: str = "", username: str = "", phone: str = "") -> dict[str, Any]:
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            await db.execute(
                """
                INSERT INTO clients (user_id, full_name, username, phone)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    full_name = CASE WHEN excluded.full_name != '' THEN excluded.full_name ELSE clients.full_name END,
                    username = CASE WHEN excluded.username != '' THEN excluded.username ELSE clients.username END,
                    phone = CASE WHEN excluded.phone != '' THEN excluded.phone ELSE clients.phone END
                """,
                (user_id, full_name.strip(), username.strip().lstrip("@"), phone.strip()),
            )
            await db.commit()
            cur = await db.execute("SELECT * FROM clients WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
            return dict(row)

    async def get_client_lang(self, user_id: int) -> str:
        async with self._connect() as db:
            cur = await db.execute("SELECT lang FROM clients WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
            return str(row[0]) if row and row[0] in {"uz", "ru", "en"} else ""

    async def set_client_lang(self, user_id: int, lang: str) -> None:
        async with self._connect() as db:
            await db.execute(
                """
                INSERT INTO clients (user_id, lang)
                VALUES (?, ?)
                ON CONFLICT(user_id) DO UPDATE SET lang = excluded.lang
                """,
                (user_id, lang),
            )
            await db.commit()

    # ---------- Services (3 Languages) ----------
    async def get_services(self) -> list[dict[str, Any]]:
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM services_v2 WHERE active = 1 ORDER BY id ASC")
            return [dict(r) for r in await cur.fetchall()]

    async def get_service(self, service_id: int) -> dict[str, Any] | None:
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM services_v2 WHERE id = ?", (service_id,))
            row = await cur.fetchone()
            return dict(row) if row else None

    # ---------- Slots (Free vs Taken visual status!) ----------
    async def get_work_slots(self) -> list[str]:
        raw = await self.get_setting("work_slots", "")
        if raw:
            slots = [s.strip() for s in raw.split(",") if s.strip()]
            if slots:
                return slots
        return list(DEFAULT_SLOTS)

    async def is_day_blocked(self, book_date: str) -> bool:
        async with self._connect() as db:
            cur = await db.execute("SELECT 1 FROM blocked_days WHERE book_date = ?", (book_date,))
            return (await cur.fetchone()) is not None

    async def toggle_block_day(self, book_date: str) -> bool:
        async with self._connect() as db:
            cur = await db.execute("SELECT 1 FROM blocked_days WHERE book_date = ?", (book_date,))
            if await cur.fetchone():
                await db.execute("DELETE FROM blocked_days WHERE book_date = ?", (book_date,))
                await db.commit()
                return False
            await db.execute("INSERT INTO blocked_days (book_date) VALUES (?)", (book_date,))
            await db.commit()
            return True

    async def get_day_slots_status(self, book_date: str) -> list[tuple[str, str]]:
        """
        Har bir soatni ('09:00', 'free' | 'taken') ko'rinishida qaytaradi.
        Bugungi o'tib ketgan soatlar olib tashlanadi; band qilingan soatlar esa 'taken' bo'lib
        mijozlarga 🔴 14:00 🔒 ko'rinishida yaqqol ko'rinib turadi!
        """
        if await self.is_day_blocked(book_date):
            return []
        all_slots = await self.get_work_slots()
        async with self._connect() as db:
            cur = await db.execute(
                "SELECT book_time FROM bookings WHERE book_date = ? AND status IN ('active', 'busy_manual')",
                (book_date,),
            )
            taken = {str(r[0]) for r in await cur.fetchall()}

        now = now_tashkent()
        today_str = now.strftime("%Y-%m-%d")
        now_hm = (now + timedelta(minutes=10)).strftime("%H:%M")

        result: list[tuple[str, str]] = []
        for s in all_slots:
            if book_date == today_str and s <= now_hm:
                continue
            st = "taken" if s in taken else "free"
            result.append((s, st))
        return result

    async def get_free_slots_for_date(self, book_date: str) -> list[str]:
        return [s for s, st in await self.get_day_slots_status(book_date) if st == "free"]

    async def create_booking(
        self,
        client_id: int,
        client_name: str,
        client_phone: str,
        service_title: str,
        service_price: str,
        book_date: str,
        book_time: str,
        status: str = "active",
    ) -> int | None:
        async with self._connect() as db:
            cur = await db.execute(
                "SELECT 1 FROM bookings WHERE book_date = ? AND book_time = ? AND status IN ('active', 'busy_manual') LIMIT 1",
                (book_date, book_time),
            )
            if await cur.fetchone():
                return None
            cols_cur = await db.execute("PRAGMA table_info(bookings)")
            cols = {r[1] for r in await cols_cur.fetchall()}
            if "service_id" in cols:
                cur_ins = await db.execute(
                    """
                    INSERT INTO bookings (client_id, client_name, client_phone, service_id, service_title, service_price, book_date, book_time, status)
                    VALUES (?, ?, ?, 0, ?, ?, ?, ?, ?)
                    """,
                    (client_id, client_name.strip(), client_phone.strip(), service_title, service_price, book_date, book_time, status),
                )
            else:
                cur_ins = await db.execute(
                    """
                    INSERT INTO bookings (client_id, client_name, client_phone, service_title, service_price, book_date, book_time, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (client_id, client_name.strip(), client_phone.strip(), service_title, service_price, book_date, book_time, status),
                )
            bid = int(cur_ins.lastrowid)
            await db.commit()
            return bid

    async def get_booking(self, booking_id: int) -> dict[str, Any] | None:
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,))
            row = await cur.fetchone()
            return dict(row) if row else None

    async def get_client_active_bookings(self, client_id: int) -> list[dict[str, Any]]:
        today_str = now_tashkent().strftime("%Y-%m-%d")
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """
                SELECT * FROM bookings
                WHERE client_id = ? AND status = 'active' AND book_date >= ?
                ORDER BY book_date ASC, book_time ASC
                """,
                (client_id, today_str),
            )
            return [dict(r) for r in await cur.fetchall()]

    async def get_bookings_for_date(self, book_date: str) -> list[dict[str, Any]]:
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """
                SELECT * FROM bookings
                WHERE book_date = ? AND status IN ('active', 'busy_manual', 'completed')
                ORDER BY book_time ASC
                """,
                (book_date,),
            )
            return [dict(r) for r in await cur.fetchall()]

    async def update_booking_status(self, booking_id: int, status: str) -> dict[str, Any] | None:
        async with self._connect() as db:
            await db.execute("UPDATE bookings SET status = ? WHERE id = ?", (status, booking_id))
            await db.commit()
        return await self.get_booking(booking_id)

    async def get_due_1h_reminders(self) -> list[dict[str, Any]]:
        now = now_tashkent()
        today_s = now.strftime("%Y-%m-%d")
        soon_s = (now + timedelta(minutes=70)).strftime("%H:%M")
        now_s = now.strftime("%H:%M")
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """
                SELECT * FROM bookings
                WHERE status = 'active' AND reminded_1h = 0
                  AND book_date = ? AND book_time >= ? AND book_time <= ?
                """,
                (today_s, now_s, soon_s),
            )
            rows = [dict(r) for r in await cur.fetchall()]
            for r in rows:
                await db.execute("UPDATE bookings SET reminded_1h = 1 WHERE id = ?", (r["id"],))
            if rows:
                await db.commit()
            return rows
