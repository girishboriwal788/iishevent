from flask import Flask, request, jsonify, render_template, redirect, session, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import sqlite3, os, uuid, qrcode, io, base64, random, threading
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text     import MIMEText
from datetime import datetime, timedelta
from functools import wraps

try:
    from twilio.rest import Client as TwilioClient
    TWILIO_AVAILABLE = True
except ImportError:
    TWILIO_AVAILABLE = False

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'iishevent_secret_2026_xk9')

BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
DB_PATH    = os.path.join(BASE_DIR, 'database', 'iishevent.db')
UPLOAD_DIR = os.path.join(BASE_DIR, 'static', 'uploads')
USERS_FILE = os.path.join(BASE_DIR, 'database', 'users_data.txt')

ALLOWED = {
    'png','jpg','jpeg','gif','webp','heic','heif','bmp','tiff','tif','avif',
    'mp4','mov','avi','mkv','wmv','flv','webm','m4v','3gp',
    'pdf','doc','docx','xls','xlsx','ppt','pptx','txt','rtf','csv',
    'zip','rar','7z','mp3','aac','wav'
}
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024  # 100MB for cloud

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

otp_store = {}

# ════════════════════════════════════════════════════
#  CONFIG — Railway pe Environment Variables se aata hai
#  Railway Dashboard → Variables mein daalo
# ════════════════════════════════════════════════════
SMTP_EMAIL    = os.environ.get('SMTP_EMAIL',    'iishevents0@gmail.com')
SMTP_PASSWORD = os.environ.get('SMTP_PASSWORD', 'yrbe uqxm djuf gsam')
SMTP_NAME     = "iishevent's Team"

TWILIO_ACCOUNT_SID = os.environ.get('TWILIO_ACCOUNT_SID', '')
TWILIO_AUTH_TOKEN  = os.environ.get('TWILIO_AUTH_TOKEN',  '')
TWILIO_WA_FROM     = os.environ.get('TWILIO_WA_FROM',     'whatsapp:+14155238886')

# SITE_URL — Railway automatically RAILWAY_PUBLIC_DOMAIN set karta hai
RAILWAY_DOMAIN = os.environ.get('RAILWAY_PUBLIC_DOMAIN', '')
if RAILWAY_DOMAIN:
    SITE_URL = f"https://{RAILWAY_DOMAIN}"
else:
    SITE_URL = os.environ.get('SITE_URL', 'http://localhost:5000')
# ════════════════════════════════════════════════════


# ── Email sender ─────────────────────────────────────
def _send_email(to_email, to_name, subject, html_body):
    try:
        msg = MIMEMultipart('alternative')
        msg['Subject'] = subject
        msg['From']    = f"{SMTP_NAME} <{SMTP_EMAIL}>"
        msg['To']      = to_email
        msg.attach(MIMEText(html_body, 'html', 'utf-8'))
        with smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=10) as smtp:
            smtp.login(SMTP_EMAIL, SMTP_PASSWORD)
            smtp.sendmail(SMTP_EMAIL, to_email, msg.as_string())
        print(f"[EMAIL ✓] {to_email} - app.py:70")
    except Exception as e:
        print(f"[EMAIL ✗] {to_email}: {e} - app.py:72")

def send_email_async(to_email, to_name, subject, html_body):
    threading.Thread(target=_send_email, args=(to_email, to_name, subject, html_body), daemon=True).start()

