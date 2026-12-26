import getpass
import os
import re
import secrets
import sqlite3
import uuid
from contextlib import closing
from functools import wraps
from pathlib import Path

from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash

HERE = Path(__file__).resolve().parent
DB = HERE / "db.sqlite"
UPLOADS = HERE / "static" / "uploads"
UPLOADS.mkdir(parents=True, exist_ok=True)

CATEGORIES = ["Women", "Men", "Kids", "Handicraft"]
SIZES = ["S", "M", "L", "XL", "Free Size"]
STATUSES = ["Placed", "Payment Pending", "Shipped", "Delivered", "Cancelled"]
UPI_ID = "yourname@upi"   # ithe tumcha UPI ID taka
ADMIN_EMAIL = "admin@swadesh.local"

app = Flask(__name__)
app.config.update(SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
                  SESSION_COOKIE_SAMESITE="Lax",
                  MAX_CONTENT_LENGTH=4 * 1024 * 1024)
CSRFProtect(app)


def query(sql, args=()):
    with closing(sqlite3.connect(DB)) as con, con:
        con.row_factory = sqlite3.Row
        cur = con.execute(sql, args)
        return cur.fetchall() if cur.description else cur.lastrowid


@app.template_filter("inr")
def inr(value):
    s = str(int(round(value)))
    head, tail = s[:-3], s[-3:]
    head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
    return "₹" + (f"{head},{tail}" if head else tail)


def init_db():
    query("""CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT,
             email TEXT UNIQUE, password_hash TEXT, is_admin INTEGER DEFAULT 0)""")
    query("""CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, name TEXT,
             category TEXT, price REAL, mrp REAL, colour TEXT, sizes TEXT, icon TEXT,
             image TEXT, desc_en TEXT, desc_mr TEXT, sold INTEGER DEFAULT 0,
             festive INTEGER DEFAULT 0, active INTEGER DEFAULT 1)""")
    query("""CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, user_id INTEGER,
             name TEXT, phone TEXT, address TEXT, city TEXT, pincode TEXT,
             payment TEXT, upi_ref TEXT, total REAL, status TEXT,
             created TEXT DEFAULT (datetime('now','localtime')))""")
    query("""CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, order_id INTEGER,
             name TEXT, size TEXT, qty INTEGER, price REAL)""")
    if query("SELECT COUNT(*) AS n FROM products")[0]["n"]:
        return

    clothes = "S,M,L,XL"
    free = "Free Size"
    # name, category, price, mrp, colour, sizes, icon, english, marathi, festive
    seed = [
        ("Paithani Saree", "Women", 4999, 6999, "Purple", free, "🥻",
         "Peacock border Paithani style saree.", "मोराच्या काठाची पैठणी साडी.", 1),
        ("Cotton Kurti", "Women", 699, 999, "Indigo", clothes, "👗",
         "Block printed daily wear kurti.", "रोज वापरायची ब्लॉक प्रिंट कुर्ती.", 0),
        ("Festive Lehenga", "Women", 3499, 4999, "Maroon", clothes, "💃",
         "Lehenga with golden work.", "सोनेरी कामाचा लेहंगा.", 1),
        ("Khun Blouse", "Women", 549, 799, "Green", clothes, "👚",
         "Traditional khun fabric blouse.", "पारंपरिक खण कापडाचा ब्लाउज.", 0),
        ("Bandhani Dupatta", "Women", 449, 699, "Red", free, "🧣",
         "Tie and dye dupatta.", "बांधणी ओढणी.", 1),
        ("Kurta Pajama", "Men", 1299, 1899, "Cream", clothes, "👘",
         "Festive cotton kurta pajama.", "सणासाठी सुती कुर्ता पायजमा.", 1),
        ("Cotton Dhoti Set", "Men", 899, 1299, "White", free, "🕉️",
         "Dhoti with zari border.", "जरी काठाचे धोतर.", 0),
        ("Kids Ethnic Set", "Kids", 799, 1199, "Yellow", "S,M,L", "🧒",
         "Soft cotton ethnic wear for children.", "मुलांसाठी मऊ पारंपरिक पोशाख.", 1),
        ("Warli Painting", "Handicraft", 1199, 1599, "Brown", free, "🖼️",
         "Warli art wall painting.", "वारली कलेचे भिंतीचित्र.", 0),
        ("Brass Diya Set", "Handicraft", 599, 899, "Golden", free, "🪔",
         "Set of brass diyas.", "पितळी दिव्यांचा संच.", 1),
        ("Bamboo Basket", "Handicraft", 399, 549, "Natural", free, "🧺",
         "Hand woven bamboo basket.", "हाताने विणलेली बांबूची टोपली.", 0),
        ("Terracotta Pot", "Handicraft", 349, 499, "Terracotta", free, "🏺",
         "Decorative clay pot.", "सजावटीचे मातीचे भांडे.", 0),
        ("Kolhapuri Chappal", "Handicraft", 999, 1399, "Tan", "S,M,L,XL", "🩴",
         "Leather Kolhapuri chappal.", "कोल्हापुरी चामड्याची चप्पल.", 1),
        ("Wooden Toy Set", "Handicraft", 499, 699, "Multicolour", free, "🪀",
         "Painted wooden toys.", "रंगवलेली लाकडी खेळणी.", 0),
    ]
    for p in seed:
        query("""INSERT INTO products(name, category, price, mrp, colour, sizes, icon,
                 desc_en, desc_mr, festive) VALUES (?,?,?,?,?,?,?,?,?,?)""", p)


