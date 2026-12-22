import os, re, sqlite3, secrets
from datetime import date, datetime, timedelta, timezone
from flask import Flask, g, request, session, redirect, abort, flash, render_template
from werkzeug.security import generate_password_hash as hpw, check_password_hash

DATA=os.getenv("DATA_DIR","data"); os.makedirs(DATA,exist_ok=True)
BASE=os.path.dirname(os.path.abspath(__file__))
app=Flask(__name__); app.secret_key=os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.config["SESSION_COOKIE_SAMESITE"]="Lax"
PAYS=["UPI","Credit card","Debit card","Net banking","Wallet","Cash at hotel"]
SERVICES={"Spa":1500,"Gym":300,"Swimming pool":400,"Room cleaning":0,"Laundry":250}
WORDS={"Hotels":("होटल","హోటళ్లు"),"My bookings":("मेरी बुकिंग","నా బుకింగ్‌లు"),"Dashboard":("डैशबोर्ड","డాష్‌బోర్డ్"),
"Settings":("सेटिंग्स","సెట్టింగ్‌లు"),"Log in":("लॉग इन","లాగిన్"),"Log out":("लॉग आउट","లాగ్ అవుట్"),"Check-in":("चेक-इन","చెక్-ఇన్"),
"Check-out":("चेक-आउट","చెక్-అవుట్"),"Book":("बुक करें","బుక్ చేయండి"),"Search":("खोजें","వెతకండి"),"Available":("उपलब्ध","అందుబాటులో"),
"Occupied":("भरे हुए","నిండినవి"),"Name":("नाम","పేరు"),"Age":("आयु","వయస్సు"),"Gender":("लिंग","లింగం"),"Persons":("व्यक्ति","వ్యక్తులు"),
"Phone":("फ़ोन","ఫోన్"),"Email":("ईमेल","ఇమెయిల్"),"Pay":("भुगतान करें","చెల్లించండి")}
def t(w):
    i={"hi":0,"te":1}.get(session.get("lang"))
    return w if i is None else WORDS.get(w,(w,w))[i]
def today(): return datetime.now(timezone(timedelta(hours=5,minutes=30))).date()

def db():
    if "db" not in g:
        g.db=sqlite3.connect(os.path.join(DATA,"hotel.db"),timeout=10,isolation_level=None); g.db.row_factory=sqlite3.Row
    return g.db
def q(s,*a): return db().execute(s,a).fetchall()
def one(s,*a): return db().execute(s,a).fetchone()
def run(s,*a): return db().execute(s,a).lastrowid
@app.teardown_appcontext
def close(_):
    if "db" in g: g.db.close()

