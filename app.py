from flask import Flask, render_template, request, redirect, url_for, session, send_from_directory
import mysql.connector
import os
import qrcode
from urllib.parse import unquote

app = Flask(__name__)
app.secret_key = 'rutan_pangkalan_brandan_secret'

# --- KONFIGURASI DATABASE ---
db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': '',
    'database': 'rutan'
}

# --- KONFIGURASI FOLDER ---
UPLOAD_FOLDER = 'static/uploads'
BARCODE_FOLDER = 'static/barcodes'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(BARCODE_FOLDER, exist_ok=True)

# --- DAFTAR RUANGAN BARU (SESUAI REQUEST) ---
LIST_RUANGAN = [
    'Ruangan Pengelolaan',
    'Ruangan Bendahara',
    'Ruangan Staff KPR',
    'Ruangan Peltah',
    'Ruangan BMN'
]

# Agar list ruangan bisa diakses di semua template (termasuk sidebar layout)
@app.context_processor
def inject_ruangan():
    return dict(daftar_ruangan=LIST_RUANGAN)

def get_db():
    return mysql.connector.connect(**db_config)

# --- ROUTES ---

@app.route('/')
def landing():
    return render_template('landing.html')

@app.route('/login')
def login_page():
    if 'logged_in' in session:
        return redirect(url_for('dashboard'))
    return render_template('login.html')

@app.route('/login_process', methods=['POST'])
def login():
    username = request.form['username']
    password = request.form['password']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE username=%s AND password=%s", (username, password))
    user = cursor.fetchone()
    conn.close()
    
    if user:
        session['logged_in'] = True
        session['user_id'] = user['id']
        session['nama'] = user['nama_asli']
        return redirect(url_for('dashboard'))
    return "Login Gagal! <a href='/login'>Coba Lagi</a>"

# Halaman Utama (Menampilkan SEMUA Aset)
@app.route('/dashboard')
def dashboard():
    if 'logged_in' not in session: return redirect(url_for('login_page'))
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM assets ORDER BY id DESC")
    assets = cursor.fetchall()
    conn.close()
    return render_template('dashboard.html', assets=assets, title="Semua Aset", active_room="all")

# ROUTE BARU: Menampilkan Aset BERDASARKAN RUANGAN (Filter)
@app.route('/ruangan/<path:nama_ruangan>')
def view_ruangan(nama_ruangan):
    if 'logged_in' not in session: return redirect(url_for('login_page'))
    
    # Decode URL (misal %20 jadi spasi)
    nama_ruangan_clean = unquote(nama_ruangan)
    
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM assets WHERE ruangan=%s ORDER BY id DESC", (nama_ruangan_clean,))
    assets = cursor.fetchall()
    conn.close()
    
    return render_template('dashboard.html', assets=assets, title=nama_ruangan_clean, active_room=nama_ruangan_clean)

@app.route('/tambah', methods=['GET', 'POST'])
def tambah():
    if 'logged_in' not in session: return redirect(url_for('login_page'))
    
    if request.method == 'POST':
        kode = request.form['kode']
        nama = request.form['nama']
        jumlah = request.form['jumlah']
        ruangan = request.form['ruangan']
        kondisi = request.form['kondisi']
        
        file = request.files['foto']
        filename = file.filename
        if filename:
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        else:
            filename = 'default.jpg'

        conn = get_db()
        cursor = conn.cursor()
        query = "INSERT INTO assets (kode_barang, nama_barang, jumlah, ruangan, kondisi, foto) VALUES (%s, %s, %s, %s, %s, %s)"
        cursor.execute(query, (kode, nama, jumlah, ruangan, kondisi, filename))
        conn.commit()
        conn.close()
        return redirect(url_for('view_ruangan', nama_ruangan=ruangan)) # Redirect ke ruangan yang dipilih
    
    return render_template('tambah.html', ruangan_list=LIST_RUANGAN)

@app.route('/edit/<int:id>')
def edit(id):
    if 'logged_in' not in session: return redirect(url_for('login_page'))
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM assets WHERE id=%s", (id,))
    asset = cursor.fetchone()
    conn.close()
    return render_template('edit.html', asset=asset, ruangan_list=LIST_RUANGAN)

@app.route('/update', methods=['POST'])
def update():
    id_asset = request.form['id']
    kode = request.form['kode']
    nama = request.form['nama']
    jumlah = request.form['jumlah']
    ruangan = request.form['ruangan']
    kondisi = request.form['kondisi']
    file = request.files['foto']
    
    conn = get_db()
    cursor = conn.cursor()

    if file.filename != '':
        filename = file.filename
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        query = "UPDATE assets SET kode_barang=%s, nama_barang=%s, jumlah=%s, ruangan=%s, kondisi=%s, foto=%s WHERE id=%s"
        cursor.execute(query, (kode, nama, jumlah, ruangan, kondisi, filename, id_asset))
    else:
        query = "UPDATE assets SET kode_barang=%s, nama_barang=%s, jumlah=%s, ruangan=%s, kondisi=%s WHERE id=%s"
        cursor.execute(query, (kode, nama, jumlah, ruangan, kondisi, id_asset))
    
    conn.commit()
    conn.close()
    return redirect(url_for('view_ruangan', nama_ruangan=ruangan))

@app.route('/hapus/<int:id>')
def hapus(id):
    if 'logged_in' not in session: return redirect(url_for('login_page'))
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM assets WHERE id=%s", (id,))
    conn.commit()
    conn.close()
    # Redirect kembali ke halaman sebelumnya (referrer) atau dashboard
    return redirect(request.referrer or url_for('dashboard'))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('landing'))

# --- QR CODE ---
@app.route('/scan/<path:ruangan>')
def scan_ruangan(ruangan):
    ruangan_clean = unquote(ruangan)
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM assets WHERE ruangan=%s", (ruangan_clean,))
    items = cursor.fetchall()
    conn.close()
    return render_template('scan_result.html', items=items, ruangan=ruangan_clean)

@app.route('/generate_qr/<path:ruangan>')
def generate_qr(ruangan):
    ruangan_clean = unquote(ruangan)
    link = f"http://127.0.0.1:5000/scan/{ruangan_clean}"
    img = qrcode.make(link)
    filename = f"{ruangan_clean.replace(' ', '_')}.png"
    path = os.path.join(BARCODE_FOLDER, filename)
    img.save(path)
    return send_from_directory(BARCODE_FOLDER, filename)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)