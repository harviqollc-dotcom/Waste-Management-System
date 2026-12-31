import sqlite3
import csv
import io
import os
from datetime import datetime, date
from functools import wraps
from flask import Flask, request, redirect, url_for, session, flash, render_template_string, make_response
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-before-deployment")
DB_NAME = os.path.join(os.path.dirname(__file__), "waste_management.db")
STATUSES = ["Pending", "In Progress", "Completed", "Cancelled"]
WASTE_TYPES = ["Organic", "Plastic", "Paper", "Glass", "Metal", "Electronic Waste", "Construction Waste", "General Waste", "Other"]


def get_db():
    db = sqlite3.connect(DB_NAME)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize_database():
    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'Staff'
        );
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            email TEXT,
            address TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS teams (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            team_name TEXT UNIQUE NOT NULL,
            leader TEXT,
            phone TEXT,
            vehicle_registration TEXT,
            active INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            waste_type TEXT NOT NULL,
            quantity REAL NOT NULL,
            unit TEXT NOT NULL,
            collection_date TEXT NOT NULL,
            address TEXT NOT NULL,
            notes TEXT,
            status TEXT DEFAULT 'Pending',
            team_id INTEGER,
            created_at TEXT NOT NULL,
            completed_at TEXT,
            FOREIGN KEY(customer_id) REFERENCES customers(id),
            FOREIGN KEY(team_id) REFERENCES teams(id)
        );
        CREATE TABLE IF NOT EXISTS waste_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id INTEGER NOT NULL,
            waste_type TEXT NOT NULL,
            collected_quantity REAL NOT NULL,
            recycled_quantity REAL DEFAULT 0,
            disposed_quantity REAL DEFAULT 0,
            disposal_method TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            notes TEXT,
            FOREIGN KEY(request_id) REFERENCES requests(id)
        );
        """)
        if not db.execute("SELECT id FROM users WHERE username=?", ("admin",)).fetchone():
            db.execute("INSERT INTO users(username,password,role) VALUES(?,?,?)",
                       ("admin", generate_password_hash("Admin@123"), "Admin"))
        if db.execute("SELECT COUNT(*) FROM teams").fetchone()[0] == 0:
            db.executemany("INSERT INTO teams(team_name,leader,phone) VALUES(?,?,?)", [
                ("Collection Team A", "Team Leader A", ""),
                ("Collection Team B", "Team Leader B", ""),
                ("Recycling Team", "Recycling Supervisor", "")])


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        if session.get("role") != "Admin":
            flash("Administrator permission is required.")
            return redirect(url_for("dashboard"))
        return view(*args, **kwargs)
    return wrapper


BASE = """<!doctype html><html><head><title>Waste Management System</title><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
*{box-sizing:border-box}body{margin:0;font-family:Arial,sans-serif;background:#f2f6f3;color:#25372d}header{background:#173b35;color:white;padding:20px 30px;display:flex;justify-content:space-between;align-items:center}header h2{margin:0}.layout{display:flex;min-height:calc(100vh - 65px)}aside{width:220px;background:#204d3e;padding:20px 12px;flex-shrink:0}aside a{display:block;padding:12px;color:white;text-decoration:none;border-radius:5px;margin-bottom:5px}aside a:hover{background:#34765a}main{flex:1;padding:25px;min-width:0}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:15px;margin-bottom:25px}.card,.panel{background:white;padding:20px;border-radius:9px;box-shadow:0 2px 8px #0000000a}.card h3{margin:0;color:#68766d;font-size:14px}.card strong{display:block;font-size:29px;color:#1c6747;margin-top:12px}.panel{margin-bottom:20px}input,select,textarea{width:100%;padding:10px;margin-top:6px;border:1px solid #ccd8d0;border-radius:5px}label{font-weight:bold;font-size:13px}button,.btn{background:#218653;color:white;padding:10px 15px;border:0;border-radius:5px;cursor:pointer;text-decoration:none;display:inline-block}button:hover,.btn:hover{background:#176b41}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:15px}table{width:100%;border-collapse:collapse;margin-top:12px}th,td{padding:11px;border-bottom:1px solid #e6ece7;text-align:left;font-size:13px}th{background:#edf4ef}.flash{background:#fff0c8;padding:12px;border-radius:5px;margin-bottom:15px}@media(max-width:750px){.layout{display:block}aside{width:100%;display:flex;flex-wrap:wrap}aside a{font-size:12px;padding:9px}main{padding:15px}header{padding:15px}.panel{overflow-x:auto}}
</style></head><body><header><h2>♻ Waste Management System</h2><span>{{ session.get('username','') }} {% if session.get('user_id') %}| {{ session.get('role') }} | <a style="color:white" href="{{ url_for('logout') }}">Logout</a>{% endif %}</span></header>
{% if session.get('user_id') %}<div class="layout"><aside><a href="{{ url_for('dashboard') }}">Dashboard</a><a href="{{ url_for('customers') }}">Customers</a><a href="{{ url_for('new_customer') }}">Add Customer</a><a href="{{ url_for('requests') }}">Collection Requests</a><a href="{{ url_for('new_request') }}">New Collection</a><a href="{{ url_for('teams') }}">Collection Teams</a><a href="{{ url_for('waste_records') }}">Waste Records</a><a href="{{ url_for('reports') }}">Reports</a>{% if session.get('role')=='Admin' %}<a href="{{ url_for('users') }}">User Management</a>{% endif %}</aside><main>{% with messages=get_flashed_messages() %}{% for message in messages %}<div class="flash">{{ message }}</div>{% endfor %}{% endwith %}{{ content|safe }}</main></div>{% else %}<main>{% with messages=get_flashed_messages() %}{% for message in messages %}<div class="flash">{{ message }}</div>{% endfor %}{% endwith %}{{ content|safe }}</main>{% endif %}</body></html>"""


def render_page(content, **kwargs):
    return render_template_string(BASE, content=render_template_string(content, **kwargs))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        with get_db() as db:
            user = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if user and check_password_hash(user["password"], password):
            session.clear()
            session.update(user_id=user["id"], username=user["username"], role=user["role"])
            return redirect(url_for("dashboard"))
        flash("Incorrect username or password.")
    return render_page("""<div class="panel" style="max-width:420px;margin:50px auto"><h2>System Login</h2><form method="post"><label>Username</label><input name="username" required><br><br><label>Password</label><input type="password" name="password" required><br><br><button>Login</button></form><p>Initial administrator: admin</p><p>Initial password: Admin@123</p><small>Change this password before deployment.</small></div>""")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have logged out.")
    return redirect(url_for("login"))


@app.route("/")
@app.route("/dashboard")
@login_required
def dashboard():
    with get_db() as db:
        customers = db.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        total_requests = db.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
        pending = db.execute("SELECT COUNT(*) FROM requests WHERE status='Pending'").fetchone()[0]
        progress = db.execute("SELECT COUNT(*) FROM requests WHERE status='In Progress'").fetchone()[0]
        completed = db.execute("SELECT COUNT(*) FROM requests WHERE status='Completed'").fetchone()[0]
        teams_count = db.execute("SELECT COUNT(*) FROM teams WHERE active=1").fetchone()[0]
        collected = db.execute("SELECT COALESCE(SUM(collected_quantity),0) FROM waste_records").fetchone()[0]
        recycled = db.execute("SELECT COALESCE(SUM(recycled_quantity),0) FROM waste_records").fetchone()[0]
        recent = db.execute("SELECT r.*,c.name AS customer_name FROM requests r JOIN customers c ON c.id=r.customer_id ORDER BY r.id DESC LIMIT 8").fetchall()
        categories = db.execute("SELECT waste_type,SUM(collected_quantity) AS quantity FROM waste_records GROUP BY waste_type").fetchall()
    return render_page("""<h2>Dashboard Overview</h2><div class="cards"><div class="card"><h3>Total Customers</h3><strong>{{ customers }}</strong></div><div class="card"><h3>Total Requests</h3><strong>{{ total_requests }}</strong></div><div class="card"><h3>Pending</h3><strong>{{ pending }}</strong></div><div class="card"><h3>In Progress</h3><strong>{{ progress }}</strong></div><div class="card"><h3>Completed</h3><strong>{{ completed }}</strong></div><div class="card"><h3>Active Teams</h3><strong>{{ teams_count }}</strong></div><div class="card"><h3>Collected (kg)</h3><strong>{{ '%.2f'|format(collected) }}</strong></div><div class="card"><h3>Recycled (kg)</h3><strong>{{ '%.2f'|format(recycled) }}</strong></div></div><div class="panel"><h3>Waste Collection by Category</h3><canvas id="wasteChart" height="100"></canvas></div><div class="panel"><h3>Recent Collection Requests</h3><table><tr><th>ID</th><th>Customer</th><th>Waste</th><th>Quantity</th><th>Date</th><th>Status</th></tr>{% for r in recent %}<tr><td>{{r.id}}</td><td>{{r.customer_name}}</td><td>{{r.waste_type}}</td><td>{{r.quantity}} {{r.unit}}</td><td>{{r.collection_date}}</td><td>{{r.status}}</td></tr>{% endfor %}</table></div><script>new Chart(document.getElementById('wasteChart'),{type:'bar',data:{labels:{{labels|tojson}},datasets:[{label:'Waste collected (kg)',data:{{quantities|tojson}}}]},options:{responsive:true,scales:{y:{beginAtZero:true}}}});</script>""", customers=customers,total_requests=total_requests,pending=pending,progress=progress,completed=completed,teams_count=teams_count,collected=collected,recycled=recycled,recent=recent,labels=[r['waste_type'] for r in categories],quantities=[r['quantity'] for r in categories])


@app.route("/customers")
@login_required
def customers():
    search = request.args.get("search", "").strip()
    with get_db() as db:
        rows = db.execute("SELECT * FROM customers WHERE name LIKE ? OR phone LIKE ? OR address LIKE ? ORDER BY id DESC", (f"%{search}%",)*3).fetchall()
    return render_page("""<div class="panel"><h2>Customer Management</h2><form method="get"><input name="search" placeholder="Search customers" value="{{search}}"><button>Search</button><a class="btn" href="{{url_for('customers')}}">Clear</a></form><br><a class="btn" href="{{url_for('new_customer')}}">Add New Customer</a><table><tr><th>ID</th><th>Name</th><th>Phone</th><th>Email</th><th>Address</th></tr>{% for c in rows %}<tr><td>{{c.id}}</td><td>{{c.name}}</td><td>{{c.phone}}</td><td>{{c.email or '-'}}</td><td>{{c.address}}</td></tr>{% endfor %}</table></div>""", rows=rows,search=search)


@app.route("/customers/new", methods=["GET", "POST"])
@login_required
def new_customer():
    if request.method == "POST":
        values = [request.form.get(k, "").strip() for k in ["name", "phone", "email", "address"]]
        if not values[0] or not values[1] or not values[3]:
            flash("Name, phone and address are required.")
            return redirect(url_for("new_customer"))
        with get_db() as db:
            db.execute("INSERT INTO customers(name,phone,email,address,created_at) VALUES(?,?,?,?,?)", (*values, datetime.now().isoformat(timespec="seconds")))
        flash("Customer registered successfully.")
        return redirect(url_for("customers"))
    return render_page("""<div class="panel"><h2>Register Customer</h2><form method="post"><label>Customer Name *</label><input name="name" required><br><br><label>Phone Number *</label><input name="phone" required><br><br><label>Email</label><input type="email" name="email"><br><br><label>Collection Address *</label><textarea name="address" required></textarea><br><br><button>Save Customer</button></form></div>""")


@app.route("/requests")
@login_required
def requests():
    search = request.args.get("search", "").strip()
    status = request.args.get("status", "").strip()
    sql = "SELECT r.*,c.name AS customer_name,t.team_name FROM requests r JOIN customers c ON c.id=r.customer_id LEFT JOIN teams t ON t.id=r.team_id WHERE (c.name LIKE ? OR r.address LIKE ?)"
    params = [f"%{search}%", f"%{search}%"]
    if status in STATUSES:
        sql += " AND r.status=?"
        params.append(status)
    sql += " ORDER BY r.id DESC"
    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
        team_rows = db.execute("SELECT * FROM teams WHERE active=1").fetchall()
    return render_page("""<div class="panel"><h2>Waste Collection Requests</h2><form method="get" class="grid"><div><label>Search</label><input name="search" value="{{search}}"></div><div><label>Status</label><select name="status"><option value="">All statuses</option>{% for s in statuses %}<option value="{{s}}" {% if status==s %}selected{% endif %}>{{s}}</option>{% endfor %}</select></div><div style="align-self:end"><button>Filter</button><a class="btn" href="{{url_for('requests')}}">Clear</a></div></form><br><a class="btn" href="{{url_for('new_request')}}">Register Collection</a><table><tr><th>ID</th><th>Customer</th><th>Waste</th><th>Quantity</th><th>Date</th><th>Team</th><th>Status</th><th>Actions</th></tr>{% for r in rows %}<tr><td>{{r.id}}</td><td>{{r.customer_name}}</td><td>{{r.waste_type}}</td><td>{{r.quantity}} {{r.unit}}</td><td>{{r.collection_date}}</td><td>{{r.team_name or 'Not assigned'}}</td><td>{{r.status}}</td><td><form method="post" action="{{url_for('assign_team',rid=r.id)}}"><select name="team_id" required><option value="">Assign team</option>{% for t in teams %}<option value="{{t.id}}" {% if r.team_id==t.id %}selected{% endif %}>{{t.team_name}}</option>{% endfor %}</select><button>Assign</button></form><form method="post" action="{{url_for('update_status',rid=r.id)}}"><select name="status">{% for s in statuses %}<option {% if r.status==s %}selected{% endif %}>{{s}}</option>{% endfor %}</select><button>Save</button></form></td></tr>{% endfor %}</table></div>""", rows=rows,teams=team_rows,statuses=STATUSES,search=search,status=status)


@app.route("/requests/new", methods=["GET", "POST"])
@login_required
def new_request():
    with get_db() as db:
        customer_rows = db.execute("SELECT * FROM customers ORDER BY name").fetchall()
    if request.method == "POST":
        try:
            customer_id = int(request.form["customer_id"])
            waste_type = request.form["waste_type"]
            quantity = float(request.form["quantity"])
            unit = request.form["unit"]
            collection_date = request.form["collection_date"]
            address = request.form["address"].strip()
            notes = request.form.get("notes", "").strip()
            if waste_type not in WASTE_TYPES or quantity <= 0 or not address or unit not in ["kg", "tonnes", "bags", "bins", "cubic metres"]:
                raise ValueError
            with get_db() as db:
                if not db.execute("SELECT id FROM customers WHERE id=?", (customer_id,)).fetchone():
                    raise ValueError
                db.execute("INSERT INTO requests(customer_id,waste_type,quantity,unit,collection_date,address,notes,created_at) VALUES(?,?,?,?,?,?,?,?)", (customer_id,waste_type,quantity,unit,collection_date,address,notes,datetime.now().isoformat(timespec="seconds")))
            flash("Collection request created successfully.")
            return redirect(url_for("requests"))
        except (ValueError, KeyError):
            flash("Please enter valid collection details.")
    return render_page("""<div class="panel"><h2>New Waste Collection Request</h2>{% if not customers %}<p>Register a customer first.</p><a class="btn" href="{{url_for('new_customer')}}">Add Customer</a>{% else %}<form method="post"><label>Customer *</label><select name="customer_id" required>{% for c in customers %}<option value="{{c.id}}">{{c.name}} - {{c.phone}}</option>{% endfor %}</select><br><br><label>Waste Category *</label><select name="waste_type">{% for w in waste_types %}<option>{{w}}</option>{% endfor %}</select><br><br><div class="grid"><div><label>Estimated Quantity *</label><input type="number" step="0.01" min="0.01" name="quantity" required></div><div><label>Unit</label><select name="unit"><option>kg</option><option>tonnes</option><option>bags</option><option>bins</option><option>cubic metres</option></select></div></div><br><label>Collection Date *</label><input type="date" name="collection_date" min="{{today}}" required><br><br><label>Collection Address *</label><textarea name="address" required></textarea><br><br><label>Additional Notes</label><textarea name="notes"></textarea><br><br><button>Submit Request</button></form>{% endif %}</div>""", customers=customer_rows,waste_types=WASTE_TYPES,today=date.today().isoformat())


@app.route("/requests/<int:rid>/assign", methods=["POST"])
@login_required
def assign_team(rid):
    try:
        team_id = int(request.form["team_id"])
        with get_db() as db:
            if not db.execute("SELECT id FROM teams WHERE id=? AND active=1", (team_id,)).fetchone():
                flash("Select a valid active team.")
            else:
                db.execute("UPDATE requests SET team_id=? WHERE id=?", (team_id, rid))
                flash("Team assignment processed.")
    except (ValueError, KeyError):
        flash("Invalid team selection.")
    return redirect(url_for("requests"))


@app.route("/requests/<int:rid>/status", methods=["POST"])
@login_required
def update_status(rid):
    status = request.form.get("status")
    if status not in STATUSES:
        flash("Invalid status.")
        return redirect(url_for("requests"))
    with get_db() as db:
        if not db.execute("SELECT id FROM requests WHERE id=?", (rid,)).fetchone():
            flash("Collection request not found.")
        else:
            completed_at = datetime.now().isoformat(timespec="seconds") if status == "Completed" else None
            db.execute("UPDATE requests SET status=?,completed_at=? WHERE id=?", (status,completed_at,rid))
            flash("Collection status updated.")
    return redirect(url_for("requests"))


@app.route("/teams", methods=["GET", "POST"])
@login_required
def teams():
    if request.method == "POST":
        name = request.form.get("team_name", "").strip()
        leader = request.form.get("leader", "").strip()
        phone = request.form.get("phone", "").strip()
        vehicle = request.form.get("vehicle", "").strip()
        if not name:
            flash("Team name is required.")
        else:
            try:
                with get_db() as db:
                    db.execute("INSERT INTO teams(team_name,leader,phone,vehicle_registration) VALUES(?,?,?,?)", (name,leader,phone,vehicle))
                flash("Collection team added.")
            except sqlite3.IntegrityError:
                flash("A team with that name already exists.")
        return redirect(url_for("teams"))
    with get_db() as db:
        rows = db.execute("SELECT * FROM teams ORDER BY id DESC").fetchall()
    return render_page("""<div class="panel"><h2>Collection Teams</h2><form method="post" class="grid"><div><label>Team Name *</label><input name="team_name" required></div><div><label>Team Leader</label><input name="leader"></div><div><label>Phone</label><input name="phone"></div><div><label>Vehicle Registration</label><input name="vehicle"></div><div style="align-self:end"><button>Add Team</button></div></form><table><tr><th>Team</th><th>Leader</th><th>Phone</th><th>Vehicle</th><th>Status</th></tr>{% for t in rows %}<tr><td>{{t.team_name}}</td><td>{{t.leader or '-'}}</td><td>{{t.phone or '-'}}</td><td>{{t.vehicle_registration or '-'}}</td><td>{{'Active' if t.active else 'Inactive'}}</td></tr>{% endfor %}</table></div>""", rows=rows)


@app.route("/waste-records", methods=["GET", "POST"])
@login_required
def waste_records():
    if request.method == "POST":
        try:
            request_id = int(request.form["request_id"])
            collected = float(request.form["collected"])
            recycled = float(request.form["recycled"])
            disposed = float(request.form["disposed"])
            method = request.form["method"]
            notes = request.form.get("notes", "").strip()
            if min(collected,recycled,disposed) < 0 or recycled + disposed > collected:
                raise ValueError
            with get_db() as db:
                req = db.execute("SELECT waste_type FROM requests WHERE id=? AND status='Completed'", (request_id,)).fetchone()
                if not req:
                    flash("Only completed collection requests can have waste records.")
                    return redirect(url_for("waste_records"))
                db.execute("INSERT INTO waste_records(request_id,waste_type,collected_quantity,recycled_quantity,disposed_quantity,disposal_method,recorded_at,notes) VALUES(?,?,?,?,?,?,?,?)", (request_id,req["waste_type"],collected,recycled,disposed,method,datetime.now().isoformat(timespec="seconds"),notes))
            flash("Waste processing record saved.")
        except (ValueError, KeyError):
            flash("Enter valid quantities. Recycled plus disposed must not exceed collected.")
        return redirect(url_for("waste_records"))
    with get_db() as db:
        eligible = db.execute("SELECT r.id,c.name,r.waste_type FROM requests r JOIN customers c ON c.id=r.customer_id WHERE r.status='Completed'").fetchall()
        rows = db.execute("SELECT w.*,c.name AS customer_name FROM waste_records w JOIN requests r ON r.id=w.request_id JOIN customers c ON c.id=r.customer_id ORDER BY w.id DESC").fetchall()
    return render_page("""<div class="panel"><h2>Record Waste Processing</h2>{% if eligible %}<form method="post"><label>Completed Collection Request *</label><select name="request_id" required>{% for r in eligible %}<option value="{{r.id}}">#{{r.id}} - {{r.name}} - {{r.waste_type}}</option>{% endfor %}</select><br><br><div class="grid"><div><label>Collected Quantity (kg)</label><input type="number" step="0.01" min="0" name="collected" required></div><div><label>Recycled Quantity (kg)</label><input type="number" step="0.01" min="0" name="recycled" value="0" required></div><div><label>Disposed Quantity (kg)</label><input type="number" step="0.01" min="0" name="disposed" value="0" required></div></div><br><label>Processing Method</label><select name="method" required><option>Recycling</option><option>Composting</option><option>Landfill</option><option>Incineration</option><option>Specialized Treatment</option><option>Other</option></select><br><br><label>Notes</label><textarea name="notes"></textarea><br><br><button>Save Waste Record</button></form>{% else %}<p>No completed collection requests are available.</p>{% endif %}</div><div class="panel"><h2>Waste Processing History</h2><table><tr><th>Request</th><th>Customer</th><th>Category</th><th>Collected kg</th><th>Recycled kg</th><th>Disposed kg</th><th>Method</th></tr>{% for r in rows %}<tr><td>#{{r.request_id}}</td><td>{{r.customer_name}}</td><td>{{r.waste_type}}</td><td>{{r.collected_quantity}}</td><td>{{r.recycled_quantity}}</td><td>{{r.disposed_quantity}}</td><td>{{r.disposal_method}}</td></tr>{% endfor %}</table></div>""", eligible=eligible,rows=rows)


@app.route("/reports")
@login_required
def reports():
    start, end = request.args.get("start", ""), request.args.get("end", "")
    sql = "SELECT r.*,c.name AS customer_name,t.team_name FROM requests r JOIN customers c ON c.id=r.customer_id LEFT JOIN teams t ON t.id=r.team_id WHERE 1=1"
    params = []
    if start:
        sql += " AND r.collection_date>=?"; params.append(start)
    if end:
        sql += " AND r.collection_date<=?"; params.append(end)
    sql += " ORDER BY r.collection_date DESC"
    with get_db() as db:
        rows = db.execute(sql,params).fetchall()
        totals = db.execute("SELECT COALESCE(SUM(collected_quantity),0) collected,COALESCE(SUM(recycled_quantity),0) recycled,COALESCE(SUM(disposed_quantity),0) disposed FROM waste_records").fetchone()
        category_rows = db.execute("SELECT waste_type,SUM(collected_quantity) quantity FROM waste_records GROUP BY waste_type").fetchall()
    rate = round(totals["recycled"] / totals["collected"] * 100, 2) if totals["collected"] else 0
    return render_page("""<div class="panel"><h2>Waste Management Reports</h2><form method="get" class="grid"><div><label>Start Date</label><input type="date" name="start" value="{{start}}"></div><div><label>End Date</label><input type="date" name="end" value="{{end}}"></div><div style="align-self:end"><button>Generate Report</button></div></form><br><a class="btn" href="{{url_for('export_csv',start=start,end=end)}}">Export CSV</a></div><div class="cards"><div class="card"><h3>Collected (kg)</h3><strong>{{'%.2f'|format(totals.collected)}}</strong></div><div class="card"><h3>Recycled (kg)</h3><strong>{{'%.2f'|format(totals.recycled)}}</strong></div><div class="card"><h3>Disposed (kg)</h3><strong>{{'%.2f'|format(totals.disposed)}}</strong></div><div class="card"><h3>Recycling Rate</h3><strong>{{rate}}%</strong></div></div><div class="panel"><h3>Collection Report</h3><table><tr><th>ID</th><th>Customer</th><th>Waste</th><th>Quantity</th><th>Date</th><th>Team</th><th>Status</th></tr>{% for r in rows %}<tr><td>#{{r.id}}</td><td>{{r.customer_name}}</td><td>{{r.waste_type}}</td><td>{{r.quantity}} {{r.unit}}</td><td>{{r.collection_date}}</td><td>{{r.team_name or '-'}}</td><td>{{r.status}}</td></tr>{% endfor %}</table></div><div class="panel"><h3>Waste Category Analysis</h3><canvas id="reportChart" height="100"></canvas></div><script>new Chart(document.getElementById('reportChart'),{type:'pie',data:{labels:{{labels|tojson}},datasets:[{data:{{quantities|tojson}}}]},options:{responsive:true}});</script>""",rows=rows,totals=totals,start=start,end=end,rate=rate,labels=[r["waste_type"] for r in category_rows],quantities=[r["quantity"] for r in category_rows])


@app.route("/export")
@login_required
def export_csv():
    start, end = request.args.get("start", ""), request.args.get("end", "")
    sql = "SELECT r.id,c.name,c.phone,r.waste_type,r.quantity,r.unit,r.collection_date,r.address,r.status,t.team_name FROM requests r JOIN customers c ON c.id=r.customer_id LEFT JOIN teams t ON t.id=r.team_id WHERE 1=1"
    params = []
    if start:
        sql += " AND r.collection_date>=?"; params.append(start)
    if end:
        sql += " AND r.collection_date<=?"; params.append(end)
    sql += " ORDER BY r.id DESC"
    with get_db() as db:
        rows = db.execute(sql,params).fetchall()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Request ID","Customer","Phone","Waste Type","Quantity","Unit","Collection Date","Address","Status","Collection Team"])
    for r in rows:
        writer.writerow([r["id"],r["name"],r["phone"],r["waste_type"],r["quantity"],r["unit"],r["collection_date"],r["address"],r["status"],r["team_name"] or ""])
    response = make_response("\ufeff" + output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=waste_collection_report.csv"
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    return response


@app.route("/users", methods=["GET", "POST"])
@admin_required
def users():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "")
        if not username or len(password) < 8 or role not in ["Admin", "Staff"]:
            flash("Enter a username, password of at least 8 characters and valid role.")
            return redirect(url_for("users"))
        try:
            with get_db() as db:
                db.execute("INSERT INTO users(username,password,role) VALUES(?,?,?)", (username,generate_password_hash(password),role))
            flash("System user created successfully.")
        except sqlite3.IntegrityError:
            flash("Username already exists.")
        return redirect(url_for("users"))
    with get_db() as db:
        rows = db.execute("SELECT id,username,role FROM users ORDER BY id").fetchall()
    return render_page("""<div class="panel"><h2>Create System User</h2><form method="post" class="grid"><div><label>Username</label><input name="username" required></div><div><label>Password (minimum 8 characters)</label><input type="password" name="password" minlength="8" required></div><div><label>Role</label><select name="role"><option>Staff</option><option>Admin</option></select></div><div style="align-self:end"><button>Create User</button></div></form></div><div class="panel"><h2>Registered Users</h2><table><tr><th>ID</th><th>Username</th><th>Role</th></tr>{% for u in rows %}<tr><td>{{u.id}}</td><td>{{u.username}}</td><td>{{u.role}}</td></tr>{% endfor %}</table></div>""",rows=rows)


if __name__ == "__main__":
    initialize_database()
    app.run(host="127.0.0.1", port=5000, debug=True)
