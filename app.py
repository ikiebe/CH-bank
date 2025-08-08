from flask import Flask, render_template, request, redirect, session
import sqlite3, os, requests
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'supersecretkey'  # Insecure: hardcoded key

LOG_FILE = 'access.log'
def log_event(event):
    with open(LOG_FILE, 'a') as log:
        log.write(f"[{datetime.datetime.now()}] {event}\n")


UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Initialize SQLite DB
conn = sqlite3.connect('database.db')
c = conn.cursor()
c.execute('''CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT,
                password TEXT,
                balance REAL DEFAULT 1000.00
            )''')
c.execute('''CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT,
                comment TEXT
            )''')
conn.commit()
conn.close()

@app.route('/')
def home():
    if 'user' in session:
        return redirect('/dashboard')
    return redirect('/login')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']  # Insecure: no hashing

        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("INSERT INTO users (username, password) VALUES (?, ?)", (username, password))
        conn.commit()
        conn.close()

        return redirect('/login')
    return render_template('register.html')

from flask import Flask, render_template, request, redirect, session, jsonify
import sqlite3

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        # still vulnerable (intentionally)
        query = f"SELECT * FROM users WHERE username = '{username}' AND password = '{password}'"
        c.execute(query)
        user = c.fetchone()
        conn.close()

        if user:
            session['user'] = user[1]
            return jsonify({'success': True, 'redirect_url': '/dashboard'})
        else:
            return jsonify({'success': False, 'message': 'Login failed. Invalid credentials.'})

    # GET method → load the page
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.pop('user', None)  # Insecure: No session expiration enforcement
    return redirect('/login')

@app.route('/dashboard', methods=['GET', 'POST'])
def dashboard():
    if 'user' not in session:
        return redirect('/login')

    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    # 🔥 Handle comment submission right here
    if request.method == 'POST':
        comment = request.form['comment']  # intentionally unsanitized (XSS vuln)
        c.execute("INSERT INTO notes (username, comment) VALUES (?, ?)", (session['user'], comment))
        conn.commit()

    # get balance
    c.execute("SELECT balance FROM users WHERE username = ?", (session['user'],))
    result = c.fetchone()
    balance = result[0] if result else 0.0

    # get notes
    c.execute("SELECT username, comment FROM notes")
    notes = c.fetchall()

    conn.close()
    return render_template('dashboard.html', username=session['user'], balance=balance, notes=notes)

@app.route('/transfer', methods=['GET', 'POST'])
def transfer():
    if 'user' not in session:
        return redirect('/login')

    if request.method == 'POST':
        recipient = request.form['receiver']
        amount = float(request.form['amount'])

        conn = sqlite3.connect('database.db')
        c = conn.cursor()

        # Insecure: No check if recipient exists
        # Insecure: No CSRF token
        # Insecure: No balance check before deduction

        c.execute("UPDATE users SET balance = balance - ? WHERE username = ?", (amount, session['user']))
        c.execute("UPDATE users SET balance = balance + ? WHERE username = ?", (amount, recipient))

        conn.commit()
        conn.close()

        return "<h3>Transfer complete (insecurely)!</h3><a href='/dashboard'>Go Back</a>"

    return render_template('transfer.html')

@app.route('/admin')
def admin_panel():
    # Insecure: No authentication check, any user can access this page
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT username, balance FROM users")
    users = c.fetchall()
    conn.close()

    return render_template('admin.html', users=users)

@app.route('/transactions', methods=['GET', 'POST'])
def transactions():
    if 'user' not in session:
        return redirect('/login')

    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    if request.method == 'POST':
        comment = request.form['comment']  # Insecure: not sanitized (XSS!)
        c.execute("INSERT INTO notes (username, comment) VALUES (?, ?)", (session['user'], comment))
        conn.commit()

    c.execute("SELECT username, comment FROM notes")
    notes = c.fetchall()
    conn.close()

    return render_template('transactions.html', notes=notes)

@app.route('/upload', methods=['GET', 'POST'])
def upload():
    if 'user' not in session:
        return redirect('/login')

    if request.method == 'POST':
        file = request.files['file']
        filename = secure_filename(file.filename)  # Insecure: allows .php, .exe, etc.
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        return f"<h3>File '{filename}' uploaded successfully (not scanned)!</h3><a href='/dashboard'>Go Back</a>"

    return render_template('upload.html')


@app.route('/fetch-url', methods=['GET', 'POST'])
def fetch_url():
    if 'user' not in session:
        return redirect('/login')

    content = ''
    if request.method == 'POST':
        target_url = request.form['url']  # Insecure: No URL validation
        try:
            response = requests.get(target_url, timeout=5)
            content = response.text[:500]  # Return first 500 chars only
        except Exception as e:
            content = f"Error fetching URL: {e}"

    return render_template('fetch_url.html', content=content)


@app.route('/cards')
def view_cards():
    # ❌ Broken Access Control: no check if user is logged in or if card belongs to them
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT id, user, number, name, exp_month, exp_year, cvv FROM cards")
    cards = c.fetchall()
    conn.close()
    # cards = [(id, user, number, name, exp_month, exp_year, cvv), ...]
    return render_template('cards.html', cards=cards)


@app.route('/cards/add', methods=['POST', 'GET'])
def add_card():
    card_number = request.form.get('card_number')
    card_name   = request.form.get('card_name')
    exp_month   = request.form.get('exp_month')
    exp_year    = request.form.get('exp_year')
    cvv         = request.form.get('cvv')

    # 🚨 VULNERABLE: storing raw details, no validation, no CSRF
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("INSERT INTO cards (user, number, name, exp_month, exp_year, cvv) VALUES (?, ?, ?, ?, ?, ?)",
              (session['user'], card_number, card_name, exp_month, exp_year, cvv))
    conn.commit()
    conn.close()

    return "✅ Card added (insecurely!)"




if __name__ == '__main__':
    app.run(debug=True)


