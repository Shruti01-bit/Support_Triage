"""SQLite storage for orders, refunds and support tickets."""
import os, sqlite3
from contextlib import contextmanager

PATH = os.getenv("DB_PATH", "support.db")

SCHEMA = """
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