# ── WhatsApp sender ───────────────────────────────────
def _send_whatsapp(to_mobile, body):
    if not TWILIO_AVAILABLE or not TWILIO_ACCOUNT_SID: return
    try:
        digits = ''.join(c for c in to_mobile if c.isdigit())
        if not digits.startswith('91') and len(digits) == 10:
            digits = '91' + digits
        client = TwilioClient(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
        msg = client.messages.create(from_=TWILIO_WA_FROM, to=f"whatsapp:+{digits}", body=body)
        print(f"[WA ✓] {msg.sid} - app.py:86")
    except Exception as e:
        print(f"[WA ✗] {e} - app.py:88")

def send_whatsapp_async(to_mobile, body):
    threading.Thread(target=_send_whatsapp, args=(to_mobile, body), daemon=True).start()

# ── Message templates ─────────────────────────────────
def welcome_email_html(name):
    return f"""<!DOCTYPE html><html><body style="margin:0;padding:0;background:#060606;font-family:'Helvetica Neue',Arial,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#060606;padding:40px 20px;"><tr><td align="center">
<table width="520" cellpadding="0" cellspacing="0" style="background:#111;border:1px solid rgba(201,168,76,0.25);border-radius:16px;overflow:hidden;">
<tr><td style="background:linear-gradient(135deg,#1a1400,#0a0a0a);padding:36px 40px;text-align:center;border-bottom:1px solid rgba(201,168,76,0.15);">
<h1 style="margin:0;font-size:28px;font-weight:300;color:#c9a84c;letter-spacing:2px;">iishevent's</h1></td></tr>
<tr><td style="padding:36px 40px;">
<h2 style="margin:0 0 16px;font-size:24px;font-weight:300;color:#f0ece4;">Welcome, {name}! 🎉</h2>
<p style="margin:0 0 20px;font-size:14px;color:rgba(240,236,228,0.7);line-height:1.7;">Your account is ready! <strong style="color:#c9a84c;">7-day FREE trial</strong> active!</p>
<div style="text-align:center;margin-top:32px;">
<a href="{SITE_URL}/dashboard" style="display:inline-block;background:linear-gradient(135deg,#c9a84c,#9a6e28);color:#000;text-decoration:none;border-radius:50px;padding:14px 36px;font-size:13px;font-weight:700;">Go to Dashboard →</a>
</div></td></tr>
<tr><td style="padding:20px 40px;text-align:center;border-top:1px solid rgba(201,168,76,0.1);">
<p style="margin:0;font-size:11px;color:rgba(240,236,228,0.3);">© 2026 iishevent's · With love ❤️</p></td></tr>
</table></td></tr></table></body></html>"""

def thankyou_email_html(name):
    return f"""<!DOCTYPE html><html><body style="margin:0;padding:0;background:#060606;font-family:'Helvetica Neue',Arial,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#060606;padding:40px 20px;"><tr><td align="center">
<table width="520" cellpadding="0" cellspacing="0" style="background:#111;border:1px solid rgba(201,168,76,0.25);border-radius:16px;overflow:hidden;">
<tr><td style="background:linear-gradient(135deg,#1a1400,#0a0a0a);padding:36px 40px;text-align:center;">
<h1 style="margin:0;font-size:28px;font-weight:300;color:#c9a84c;">iishevent's</h1></td></tr>
<tr><td style="padding:36px 40px;text-align:center;">
<div style="font-size:48px;margin-bottom:20px;">👋</div>
<h2 style="margin:0 0 14px;font-size:24px;font-weight:300;color:#f0ece4;">Welcome back, {name}!</h2>
<p style="margin:0 0 24px;font-size:14px;color:rgba(240,236,228,0.65);line-height:1.7;">Thank you for visiting iishevent's! 🌸</p>
<a href="{SITE_URL}/dashboard" style="display:inline-block;background:linear-gradient(135deg,#c9a84c,#9a6e28);color:#000;text-decoration:none;border-radius:50px;padding:14px 36px;font-size:13px;font-weight:700;">Dashboard →</a>
</td></tr></table></td></tr></table></body></html>"""

def otp_email_html(name, otp):
    return f"""<!DOCTYPE html><html><body style="margin:0;padding:0;background:#060606;font-family:'Helvetica Neue',Arial,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#060606;padding:40px 20px;"><tr><td align="center">
<table width="520" cellpadding="0" cellspacing="0" style="background:#111;border:1px solid rgba(201,168,76,0.25);border-radius:16px;overflow:hidden;">
<tr><td style="background:linear-gradient(135deg,#1a1400,#0a0a0a);padding:36px 40px;text-align:center;">
<h1 style="margin:0;font-size:28px;font-weight:300;color:#c9a84c;">iishevent's</h1></td></tr>
<tr><td style="padding:36px 40px;text-align:center;">
<div style="font-size:40px;margin-bottom:16px;">🔐</div>
<h2 style="margin:0 0 12px;font-size:22px;font-weight:300;color:#f0ece4;">Hi {name}, your OTP</h2>
<div style="background:rgba(201,168,76,0.1);border:2px solid rgba(201,168,76,0.4);border-radius:12px;display:inline-block;padding:18px 40px;margin:20px 0;">
<span style="font-size:38px;font-weight:700;color:#c9a84c;letter-spacing:10px;">{otp}</span></div>
<p style="margin:16px 0 0;font-size:13px;color:rgba(240,236,228,0.5);">Valid for <strong style="color:#f0ece4;">10 minutes</strong>. Do not share.</p>
</td></tr></table></td></tr></table></body></html>"""

def wa_welcome_msg(name):
    return f"🌸 *Welcome to iishevent's, {name}!*\n\nYour account is ready! 🎉\n✦ Create events\n✦ Upload photos\n✦ Share QR code\n✦ AI Face Search\n\n🔗 {SITE_URL}\n\n_Team iishevent's_"

def wa_thankyou_msg(name):
    return f"👋 *Welcome back, {name}!*\n\nThank you for visiting iishevent's! 🌸\n\n🔗 {SITE_URL}/dashboard\n\n_Team iishevent's_"

def wa_otp_msg(name, otp):
    return f"🔐 *iishevent's OTP*\n\nHi {name},\n\nYour OTP: *{otp}*\n\n⏰ Valid 10 minutes. Do not share.\n\n_Team iishevent's_"

def wa_goodbye_msg(name):
    return f"👋 *Goodbye, {name}!*\n\nSigned out safely. 🔒\n\nSee you soon!\n🔗 {SITE_URL}\n\n_Team iishevent's_"

# ── User log ──────────────────────────────────────────
def log_user_to_file(action, username, email, mobile, plan='trial'):
    now  = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{now}]  ACTION={action} | NAME={username} | EMAIL={email} | MOBILE={mobile} | PLAN={plan}\n"
    try:
        with open(USERS_FILE, 'a', encoding='utf-8') as f:
            f.write(line)
    except: pass

