import os
import secrets
import sqlite3
from datetime import datetime

from flask import (
    Blueprint,
    Flask,
    g,
    redirect,
    render_template,
    request,
    jsonify,
    session,
    url_for,
    abort,
)
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__, static_folder=None)
bp = Blueprint(
    "billsplit",
    __name__,
    url_prefix="/billsplit",
    static_folder="static",
    static_url_path="/static",
    template_folder="templates",
)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "billsplit.db")
SECRET_KEY_PATH = os.path.join(BASE_DIR, "secret_key.txt")

PUBLIC_ENDPOINTS = {"billsplit.login", "billsplit.register", "billsplit.static"}


def _load_or_create_secret_key():
    if os.path.exists(SECRET_KEY_PATH):
        with open(SECRET_KEY_PATH, "r") as f:
            return f.read().strip()
    key = secrets.token_hex(32)
    with open(SECRET_KEY_PATH, "w") as f:
        f.write(key)
    return key


app.secret_key = _load_or_create_secret_key()


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@bp.teardown_app_request
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS bills (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            store TEXT NOT NULL,
            tax REAL NOT NULL,
            tip REAL NOT NULL DEFAULT 0,
            total REAL NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS people (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bill_id INTEGER NOT NULL REFERENCES bills(id),
            name TEXT NOT NULL,
            code TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bill_id INTEGER NOT NULL REFERENCES bills(id),
            name TEXT NOT NULL,
            price REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS item_buyers (
            item_id INTEGER NOT NULL REFERENCES items(id),
            person_id INTEGER NOT NULL REFERENCES people(id)
        );
        CREATE TABLE IF NOT EXISTS groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS group_members (
            group_id INTEGER NOT NULL REFERENCES groups(id),
            name TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )
    for migration in (
        "ALTER TABLE bills ADD COLUMN tip REAL NOT NULL DEFAULT 0",
        "ALTER TABLE bills ADD COLUMN user_id INTEGER REFERENCES users(id)",
        "ALTER TABLE groups ADD COLUMN user_id INTEGER REFERENCES users(id)",
    ):
        try:
            db.execute(migration)
        except sqlite3.OperationalError:
            pass
    db.commit()
    db.close()


def compute_summary(people, items, tax, tip=0):
    """people: [{client_id, name}], items: [{name, price, buyer_ids: [client_id,...]}]"""
    subtotals = {p["client_id"]: 0.0 for p in people}
    for item in items:
        buyers = item["buyer_ids"]
        if not buyers:
            continue
        share = item["price"] / len(buyers)
        for pid in buyers:
            if pid in subtotals:
                subtotals[pid] += share

    total_before_tax = sum(subtotals.values())
    extra = tax + tip
    split = {}
    for p in people:
        cid = p["client_id"]
        subtotal = subtotals[cid]
        if total_before_tax > 0:
            split[cid] = round(subtotal + (subtotal / total_before_tax) * extra, 2)
        else:
            split[cid] = 0.0

    grand_total = round(total_before_tax + extra, 2)
    return {
        "subtotals": {k: round(v, 2) for k, v in subtotals.items()},
        "split": split,
        "total": grand_total,
    }


def _load_bill_for_calc(db, bill_id, user_id):
    """Returns (bill_row, people_rows, people_for_calc, items_for_calc, buyers_by_item)."""
    bill = db.execute(
        "SELECT * FROM bills WHERE id = ? AND user_id = ?", (bill_id, user_id)
    ).fetchone()
    if bill is None:
        return None

    people = db.execute(
        "SELECT id, name, code FROM people WHERE bill_id = ?", (bill_id,)
    ).fetchall()
    items = db.execute(
        "SELECT id, name, price FROM items WHERE bill_id = ?", (bill_id,)
    ).fetchall()
    buyer_rows = db.execute(
        """SELECT item_buyers.item_id, item_buyers.person_id
           FROM item_buyers
           JOIN items ON items.id = item_buyers.item_id
           WHERE items.bill_id = ?""",
        (bill_id,),
    ).fetchall()

    buyers_by_item = {}
    for row in buyer_rows:
        buyers_by_item.setdefault(row["item_id"], []).append(row["person_id"])

    people_for_calc = [{"client_id": p["id"], "name": p["name"]} for p in people]
    items_for_calc = [
        {
            "name": it["name"],
            "price": it["price"],
            "buyer_ids": buyers_by_item.get(it["id"], []),
        }
        for it in items
    ]
    return bill, people, items, people_for_calc, items_for_calc, buyers_by_item


def _delete_bill_rows(db, bill_id):
    db.execute(
        """DELETE FROM item_buyers WHERE item_id IN
           (SELECT id FROM items WHERE bill_id = ?)""",
        (bill_id,),
    )
    db.execute("DELETE FROM items WHERE bill_id = ?", (bill_id,))
    db.execute("DELETE FROM people WHERE bill_id = ?", (bill_id,))


def _save_bill_contents(db, bill_id, people, items):
    client_id_to_db_id = {}
    for p in people:
        person_cur = db.execute(
            "INSERT INTO people (bill_id, name, code) VALUES (?, ?, ?)",
            (bill_id, p["name"], p.get("code", p["name"][0].upper())),
        )
        client_id_to_db_id[p["client_id"]] = person_cur.lastrowid

    for item in items:
        item_cur = db.execute(
            "INSERT INTO items (bill_id, name, price) VALUES (?, ?, ?)",
            (bill_id, item["name"], item["price"]),
        )
        item_id = item_cur.lastrowid
        for client_pid in item.get("buyer_ids", []):
            db_pid = client_id_to_db_id.get(client_pid)
            if db_pid is not None:
                db.execute(
                    "INSERT INTO item_buyers (item_id, person_id) VALUES (?, ?)",
                    (item_id, db_pid),
                )


@bp.before_request
def require_login():
    if request.endpoint in PUBLIC_ENDPOINTS:
        return None
    if not session.get("user_id"):
        return redirect(url_for("billsplit.login", next=request.path))
    return None


@bp.context_processor
def inject_username():
    return {"current_username": session.get("username")}


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    confirm = request.form.get("confirm") or ""

    if not username or not password:
        return render_template(
            "register.html", error="Username and password are required."
        )
    if password != confirm:
        return render_template("register.html", error="Passwords don't match.")

    db = get_db()
    existing = db.execute(
        "SELECT id FROM users WHERE username = ?", (username,)
    ).fetchone()
    if existing:
        return render_template(
            "register.html", error="That username is already taken."
        )

    cur = db.execute(
        "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
        (username, generate_password_hash(password), datetime.utcnow().isoformat()),
    )
    db.commit()
    session["user_id"] = cur.lastrowid
    session["username"] = username
    return redirect(url_for("billsplit.bills_list"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html", next=request.args.get("next", ""))

    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    next_url = request.form.get("next") or url_for("billsplit.bills_list")

    db = get_db()
    user = db.execute(
        "SELECT * FROM users WHERE username = ?", (username,)
    ).fetchone()
    if user is None or not check_password_hash(user["password_hash"], password):
        return render_template(
            "login.html", error="Invalid username or password.", next=next_url
        )

    session["user_id"] = user["id"]
    session["username"] = user["username"]
    return redirect(next_url)


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("billsplit.login"))


@bp.route("/new")
def index():
    db = get_db()
    last_bill = db.execute(
        "SELECT id FROM bills WHERE user_id = ? ORDER BY created_at DESC LIMIT 1",
        (session["user_id"],),
    ).fetchone()
    last_bill_people = []
    if last_bill:
        rows = db.execute(
            "SELECT name FROM people WHERE bill_id = ?", (last_bill["id"],)
        ).fetchall()
        last_bill_people = [r["name"] for r in rows]
    return render_template("index.html", last_bill_people=last_bill_people)


@bp.route("/bills/<int:bill_id>/edit")
def edit_bill(bill_id):
    db = get_db()
    loaded = _load_bill_for_calc(db, bill_id, session["user_id"])
    if loaded is None:
        abort(404)
    bill, people, items, _, _, buyers_by_item = loaded

    initial_state = {
        "bill_id": bill["id"],
        "name": bill["name"],
        "store": bill["store"],
        "tax": bill["tax"],
        "tip": bill["tip"],
        "people": [
            {"client_id": p["id"], "name": p["name"], "code": p["code"]}
            for p in people
        ],
        "items": [
            {
                "client_id": it["id"],
                "name": it["name"],
                "price": it["price"],
                "buyer_ids": buyers_by_item.get(it["id"], []),
            }
            for it in items
        ],
    }
    return render_template(
        "index.html", last_bill_people=[], initial_state=initial_state
    )


@bp.route("/")
@bp.route("/bills")
def bills_list():
    db = get_db()
    rows = db.execute(
        "SELECT id, name, store, total, created_at FROM bills WHERE user_id = ? ORDER BY created_at DESC",
        (session["user_id"],),
    ).fetchall()
    return render_template("history.html", bills=rows)


@bp.route("/bills/<int:bill_id>")
def bill_detail(bill_id):
    db = get_db()
    loaded = _load_bill_for_calc(db, bill_id, session["user_id"])
    if loaded is None:
        abort(404)
    bill, people, items, people_for_calc, items_for_calc, buyers_by_item = loaded

    summary = compute_summary(people_for_calc, items_for_calc, bill["tax"], bill["tip"])

    items_view = []
    person_by_id = {p["id"]: p["name"] for p in people}
    for it in items:
        buyer_names = [person_by_id[pid] for pid in buyers_by_item.get(it["id"], [])]
        items_view.append(
            {"name": it["name"], "price": it["price"], "buyers": buyer_names}
        )

    people_view = [
        {"name": p["name"], "code": p["code"], "split": summary["split"][p["id"]]}
        for p in people
    ]

    return render_template(
        "bill.html",
        bill=bill,
        people=people_view,
        items=items_view,
        total=summary["total"],
    )


@bp.route("/bills/<int:bill_id>", methods=["DELETE"])
def delete_bill(bill_id):
    db = get_db()
    bill = db.execute(
        "SELECT id FROM bills WHERE id = ? AND user_id = ?",
        (bill_id, session["user_id"]),
    ).fetchone()
    if bill is None:
        abort(404)
    _delete_bill_rows(db, bill_id)
    db.execute("DELETE FROM bills WHERE id = ?", (bill_id,))
    db.commit()
    return jsonify({"ok": True})


def _bill_payload_from_request():
    data = request.get_json()
    name = (data.get("name") or "").strip()
    store = (data.get("store") or "").strip()
    tax = float(data.get("tax") or 0)
    tip = float(data.get("tip") or 0)
    people = data.get("people") or []
    items = data.get("items") or []
    return data, name, store, tax, tip, people, items


@bp.route("/api/bills", methods=["POST"])
def create_bill():
    _, name, store, tax, tip, people, items = _bill_payload_from_request()

    if not name or not store:
        return jsonify({"error": "Bill name and store are required"}), 400
    if not people:
        return jsonify({"error": "At least one person is required"}), 400

    summary = compute_summary(people, items, tax, tip)

    db = get_db()
    cur = db.execute(
        "INSERT INTO bills (name, store, tax, tip, total, created_at, user_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            name,
            store,
            tax,
            tip,
            summary["total"],
            datetime.utcnow().isoformat(),
            session["user_id"],
        ),
    )
    bill_id = cur.lastrowid
    _save_bill_contents(db, bill_id, people, items)

    db.commit()
    return jsonify({"id": bill_id}), 201


@bp.route("/api/bills/<int:bill_id>", methods=["PUT"])
def update_bill(bill_id):
    db = get_db()
    existing = db.execute(
        "SELECT id FROM bills WHERE id = ? AND user_id = ?",
        (bill_id, session["user_id"]),
    ).fetchone()
    if existing is None:
        abort(404)

    _, name, store, tax, tip, people, items = _bill_payload_from_request()

    if not name or not store:
        return jsonify({"error": "Bill name and store are required"}), 400
    if not people:
        return jsonify({"error": "At least one person is required"}), 400

    summary = compute_summary(people, items, tax, tip)

    db.execute(
        "UPDATE bills SET name = ?, store = ?, tax = ?, tip = ?, total = ? WHERE id = ?",
        (name, store, tax, tip, summary["total"], bill_id),
    )
    _delete_bill_rows(db, bill_id)
    _save_bill_contents(db, bill_id, people, items)

    db.commit()
    return jsonify({"id": bill_id})


@bp.route("/api/groups", methods=["GET"])
def list_groups():
    db = get_db()
    groups = db.execute(
        "SELECT id, name FROM groups WHERE user_id = ? ORDER BY name",
        (session["user_id"],),
    ).fetchall()
    result = []
    for grp in groups:
        members = db.execute(
            "SELECT name FROM group_members WHERE group_id = ?", (grp["id"],)
        ).fetchall()
        result.append(
            {"id": grp["id"], "name": grp["name"], "people": [m["name"] for m in members]}
        )
    return jsonify(result)


@bp.route("/api/groups", methods=["POST"])
def create_group():
    data = request.get_json()
    name = (data.get("name") or "").strip()
    people = data.get("people") or []
    if not name:
        return jsonify({"error": "Group name is required"}), 400
    if not people:
        return jsonify({"error": "At least one person is required"}), 400

    db = get_db()
    existing = db.execute(
        "SELECT id FROM groups WHERE name = ? AND user_id = ?",
        (name, session["user_id"]),
    ).fetchone()
    if existing:
        return jsonify({"error": "A group with that name already exists"}), 400

    cur = db.execute(
        "INSERT INTO groups (name, created_at, user_id) VALUES (?, ?, ?)",
        (name, datetime.utcnow().isoformat(), session["user_id"]),
    )
    group_id = cur.lastrowid
    for person_name in people:
        db.execute(
            "INSERT INTO group_members (group_id, name) VALUES (?, ?)",
            (group_id, person_name),
        )
    db.commit()
    return jsonify({"id": group_id}), 201


@bp.route("/api/groups/<int:group_id>", methods=["DELETE"])
def delete_group(group_id):
    db = get_db()
    existing = db.execute(
        "SELECT id FROM groups WHERE id = ? AND user_id = ?",
        (group_id, session["user_id"]),
    ).fetchone()
    if existing is None:
        abort(404)
    db.execute("DELETE FROM group_members WHERE group_id = ?", (group_id,))
    db.execute("DELETE FROM groups WHERE id = ?", (group_id,))
    db.commit()
    return jsonify({"ok": True})


@bp.route("/analytics")
def analytics():
    db = get_db()
    bills = db.execute(
        "SELECT * FROM bills WHERE user_id = ? ORDER BY created_at",
        (session["user_id"],),
    ).fetchall()

    total_spent = 0.0
    spend_by_store = {}
    spend_by_month = {}
    spend_by_person = {}

    for bill in bills:
        total_spent += bill["total"]
        spend_by_store[bill["store"]] = spend_by_store.get(bill["store"], 0) + bill["total"]
        month = bill["created_at"][:7]
        spend_by_month[month] = spend_by_month.get(month, 0) + bill["total"]

        loaded = _load_bill_for_calc(db, bill["id"], session["user_id"])
        if loaded is None:
            continue
        _, people, _, people_for_calc, items_for_calc, _ = loaded
        summary = compute_summary(people_for_calc, items_for_calc, bill["tax"], bill["tip"])
        for p in people:
            spend_by_person[p["name"]] = (
                spend_by_person.get(p["name"], 0) + summary["split"][p["id"]]
            )

    def to_bars(d):
        items_sorted = sorted(d.items(), key=lambda kv: kv[1], reverse=True)
        max_val = max((v for _, v in items_sorted), default=0)
        return [
            {
                "label": k,
                "value": round(v, 2),
                "pct": round((v / max_val) * 100, 1) if max_val else 0,
            }
            for k, v in items_sorted
        ]

    return render_template(
        "analytics.html",
        total_bills=len(bills),
        total_spent=round(total_spent, 2),
        spend_by_store=to_bars(spend_by_store),
        spend_by_month=to_bars(spend_by_month),
        spend_by_person=to_bars(spend_by_person),
    )


app.register_blueprint(bp)
init_db()


if __name__ == "__main__":
    app.run(debug=True)
