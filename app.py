"""Trip Companion web application."""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps
from pathlib import Path
from email.message import EmailMessage
from email.utils import parseaddr
import os
import secrets
import smtplib
import sqlite3

from flask import Flask, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = Path(__file__).resolve().parent
STYLES = {
    "Solo": "Keep your schedule flexible and share your itinerary with someone you trust.",
    "Couple": "Leave time for relaxed meals and scenic stops.",
    "Family": "Allow extra breaks and check accessibility for all ages.",
    "Friends": "Agree on a shared budget and plan transport together.",
}
CATEGORIES = ("Transport", "Hotel", "Food", "Tickets", "Shopping", "Fuel", "Other")
BOOKING_TYPES = ("Hotel", "Homestay", "Resort", "Hostel", "Guest house", "Forest / nature lodge")
DISTRICTS = []
for line in (ROOT / "districts.txt").read_text(encoding="utf-8-sig").splitlines():
    name, *places = line.split("|")
    DISTRICTS.append({
        "name": name, "landmark": places[0],
        "places": [(p, f"Explore {p} in {name}. Check current access and opening times before visiting.") for p in places],
        "stays": ["Budget lodge", "Mid-range hotel", "Homestay"],
    })
BY_NAME = {d["name"]: d for d in DISTRICTS}


