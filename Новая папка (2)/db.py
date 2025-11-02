# db.py
import aiosqlite
DB_PATH = "kinobot.db"

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            name TEXT,
            username TEXT,
            balance INTEGER DEFAULT 0,
            join_date TEXT
        )""")
        await db.execute("""
        CREATE TABLE IF NOT EXISTS movies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            movie_id TEXT UNIQUE,
            title TEXT,
            description TEXT,
            trailer_file_id TEXT,
            full_file_id TEXT,
            duration INTEGER,
            size_mb REAL,
            type TEXT,
            price INTEGER DEFAULT 0,
            added_date TEXT
        )""")
        await db.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount INTEGER,
            status TEXT,
            proof_file_id TEXT,
            date TEXT
        )""")
        await db.execute("""
        CREATE TABLE IF NOT EXISTS purchases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            movie_id INTEGER,
            date TEXT
        )""")
        await db.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )""")
        await db.commit()

# --- Users
async def add_user(user_id, name, username, join_date):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT OR IGNORE INTO users (user_id, name, username, join_date) VALUES (?, ?, ?, ?)",
                         (user_id, name, username, join_date))
        await db.commit()

async def get_balance(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        return row[0] if row else 0

async def update_balance(user_id, delta):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT OR IGNORE INTO users (user_id, name, username, join_date) VALUES (?, '', '', '')", (user_id,))
        await db.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (delta, user_id))
        await db.commit()

# --- Movies
async def insert_movie(movie_id, title, description, trailer_file_id, full_file_id, duration, size_mb, type_, price, added_date):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO movies (movie_id, title, description, trailer_file_id, full_file_id, duration, size_mb, type, price, added_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (movie_id, title, description, trailer_file_id, full_file_id, duration, size_mb, type_, price, added_date))
        await db.commit()

async def get_movie_by_movie_id(movie_id):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT * FROM movies WHERE movie_id = ?", (movie_id,))
        return await cur.fetchone()

async def list_movies(limit=100, order_by="added_date DESC"):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(f"SELECT * FROM movies ORDER BY {order_by} LIMIT ?", (limit,))
        return await cur.fetchall()

async def update_movie_price_by_movie_id(movie_id, new_price):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE movies SET price = ? WHERE movie_id = ?", (new_price, movie_id))
        await db.commit()

async def update_movie_price_by_ids(movie_ids, pct):
    async with aiosqlite.connect(DB_PATH) as db:
        for mid in movie_ids:
            cur = await db.execute("SELECT price FROM movies WHERE movie_id = ?", (mid,))
            r = await cur.fetchone()
            if r:
                newp = int(r[0] * (100 + pct) / 100)
                await db.execute("UPDATE movies SET price = ? WHERE movie_id = ?", (newp, mid))
        await db.commit()

async def update_movie_price_all(pct):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT movie_id, price FROM movies")
        rows = await cur.fetchall()
        for r in rows:
            newp = int(r[1] * (100 + pct) / 100)
            await db.execute("UPDATE movies SET price = ? WHERE movie_id = ?", (newp, r[0]))
        await db.commit()

# --- Payments
async def insert_payment(user_id, amount, proof_file_id, date, status="pending"):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT INTO payments (user_id, amount, status, proof_file_id, date) VALUES (?, ?, ?, ?, ?)",
                         (user_id, amount, status, proof_file_id, date))
        await db.commit()

async def set_payment_status(payment_id, status):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE payments SET status = ? WHERE id = ?", (status, payment_id))
        await db.commit()

# --- Purchases
async def add_purchase(user_id, movie_db_id, date):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT INTO purchases (user_id, movie_id, date) VALUES (?, ?, ?)", (user_id, movie_db_id, date))
        await db.commit()

# --- Settings
async def set_setting(key, value):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
        await db.commit()

async def get_setting(key):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT value FROM settings WHERE key = ?", (key,))
        r = await cur.fetchone()
        return r[0] if r else None
