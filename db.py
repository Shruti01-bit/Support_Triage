"""SQLite storage for orders, refunds and support tickets."""
import hashlib, hmac, os, sqlite3
from contextlib import contextmanager

PATH = os.getenv("DB_PATH", "support.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY, salt BLOB, hash BLOB);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, username TEXT, role TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, customer TEXT, item TEXT,
  amount INTEGER, status TEXT, delivered_on TEXT);
CREATE TABLE IF NOT EXISTS refunds(order_id TEXT PRIMARY KEY, amount INTEGER,
  created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY, customer TEXT, message TEXT,
  reason TEXT, status TEXT DEFAULT 'open', created TEXT DEFAULT CURRENT_TIMESTAMP);
"""

SEED = [  # id, customer, item, amount, status, days since delivery
    ("A101", "asha", "Headphones", 1999, "delivered", 3),
    ("A102", "asha", "Monitor", 12999, "delivered", 2),
    ("A103", "asha", "Keyboard", 899, "delivered", 20),
    ("A104", "ravi", "Mouse", 499, "shipped", None),
]

@contextmanager
def connect():
    con = sqlite3.connect(PATH)
    con.row_factory = sqlite3.Row
    try:
        with con:  # commits on success
            yield con
    finally:
        con.close()

def init():
    with connect() as con:
        con.executescript(SCHEMA)
        for *row, days in SEED:
            con.execute("INSERT OR IGNORE INTO orders VALUES(?,?,?,?,?,date('now',?))",
                        (*row, None if days is None else f"-{days} days"))

def get_order(order_id, customer):
    with connect() as con:
        return con.execute(
            "SELECT *, julianday(date('now')) - julianday(delivered_on) AS days_ago "
            "FROM orders WHERE id=? AND customer=?", (order_id, customer)).fetchone()

def add_refund(order_id, amount):
    """Returns False if this order already has a refund request."""
    with connect() as con:
        return con.execute("INSERT OR IGNORE INTO refunds(order_id, amount) VALUES(?,?)",
                           (order_id, amount)).rowcount == 1

def add_ticket(customer, message, reason):
    with connect() as con:
        return con.execute("INSERT INTO tickets(customer, message, reason) VALUES(?,?,?)",
                           (customer, message, reason)).lastrowid

def find_order(order_id):
    """Staff lookup: any customer's order."""
    with connect() as con:
        return con.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()

def save_order(order_id, customer, item, amount, status, days_ago=0):
    """Stores a new order. Returns (order, created); an existing order is never overwritten."""
    delivered = f"-{int(days_ago)} days" if status == "delivered" else None
    with connect() as con:
        created = con.execute(
            "INSERT OR IGNORE INTO orders VALUES(?,?,?,?,?,date('now',?))",
            (order_id, customer.strip().lower(), item.strip(), int(amount), status, delivered)).rowcount == 1
    return find_order(order_id), created

def all_rows(table):
    assert table in ("orders", "refunds", "tickets")
    with connect() as con:
        return [dict(r) for r in con.execute(f"SELECT * FROM {table}")]

def _hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)

def register(username, password):
    """Returns False if the username is taken. Only a salted hash is stored."""
    salt = os.urandom(16)
    with connect() as con:
        return con.execute("INSERT OR IGNORE INTO users VALUES(?,?,?)",
                           (username, salt, _hash(password, salt))).rowcount == 1

def check_login(username, password):
    with connect() as con:
        row = con.execute("SELECT salt, hash FROM users WHERE username=?", (username,)).fetchone()
    return bool(row) and hmac.compare_digest(row["hash"], _hash(password, row["salt"]))

def save_message(username, role, text):
    with connect() as con:
        con.execute("INSERT INTO messages(username, role, text) VALUES(?,?,?)", (username, role, text))

def get_messages(username):
    with connect() as con:
        return con.execute("SELECT role, text FROM messages WHERE username=? ORDER BY id", (username,)).fetchall()