# ── DB ────────────────────────────────────────────────
def get_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db

def init_db():
    db = get_db()
    db.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL, mobile TEXT DEFAULT '',
            plan TEXT DEFAULT 'trial', trial_start TEXT DEFAULT CURRENT_TIMESTAMP,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            title TEXT NOT NULL, description TEXT, date TEXT, pin TEXT,
            share_token TEXT UNIQUE NOT NULL, qr_url TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS photos (
            id INTEGER PRIMARY KEY AUTOINCREMENT, event_id INTEGER NOT NULL,
            user_id INTEGER, filename TEXT NOT NULL,
            uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(event_id) REFERENCES events(id)
        );
    ''')
    try: db.execute("ALTER TABLE users ADD COLUMN mobile TEXT DEFAULT ''"); db.commit()
    except: pass
    db.commit(); db.close()

init_db()

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session: return jsonify({'error':'Unauthorized'}), 401
        return f(*args, **kwargs)
    return decorated

def allowed_file(fn):
    return '.' in fn and fn.rsplit('.', 1)[1].lower() in ALLOWED

def trial_days_left(ts):
    try: start=datetime.fromisoformat(ts); return max(0,7-(datetime.now()-start).days)
    except: return 7

def make_qr(token):
    try:
        url = f"{SITE_URL}/event/{token}"
        qr  = qrcode.QRCode(version=1, box_size=8, border=2, error_correction=qrcode.constants.ERROR_CORRECT_L)
        qr.add_data(url); qr.make(fit=True)
        img = qr.make_image(fill_color="#c9a84c", back_color="#000000")
        buf = io.BytesIO(); img.save(buf, format='PNG')
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    except: return ""

def parse_date(s):
    for fmt in ('%Y-%m-%d','%d-%m-%Y','%d/%m/%Y','%m/%d/%Y'):
        try: return datetime.strptime(s, fmt).strftime('%Y-%m-%d')
        except: pass
    return s

# ── PAGES ─────────────────────────────────────────────
@app.route('/') 
def index(): return render_template('index.html')

@app.route('/login')
def login_page():
    if 'user_id' in session: return redirect('/dashboard')
    return render_template('login.html')

@app.route('/register')
def register_page():
    if 'user_id' in session: return redirect('/dashboard')
    return render_template('register.html')

@app.route('/dashboard')
def dashboard_page():
    if 'user_id' not in session: return redirect('/login')
    return render_template('dashboard.html')

@app.route('/event/<token>')
def event_view(token):
    db = get_db()
    event = db.execute('SELECT * FROM events WHERE share_token=?', (token,)).fetchone()
    db.close()
    if not event: return "Event not found", 404
    return render_template('event_view.html', event_token=token, event_title=event['title'],
        event_date=event['date'] or '', event_description=event['description'] or '', has_pin=bool(event['pin']))

@app.route('/uploads/<filename>')
def serve_upload(filename): return send_from_directory(UPLOAD_DIR, filename)

# ── OTP ───────────────────────────────────────────────
@app.route('/api/otp/send', methods=['POST'])
def send_otp():
    d      = request.get_json() or {}
    email  = (d.get('email')  or '').strip().lower()
    name   = (d.get('name')   or 'Friend').strip()
    mobile = (d.get('mobile') or '').strip()
    if not email: return jsonify({'error':'Email required'}), 400
    db   = get_db()
    user = db.execute('SELECT id FROM users WHERE email=?', (email,)).fetchone()
    db.close()
    if user: return jsonify({'error':'Email already registered'}), 409
    otp = str(random.randint(100000, 999999))
    otp_store[email] = {'otp':otp, 'expires':datetime.now()+timedelta(minutes=10), 'verified':False}
    send_email_async(email, name, f"Your iishevent's OTP — {otp}", otp_email_html(name, otp))
    if mobile: send_whatsapp_async(mobile, wa_otp_msg(name, otp))
    print(f"[OTP] {email} => {otp}")
    return jsonify({'message':'OTP sent to your email!'})

@app.route('/api/otp/verify', methods=['POST'])
def verify_otp():
    d      = request.get_json() or {}
    email  = (d.get('email') or '').strip().lower()
    otp    = (d.get('otp')   or '').strip()
    record = otp_store.get(email)
    if not record: return jsonify({'error':'No OTP requested'}), 400
    if datetime.now() > record['expires']: del otp_store[email]; return jsonify({'error':'OTP expired'}), 400
    if record['otp'] != otp: return jsonify({'error':'Incorrect OTP'}), 400
    otp_store[email]['verified'] = True
    return jsonify({'message':'OTP verified!'})

# ── AUTH ──────────────────────────────────────────────
@app.route('/api/register', methods=['POST'])
def api_register():
    d         = request.get_json()
    username  = (d.get('username') or '').strip()
    email     = (d.get('email')    or '').strip().lower()
    password  = (d.get('password') or '').strip()
    mobile    = (d.get('mobile')   or '').strip()
    otp_input = (d.get('otp')      or '').strip()
    if not all([username, email, password]): return jsonify({'error':'All fields required'}), 400
    if len(password) < 6: return jsonify({'error':'Password min 6 characters'}), 400
    record = otp_store.get(email)
    if not record: return jsonify({'error':'Please verify OTP first'}), 400
    if not record.get('verified'):
        if datetime.now() > record['expires']: return jsonify({'error':'OTP expired'}), 400
        if record['otp'] != otp_input: return jsonify({'error':'Incorrect OTP'}), 400
    db = get_db()
    if db.execute('SELECT id FROM users WHERE email=?', (email,)).fetchone():
        db.close(); return jsonify({'error':'Email already registered'}), 409
    db.execute('INSERT INTO users (username,email,password,mobile) VALUES (?,?,?,?)',
               (username, email, generate_password_hash(password), mobile))
    db.commit()
    user = db.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
    db.close()
    otp_store.pop(email, None)
    log_user_to_file('REGISTER', username, email, mobile, 'trial')
    session.update({'user_id':user['id'],'username':username,'email':email,'mobile':mobile})
    send_email_async(email, username, "🌸 Welcome to iishevent's!", welcome_email_html(username))
    if mobile: send_whatsapp_async(mobile, wa_welcome_msg(username))
    return jsonify({'message':'Account created!','redirect':'/dashboard','username':username,'email':email,'mobile':mobile}), 201

@app.route('/api/login', methods=['POST'])
def api_login():
    d        = request.get_json()
    email    = (d.get('email')    or '').strip().lower()
    password = (d.get('password') or '').strip()
    db   = get_db()
    user = db.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
    db.close()
    if not user or not check_password_hash(user['password'], password):
        return jsonify({'error':'Invalid email or password'}), 401
    session.update({'user_id':user['id'],'username':user['username'],'email':email,'mobile':user['mobile'] or ''})
    log_user_to_file('LOGIN', user['username'], email, user['mobile'] or '', user['plan'])
    send_email_async(email, user['username'], "👋 Welcome back to iishevent's!", thankyou_email_html(user['username']))
    if user['mobile']: send_whatsapp_async(user['mobile'], wa_thankyou_msg(user['username']))
    return jsonify({'message':'Welcome back!','redirect':'/dashboard','username':user['username'],'email':email,'mobile':user['mobile'] or ''})

@app.route('/logout', methods=['POST'])
def logout():
    if 'email' in session:
        log_user_to_file('LOGOUT', session.get('username','?'), session['email'], session.get('mobile',''), '')
        if session.get('mobile'): send_whatsapp_async(session['mobile'], wa_goodbye_msg(session.get('username','Friend')))
    session.clear()
    return jsonify({'redirect':'/'})

# ── DASHBOARD ─────────────────────────────────────────
@app.route('/api/dashboard')
@login_required
def api_dashboard():
    db   = get_db()
    user = db.execute('SELECT * FROM users WHERE id=?', (session['user_id'],)).fetchone()
    evts = db.execute('''SELECT e.*, COUNT(p.id) as photo_count FROM events e
        LEFT JOIN photos p ON p.event_id=e.id WHERE e.user_id=?
        GROUP BY e.id ORDER BY e.created_at DESC''', (session['user_id'],)).fetchall()
    db.close()
    return jsonify({'user':{'id':user['id'],'username':user['username'],'email':user['email'],
        'mobile':user['mobile'] or '','plan':user['plan'],'trial_days_left':trial_days_left(user['trial_start'])},
        'events':[{'id':e['id'],'title':e['title'],'description':e['description'],'date':e['date'],
        'pin':bool(e['pin']),'token':e['share_token'],'qr_url':e['qr_url'] or '','photo_count':e['photo_count']} for e in evts]})

# ── EVENTS ────────────────────────────────────────────
@app.route('/api/events', methods=['POST'])
@login_required
def create_event():
    d = request.get_json()
    title = (d.get('title') or '').strip()
    if not title: return jsonify({'error':'Title required'}), 400
    token  = uuid.uuid4().hex[:12]
    qr_url = make_qr(token)
    db = get_db()
    db.execute('INSERT INTO events (user_id,title,description,date,pin,share_token,qr_url) VALUES (?,?,?,?,?,?,?)',
               (session['user_id'],title,(d.get('description') or '').strip(),
                parse_date((d.get('date') or '').strip()),(d.get('pin') or '') or None,token,qr_url))
    db.commit(); db.close()
    return jsonify({'message':'Event created!','token':token}), 201

@app.route('/api/events/<token>', methods=['DELETE'])
@login_required
def delete_event(token):
    db    = get_db()
    event = db.execute('SELECT * FROM events WHERE share_token=? AND user_id=?',(token,session['user_id'])).fetchone()
    if not event: db.close(); return jsonify({'error':'Not found'}), 404
    for p in db.execute('SELECT filename FROM photos WHERE event_id=?',(event['id'],)).fetchall():
        fp = os.path.join(UPLOAD_DIR, p['filename'])
        if os.path.exists(fp): os.remove(fp)
    db.execute('DELETE FROM photos WHERE event_id=?',(event['id'],))
    db.execute('DELETE FROM events WHERE id=?',(event['id'],))
    db.commit(); db.close()
    return jsonify({'message':'Deleted'})

# ── PHOTOS ────────────────────────────────────────────
@app.route('/api/events/<token>/upload', methods=['POST'])
def upload_photos(token):
    db    = get_db()
    event = db.execute('SELECT * FROM events WHERE share_token=?',(token,)).fetchone()
    if not event: db.close(); return jsonify({'error':'Event not found'}), 404
    uploaded = 0
    for f in request.files.getlist("photos"):
        if f and f.filename and allowed_file(f.filename):
            filename = f"{uuid.uuid4().hex}_{secure_filename(f.filename)}"
            f.save(os.path.join(UPLOAD_DIR, filename))
            db.execute("INSERT INTO photos (event_id,user_id,filename) VALUES (?,?,?)",
                       (event["id"],session.get("user_id"),filename))
            uploaded += 1
    db.commit(); db.close()
    return jsonify({"uploaded":uploaded})

@app.route('/api/events/<token>/photos')
@login_required
def get_event_photos(token):
    db    = get_db()
    event = db.execute('SELECT * FROM events WHERE share_token=? AND user_id=?',(token,session['user_id'])).fetchone()
    if not event: db.close(); return jsonify({'error':'Not found'}), 404
    photos = db.execute('SELECT * FROM photos WHERE event_id=? ORDER BY uploaded_at DESC',(event['id'],)).fetchall()
    db.close()
    return jsonify({'photos':[dict(p) for p in photos]})

@app.route('/api/photos/<int:pid>', methods=['DELETE'])
@login_required
def delete_photo(pid):
    db    = get_db()
    photo = db.execute('''SELECT p.* FROM photos p JOIN events e ON e.id=p.event_id
                          WHERE p.id=? AND e.user_id=?''',(pid,session['user_id'])).fetchone()
    if not photo: db.close(); return jsonify({'error':'Not found'}), 404
    fp = os.path.join(UPLOAD_DIR, photo['filename'])
    if os.path.exists(fp): os.remove(fp)
    db.execute('DELETE FROM photos WHERE id=?',(pid,)); db.commit(); db.close()
    return jsonify({'message':'Deleted'})

# ── PUBLIC ────────────────────────────────────────────
@app.route('/api/public/photos/<token>')
def public_photos(token):
    db    = get_db()
    event = db.execute('SELECT * FROM events WHERE share_token=?',(token,)).fetchone()
    if not event: db.close(); return jsonify({'error':'Not found'}), 404
    photos = db.execute('SELECT * FROM photos WHERE event_id=? ORDER BY uploaded_at DESC',(event['id'],)).fetchall()
    db.close()
    return jsonify({'photos':[dict(p) for p in photos]})

@app.route('/api/public/event/<token>', methods=['POST'])
def verify_pin(token):
    data  = request.get_json() or {}
    db    = get_db()
    event = db.execute('SELECT * FROM events WHERE share_token=?',(token,)).fetchone()
    db.close()
    if not event: return jsonify({'error':'Not found'}), 404
    if event['pin'] and event['pin'] != (data.get('pin') or '').strip():
        return jsonify({'error':'Wrong PIN'}), 403
    return jsonify({'ok':True})

# ── ADMIN ─────────────────────────────────────────────
@app.route('/admin/data')
def admin_data():
    db     = get_db()
    users  = db.execute('SELECT id,username,email,mobile,plan,trial_start,created_at FROM users').fetchall()
    events = db.execute('SELECT e.*,u.username as owner FROM events e JOIN users u ON u.id=e.user_id').fetchall()
    photos = db.execute('SELECT p.*,u.username as owner FROM photos p LEFT JOIN users u ON u.id=p.user_id').fetchall()
    db.close()
    return render_template('admin.html', users=users, events=events, photos=photos)

@app.route('/api/admin/logs')
def admin_logs():
    if not os.path.exists(USERS_FILE): return jsonify({'logs':[]})
    with open(USERS_FILE,'r',encoding='utf-8') as f: lines = f.readlines()
    return jsonify({'logs':[l.strip() for l in lines if l.strip()]})

@app.errorhandler(413)
def too_large(e): return jsonify({'error':'File too large. Max 100MB.'}), 413

# ── RUN ───────────────────────────────────────────────
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
