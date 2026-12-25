"""Inventory & Stock Alert System - Flask + SQLite."""
import os
import sqlite3

from flask import Flask, redirect, request
from markupsafe import escape

app = Flask(__name__)
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "inventory.db")


def query(sql, args=()):
    con = sqlite3.connect(DB)
    rows = con.execute(sql, args).fetchall()
    con.commit()
    con.close()
    return rows


query("""CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    supplier TEXT NOT NULL,
    reorder_level INTEGER NOT NULL)""")
query("""CREATE TABLE IF NOT EXISTS moves (
    id INTEGER PRIMARY KEY,
    item_id INTEGER REFERENCES items(id),
    qty INTEGER NOT NULL,
    moved_at TEXT DEFAULT CURRENT_TIMESTAMP)""")

# Current stock = sum of all stock movements (in is +, out is -)
STOCK_SQL = """
    SELECT i.id, i.name, i.supplier, i.reorder_level,
           COALESCE(SUM(m.qty), 0) AS stock
    FROM items i LEFT JOIN moves m ON m.item_id = i.id
    GROUP BY i.id"""


def page(body):
    root = request.script_root  # '/inventory' when mounted
    return ("<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<p><a href='{root}/'>Stock</a> | <a href='{root}/report'>Report</a></p>"
            + body)


@app.route("/")
def home():
    root = request.script_root
    q = request.args.get("q", "")
    html = "<h2>Inventory</h2>"
    html += f"<p style='color:red'>{escape(request.args.get('error', ''))}</p>"
    html += (f"<form><input name='q' value='{escape(q)}' placeholder='Item or supplier'> "
             "<button>Search</button></form>")
    html += f"""<h3>New Item</h3><form method='post' action='{root}/add'>
    <p><input name='name' placeholder='Item name' required></p>
    <p><input name='supplier' placeholder='Supplier' required></p>
    <p><input name='level' type='number' min='0' placeholder='Low stock level' required></p>
    <button>Add Item</button></form><h3>Stock</h3>"""
    rows = query(f"SELECT * FROM ({STOCK_SQL}) WHERE name LIKE ? OR supplier LIKE ?",
                 (f"%{q}%", f"%{q}%"))
    for iid, name, supplier, level, stock in rows:
        alert = " <b style='color:red'>LOW STOCK</b>" if stock <= level else ""
        html += f"<p>{escape(name)} | {escape(supplier)} | Qty {stock}{alert}</p>"
        html += (f"<form method='post' action='{root}/move/{iid}'>"
                 "<input name='qty' type='number' min='1' placeholder='Qty' required> "
                 "<button name='kind' value='in'>Stock In</button> "
                 "<button name='kind' value='out'>Stock Out</button></form>")
    return page(html)


@app.route("/add", methods=["POST"])
def add():
    f = request.form
    query("INSERT INTO items (name, supplier, reorder_level) VALUES (?, ?, ?)",
          (f["name"].strip(), f["supplier"].strip(), int(f["level"])))
    return redirect(request.script_root + "/")


@app.route("/move/<int:iid>", methods=["POST"])
def move(iid):
    root = request.script_root
    qty = int(request.form["qty"])
    if qty < 1:
        return redirect(root + "/?error=Quantity must be 1 or more")
    if request.form["kind"] == "out":
        stock = query("SELECT COALESCE(SUM(qty), 0) FROM moves WHERE item_id = ?", (iid,))[0][0]
        if qty > stock:
            return redirect(root + "/?error=Not enough stock")
        qty = -qty
    query("INSERT INTO moves (item_id, qty) VALUES (?, ?)", (iid, qty))
    return redirect(root + "/")


@app.route("/report")
def report():
    html = "<h3>Supplier Report</h3>"
    for supplier, count, total in query(
            f"SELECT supplier, COUNT(*), SUM(stock) FROM ({STOCK_SQL}) GROUP BY supplier"):
        html += f"<p>{escape(supplier)}: {count} item(s), {total} units</p>"
    html += "<h3>Low Stock</h3>"
    for name, stock, level in query(
            f"SELECT name, stock, reorder_level FROM ({STOCK_SQL}) WHERE stock <= reorder_level"):
        html += f"<p>{escape(name)}: {stock} left (level {level})</p>"
    return page(html)
