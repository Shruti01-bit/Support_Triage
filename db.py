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
        # upgrade databases created before approvals existed
        if "status" not in [c["name"] for c in con.execute("PRAGMA table_info(refunds)")]:
            con.execute("ALTER TABLE refunds ADD COLUMN status TEXT DEFAULT 'approved'")
        for *row, days in SEED:
            con.execute("INSERT OR IGNORE INTO orders VALUES(?,?,?,?,?,date('now',?))",
                        (*row, None if days is None else f"-{days} days"))

def get_order(order_id, customer):
    with connect() as con:
        return con.execute(
            "SELECT *, julianday(date('now')) - julianday(delivered_on) AS days_ago "
            "FROM orders WHERE id=? AND customer=?", (order_id, customer)).fetchone()

def add_refund(order_id, amount, status):
    """Returns False if this order already has a refund request."""
    with connect() as con:
        return con.execute("INSERT OR IGNORE INTO refunds(order_id, amount, status) VALUES(?,?,?)",
                           (order_id, amount, status)).rowcount == 1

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

def refund_status(order_id):
    with connect() as con:
        row = con.execute("SELECT status FROM refunds WHERE order_id=?", (order_id,)).fetchone()
    return row["status"] if row else None

def pending_refunds():
    with connect() as con:
        return con.execute("SELECT r.order_id, r.amount, o.customer, o.item FROM refunds r "
                           "JOIN orders o ON o.id=r.order_id WHERE r.status='pending'").fetchall()

def decide_refund(order_id, approve):
    """Changes a pending refund only, and tells the customer in their chat."""
    status = "approved" if approve else "rejected"
    with connect() as con:
        if con.execute("UPDATE refunds SET status=? WHERE order_id=? AND status='pending'",
                       (status, order_id)).rowcount != 1:
            return False
        customer = con.execute("SELECT customer FROM orders WHERE id=?", (order_id,)).fetchone()["customer"]
    save_message(customer, "assistant", f"Your refund request for order {order_id} was {status} by our team.")
    return True

def open_tickets():
    with connect() as con:
        return con.execute("SELECT id, customer, message FROM tickets WHERE status='open' ORDER BY id").fetchall()

def reply_ticket(ticket_id, reply):
    """Closes an open ticket and posts the staff reply in the customer's chat."""
    with connect() as con:
        if con.execute("UPDATE tickets SET status='closed' WHERE id=? AND status='open'",
                       (ticket_id,)).rowcount != 1:
            return False
        customer = con.execute("SELECT customer FROM tickets WHERE id=?", (ticket_id,)).fetchone()["customer"]
    save_message(customer, "assistant", f"Reply from our team (ticket {ticket_id}): {reply}")
    return True

def add_log(agents, tools, seconds, error):
    with connect() as con:
        con.execute("CREATE TABLE IF NOT EXISTS logs(created TEXT DEFAULT CURRENT_TIMESTAMP, "
                    "agents TEXT, tools TEXT, seconds REAL, error TEXT)")
        con.execute("INSERT INTO logs(agents, tools, seconds, error) VALUES(?,?,?,?)",
                    (agents, tools, round(seconds, 2), error))

def recent_logs():
    with connect() as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='logs'").fetchone():
            return []
        return [dict(r) for r in con.execute("SELECT * FROM logs ORDER BY rowid DESC LIMIT 100")]
