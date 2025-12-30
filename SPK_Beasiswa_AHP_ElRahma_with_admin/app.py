# app.py (FIXED & COMPLETE)
import os
import sqlite3
from flask import (
    Flask, render_template, request, redirect, url_for, flash, session, g, send_file
)
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import date, datetime
import pandas as pd

app = Flask(__name__)
app.secret_key = 'stikom_elrahma_secret'

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, 'data.db')
UPLOADS = os.path.join(BASE_DIR, 'uploads')
os.makedirs(UPLOADS, exist_ok=True)

# ---------------- DB HELPERS ----------------
def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def log_action(action, user=None):
    try:
        db = get_db()
        ts = datetime.now().isoformat(sep=' ', timespec='seconds')
        db.execute("INSERT INTO logs(action,user,created_at) VALUES (?,?,?)", (action, user or '', ts))
        db.commit()
    except Exception:
        # jangan bikin aplikasi crash jika logging gagal
        pass

# ---------------- INIT DB ----------------
def init_db():
    db = get_db()
    cur = db.cursor()
    # admins
    cur.execute("""
    CREATE TABLE IF NOT EXISTS admins (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        password TEXT,
        fullname TEXT
    )""")
    # default admin if none
    cur.execute("SELECT COUNT(*) FROM admins")
    if cur.fetchone()[0] == 0:
        cur.execute("INSERT INTO admins(username,password,fullname) VALUES (?,?,?)",
                    ('admin', generate_password_hash('admin123'), 'Administrator'))
    # applicants
    cur.execute("""
    CREATE TABLE IF NOT EXISTS applicants (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nama TEXT NOT NULL,
        nim TEXT NOT NULL,
        prodi TEXT,
        ipk REAL NOT NULL,
        penghasilan REAL NOT NULL,
        tanggungan INTEGER NOT NULL,
        status TEXT DEFAULT 'Menunggu',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    # users (mahasiswa)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nim TEXT UNIQUE NOT NULL,
        nama TEXT NOT NULL,
        password TEXT NOT NULL
    )""")
    # kriteria, sub_kriteria, periode, announcements, documents, logs
    cur.execute("""
    CREATE TABLE IF NOT EXISTS kriteria (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kode TEXT UNIQUE,
        nama TEXT,
        bobot REAL DEFAULT 0
    )""")
    cur.execute("""
    CREATE TABLE IF NOT EXISTS sub_kriteria (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kriteria_id INTEGER,
        nama TEXT,
        nilai REAL DEFAULT 0
    )""")
    cur.execute("""
    CREATE TABLE IF NOT EXISTS periode (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nama TEXT,
        tanggal_mulai TEXT,
        tanggal_selesai TEXT,
        aktif INTEGER DEFAULT 0
    )""")
    cur.execute("""
    CREATE TABLE IF NOT EXISTS announcements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        judul TEXT,
        isi TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    cur.execute("""
    CREATE TABLE IF NOT EXISTS documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nama TEXT,
        filename TEXT,
        uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    cur.execute("""
    CREATE TABLE IF NOT EXISTS logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        action TEXT,
        user TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    db.commit()

with app.app_context():
    init_db()

# ---------------- AUTH DECORATOR ----------------
def admin_required(f):
    from functools import wraps
    @wraps(f)
    def wrapped(*a, **kw):
        if 'admin' not in session:
            flash('Silakan login sebagai admin.', 'warning')
            return redirect(url_for('admin_login'))
        return f(*a, **kw)
    return wrapped

# ---------------- AHP (simple weighted version used earlier) ----------------
def hitung_ahp(applicants):
    """
    applicants: list of sqlite3.Row or dict with keys 'nama','nim','ipk','penghasilan','tanggungan'
    returns list of dicts sorted by skor desc: [{'nama':..., 'nim':..., 'skor':...}, ...]
    """
    if not applicants:
        return []
    bobot = {'ipk': 0.5, 'penghasilan': 0.3, 'tanggungan': 0.2}
    arr = [dict(a) for a in applicants]
    # safe defaults
    max_ipk = max((a.get('ipk') or 0) for a in arr) or 1
    min_penghasilan = min((a.get('penghasilan') or 1) for a in arr) or 1
    max_tanggungan = max((a.get('tanggungan') or 0) for a in arr) or 1
    hasil = []
    for a in arr:
        # avoid division by zero
        ipk_val = a.get('ipk') or 0
        penghasilan_val = a.get('penghasilan') or 1
        tanggungan_val = a.get('tanggungan') or 0

        skor_ipk = (ipk_val / max_ipk) if max_ipk else 0
        skor_penghasilan = (min_penghasilan / penghasilan_val) if penghasilan_val else 0
        skor_tanggungan = (tanggungan_val / max_tanggungan) if max_tanggungan else 0
        total_skor = (
            skor_ipk * bobot['ipk'] +
            skor_penghasilan * bobot['penghasilan'] +
            skor_tanggungan * bobot['tanggungan']
        )
        hasil.append({'nama': a.get('nama'), 'nim': a.get('nim'), 'skor': total_skor})
    hasil.sort(key=lambda x: x['skor'], reverse=True)
    return hasil

# ---------------- PUBLIC ROUTES ----------------
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/choose_login')
def choose_login():
    return render_template('choose_login.html')

# public form (anyone)
@app.route('/form', methods=['GET','POST'])
def form():
    if request.method == 'POST':
        nama = request.form.get('nama') or ''
        nim = request.form.get('nim') or ''
        prodi = request.form.get('prodi') or ''
        try:
            ipk = float(request.form.get('ipk') or 0)
        except:
            ipk = 0.0
        try:
            penghasilan = float(request.form.get('penghasilan') or 0)
        except:
            penghasilan = 0.0
        try:
            tanggungan = int(request.form.get('tanggungan') or 0)
        except:
            tanggungan = 0
        db = get_db()
        db.execute("""INSERT INTO applicants (nama,nim,prodi,ipk,penghasilan,tanggungan)
                      VALUES (?,?,?,?,?,?)""", (nama,nim,prodi,ipk,penghasilan,tanggungan))
        db.commit()
        flash('Data pendaftaran berhasil disimpan!', 'success')
        log_action(f'New applicant {nama} ({nim})')
        return redirect(url_for('form'))
    return render_template('form.html')

@app.route('/hasil')
def hasil_public():
    # try to show hasil.xlsx if exists else show message
    hasil_path = os.path.join(UPLOADS, 'hasil.xlsx')
    results = []
    if os.path.exists(hasil_path):
        try:
            df = pd.read_excel(hasil_path, sheet_name='Ranking')
            results = df.to_dict(orient='records')
        except Exception:
            results = []
    return render_template('hasil.html', results=results)

# ---------------- MAHASISWA AUTH ----------------
@app.route('/register', methods=['GET','POST'])
def mahasiswa_register():
    if request.method == 'POST':
        nama = request.form.get('nama')
        nim = request.form.get('nim')
        password = request.form.get('password')
        db = get_db()
        cur = db.execute("SELECT * FROM users WHERE nim=?", (nim,))
        if cur.fetchone():
            flash('NIM sudah terdaftar', 'warning')
            return redirect(url_for('mahasiswa_register'))
        hashed = generate_password_hash(password)
        db.execute("INSERT INTO users(nim,nama,password) VALUES (?,?,?)", (nim,nama,hashed))
        db.commit()
        flash('Registrasi berhasil, silakan login.', 'success')
        log_action(f'user_register:{nim}', user=nim)
        return redirect(url_for('mahasiswa_login'))
    return render_template('mahasiswa_register.html')

@app.route('/login', methods=['GET','POST'])
def mahasiswa_login():
    if request.method == 'POST':
        nim = request.form.get('nim')
        password = request.form.get('password')
        db = get_db()
        cur = db.execute("SELECT * FROM users WHERE nim=?", (nim,))
        u = cur.fetchone()
        if not u:
            flash('NIM tidak ditemukan', 'danger')
            return redirect(url_for('mahasiswa_login'))
        if check_password_hash(u['password'], password):
            session['mahasiswa'] = u['nim']
            flash('Login berhasil', 'success')
            log_action('mahasiswa_login', user=nim)
            return redirect(url_for('mahasiswa_dashboard'))
        flash('Password salah', 'danger')
    return render_template('mahasiswa_login.html')

@app.route('/logout')
def mahasiswa_logout():
    session.pop('mahasiswa', None)
    flash('Logout berhasil', 'info')
    return redirect(url_for('mahasiswa_login'))

@app.route('/mahasiswa/dashboard')
def mahasiswa_dashboard():
    if 'mahasiswa' not in session:
        flash('Silakan login', 'warning')
        return redirect(url_for('mahasiswa_login'))
    nim = session['mahasiswa']
    db = get_db()
    cur = db.execute("SELECT * FROM users WHERE nim=?", (nim,))
    user = cur.fetchone()
    cur2 = db.execute("SELECT * FROM applicants WHERE nim=?", (nim,))
    appdata = cur2.fetchone()
    return render_template('mahasiswa_dashboard.html', mahasiswa=user, applicant=appdata)

@app.route('/mahasiswa/apply', methods=['GET','POST'])
def mahasiswa_apply():
    if 'mahasiswa' not in session:
        flash('Silakan login', 'warning')
        return redirect(url_for('mahasiswa_login'))
    nim = session['mahasiswa']
    db = get_db()
    cur = db.execute("SELECT * FROM applicants WHERE nim=?", (nim,))
    existing = cur.fetchone()
    if request.method == 'POST':
        nama = request.form.get('nama') or ''
        prodi = request.form.get('prodi') or ''
        try:
            ipk = float(request.form.get('ipk') or 0)
        except:
            ipk = 0.0
        try:
            penghasilan = float(request.form.get('penghasilan') or 0)
        except:
            penghasilan = 0.0
        try:
            tanggungan = int(request.form.get('tanggungan') or 0)
        except:
            tanggungan = 0
        if existing:
            if existing['status'] != 'Menunggu':
                flash('Tidak bisa ubah karena sudah diproses', 'danger')
                return redirect(url_for('mahasiswa_dashboard'))
            db.execute("""UPDATE applicants SET nama=?, prodi=?, ipk=?, penghasilan=?, tanggungan=?, created_at=CURRENT_TIMESTAMP
                          WHERE nim=?""", (nama,prodi,ipk,penghasilan,tanggungan,nim))
            db.commit()
            flash('Data diperbarui', 'success')
            log_action('applicant_update', user=nim)
        else:
            db.execute("""INSERT INTO applicants (nama,nim,prodi,ipk,penghasilan,tanggungan)
                          VALUES (?,?,?,?,?,?)""", (nama,nim,prodi,ipk,penghasilan,tanggungan))
            db.commit()
            flash('Pendaftaran dikirim', 'success')
            log_action('applicant_create', user=nim)
        return redirect(url_for('mahasiswa_dashboard'))
    return render_template('form_mhs.html', existing=existing)

# ---------------- ADMIN AUTH ----------------
@app.route('/admin/login', methods=['GET','POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        db = get_db()
        cur = db.execute("SELECT * FROM admins WHERE username=?", (username,))
        a = cur.fetchone()
        if a and check_password_hash(a['password'], password):
            session['admin'] = a['username']
            flash('Login admin berhasil', 'success')
            log_action('admin_login', user=a['username'])
            return redirect(url_for('admin_dashboard'))
        flash('Username/password salah', 'danger')
    return render_template('admin_login.html')

@app.route('/admin/resetpw', methods=['GET','POST'])
def admin_resetpw():
    # halaman reset password admin (gunakan form untuk username + new_password)
    if request.method == 'POST':
        username = request.form.get('username')
        new_password = request.form.get('new_password')
        if not username or not new_password:
            flash('Username dan password baru harus diisi', 'warning')
            return redirect(url_for('admin_resetpw'))
        db = get_db()
        cur = db.execute("SELECT * FROM admins WHERE username=?", (username,))
        row = cur.fetchone()
        if not row:
            flash('Username admin tidak ditemukan', 'danger')
            return redirect(url_for('admin_resetpw'))
        hashed = generate_password_hash(new_password)
        db.execute("UPDATE admins SET password=? WHERE username=?", (hashed, username))
        db.commit()
        flash('Password admin berhasil direset', 'success')
        log_action('admin_resetpw', user=username)
        return redirect(url_for('admin_login'))
    return render_template('admin_resetpw.html')

@app.route('/admin/logout')
def admin_logout():
    user = session.pop('admin', None)
    flash('Admin logout', 'info')
    log_action('admin_logout', user=user)
    return redirect(url_for('admin_login'))

# ---------------- ADMIN PAGES ----------------
@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    db = get_db()
    cur = db.execute("SELECT * FROM applicants ORDER BY created_at DESC")
    applicants = cur.fetchall()
    cur2 = db.execute("SELECT id,nim,nama FROM users ORDER BY nim")
    students = cur2.fetchall()
    total_pendaftar = len(applicants)
    avg_ipk = round(sum([a['ipk'] for a in applicants]) / total_pendaftar, 2) if total_pendaftar else 0
    today = date.today().strftime('%Y-%m-%d')
    cur3 = db.execute("SELECT COUNT(*) FROM applicants WHERE DATE(created_at)=?", (today,))
    pendaftar_hari_ini = cur3.fetchone()[0]
    ahp_results = hitung_ahp(applicants)
    return render_template('admin_dashboard.html',
                           applicants=applicants,
                           students=students,
                           total_pendaftar=total_pendaftar,
                           avg_ipk=avg_ipk,
                           pendaftar_hari_ini=pendaftar_hari_ini,
                           ahp_results=ahp_results)

@app.route('/admin/hasil')
@admin_required
def admin_hasil():
    # baca file hasil.xlsx jika ada, kembalikan labels & scores ke template chart
    hasil_path = os.path.join(UPLOADS, 'hasil.xlsx')
    labels = []
    scores = []
    ranking = []
    if os.path.exists(hasil_path):
        try:
            df = pd.read_excel(hasil_path, sheet_name='Ranking')
            # asumsi kolom pertama = alternative/nama, kolom kedua = score
            if df.shape[1] >= 2:
                labels = df.iloc[:, 0].astype(str).tolist()
                scores = df.iloc[:, 1].astype(float).tolist()
                ranking = df.to_dict(orient='records')
            else:
                # fallback: buat dari dataframe
                ranking = df.to_dict(orient='records')
        except Exception as e:
            flash('Gagal membaca file hasil.xlsx: ' + str(e), 'danger')
    else:
        flash('File hasil belum tersedia. Silakan jalankan perhitungan AHP terlebih dahulu.', 'warning')
    return render_template('admin_hasil.html', labels=labels, scores=scores, ranking=ranking)


@app.route('/admin/manage')
@admin_required
def admin_manage():
    db = get_db()

    periode = db.execute(
        "SELECT * FROM periode ORDER BY id DESC"
    ).fetchall()

    announcements = db.execute(
        "SELECT * FROM announcements ORDER BY created_at DESC"
    ).fetchall()

    documents = db.execute(
        "SELECT * FROM documents ORDER BY uploaded_at DESC"
    ).fetchall()

    return render_template(
        'admin_manage.html',
        periode=periode,
        announcements=announcements,
        documents=documents
    )

# admin: CRUD applicants (detail/edit/delete)
@app.route('/admin/students')
@admin_required
def admin_students():
    cur = get_db().execute("SELECT * FROM applicants ORDER BY created_at DESC")
    return render_template('admin_students.html', applicants=cur.fetchall())

@app.route('/admin/detail/<int:id>')
@admin_required
def admin_detail(id):
    cur = get_db().execute("SELECT * FROM applicants WHERE id=?", (id,))
    a = cur.fetchone()
    if not a:
        flash('Data tidak ditemukan', 'warning')
        return redirect(url_for('admin_students'))
    return render_template('admin_detail.html', a=a)

@app.route('/admin/edit/<int:id>', methods=['GET','POST'])
@admin_required
def admin_edit(id):
    db = get_db()
    if request.method == 'POST':
        nama = request.form.get('nama')
        try:
            ipk = float(request.form.get('ipk') or 0)
        except:
            ipk = 0.0
        try:
            penghasilan = float(request.form.get('penghasilan') or 0)
        except:
            penghasilan = 0.0
        try:
            tanggungan = int(request.form.get('tanggungan') or 0)
        except:
            tanggungan = 0
        status = request.form.get('status') or 'Menunggu'
        db.execute("""UPDATE applicants SET nama=?, ipk=?, penghasilan=?, tanggungan=?, status=? WHERE id=?""",
                   (nama, ipk, penghasilan, tanggungan, status, id))
        db.commit()
        flash('Data diperbarui', 'success')
        log_action('admin_edit_applicant', user=session.get('admin'))
        return redirect(url_for('admin_students'))
    cur = db.execute("SELECT * FROM applicants WHERE id=?", (id,))
    return render_template('admin_edit.html', a=cur.fetchone())

@app.route('/admin/delete/<int:id>', methods=['POST','GET'])
@admin_required
def admin_delete(id):
    db = get_db()
    db.execute("DELETE FROM applicants WHERE id=?", (id,))
    db.commit()
    flash('Data pelamar dihapus', 'info')
    log_action('admin_delete_applicant', user=session.get('admin'))
    return redirect(url_for('admin_students'))

# ---------------- ADMIN: MANAGE Kriteria, Sub-kriteria, Periode ----------------
@app.route('/admin/kriteria', methods=['GET','POST'])
@admin_required
def admin_kriteria():
    db = get_db()
    if request.method == 'POST':
        kode = request.form.get('kode')
        nama = request.form.get('nama')
        try:
            bobot = float(request.form.get('bobot') or 0)
        except:
            bobot = 0.0
        db.execute("INSERT INTO kriteria (kode,nama,bobot) VALUES (?,?,?)", (kode, nama, bobot))
        db.commit()
        flash('Kriteria ditambahkan', 'success')
        log_action('kriteria_add', user=session.get('admin'))
        return redirect(url_for('admin_kriteria'))
    cur = db.execute("SELECT * FROM kriteria")
    return render_template('admin_kriteria.html', kriteria=cur.fetchall())

@app.route('/admin/kriteria/delete/<int:id>', methods=['POST'])
@admin_required
def admin_kriteria_delete(id):
    db = get_db()
    db.execute("DELETE FROM kriteria WHERE id=?", (id,))
    db.commit()
    flash('Kriteria dihapus', 'info')
    log_action('kriteria_delete', user=session.get('admin'))
    return redirect(url_for('admin_kriteria'))

@app.route('/admin/subkriteria', methods=['GET', 'POST'])
@admin_required
def admin_subkriteria():
    db = get_db()
    cur = db.cursor()

    if request.method == 'POST':
        kriteria_id = request.form['kriteria_id']
        nama = request.form['nama']
        bobot = request.form['bobot']

        cur.execute("""
            INSERT INTO sub_kriteria (kriteria_id, nama, bobot)
            VALUES (?, ?, ?)
        """, (kriteria_id, nama, bobot))
        db.commit()
        flash('Sub kriteria berhasil ditambahkan', 'success')
        return redirect(url_for('admin_subkriteria'))

    cur.execute("SELECT * FROM kriteria")
    kriteria = cur.fetchall()

    cur.execute("""
        SELECT sk.id, sk.nama, sk.bobot, k.nama AS kriteria
        FROM sub_kriteria sk
        JOIN kriteria k ON sk.kriteria_id = k.id
        ORDER BY k.nama
    """)
    subkriteria = cur.fetchall()

    return render_template(
        'admin_subkriteria.html',
        kriteria=kriteria,
        subkriteria=subkriteria
    )


@app.route('/admin/periode', methods=['GET','POST'])
@admin_required
def admin_periode():
    db = get_db()
    if request.method == 'POST':
        nama = request.form.get('nama')
        mulai = request.form.get('mulai')
        selesai = request.form.get('selesai')
        aktif = 1 if request.form.get('aktif')=='on' else 0
        if aktif:
            db.execute("UPDATE periode SET aktif=0")
        db.execute("INSERT INTO periode (nama,tanggal_mulai,tanggal_selesai,aktif) VALUES (?,?,?,?)",
                   (nama,mulai,selesai,aktif))
        db.commit()
        flash('Periode dibuat', 'success')
        log_action('periode_add', user=session.get('admin'))
        return redirect(url_for('admin_periode'))
    cur = db.execute("SELECT * FROM periode ORDER BY id DESC")
    return render_template('admin_periode.html', periode=cur.fetchall())

# ---------------- ADMIN: PAIRWISE (upload preview) ----------------
@app.route('/admin/ahp/pairwise', methods=['GET','POST'])
@admin_required
def admin_pairwise():
    preview = None
    if request.method == 'POST':
        f = request.files.get('criteria_file')
        if f:
            filename = f.filename
            path = os.path.join(UPLOADS, 'criteria_pairwise.csv')
            f.save(path)
            flash('File matriks perbandingan disimpan', 'success')
            log_action('pairwise_upload', user=session.get('admin'))
            return redirect(url_for('admin_pairwise'))
    path = os.path.join(UPLOADS, 'criteria_pairwise.csv')
    if os.path.exists(path):
        try:
            preview = pd.read_csv(path, index_col=0).to_html(classes='table-auto')
        except Exception:
            preview = None
    return render_template('admin_pairwise.html', preview=preview)


# ---------------- ADMIN: RUN AHP (buat alternatives.csv dari DB -> jalankan hitung_ahp -> simpan Excel) ----------------
@app.route('/admin/run_ahp', methods=['POST'])
@admin_required
def admin_run_ahp():
    db = get_db()
    rows = db.execute("SELECT * FROM applicants ORDER BY id").fetchall()
    if not rows:
        flash('Tidak ada pendaftar.', 'warning')
        return redirect(url_for('admin_dashboard'))
    # prepare alternatives.csv (columns must match expected by hitung_ahp if using csv)
    alt_path = os.path.join(UPLOADS, 'alternatives.csv')
    try:
        with open(alt_path, 'w', encoding='utf-8') as f:
            f.write("Nama,Nilai_Akademik,Penghasilan,Tanggungan,Prestasi\n")
            for r in rows:
                # If 'prestasi' column missing, use 0
                prestasi = r['prestasi'] if 'prestasi' in r.keys() else 0
                f.write(f"{r['nama']},{r['ipk']},{r['penghasilan']},{r['tanggungan']},{prestasi}\n")
    except Exception as e:
        flash('Gagal membuat alternatives.csv: ' + str(e), 'danger')
        return redirect(url_for('admin_dashboard'))

    # use the in-code hitung_ahp (list-based)
    results = hitung_ahp(rows)  # rows is list-like; our function accepts that
    # write results to Excel
    out = os.path.join(UPLOADS, 'hasil.xlsx')
    try:
        df = pd.DataFrame(results)
        # if no score column exist, create it
        if 'skor' in df.columns:
            df = df.rename(columns={'skor': 'score'})
        df.to_excel(out, index=False, sheet_name='Ranking')
    except Exception as e:
        flash('Gagal menyimpan hasil.xlsx: ' + str(e), 'danger')
        return redirect(url_for('admin_dashboard'))

    flash('Perhitungan AHP selesai. Hasil disimpan (uploads/hasil.xlsx).', 'success')
    log_action('run_ahp', user=session.get('admin'))
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/download_hasil')
@admin_required
def admin_download_hasil():
    p = os.path.join(UPLOADS, 'hasil.xlsx')
    if os.path.exists(p):
        return send_file(p, as_attachment=True)
    flash('File hasil belum tersedia.', 'warning')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/export_excel')
@admin_required
def export_excel():
    # Kirim file hasil.xlsx bila ada
    out = os.path.join(UPLOADS, 'hasil.xlsx')
    if os.path.exists(out):
        return send_file(out, as_attachment=True)
    flash('File hasil belum tersedia.', 'warning')
    return redirect(url_for('admin_dashboard'))


# ---------------- ADMIN: ANNOUNCEMENTS, DOCUMENTS, USERS, LOGS ----------------
@app.route('/admin/announcements', methods=['GET','POST'])
@admin_required
def admin_announcements():
    db = get_db()
    if request.method == 'POST':
        judul = request.form.get('judul')
        isi = request.form.get('isi')
        db.execute("INSERT INTO announcements (judul,isi) VALUES (?,?)", (judul,isi))
        db.commit()
        flash('Pengumuman ditambahkan', 'success')
        log_action('announcement_add', user=session.get('admin'))
        return redirect(url_for('admin_announcements'))
    cur = db.execute("SELECT * FROM announcements ORDER BY created_at DESC")
    return render_template('admin_announcements.html', announcements=cur.fetchall())

@app.route('/admin/documents', methods=['GET','POST'])
@admin_required
def admin_documents():
    db = get_db()
    if request.method == 'POST':
        f = request.files.get('docfile')
        if f:
            filename = f.filename
            savepath = os.path.join(UPLOADS, filename)
            f.save(savepath)
            db.execute("INSERT INTO documents (nama,filename) VALUES (?,?)", (filename, filename))
            db.commit()
            flash('Dokumen diunggah', 'success')
            log_action('document_upload', user=session.get('admin'))
            return redirect(url_for('admin_documents'))
    cur = db.execute("SELECT * FROM documents ORDER BY uploaded_at DESC")
    return render_template('admin_documents.html', documents=cur.fetchall())

@app.route('/admin/users', methods=['GET','POST'])
@admin_required
def admin_users():
    db = get_db()
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        fullname = request.form.get('fullname') or ''
        if not username or not password:
            flash('Username & password harus diisi', 'warning')
            return redirect(url_for('admin_users'))
        hashed = generate_password_hash(password)
        try:
            db.execute("INSERT INTO admins (username,password,fullname) VALUES (?,?,?)",
                       (username,hashed,fullname))
            db.commit()
            flash('Admin baru dibuat', 'success')
            log_action('admin_create', user=session.get('admin'))
        except Exception as e:
            flash(f'Gagal membuat admin: {e}', 'danger')
    cur = get_db().execute("SELECT id,username,fullname FROM admins ORDER BY id DESC")
    return render_template('admin_users.html', users=cur.fetchall())

@app.route('/admin/logs')
@admin_required
def admin_logs():
    cur = get_db().execute("SELECT * FROM logs ORDER BY created_at DESC LIMIT 200")
    return render_template('admin_logs.html', logs=cur.fetchall())

# ---------------- MISC ----------------
@app.route('/mahasiswa_lupapw', methods=['GET','POST'])
def forgot_password():
    if request.method == 'POST':
        nim = request.form.get('nim')
        new_password = request.form.get('new_password')
        db = get_db()
        cur = db.execute("SELECT * FROM users WHERE nim=?", (nim,))
        if not cur.fetchone():
            flash('NIM tidak ditemukan', 'danger')
            return redirect(url_for('forgot_password'))
        hashed = generate_password_hash(new_password)
        db.execute("UPDATE users SET password=? WHERE nim=?", (hashed,nim))
        db.commit()
        flash('Password direset', 'success')
        log_action('mahasiswa_lupapw', user=nim)
        return redirect(url_for('mahasiswa_login'))
    return render_template('mahasiswa_lupapw.html')

# ---------------- RUN ----------------
if __name__ == '__main__':
    # ensure directories exist
    os.makedirs(UPLOADS, exist_ok=True)
    app.run(debug=True)