def create_app(config=None):
    app = Flask(__name__)
    instance = ROOT / "instance"
    instance.mkdir(exist_ok=True)
    keyfile = instance / "session-key"
    if not os.environ.get("TRIP_SECRET_KEY") and not keyfile.exists():
        try:
            with keyfile.open("x", encoding="ascii") as f:
                f.write(secrets.token_hex(32))
        except FileExistsError:
            pass
    app.config.update(
        SECRET_KEY=os.environ.get("TRIP_SECRET_KEY") or keyfile.read_text(encoding="ascii"),
        DATABASE=str(instance / "trips.sqlite3"),
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    if config:
        app.config.update(config)

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
            g.db.execute("PRAGMA busy_timeout = 5000")
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        connection = g.pop("db", None)
        if connection is not None:
            connection.close()

    with app.app_context():
        connection = db()
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            connection.executescript("BEGIN;\n" + (ROOT / "schema.sql").read_text(encoding="utf-8-sig") +
                                     "\nPRAGMA user_version = 1;\nCOMMIT;")
            version = 1
        migrations = sorted((ROOT / "migrations").glob("[0-9][0-9][0-9]_*.sql"))
        for migration in migrations:
            target = int(migration.name[:3])
            if target <= version:
                continue
            if target != version + 1:
                raise RuntimeError("Database migration sequence has a gap")
            connection.executescript("BEGIN;\n" + migration.read_text(encoding="utf-8-sig") +
                                     f"\nPRAGMA user_version = {target};\nCOMMIT;")
            version = target
        if version > 1 + len(migrations):
            raise RuntimeError("Database is newer than this application")

    @app.before_request
    def load_user():
        g.user = None
        if session.get("user_id"):
            g.user = db().execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
            if g.user is None:
                session.clear()

    @app.context_processor
    def common():
        return dict(districts=DISTRICTS, styles=STYLES, current_user=g.user, today=date.today().isoformat())

    def login_required(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if g.user is None:
                flash("Please log in to continue.", "error")
                return redirect(url_for("login"))
            return fn(*args, **kwargs)
        return wrapped

    def field(name, limit=150):
        return request.form.get(name, "").strip()[:limit]

    def valid_date(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None

    def trips_for_user():
        return db().execute("SELECT * FROM trips WHERE user_id=? ORDER BY id DESC", (g.user["id"],)).fetchall()

    @app.route("/")
    def home():
        return render_template("home.html")

    @app.route("/about")
    def about():
        return render_template("about.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            full, username, email = field("full_name"), field("username", 50), field("email", 254).lower()
            password, district, style = request.form.get("password", ""), field("district"), field("travel_style")
            if not full or len(username) < 3 or "@" not in email or len(password) < 6 or district not in (*BY_NAME, "") or style not in STYLES:
                flash("Please check your registration details.", "error")
            else:
                try:
                    with db():
                        db().execute("INSERT INTO users(full_name,username,email,password_hash,district,travel_style) VALUES(?,?,?,?,?,?)",
                                     (full, username, email, generate_password_hash(password), district, style))
                    flash("Account created. Please log in.", "success")
                    return redirect(url_for("login"))
                except sqlite3.IntegrityError:
                    flash("That username or email is already registered.", "error")
        return render_template("register.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            user = db().execute("SELECT * FROM users WHERE email=?", (field("email", 254).lower(),)).fetchone()
            if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
                session.clear()
                session["user_id"] = user["id"]
                return redirect(url_for("dashboard"))
            flash("Email or password is incorrect.", "error")
        return render_template("login.html")

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("home"))

    @app.route("/profile", methods=["GET", "POST"])
    @login_required
    def profile():
        if request.method == "POST":
            full, email = field("full_name"), field("email", 254).lower()
            district, style = field("district"), field("travel_style")
            if not full or "@" not in email or district not in (*BY_NAME, "") or style not in STYLES:
                flash("Please check your profile details.", "error")
            else:
                try:
                    with db():
                        db().execute("UPDATE users SET full_name=?,email=?,phone=?,district=?,travel_style=? WHERE id=?",
                                     (full, email, field("phone", 40), district, style, g.user["id"]))
                    flash("Profile saved.", "success")
                    return redirect(url_for("profile"))
                except sqlite3.IntegrityError:
                    flash("That email is already in use.", "error")
        return render_template("profile.html", user=g.user)

    @app.route("/explore")
    def explorer():
        q = request.args.get("q", "").strip()
        found = [d for d in DISTRICTS if q.casefold() in str(d).casefold()]
        return render_template("explorer.html", found=found, q=q)

    @app.route("/hotels")
    def hotels():
        district = request.args.get("district", "")
        properties = [
            dict(district=d["name"], name=f'{d["name"]} {kind}', type=kind,
                 description=f"An illustrative {kind.lower()} option for planning a stay in {d['name']}.")
            for d in DISTRICTS if not district or d["name"] == district
            for kind in ("Budget hotel", "Homestay", "Family resort")
        ]
        return render_template("hotels.html", properties=properties, filter_district=district)

    @app.route("/planner", methods=["GET", "POST"])
    @login_required
    def planner():
        selected, duration, chosen_style, itinerary = None, 1, g.user["travel_style"], []
        if request.method == "GET" and request.args.get("trip", type=int):
            trip = db().execute("SELECT * FROM trips WHERE id=? AND user_id=?",
                                (request.args.get("trip", type=int), g.user["id"])).fetchone()
            if trip and trip["district"] in BY_NAME:
                selected, duration, chosen_style = BY_NAME[trip["district"]], trip["duration"], trip["travel_style"]
                places = selected["places"]
                itinerary = [dict(day=i+1, places=[places[i]] if i < len(places) else [])
                             for i in range(duration)]
        if request.method == "POST":
            selected = BY_NAME.get(field("district"))
            chosen_style = field("travel_style")
            try:
                duration = int(field("duration"))
            except ValueError:
                duration = 0
            start, end = field("start_date"), field("end_date")
            a, b = valid_date(start), valid_date(end)
            if not selected or chosen_style not in STYLES or not 1 <= duration <= 14 or (start and not a) or (end and not b) or (end and not start) or (a and b and (b-a).days + 1 != duration):
                flash("Check the destination, duration and dates. Dates should match the number of days.", "error")
                selected = None
                duration = 1
            else:
                if a and not b:
                    try:
                        end = (a + timedelta(days=duration-1)).isoformat()
                    except OverflowError:
                        flash("The trip dates exceed the supported range.", "error")
                        return render_template("planner.html", selected=None, duration=1,
                                               chosen_style=chosen_style, itinerary=[])
                with db():
                    cursor = db().execute("INSERT INTO trips(user_id,district,duration,travel_style,start_date,end_date,notes) VALUES(?,?,?,?,?,?,?)",
                                          (g.user["id"], selected["name"], duration, chosen_style, start, end, field("notes", 2000)))
                flash("Trip saved to your history.", "success")
                return redirect(url_for("planner", trip=cursor.lastrowid))
        return render_template("planner.html", selected=selected, duration=duration, chosen_style=chosen_style, itinerary=itinerary)

    @app.route("/history")
    @login_required
    def history():
        return render_template("history.html", trips=trips_for_user())

    @app.route("/dashboard")
    @login_required
    def dashboard():
        total = db().execute("SELECT COALESCE(SUM(amount_paise),0) FROM expenses WHERE user_id=?", (g.user["id"],)).fetchone()[0]
        count = db().execute("SELECT COUNT(*) FROM bookings WHERE user_id=?", (g.user["id"],)).fetchone()[0]
        return render_template("dashboard.html", trips=trips_for_user(), expense_total=total/100, booking_count=count)

    @app.route("/expenses", methods=["GET", "POST"])
    @login_required
    def expenses():
        if request.method == "POST":
            title, category, when = field("title"), field("category"), field("expense_date")
            participants_text = field("participants", 1200)
            payer = field("payer", 60) or g.user["full_name"]
            participants = [name.strip() for name in participants_text.split(",")] if participants_text else []
            valid_sharing = (
                not participants or (
                    2 <= len(participants) <= 20
                    and all(0 < len(name) <= 60 for name in participants)
                    and len({name.casefold() for name in participants}) == len(participants)
                    and payer.casefold() in {name.casefold() for name in participants}
                )
            )
            try:
                amount = Decimal(field("amount"))
                paise = int(amount * 100) if amount.is_finite() and 0 < amount <= 100000000 and amount == amount.quantize(Decimal(".01")) else 0
            except (InvalidOperation, ValueError, OverflowError):
                paise = 0
            if not valid_sharing:
                flash("Enter 2–20 unique participant names, including the payer.", "error")
            elif not title or not paise or category not in CATEGORIES or not valid_date(when):
                flash("Enter a valid expense, amount, date and category.", "error")
            else:
                with db():
                    cursor = db().execute("INSERT INTO expenses(user_id,title,amount_paise,category,expense_date) VALUES(?,?,?,?,?)",
                                          (g.user["id"], title, paise, category, when))
                    if participants:
                        base, remainder = divmod(paise, len(participants))
                        db().executemany(
                            "INSERT INTO expense_shares(expense_id,participant,share_paise,paid_paise) VALUES(?,?,?,?)",
                            [(cursor.lastrowid, name, base + (i < remainder),
                              paise if name.casefold() == payer.casefold() else 0)
                             for i, name in enumerate(participants)],
                        )
                flash("Expense saved.", "success")
                return redirect(url_for("expenses"))
        rows = db().execute("SELECT *, amount_paise / 100.0 AS amount FROM expenses WHERE user_id=? ORDER BY expense_date DESC,id DESC", (g.user["id"],)).fetchall()
        shares = db().execute(
            "SELECT s.* FROM expense_shares s JOIN expenses e ON e.id=s.expense_id WHERE e.user_id=? ORDER BY s.id",
            (g.user["id"],),
        ).fetchall()
        balances, shared_expenses = {}, {}
        for share in shares:
            key = share["participant"].casefold()
            entry = balances.setdefault(key, {"name": share["participant"], "balance": 0})
            entry["balance"] += share["paid_paise"] - share["share_paise"]
            shared_expenses[share["expense_id"]] = True
        return render_template("expenses.html", expenses=rows, total=sum(r["amount_paise"] for r in rows)/100,
                               balances=list(balances.values()), shared_expenses=shared_expenses)

    @app.post("/expenses/<int:expense_id>/delete")
    @login_required
    def delete_expense(expense_id):
        with db():
            db().execute("DELETE FROM expenses WHERE id=? AND user_id=?", (expense_id, g.user["id"]))
        flash("Expense removed if it existed.", "success")
        return redirect(url_for("expenses"))

    @app.route("/booking", methods=["GET", "POST"])
    @login_required
    def booking():
        if request.method == "POST":
            district, name, kind = field("district"), field("property_name"), field("booking_type")
            start, end = field("check_in"), field("check_out")
            a, b = valid_date(start), valid_date(end)
            try:
                guests = int(field("guests"))
            except ValueError:
                guests = 0
            if district not in BY_NAME or not name or kind not in BOOKING_TYPES or not a or not b or a < date.today() or b <= a or not 1 <= guests <= 30:
                flash("Check the stay details, dates and guest count.", "error")
            else:
                with db():
                    db().execute("INSERT INTO bookings(user_id,property_name,district,booking_type,check_in,check_out,guests) VALUES(?,?,?,?,?,?,?)",
                                 (g.user["id"], name, district, kind, start, end, guests))
                flash("Demo booking request saved. No reservation has been made.", "success")
                return redirect(url_for("my_bookings"))
        return render_template("booking.html")

    @app.route("/bookings")
    @login_required
    def my_bookings():
        rows = db().execute("SELECT * FROM bookings WHERE user_id=? ORDER BY id DESC", (g.user["id"],)).fetchall()
        return render_template("my_bookings.html", bookings=rows)

    @app.post("/send-email")
    def send_email():
        """Optional compatibility endpoint for the original contact form backend."""
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return {"success": False, "message": "Invalid request."}, 400
        name, email, message = (str(data.get(k, "")).strip() for k in ("name", "email", "message"))
        if not name or not message or len(name) > 150 or len(message) > 5000 or len(email) > 254 or parseaddr(email)[1] != email or "@" not in email:
            return {"success": False, "message": "All fields and a valid email are required."}, 400
        host, sender, password = (os.environ.get(k) for k in ("SMTP_HOST", "EMAIL_USER", "EMAIL_PASS"))
        if not all((host, sender, password)):
            return {"success": False, "message": "Email is not configured."}, 503
        mail = EmailMessage()
        try:
            mail["From"] = sender
            mail["To"] = sender
            mail["Reply-To"] = email
            mail["Subject"] = "New Website Message"
            mail.set_content(f"Name: {name}\nEmail: {email}\nMessage: {message}")
            with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", "587")), timeout=15) as smtp:
                smtp.starttls()
                smtp.login(sender, password)
                smtp.send_message(mail)
        except (OSError, ValueError, smtplib.SMTPException):
            return {"success": False, "message": "Email could not be sent."}, 502
        return {"success": True, "message": "Email sent successfully."}

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("404.html"), 404

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")))