def create_admin():
    if query("SELECT 1 FROM users WHERE is_admin=1"):
        return
    print(f"Admin email: {ADMIN_EMAIL}. Password type kartana disat nahi.")
    while True:
        pw = getpass.getpass("New admin password (min 8): ")
        if len(pw) >= 8 and pw == getpass.getpass("Repeat: "):
            break
        print("Chhota ahe kinva match zala nahi.")
    query("INSERT INTO users(name, email, password_hash, is_admin) VALUES (?,?,?,1)",
          ("Admin", ADMIN_EMAIL, generate_password_hash(pw)))


@app.before_request
def load_user():
    rows = query("SELECT * FROM users WHERE id=?", (session.get("uid"),))
    g.user = rows[0] if rows else None


@app.context_processor
def shared():
    return {"categories": CATEGORIES, "cart_count": sum(session.get("cart", {}).values())}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not g.user:
            flash("Aadhi login kara.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not g.user["is_admin"]:
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def get_product(pid):
    rows = query("SELECT * FROM products WHERE id=? AND active=1", (pid,))
    if not rows:
        abort(404)
    return rows[0]


@app.route("/")
def index():
    return render_template(
        "index.html",
        festive=query("SELECT * FROM products WHERE active=1 AND festive=1 LIMIT 8"),
        best=query("SELECT * FROM products WHERE active=1 ORDER BY sold DESC, id LIMIT 8"))


@app.route("/shop")
def shop():
    a = request.args
    where, args = ["active=1"], []
    if a.get("q"):
        where.append("(name LIKE ? OR desc_en LIKE ? OR desc_mr LIKE ?)")
        args += [f"%{a['q']}%"] * 3
    for key in ("category", "colour"):
        if a.get(key):
            where.append(f"{key}=?")
            args.append(a[key])
    if a.get("size"):
        where.append("(',' || sizes || ',') LIKE ?")
        args.append(f"%,{a['size']},%")
    if a.get("max_price", type=float):
        where.append("price<=?")
        args.append(a.get("max_price", type=float))
    order = {"low": "price", "high": "price DESC", "popular": "sold DESC"}.get(a.get("sort"), "id DESC")
    products = query(f"SELECT * FROM products WHERE {' AND '.join(where)} ORDER BY {order}", args)
    colours = [r["colour"] for r in query(
        "SELECT DISTINCT colour FROM products WHERE active=1 ORDER BY colour")]
    return render_template("shop.html", products=products, colours=colours, sizes=SIZES, a=a)


@app.route("/product/<int:pid>")
def product(pid):
    p = get_product(pid)
    related = query("SELECT * FROM products WHERE active=1 AND category=? AND id!=? LIMIT 4",
                    (p["category"], pid))
    return render_template("product.html", p=p, related=related)


@app.post("/cart/add/<int:pid>")
def add_to_cart(pid):
    p = get_product(pid)
    size = request.form.get("size")
    if size not in p["sizes"].split(","):
        flash("Size select kara.", "warning")
        return redirect(url_for("product", pid=pid))
    cart = session.get("cart", {})
    key = f"{pid}|{size}"
    cart[key] = min(cart.get(key, 0) + 1, 10)
    session["cart"] = cart
    if request.form.get("buy"):
        return redirect(url_for("checkout"))
    flash(f"{p['name']} cart madhe add zala.", "success")
    return redirect(url_for("product", pid=pid))


def cart_lines():
    lines = []
    cart = session.get("cart", {})
    for key, qty in list(cart.items()):
        pid, size = key.split("|", 1)
        rows = query("SELECT * FROM products WHERE id=? AND active=1", (pid,))
        if rows:
            lines.append({"key": key, "p": rows[0], "size": size, "qty": qty,
                          "total": rows[0]["price"] * qty})
        else:
            cart.pop(key)
            session.modified = True
    return lines, sum(x["total"] for x in lines)


@app.route("/cart")
def cart():
    lines, total = cart_lines()
    return render_template("cart.html", lines=lines, total=total)


@app.post("/cart/update")
def update_cart():
    cart = session.get("cart", {})
    key = request.form.get("key")
    if key in cart:
        qty = cart[key] + {"plus": 1, "minus": -1, "remove": -99}.get(request.form.get("action"), 0)
        if qty <= 0:
            cart.pop(key)
        else:
            cart[key] = min(qty, 10)
        session["cart"] = cart
    return redirect(url_for("cart"))


@app.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    lines, total = cart_lines()
    if not lines:
        return redirect(url_for("cart"))
    if request.method == "POST":
        f = {k: request.form.get(k, "").strip()
             for k in ("name", "phone", "address", "city", "pincode", "payment", "upi_ref")}
        if not (f["name"] and f["address"] and f["city"]
                and re.fullmatch(r"[6-9]\d{9}", f["phone"])
                and re.fullmatch(r"\d{6}", f["pincode"])
                and f["payment"] in ("COD", "UPI")):
            flash("Sagli mahiti barobar bhara (10 digit mobile, 6 digit pincode).", "danger")
        elif f["payment"] == "UPI" and not re.fullmatch(r"\d{12}", f["upi_ref"]):
            flash("UPI payment cha 12 digit UTR number taka.", "danger")
        else:
            status = "Payment Pending" if f["payment"] == "UPI" else "Placed"
            oid = query("""INSERT INTO orders(user_id, name, phone, address, city, pincode,
                           payment, upi_ref, total, status) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (g.user["id"], f["name"], f["phone"], f["address"], f["city"],
                         f["pincode"], f["payment"], f["upi_ref"], total, status))
            for x in lines:
                query("INSERT INTO items(order_id, name, size, qty, price) VALUES (?,?,?,?,?)",
                      (oid, x["p"]["name"], x["size"], x["qty"], x["p"]["price"]))
                query("UPDATE products SET sold=sold+? WHERE id=?", (x["qty"], x["p"]["id"]))
            session.pop("cart", None)
            flash(f"Dhanyavaad! Order #{oid} milali.", "success")
            return redirect(url_for("orders"))
    return render_template("checkout.html", lines=lines, total=total, upi=UPI_ID)


@app.route("/orders")
@login_required
def orders():
    rows = query("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC", (g.user["id"],))
    items = {o["id"]: query("SELECT * FROM items WHERE order_id=?", (o["id"],)) for o in rows}
    return render_template("orders.html", orders=rows, items=items)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        rows = query("SELECT * FROM users WHERE email=?", (email,))
        if request.form.get("action") == "signup":
            name = request.form.get("name", "").strip()
            if not name or "@" not in email or len(password) < 8:
                flash("Nav, email ani 8+ characters cha password dya.", "danger")
                return redirect(url_for("login"))
            if rows or email == ADMIN_EMAIL:
                flash("Ha email aadhich register aahe.", "danger")
                return redirect(url_for("login"))
            uid = query("INSERT INTO users(name, email, password_hash) VALUES (?,?,?)",
                        (name, email, generate_password_hash(password)))
        elif rows and check_password_hash(rows[0]["password_hash"], password):
            uid = rows[0]["id"]
        else:
            flash("Email kinva password chukicha aahe.", "danger")
            return redirect(url_for("login"))
        cart = session.get("cart", {})
        session.clear()
        session["uid"], session["cart"] = uid, cart
        return redirect(url_for("index"))
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/admin")
@app.route("/admin/edit/<int:pid>")
@admin_required
def admin(pid=None):
    return render_template(
        "admin.html", edit=get_product(pid) if pid else None,
        products=query("SELECT * FROM products WHERE active=1 ORDER BY id DESC"),
        orders=query("SELECT * FROM orders ORDER BY id DESC"), statuses=STATUSES)


@app.post("/admin/save")
@app.post("/admin/save/<int:pid>")
@admin_required
def save_product(pid=None):
    f = request.form
    old = get_product(pid) if pid else None
    name, category = f.get("name", "").strip(), f.get("category")
    colour = f.get("colour", "").strip().title()
    price = f.get("price", type=float)
    mrp = f.get("mrp", type=float)
    sizes = [s for s in f.getlist("sizes") if s in SIZES]
    if not (name and colour and sizes and category in CATEGORIES
            and price and mrp and 0 < price <= mrp < 10000000):
        flash("Mahiti check kara. Price MRP peksha jast nasavi.", "danger")
        return redirect(url_for("admin"))

    image = old["image"] if old else None
    photo = request.files.get("photo")
    if photo and photo.filename:
        ext = Path(photo.filename).suffix.lower()
        if ext not in (".jpg", ".jpeg", ".png", ".webp"):
            flash("Fakta JPG, PNG kinva WEBP photo.", "danger")
            return redirect(url_for("admin"))
        image = uuid.uuid4().hex + ext
        photo.save(UPLOADS / image)

    data = [name, category, price, mrp, colour, ",".join(sizes), f.get("icon", "")[:4] or "🪔",
            image, f.get("desc_en", "").strip(), f.get("desc_mr", "").strip(),
            1 if f.get("festive") else 0]
    cols = "name category price mrp colour sizes icon image desc_en desc_mr festive".split()
    if pid:
        query(f"UPDATE products SET {', '.join(c + '=?' for c in cols)} WHERE id=?", [*data, pid])
    else:
        query(f"INSERT INTO products({', '.join(cols)}) VALUES ({','.join('?' * len(cols))})", data)
    flash("Product save zala.", "success")
    return redirect(url_for("admin"))


@app.post("/admin/delete/<int:pid>")
@admin_required
def delete_product(pid):
    query("UPDATE products SET active=0 WHERE id=?", (pid,))
    flash("Product delete zala.", "success")
    return redirect(url_for("admin"))


@app.post("/admin/order/<int:oid>")
@admin_required
def update_order(oid):
    if request.form.get("status") in STATUSES:
        query("UPDATE orders SET status=? WHERE id=?", (request.form["status"], oid))
    return redirect(url_for("admin"))


init_db()

if __name__ == "__main__":
    create_admin()
    app.run(debug=False)