with app.app_context():
    db().executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name,email UNIQUE,phone,pw,role DEFAULT 'guest');
    CREATE TABLE IF NOT EXISTS hotels(id INTEGER PRIMARY KEY,name,city,stars INT,price INT,rooms INT);
    CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY,uid,hid,name,age INT,gender,persons INT,cin,cout,total REAL,status DEFAULT 'Booked',room INT);
    CREATE TABLE IF NOT EXISTS tx(id INTEGER PRIMARY KEY,bid,method,amount REAL,status,at DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS services(id INTEGER PRIMARY KEY,bid,service,day,price INT,status DEFAULT 'Requested');
    CREATE TABLE IF NOT EXISTS dirty(hid,room INT,UNIQUE(hid,room));
    """)
    if not one("SELECT 1 FROM hotels"):
        for h in [("Charminar Grand","Hyderabad",5,7500),("Godavari Residency","Rajahmundry",3,2500),("Marina Bay Suites","Chennai",5,8200),("Garden City Inn","Bengaluru",3,3000),
                  ("Gateway Palace","Mumbai",5,11000),("Capital Comfort","Delhi",3,3200),("Pink City Haveli","Jaipur",5,6800),("Backwater Retreat","Kochi",3,2800),
                  ("Hooghly Heritage","Kolkata",3,2600),("Beachside Royale","Panaji",5,9000),("Himalayan View","Manali",3,2400),("Brahmaputra Regency","Guwahati",5,6000)]:
            run("INSERT INTO hotels(name,city,stars,price,rooms) VALUES(?,?,?,?,20)",*h)
    if not one("SELECT 1 FROM users WHERE role='admin'"):
        pw=os.getenv("ADMIN_PASSWORD") or secrets.token_urlsafe(9)
        if not os.getenv("ADMIN_PASSWORD"): print("Admin password:",pw)
        run("INSERT INTO users(name,email,pw,role) VALUES('Admin','admin@local',?,'admin')",hpw(pw))

def me(): return one("SELECT * FROM users WHERE id=?",session.get("uid"))
def need(admin=False):
    u=me()
    if not u: abort(redirect("/login"))
    if admin and u["role"]!="admin": abort(403)
    return u
def csrf():
    session.setdefault("csrf",secrets.token_hex(16)); return session["csrf"]
@app.before_request
def guard():
    if request.method=="POST" and not secrets.compare_digest(request.form.get("csrf",""),session.get("csrf") or "-"): abort(400)
@app.context_processor
def ctx(): return dict(me=me(),csrf=csrf,t=t,PAYS=PAYS,SERVICES=SERVICES,theme=session.get("theme","light"),lang=session.get("lang","en"),today=today().isoformat())

def dates(a,b):
    try: x,y=date.fromisoformat(a),date.fromisoformat(b)
    except (ValueError,TypeError): return None
    return (x,y) if today()<=x<y and (y-x).days<=30 else None
def free(h,a,b):
    used=one("SELECT COUNT(*) n FROM bookings WHERE hid=? AND status IN('Booked','Checked-in') AND cin<? AND cout>?",h["id"],b,a)["n"]
    return max(h["rooms"]-used,0)

@app.get("/")
def home():
    a=request.args
    cin=a.get("cin") or today().isoformat(); cout=a.get("cout") or (today()+timedelta(days=1)).isoformat()
    if not dates(cin,cout): flash("Check-out must be after check-in, from today, up to 30 nights"); cin,cout=today().isoformat(),(today()+timedelta(days=1)).isoformat()
    city,stars=a.get("city","").strip().lower(),a.get("stars","")
    hotels=[dict(h,free=free(h,cin,cout),photo=os.path.exists(f"{BASE}/static/photos/{h['id']}.jpg")) for h in q("SELECT * FROM hotels ORDER BY city") if city in h["city"].lower() and stars in ("",str(h["stars"]))]
    return render_template("home.html",hotels=hotels,cin=cin,cout=cout,a=a)

@app.route("/login",methods=["GET","POST"])
def login():
    f=request.form
    if request.method=="POST":
        email=f["email"].strip().lower()
        if f.get("do")=="register":
            name,phone=" ".join(f["name"].split()).title(),f["phone"].replace(" ","")
            if not name or not re.fullmatch(r"(\+91)?[6-9]\d{9}",phone) or len(f["password"])<8: flash("Enter your name, a 10-digit mobile number and an 8+ character password"); return redirect("/login")
            if one("SELECT 1 FROM users WHERE email=?",email): flash("That email is already registered"); return redirect("/login")
            run("INSERT INTO users(name,email,phone,pw) VALUES(?,?,?,?)",name,email,"+91 "+phone[-10:],hpw(f["password"]))
        u=one("SELECT * FROM users WHERE email=?",email)
        if u and check_password_hash(u["pw"],f["password"]):
            keep={k:session[k] for k in ("lang","theme") if k in session}
            session.clear(); session.update(keep,uid=u["id"]); return redirect("/")
        flash("Wrong email or password")
    return render_template("login.html")
@app.post("/logout")
def logout(): session.pop("uid",None); return redirect("/")
@app.route("/settings",methods=["GET","POST"])
def settings():
    if request.method=="POST":
        session["theme"]="dark" if request.form.get("theme")=="dark" else "light"; session["lang"]=request.form.get("lang","en"); return redirect("/settings")
    return render_template("settings.html")

@app.route("/book/<int:hid>",methods=["GET","POST"])
def book(hid):
    u=need(); h=one("SELECT * FROM hotels WHERE id=?",hid) or abort(404); f=request.form
    if request.method=="POST":
        d=dates(f.get("cin"),f.get("cout")); age=f.get("age",0,type=int); n=f.get("persons",0,type=int); name=" ".join(f["name"].split()).title()
        if not d or not name or not 18<=age<=120 or not 1<=n<=4 or f.get("gender") not in ("Female","Male","Other"): flash("Check the dates, name, age (18+) and persons (1 to 4)")
        else:
            db().execute("BEGIN IMMEDIATE")
            if not free(h,f["cin"],f["cout"]): db().execute("ROLLBACK"); flash("No rooms left for those dates")
            else:
                bid=run("INSERT INTO bookings(uid,hid,name,age,gender,persons,cin,cout,total) VALUES(?,?,?,?,?,?,?,?,?)",u["id"],hid,name,age,f["gender"],n,f["cin"],f["cout"],h["price"]*(d[1]-d[0]).days)
                db().execute("COMMIT"); return redirect(f"/booking/{bid}")
    return render_template("book.html",h=h,a=request.args)

def get(bid):
    u=need(); b=one("SELECT bookings.*,hotels.name hotel,city,rooms FROM bookings JOIN hotels ON hotels.id=hid WHERE bookings.id=?",bid)
    if not b or (u["role"]!="admin" and b["uid"]!=u["id"]): abort(404)
    return b
def bill(b):
    extra=one("SELECT COALESCE(SUM(price),0) s FROM services WHERE bid=?",b["id"])["s"]
    gst=round((b["total"]+extra)*0.18,2)   # flat demo rate
    total=round(b["total"]+extra+gst,2)
    paid=one("SELECT COALESCE(SUM(amount),0) s FROM tx WHERE bid=? AND status='Paid'",b["id"])["s"]
    return dict(room=b["total"],extra=extra,gst=gst,total=total,due=round(total-paid,2))

@app.get("/booking/<int:bid>")
def booking(bid):
    b=get(bid)
    return render_template("booking.html",b=b,bill=bill(b),txs=q("SELECT * FROM tx WHERE bid=?",bid),services=q("SELECT * FROM services WHERE bid=?",bid))
@app.post("/booking/<int:bid>/<do>")
def action(bid,do):
    b=get(bid); f=request.form; admin=me()["role"]=="admin"; due=bill(b)["due"]; active=b["status"] in ("Booked","Checked-in")
    if do=="pay" and f.get("method") in PAYS and due>0 and b["status"]!="Cancelled":
        cash=f["method"]=="Cash at hotel"
        if cash and not admin: flash("Pay cash at the front desk; staff will record it")
        else: run("INSERT INTO tx(bid,method,amount,status) VALUES(?,?,?,'Paid')",bid,f["method"],due)
    elif do=="service" and active and f.get("service") in SERVICES and b["cin"]<=f.get("day","")<=b["cout"]:
        run("INSERT INTO services(bid,service,day,price) VALUES(?,?,?,?)",bid,f["service"],f["day"],SERVICES[f["service"]])
    elif do=="cancel" and b["status"]=="Booked": run("UPDATE bookings SET status='Cancelled' WHERE id=?",bid)
    elif do=="checkin" and admin and b["status"]=="Booked" and b["cin"]<=today().isoformat()<b["cout"]:
        busy={r["room"] for r in q("SELECT room FROM bookings WHERE hid=? AND status='Checked-in' UNION SELECT room FROM dirty WHERE hid=?",b["hid"],b["hid"])}
        room=next((n for n in range(101,101+b["rooms"]) if n not in busy),None)
        if room: run("UPDATE bookings SET status='Checked-in',room=? WHERE id=?",room,bid)
        else: flash("No clean room free")
    elif do=="checkout" and admin and b["status"]=="Checked-in":
        if due>0: flash("Collect payment before check-out")
        else:
            run("UPDATE bookings SET status='Checked-out' WHERE id=?",bid); run("INSERT OR IGNORE INTO dirty VALUES(?,?)",b["hid"],b["room"])
    else: flash("That action is not allowed right now")
    return redirect(f"/booking/{bid}")

@app.get("/mine")
def mine():
    u=need(); return render_template("mine.html",rows=q("SELECT bookings.*,hotels.name hotel FROM bookings JOIN hotels ON hotels.id=hid WHERE uid=? ORDER BY bookings.id DESC",u["id"]),
        txs=q("SELECT tx.* FROM tx JOIN bookings ON bookings.id=bid WHERE uid=? ORDER BY tx.id DESC",u["id"]))

@app.route("/dashboard",methods=["GET","POST"])
def dashboard():
    need(True)
    if request.method=="POST": run("DELETE FROM dirty WHERE hid=? AND room=?",request.form["hid"],request.form["room"]); return redirect("/dashboard")
    stats=[]
    for h in q("SELECT * FROM hotels"):
        occ=one("SELECT COUNT(*) n FROM bookings WHERE hid=? AND status='Checked-in'",h["id"])["n"]
        dirty=one("SELECT COUNT(*) n FROM dirty WHERE hid=?",h["id"])["n"]
        reserved=one("SELECT COUNT(*) n FROM bookings WHERE hid=? AND status='Booked' AND cin<=? AND cout>?",h["id"],today().isoformat(),today().isoformat())["n"]
        stats.append(dict(name=h["name"],occupied=occ,reserved=reserved,cleaning=dirty,available=max(h["rooms"]-occ-reserved-dirty,0)))
    return render_template("dashboard.html",stats=stats,dirty=q("SELECT dirty.*,name FROM dirty JOIN hotels ON hotels.id=hid"),
        rows=q("SELECT * FROM bookings WHERE status IN('Booked','Checked-in') ORDER BY cin"))
