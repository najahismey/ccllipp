import urllib.parse
import os
import json
import tempfile
import zipfile
import threading
import shutil
from flask import Flask, request, jsonify, send_from_directory, Response
from flask_cors import CORS
import yt_dlp
from curl_cffi import requests
from google import genai
import hashlib

import hardware
import face_tracker
import manual_crop

import sys
# Deteksi apakah aplikasi sedang berjalan sebagai .exe (PyInstaller) atau script biasa.
# PENTING: ini WAJIB dilakukan paling atas, sebelum path apapun (logs, uploads, dll)
# dihitung -- __file__ TIDAK bisa dipakai untuk itu saat sudah di-freeze jadi .exe
# (lihat penjelasan BASE_DIR/ASSET_DIR di bawah).
if getattr(sys, 'frozen', False):
    # Windows memakai folder di dekat executable. Pada macOS, bundle .app
    # sering berada di /Applications dan tidak boleh dipakai untuk data yang
    # berubah; simpan di lokasi resmi per-user agar uploads/log/lisensi aman.
    if sys.platform == 'darwin':
        BASE_DIR = os.environ.get(
            'CLIPOI_DATA_DIR',
            os.path.join(os.path.expanduser('~'), 'Library', 'Application Support', 'Clipoi')
        )
        os.makedirs(BASE_DIR, exist_ok=True)
    else:
        BASE_DIR = os.path.dirname(sys.executable)
    # _internal (via sys._MEIPASS) cuma untuk baca ASET BUNDLED (ffmpeg.exe, dist/),
    # bukan untuk file yang perlu ditulis saat runtime.
    ASSET_DIR = sys._MEIPASS
    gui_dir = os.path.join(ASSET_DIR, 'dist')
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    ASSET_DIR = BASE_DIR
    gui_dir = 'dist'

app = Flask(__name__, static_folder=gui_dir, static_url_path='/')

# PENTING: fix untuk bug PyInstaller + requests yang sudah dikenal luas --
# di sebagian setup Windows, requests/certifi gagal menemukan file sertifikat
# SSL (cacert.pem) saat di-bundle jadi .exe, munculnya persis sebagai
# "[WinError 2] The system cannot find the file specified" saat requests.post()
# ke server manapun (termasuk license.php). Ini TIDAK ADA HUBUNGANNYA dengan
# Imunify/WAF -- itu masalah terpisah. Fix: paksa requests pakai path cacert.pem
# yang sudah pasti valid dari certifi.where(), bukan mengandalkan auto-detect
# yang kadang gagal di lingkungan frozen/.exe.
try:
    import certifi
    os.environ['SSL_CERT_FILE'] = certifi.where()
    os.environ['REQUESTS_CA_BUNDLE'] = certifi.where()
except Exception:
    pass  # kalau ini gagal, requests akan tetap mencoba auto-detect seperti biasa

CORS(app)

import logging
from logging.handlers import RotatingFileHandler

# ==========================================
# 0. SISTEM LOGGING & ASYNC JOB
# ==========================================
# PENTING: log_dir HARUS pakai BASE_DIR (folder .exe / folder script), BUKAN
# os.path.dirname(os.path.abspath(__file__)) langsung -- saat aplikasi sudah
# di-bundle jadi .exe (PyInstaller), __file__ untuk skrip utama tidak mengarah
# ke folder nyata yang bisa ditulisi (ini yang menyebabkan error
# "FileNotFoundError: ...\\_internal\\logs" yang kamu alami).
log_dir = os.path.join(BASE_DIR, 'logs')
os.makedirs(log_dir, exist_ok=True)
logging.basicConfig(
    handlers=[RotatingFileHandler(os.path.join(log_dir, 'app.log'), maxBytes=1000000, backupCount=3)],
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Dictionary global untuk melacak status proses AI & Render
JOBS = {}

# ==========================================
# 0.5 DETEKSI HARDWARE (CPU tier + siapkan semaphore job paralel)
# ==========================================
HW_TIER = hardware.detect_tier()
# Batasi jumlah render-clip yang jalan BERSAMAAN sesuai spek PC, supaya PC
# kentang tidak dipaksa render beberapa video sekaligus sampai freeze.
RENDER_SEMAPHORE = threading.Semaphore(HW_TIER['max_concurrent_jobs'])

# ==========================================
# 1. AI WHISPER (LAZY-LOAD, OFFLINE MODE)
# ==========================================
# PENTING: model TIDAK di-load di sini lagi. Loading WhisperModel makan waktu
# beberapa detik (bahkan bisa lebih lama di build .exe), dan kalau dilakukan
# di sini (sebelum webview.start() di ujung file), jendela aplikasi jadi
# nunggu itu selesai dulu baru muncul -- itulah yang bikin app "lama kebuka".
# Sekarang model baru benar-benar di-load saat PERTAMA KALI dipakai (di
# background thread render/transcribe), lewat get_whisper_model() di bawah.
model_size = "small"  # WAJIB tetap 'small' di semua tier -- ini soal akurasi subtitle, bukan kecepatan.
_whisper_model = None
_whisper_lock = threading.Lock()

def get_whisper_model():
    global _whisper_model
    if _whisper_model is None:
        with _whisper_lock:
            if _whisper_model is None:  # cek lagi di dalam lock (race condition guard)
                try:
                    logger.info(f"Memuat Whisper Model '{model_size}' (baru dipakai sekarang, bukan saat startup)...")
                    from faster_whisper import WhisperModel
                    _whisper_model = WhisperModel(
                        model_size,
                        device="cpu",
                        compute_type="int8",
                        cpu_threads=HW_TIER['whisper_threads'],
                        num_workers=1
                    )
                    logger.info(f"Whisper Model '{model_size}' siap tempur! (tier={HW_TIER['name']}, threads={HW_TIER['whisper_threads']})")
                except Exception as e:
                    logger.error(f"Failed to load WhisperModel: {e}")
                    _whisper_model = False  # tandai "gagal load" (beda dari None="belum dicoba")
    return _whisper_model or None

# ==========================================
# 2. UTILITY FUNCTIONS
# ==========================================
def format_time(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    seconds_remaining = seconds % 60
    milliseconds = int((seconds_remaining - int(seconds_remaining)) * 1000)
    return f"{hours:02d}:{minutes:02d}:{int(seconds_remaining):02d},{milliseconds:03d}"

def format_ass_time(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    cs = int((secs - int(secs)) * 100)
    return f"{hours}:{minutes:02d}:{int(secs):02d}.{cs:02d}"

# Konfigurasi Uploads
# (BASE_DIR & ASSET_DIR sudah dideteksi di paling atas file, sebelum logging setup)
LICENSE_FILE = os.path.join(BASE_DIR, 'license.dat')

def find_bundled_tool(name):
    """Temukan tool yang dibundel aplikasi atau tersedia pada PATH OS.

    Build Windows membawa file *.exe, sedangkan build macOS membawa executable
    tanpa ekstensi. Urutan ini membuat kedua paket bekerja tanpa hard-code OS.
    """
    names = [f"{name}.exe", name] if os.name == 'nt' else [name, f"{name}.exe"]
    for candidate in names:
        bundled = os.path.join(ASSET_DIR, candidate)
        if os.path.isfile(bundled):
            return bundled
    found = shutil.which(name)
    if found:
        return found
    # Simpan kandidat yang paling masuk akal agar error subprocess tetap jelas.
    return os.path.join(ASSET_DIR, names[0])


# Tool video dapat berasal dari paket aplikasi atau instalasi sistem (Homebrew di macOS).
FFMPEG_PATH = find_bundled_tool('ffmpeg')
FFPROBE_PATH = find_bundled_tool('ffprobe')

app.config['UPLOAD_FOLDER'] = os.path.join(BASE_DIR, 'uploads')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Kunci FFmpeg ke dalam radar Windows menggunakan ASSET_DIR
os.environ["PATH"] = ASSET_DIR + os.pathsep + os.environ.get("PATH", "")

@app.route('/uploads/<path:filename>')
def serve_upload(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# ==========================================
# HELPER: yt-dlp EXTRACTION WITH CLIENT FALLBACK
# ==========================================
# YouTube sering mengubah cara kerja player client-nya (SABR streaming, PO Token,
# dsb). Client tunggal seperti 'android' saja gampang kena HTTP 403 karena
# URL streaming-nya butuh token tambahan yang tidak selalu tersedia.
# Solusinya: coba beberapa client berurutan, pakai yang pertama berhasil.
YT_PLAYER_CLIENTS_FALLBACK = ['tv', 'web_safari', 'web', 'android']

def extract_with_fallback(url, base_opts, do_download=True, logger_ref=None):
    """
    Coba ekstrak info/download dari yt-dlp dengan beberapa player_client
    secara berurutan. Mengembalikan (info, error) - salah satu None.
    base_opts: dict ydl_opts dasar TANPA 'extractor_args' (akan ditambahkan otomatis).
    """
    last_error = None
    cookies_path = os.path.join(BASE_DIR, 'cookies.txt')
    use_cookies = os.path.exists(cookies_path)

    for client in YT_PLAYER_CLIENTS_FALLBACK:
        opts = dict(base_opts)
        opts['extractor_args'] = {'youtube': {'player_client': [client]}}
        if use_cookies:
            opts['cookiefile'] = cookies_path

        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=do_download)
                return info, None
        except Exception as e:
            last_error = e
            msg = str(e).lower()
            if logger_ref:
                logger_ref.warning(f"yt-dlp gagal dengan client '{client}': {e}")
            # Kalau errornya bukan soal 403/format/bot, hentikan lebih awal
            # (misalnya URL tidak valid / video privat / dihapus)
            if not any(k in msg for k in ["403", "forbidden", "sign in", "bot", "format"]):
                break
            continue

    return None, last_error

@app.route('/api/download')
def download_file():
    file_url = request.args.get('url')
    title = request.args.get('title', 'Klip_Viral')
    
    if not file_url or not file_url.startswith('/uploads/'):
        return "URL tidak valid", 400
        
    filename = file_url.replace('/uploads/', '')
    # Bersihkan judul agar aman untuk nama file Windows/Mac
    safe_title = "".join(x for x in title if x.isalnum() or x in " -_").replace(" ", "_")

    # PENTING: gunakan ekstensi file yang SEBENARNYA (mis. .zip untuk Unduh Semua),
    # jangan dipaksa .mp4 — kalau dipaksa, file zip akan disimpan dengan nama .mp4
    # dan tidak bisa di-extract / tidak bisa dibuka dengan benar.
    _, real_ext = os.path.splitext(filename)
    if not real_ext:
        real_ext = '.mp4'

    return send_from_directory(
        app.config['UPLOAD_FOLDER'], 
        filename, 
        as_attachment=True, 
        download_name=f"{safe_title}{real_ext}"
    )

@app.route('/api/download-all', methods=['POST'])
def download_all():
    """
    Menggabungkan beberapa klip video menjadi satu file .zip di UPLOAD_FOLDER,
    lalu mengembalikan path-nya (/uploads/<nama>.zip) agar frontend bisa
    memicu download-nya lewat endpoint /api/download yang sudah ada.

    Body JSON yang diharapkan:
    { "clips": [ { "url": "/uploads/xxx.mp4", "title": "Judul Klip" }, ... ] }
    """
    data = request.json or {}
    clips = data.get('clips', [])

    if not clips or not isinstance(clips, list):
        return jsonify({'error': 'Tidak ada klip untuk diunduh'}), 400

    import uuid
    zip_id = uuid.uuid4().hex
    zip_filename = f"clips_{zip_id}.zip"
    zip_path = os.path.join(app.config['UPLOAD_FOLDER'], zip_filename)

    try:
        used_names = set()
        added_count = 0

        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for i, clip in enumerate(clips):
                file_url = (clip or {}).get('url', '')
                title = (clip or {}).get('title') or f'Klip_{i + 1}'

                # Validasi dasar: hanya izinkan file yang memang ada di folder uploads,
                # dan cegah path traversal (../).
                if not file_url or not file_url.startswith('/uploads/'):
                    continue

                filename = file_url.replace('/uploads/', '')
                if '..' in filename or filename.startswith('/'):
                    continue

                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                if not os.path.isfile(filepath):
                    continue

                # Bersihkan judul agar aman untuk nama file di Windows/Mac
                safe_title = "".join(x for x in title if x.isalnum() or x in " -_").replace(" ", "_")
                if not safe_title:
                    safe_title = f"Klip_{i + 1}"

                # Hindari nama file bentrok kalau ada judul klip yang sama
                arcname = f"{safe_title}.mp4"
                counter = 1
                while arcname in used_names:
                    arcname = f"{safe_title}_{counter}.mp4"
                    counter += 1
                used_names.add(arcname)

                zf.write(filepath, arcname=arcname)
                added_count += 1

        if added_count == 0:
            os.remove(zip_path)
            return jsonify({'error': 'Tidak ada file klip yang valid ditemukan'}), 404

        logger.info(f"Zip berisi {added_count} klip berhasil dibuat: {zip_filename}")
        return jsonify({'zip_url': f"/uploads/{zip_filename}", 'count': added_count})

    except Exception as e:
        logger.error(f"Gagal membuat zip download-all: {e}")
        if os.path.exists(zip_path):
            try:
                os.remove(zip_path)
            except Exception:
                pass
        return jsonify({'error': str(e)}), 500

@app.route('/api/upload-cookie', methods=['POST'])
def upload_cookie():
    if 'cookie_file' not in request.files:
        return jsonify({'error': 'Tidak ada file cookie yang diunggah'}), 400
    
    file = request.files['cookie_file']
    if file.filename == '':
        return jsonify({'error': 'File kosong'}), 400
        
    try:
        file.save(os.path.join(BASE_DIR, 'cookies.txt'))
        return jsonify({'success': True, 'message': 'Cookies berhasil diunggah'})
    except Exception as e:
        return jsonify({'error': f'Gagal mengunggah cookies: {str(e)}'}), 500

@app.route('/api/job-status/<job_id>', methods=['GET'])
def get_job_status(job_id):
    job = JOBS.get(job_id)
    if not job:
        return jsonify({'error': 'Job tidak ditemukan'}), 404
    return jsonify(job)

@app.route('/api/upload-video', methods=['POST'])
def upload_video():
    if 'video' not in request.files:
        return jsonify({'error': 'Tidak ada file video yang diunggah'}), 400
    
    file = request.files['video']
    if file.filename == '':
        return jsonify({'error': 'File kosong'}), 400

    try:
        import uuid
        video_id = uuid.uuid4().hex
        ext = os.path.splitext(file.filename)[1] or '.mp4'
        filename = f"local_{video_id}{ext}"
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        logger.info(f"Video lokal berhasil diunggah: {filename}")
        
        return jsonify({
            'video_id': video_id, 
            'filename': filename,
            'download_url': f"/uploads/{filename}",
            'title': file.filename,
            'duration': 0 # (Opsional: Nanti bisa dihitung presisi menggunakan ffprobe)
        })
    except Exception as e:
        logger.error(f"Gagal upload video lokal: {e}")
        return jsonify({'error': str(e)}), 500
        
# ==========================================
# 3. ROUTE: VERIFIKASI LISENSI
# ==========================================
import subprocess

# Fungsi pengambil ID unik laptop
def get_hardware_id():
    try:
        import winreg
        # MachineGuid: GUID unik per instalasi Windows, dibuat Windows sendiri
        # saat setup, dan tidak berubah selama OS tidak di-install ulang.
        # Tidak butuh subprocess sama sekali -> tidak ada risiko wmic hilang/deprecated.
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography")
        hwid, _ = winreg.QueryValueEx(key, "MachineGuid")
        winreg.CloseKey(key)
        return hwid.strip()
    except Exception:
        # Fallback kalau registry entah kenapa tidak bisa dibaca (jarang terjadi)
        import uuid
        return str(uuid.getnode())

@app.route('/api/verify-license', methods=['POST'])
def verify_license():
    data = request.json
    license_key = data.get('license_key', '')
    
    if not license_key:
        return jsonify({"error": "Kunci lisensi tidak boleh kosong"}), 400
        
    hardware_id = get_hardware_id()
    
    # Tembak ke server PHP aifounder.id
    api_url = "https://aifounder.id/api/license.php?action=verify"
    payload = {
        "license_key": license_key,
        "hardware_id": hardware_id
    }
    
    # KUNCI JAWABAN DARI TEST_API: Gunakan header aplikasi native
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'application/json, text/plain, */*',
        'Content-Type': 'application/json',
        'Accept-Language': 'en-US,en;q=0.9,id;q=0.8',
        'Referer': 'https://aifounder.id/',
        'Origin': 'https://aifounder.id',
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'same-origin',
        # 'Connection' SENGAJA tidak diisi manual -- curl_cffi + impersonate
        # sudah mengatur ini otomatis sesuai HTTP/2. Kalau diisi manual,
        # nilainya bukan menimpa tapi malah DITAMBAHKAN ke header HTTP/2
        # yang sudah ada (jadi "Upgrade, HTTP2-Settings,keep-alive" yang
        # rusak/tidak pernah dikirim browser asli manapun -- sudah dites).
    }
    
    try:
        # Eksekusi tanpa verify=False agar SSL dicek normal seperti di script test
        response = requests.post(api_url, json=payload, headers=headers, timeout=15, impersonate="chrome120")
        
        try:
            result = response.json()
        except Exception as json_err:
            logger.error(
                f"verify-license: server PHP balas non-JSON (kemungkinan diblokir WAF/Imunify). "
                f"HTTP status upstream={response.status_code}, body awal={response.text[:200]!r}"
            )
            return jsonify({"error": f"Server PHP Error (Status {response.status_code}): {response.text[:50]}"}), 500
        
        if result.get("success"):
            with open(LICENSE_FILE, 'w') as f:
                f.write(license_key)
                
            return jsonify({"success": True, "message": result.get("message")}), 200
        else:
            # PENTING: log alasan penolakan yang SEBENARNYA dari server (bukan cuma
            # status 403 di log Werkzeug) -- supaya ketahuan ini beneran key
            # salah/sudah dipakai, atau WAF Imunify yang balas JSON generik.
            masked_key = (license_key[:4] + '...' + license_key[-4:]) if len(license_key) > 8 else '****'
            logger.warning(
                f"verify-license ditolak. key={masked_key} hwid={hardware_id} "
                f"upstream_status={response.status_code} response_body={result}"
            )
            return jsonify({"error": result.get("message")}), 403
            
    except Exception as e:
        logger.error(f"verify-license: exception saat menghubungi server lisensi: {e}")
        return jsonify({"error": f"Sistem Gagal: {str(e)}"}), 500
@app.route('/api/get-hwid', methods=['GET'])
def api_get_hwid():
    """Route untuk mengambil HWID agar bisa ditampilkan di UI React dan dicopy user"""
    return jsonify({"hardware_id": get_hardware_id()}), 200

@app.route('/api/verify-license-manual', methods=['POST'])
def verify_license_manual():
    """Route untuk memvalidasi kode aktivasi manual secara luring (tanpa internet ke server)"""
    data = request.json
    license_key = data.get('license_key', '').strip()
    activation_code = data.get('activation_code', '').strip()
    
    if not license_key or not activation_code:
        return jsonify({"error": "License Key dan Kode Aktivasi tidak boleh kosong"}), 400
        
    hardware_id = get_hardware_id()
    
    # RUMUS RAHASIA: Gabungan Key + HWID + Kata Sandi Unik
    # Kata sandi unik ini bebas kamu ganti, TAPI HARUS SAMA dengan yang di PHP nanti!
    secret_string = f"{license_key}{hardware_id}KREATIFIA_FAST_AFF_2026"
    
    # Enkripsi ke MD5 lalu jadikan huruf besar semua
    expected_code = hashlib.md5(secret_string.encode('utf-8')).hexdigest().upper()
    
    if activation_code.upper() == expected_code:
        # Jika kode cocok, langsung buatkan file lisensinya (Sukses!)
        with open(LICENSE_FILE, 'w') as f:
            f.write(license_key)
            
        return jsonify({"success": True, "message": "Aktivasi manual berhasil! Selamat datang."}), 200
    else:
        return jsonify({"error": "Kode Aktivasi tidak valid atau tidak cocok dengan komputer ini."}), 403
        
@app.route('/api/check-license', methods=['GET'])
def check_license():
    """Route satpam untuk dicek otomatis saat aplikasi pertama kali dibuka"""
    # 1. Cek apakah user pernah login sebelumnya
    if not os.path.exists(LICENSE_FILE):
        return jsonify({"valid": False, "message": "Belum login"}), 401
        
    # 2. Jika pernah, baca lisensi terakhir yang tersimpan
    with open(LICENSE_FILE, 'r') as f:
        license_key = f.read().strip()
        
    hardware_id = get_hardware_id()
    api_url = "https://aifounder.id/api/license.php?action=verify"
    payload = {"license_key": license_key, "hardware_id": hardware_id}
    # PENTING: samakan dengan header di verify_license() -- endpoint yang dipanggil
    # SAMA PERSIS (license.php?action=verify), jadi headernya juga harus sama.
    # Sebelumnya di sini masih pakai User-Agent browser palsu yang berbeda dari
    # verify_license(), yang membuat sebagian user lolos saat aktivasi awal tapi
    # ke-block Imunify lagi setiap kali check-license otomatis jalan.
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'application/json, text/plain, */*',
        'Content-Type': 'application/json',
        'Accept-Language': 'en-US,en;q=0.9,id;q=0.8',
        'Referer': 'https://aifounder.id/',
        'Origin': 'https://aifounder.id',
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'same-origin',
    }
    
    try:
        response = requests.post(api_url, json=payload, headers=headers, timeout=10, impersonate="chrome120")
        result = response.json()
        
        if result.get("success"):
            return jsonify({"valid": True, "license_key": license_key}), 200
        else:
            # 3. JIKA LISENSI DI-REVOKE DARI SERVER: Hapus memori lokal & tolak akses!
            if os.path.exists(LICENSE_FILE):
                os.remove(LICENSE_FILE)
            return jsonify({"valid": False, "message": "Lisensi dicabut atau kadaluarsa"}), 401
            
    except Exception as e:
        # Toleransi Offline: Jika server PHP-mu sedang down/maintenance, 
        # biarkan user jujur tetap bisa pakai aplikasinya sementara waktu.
        return jsonify({"valid": True, "message": "Server lisensi offline, menggunakan sesi lokal."}), 200
        
# ==========================================
# 4. ROUTE: CORE AI & VIDEO GENERATOR
# ==========================================
@app.route('/api/get-video', methods=['POST'])
def get_video():
    data = request.json
    url = data.get('url')
    if not url:
        return jsonify({'error': 'URL wajib diisi'}), 400

    base_opts = {
        'format': 'bv*+ba/b',
        'nocheckcertificate': True,
        'geo_bypass': True,
        'restrictfilenames': True,
        'http_headers': {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'},
        'merge_output_format': 'mp4',
        'outtmpl': os.path.join(app.config['UPLOAD_FOLDER'], '%(id)s.%(ext)s'),
        'postprocessor_args': ['-movflags', 'faststart'],
        'quiet': True,
        'no_warnings': True,
        'ffmpeg_location': FFMPEG_PATH
    }

    info, error = extract_with_fallback(url, base_opts, do_download=True, logger_ref=logger)

    if info is not None:
        if 'entries' in info:
            info = info['entries'][0]
        video_id = info.get('id')
        return jsonify({
            'title': info.get('title', 'Unknown Title'),
            'duration': info.get('duration', 0),
            'download_url': f"/uploads/{video_id}.mp4"
        })

    # Semua client gagal
    error_msg = str(error).lower() if error else ''
    print(f"YT-DLP Error (semua client gagal): {error}")
    cookies_exist = os.path.exists(os.path.join(BASE_DIR, 'cookies.txt'))
    if ("sign in" in error_msg or "bot" in error_msg) and not cookies_exist:
        return jsonify({
            'error': 'AUTH_REQUIRED',
            'message': 'Video ini diblokir YouTube. Silakan letakkan file cookies.txt yang masih valid (baru diekspor) di folder aplikasi untuk melanjutkan.'
        }), 401
    elif "sign in" in error_msg or "bot" in error_msg:
        # Cookies sudah ada tapi tetap gagal -> ini BUKAN masalah cookies lagi,
        # tapi karena yt-dlp butuh JS runtime (Deno) + package yt-dlp-ejs untuk
        # memecahkan tantangan PO Token YouTube. Jangan minta upload cookies lagi.
        return jsonify({
            'error': f'YouTube tetap menolak walau cookies sudah ada. Kemungkinan besar yt-dlp butuh JS runtime (Deno) terpasang plus package yt-dlp-ejs untuk memproses token verifikasi YouTube. Detail: {error}'
        }), 500
    elif "403" in error_msg or "forbidden" in error_msg:
        return jsonify({
            'error': f'YouTube menolak akses (403 Forbidden). Ini biasanya karena versi yt-dlp sudah usang atau cookies kedaluwarsa. Coba update yt-dlp atau gunakan cookies.txt yang baru. Detail: {error}'
        }), 500
    else:
        return jsonify({'error': f'Gagal memproses URL: {error}'}), 500

@app.route('/api/stream')
def stream_video():
    video_url = request.args.get('url')
    if not video_url:
        return jsonify({'error': 'URL missing'}), 400
        
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
        'Referer': 'https://www.youtube.com/',
        'Origin': 'https://www.youtube.com/',
        'Accept': '*/*',
        'Accept-Encoding': 'identity',
        'Connection': 'keep-alive'
    }
    if 'Range' in request.headers:
        headers['Range'] = request.headers['Range']

    if video_url.startswith('/uploads/'):
        return serve_upload(video_url.split('/uploads/')[1])

    try:
        req = requests.get(video_url, headers=headers, stream=True, timeout=10)
        return Response(
            req.iter_content(chunk_size=1024 * 1024),
            status=req.status_code,
            headers={
                'Content-Type': req.headers.get('Content-Type', 'video/mp4'),
                'Accept-Ranges': 'bytes',
                'Content-Range': req.headers.get('Content-Range', ''),
                'Content-Length': req.headers.get('Content-Length', '')
            }
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/analyze-video', methods=['POST'])
def analyze_video():
    data = request.json
    url = data.get('url')
    clip_count = data.get('clip_count', 3)
    duration = data.get('duration', 60)
    gemini_api_key = data.get('gemini_api_key', '').strip()
        
    if not url:
        return jsonify({'error': 'URL wajib diisi'}), 400

    api_key = gemini_api_key if gemini_api_key else os.environ.get('GEMINI_API_KEY')
    
    audio_path = None
    gemini_file = None
        
    try:
        import uuid
        import subprocess
        temp_id = uuid.uuid4().hex
        audio_path = None
        
        if url.startswith('/uploads/'):
            # JIKA VIDEO LOKAL: Ekstrak audio langsung pakai FFmpeg
            import urllib.parse
            filename = urllib.parse.unquote(url).replace('/uploads/', '').split('?')[0]
            input_video_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            audio_path = os.path.join(app.config['UPLOAD_FOLDER'], f"temp_audio_{temp_id}.mp3")
            
            try:
                cmd = [FFMPEG_PATH, '-y', '-i', input_video_path, '-q:a', '0', '-map', 'a', audio_path]
                startupinfo = hardware.get_startupinfo()
                subprocess.run(cmd, check=True, startupinfo=startupinfo, creationflags=hardware.get_priority_creationflags())
            except subprocess.CalledProcessError as e:
                return jsonify({'error': f'Gagal mengekstrak audio lokal: {str(e)}'}), 500
        else:
            # JIKA YOUTUBE: Download audio mentah lalu konversi manual
            raw_outtmpl = os.path.join(app.config['UPLOAD_FOLDER'], f"temp_raw_{temp_id}.%(ext)s")
            base_opts = {
                'format': 'ba/b',
                'outtmpl': raw_outtmpl,
                'restrictfilenames': True,
                'quiet': True,
                'no_warnings': True,
                'ffmpeg_location': FFMPEG_PATH
            }
            info, extract_error = extract_with_fallback(url, base_opts, do_download=True, logger_ref=logger)
            if info is not None:
                import glob
                # 1. Cari file mentah hasil download yt-dlp (bisa .webm, .m4a, dll)
                raw_files = glob.glob(os.path.join(app.config['UPLOAD_FOLDER'], f"temp_raw_{temp_id}.*"))
                
                if not raw_files:
                    return jsonify({'error': 'Sistem gagal menemukan file audio mentah setelah proses unduhan YouTube selesai.'}), 500
                    
                raw_file = raw_files[0]
                audio_path = os.path.join(app.config['UPLOAD_FOLDER'], f"temp_audio_{temp_id}.mp3")
                
                # 2. Konversi MANUAL ke MP3 menggunakan FFmpeg agar file dijamin 100% ada
                try:
                    cmd = [FFMPEG_PATH, '-y', '-i', raw_file, '-q:a', '0', '-map', 'a', audio_path]
                    startupinfo = hardware.get_startupinfo()
                    subprocess.run(cmd, check=True, startupinfo=startupinfo, creationflags=hardware.get_priority_creationflags())
                except subprocess.CalledProcessError as e:
                    return jsonify({'error': f'Gagal meracik format audio: {str(e)}'}), 500
                finally:
                    # Hapus file mentah untuk menghemat ruang penyimpanan
                    try: os.remove(raw_file)
                    except: pass
            else:
                e = extract_error
                error_msg = str(e).lower()
                cookies_exist = os.path.exists(os.path.join(BASE_DIR, 'cookies.txt'))
                if ("sign in" in error_msg or "bot" in error_msg) and not cookies_exist:
                    logger.warning("Bot detection terpicu di tahap analisis audio.")
                    return jsonify({
                        'error': 'AUTH_REQUIRED', 
                        'message': 'Video ini diblokir YouTube saat diproses. Silakan klik tombol ini untuk mengunggah file cookies.txt.'
                    }), 401
                elif "sign in" in error_msg or "bot" in error_msg:
                    logger.warning(f"Cookies sudah ada tapi tetap terkena bot-check: {e}")
                    return jsonify({
                        'error': f'YouTube tetap menolak walau cookies sudah ada. Kemungkinan besar yt-dlp butuh JS runtime (Deno) terpasang plus package yt-dlp-ejs. Detail: {e}'
                    }), 500
                if "403" in error_msg or "forbidden" in error_msg:
                    logger.warning(f"403 Forbidden di semua player client saat analisis audio: {e}")
                    return jsonify({
                        'error': f'YouTube menolak akses (403 Forbidden) di semua mode client. Kemungkinan besar yt-dlp perlu diupdate ke versi terbaru, atau cookies.txt sudah kedaluwarsa. Detail: {e}'
                    }), 500
                # Jika eror lain selain bot
                return jsonify({'error': f'Gagal mendownload audio YouTube: {str(e)}'}), 500
                
        if not api_key:
            # ==========================================
            # MODE OFFLINE (Tanpa API Key)
            # ==========================================
            from pydub import AudioSegment
            AudioSegment.converter = FFMPEG_PATH
            import pydub.utils
            pydub.utils.get_prober_name = lambda: FFPROBE_PATH
            audio = AudioSegment.from_file(audio_path)
            
            chunk_length_ms = duration * 1000
            chunks = []
            
            for i in range(0, max(1, len(audio) - chunk_length_ms + 1), chunk_length_ms):
                chunk = audio[i:i+chunk_length_ms]
                chunks.append({
                    'start': i // 1000,
                    'end': (i + len(chunk)) // 1000,
                    'rms': chunk.rms,
                    'audio_chunk': chunk
                })
                
            chunks = sorted(chunks, key=lambda x: x['rms'], reverse=True)[:clip_count]
            chunks = sorted(chunks, key=lambda x: x['start'])
            
            baseline_rms = audio.rms
            
            result = []
            for i, chunk in enumerate(chunks):
                score = 70
                if chunk['rms'] > baseline_rms * 1.5:
                    score += 10
                    
                caption = "Momen dengan aktivitas tinggi terdeteksi secara luring."
                
                if get_whisper_model():
                    temp_wav = os.path.join(app.config['UPLOAD_FOLDER'], f"temp_chunk_{uuid.uuid4().hex}.wav")
                    chunk['audio_chunk'].export(temp_wav, format="wav")
                    
                    segments, info = get_whisper_model().transcribe(temp_wav, vad_filter=True)
                    transcribed_text = " ".join([s.text.strip() for s in segments])
                    
                    try:
                        os.remove(temp_wav)
                    except:
                        pass
                        
                    if transcribed_text:
                        caption = transcribed_text[:150]
                        lower_text = transcribed_text.lower()
                        triggers = ['rahasia', 'ternyata', 'jangan', 'gila', 'fakta', 'bocoran']
                        if any(t in lower_text for t in triggers):
                            score += 15
                            
                score = min(score, 99)
                
                result.append({
                    'start': chunk['start'],
                    'end': chunk['end'],
                    'title': f"⚡ Klip Cepat {i+1}",
                    'caption': caption,
                    'viral_score': score
                })
                
            return jsonify(result)

        # ==========================================
        # MODE AI PREMIUM (Dengan Gemini)
        # ==========================================
        client = genai.Client(api_key=api_key)
        gemini_file = client.files.upload(path=audio_path)
        
        import time
        max_retries = 150  # Maksimal tunggu 5 menit (150 x 2 detik)
        retries = 0

        while retries < max_retries:
            try:
                gemini_file = client.files.get(name=gemini_file.name)
            except Exception as e:
                logger.warning(f"Gagal cek status file Gemini (akan dicoba lagi): {e}")
                time.sleep(2)
                retries += 1
                continue

            # MULAI DARI SINI DIGESER KE KANAN 1 TAB
            if gemini_file.state.name == "ACTIVE":
                break
            elif gemini_file.state.name == "FAILED":
                return jsonify({'error': 'Gemini gagal memproses file audio.'}), 500

            time.sleep(2)
            retries += 1

        if retries >= max_retries:
            return jsonify({'error': 'Timeout! Google Gemini terlalu lama merespons.'}), 500
        
        prompt = f"""You are an expert video editor. I have provided an audio track of a video.
Please find the {clip_count} most interesting or viral moments in the video.
Each clip should be around {duration} seconds long.
Return the result in pure JSON format containing an array of objects.
Do NOT wrap the JSON in markdown code blocks like ```json. Just output the raw JSON array.
Each object must have the following keys:
- "start": the start time in seconds (number)
- "end": the end time in seconds (number)
- "title": a catchy title for the clip
- "caption": a brief caption or summary for the clip
"""
        response = client.models.generate_content(
            model='gemini-3.1-flash-lite',
            contents=[gemini_file, prompt]
        )
        
        result_text = response.text.strip() if response.text else ""
        if not result_text:
            return jsonify({'error': 'Gemini mengembalikan respons kosong.'}), 500
            
        if result_text.startswith("```json"):
            result_text = result_text[7:]
        if result_text.startswith("```"):
            result_text = result_text[3:]
        if result_text.endswith("```"):
            result_text = result_text[:-3]
            
        return jsonify(json.loads(result_text.strip()))
        
    except Exception as e:
        return jsonify({'error': f'Gagal menganalisis video: {str(e)}'}), 500
    finally:
        if gemini_file and api_key:
            try: client.files.delete(name=gemini_file.name)
            except: pass
        if audio_path and os.path.exists(audio_path):
            try: os.remove(audio_path)
            except: pass

@app.route('/api/trim-video', methods=['POST'])
def trim_video():
    data = request.json
    video_url = data.get('video_url')
    start = data.get('start')
    duration = data.get('duration')
    
    if not video_url or start is None or not duration:
        return jsonify({'error': 'Missing parameters'}), 400

    # PERBAIKAN: Bersihkan URL dari enkripsi dan embel-embel streaming
    decoded_url = urllib.parse.unquote(video_url)
    filename = decoded_url.split('/uploads/')[-1].split('?')[0]
    filename = os.path.basename(filename) # Pastikan hanya mengambil nama filenya saja
    
    input_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    
    import uuid, subprocess
    output_filename = f"clip_{uuid.uuid4().hex}.mp4"
    output_path = os.path.join(app.config['UPLOAD_FOLDER'], output_filename)
    
    try:
        cmd = [
            FFMPEG_PATH, '-y',
            '-ss', str(start),
            '-i', input_path,
            '-t', str(duration),
            '-c:v', 'libx264',
            '-preset', 'ultrafast',
            '-crf', '15',
            '-c:a', 'aac',
            '-b:a', '128k',
            output_path
        ]
        import subprocess
        startupinfo = hardware.get_startupinfo()
        
        subprocess.run(cmd, check=True, startupinfo=startupinfo, creationflags=hardware.get_priority_creationflags())
        return jsonify({'download_url': f"/uploads/{output_filename}"})
    except subprocess.CalledProcessError as e:
        return jsonify({'error': f"FFmpeg trim failed: {e}"}), 500
    except Exception as e:
        return jsonify({'error': str(e)}), 500

def get_ass_animation_tag(animation_style, word=None):
    if animation_style == 'pop':
        return r"{\fscx120\fscy120\t(0,100,\fscx100\fscy100)}"
    elif animation_style == 'fade':
        return r"{\fad(200,200)}"
    elif animation_style == 'typewriter' and word is not None:
        if isinstance(word, dict):
            start_time = word.get('start', 0)
            end_time = word.get('end', 1)
        else:
            start_time = getattr(word, 'start', 0)
            end_time = getattr(word, 'end', 1)
        dur = int(max(0.01, end_time - start_time) * 100)
        return r"{\k" + str(dur) + r"}"
    return ""

def process_render_clip(job_id, clip_url, settings):
    with RENDER_SEMAPHORE:
        hardware.lower_current_thread_priority()
        try:
            JOBS[job_id]['status'] = 'processing'
            JOBS[job_id]['progress'] = 10
            
            import urllib.parse
            decoded_url = urllib.parse.unquote(clip_url)
            filename = decoded_url.split('/uploads/')[-1].split('?')[0]
            filename = os.path.basename(filename)
            input_absolute_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            
            import uuid, subprocess
            output_filename = f"rendered_{uuid.uuid4().hex}.mp4"
            
            filters = []
            srt_path = None

            # --- CROP: manual (kalau user set keyframe sendiri) > face tracking > center-crop ---
            visual_settings = settings.get('visual', {}) or {}
            visual_mode = visual_settings.get('mode', 'auto')
            manual_keyframes = visual_settings.get('keyframes') or []

            crop_filter = None

            if visual_mode == 'manual' and manual_keyframes:
                crop_filter = manual_crop.get_manual_crop_filter(
                    input_absolute_path, manual_keyframes, crop_w=1080, crop_h=1920
                )
                if crop_filter:
                    logger.info(f"[{job_id}] Crop MANUAL dari {len(manual_keyframes)} keyframe user diterapkan (override face tracking).")
                else:
                    logger.warning(f"[{job_id}] Crop manual gagal dibangun, fallback ke face tracking/center-crop.")

            if not crop_filter:
                dynamic_crop = face_tracker.get_dynamic_crop_filter(
                    input_absolute_path, crop_w=1080, crop_h=1920
                )
                if dynamic_crop:
                    crop_filter = f"scale=-1:1920:flags=lanczos,{dynamic_crop}"
                    logger.info(f"[{job_id}] Face tracking aktif, crop dinamis mengikuti wajah.")
                else:
                    crop_filter = "scale=-1:1920:flags=lanczos,crop=1080:1920"
                    logger.info(f"[{job_id}] Face tracking tidak aktif/tidak ada wajah, pakai center-crop.")

            filters.append(crop_filter)
            
            teks = settings.get('teks', {})
            sub_color = teks.get('subColor', '&H00FFFFFF')
            sub_size = int(float(teks.get('subSize', 40)))
            sub_margin_v = int(float(teks.get('subMarginV', 410)))
            text_style = teks.get('textStyle', '')
            caption_style = teks.get('caption_style', 'sentence') # Mode baru dari PRD v2
            animation_style = teks.get('animationStyle', 'static') # Animasi Teks Baru!
            
            watermark = teks.get('watermark', '')
            wm_color = teks.get('wmColor', 'white')
            wm_x = int(float(teks.get('wmX', 20)))
            wm_y = int(float(teks.get('wmY', 20)))
            wm_size = int(float(teks.get('wmSize', 40)))
            
            srt_content = teks.get('srtContent', '').strip()
            
            if not srt_content and teks.get('autoSubtitle') and get_whisper_model():
                JOBS[job_id]['progress'] = 30
                logger.info(f"[{job_id}] Memulai Whisper Transcribe (Dual Mode)")
                
                segments, info = get_whisper_model().transcribe(input_absolute_path, beam_size=5, word_timestamps=True, vad_filter=True)
                segments_list = list(segments) # Ubah ke list agar bisa di-loop 2 kali
                
                # 1. Generate SRT Per Kalimat
                idx = 1
                gen_sentence = ""
                for segment in segments_list:
                    gen_sentence += f"{idx}\n{format_time(segment.start)} --> {format_time(segment.end)}\n{segment.text.strip()}\n\n"
                    idx += 1
                
                # 2. Generate SRT Per Kata
                idx = 1
                gen_word = ""
                for segment in segments_list:
                    if getattr(segment, 'words', None):
                        for word in segment.words:
                            gen_word += f"{idx}\n{format_time(word.start)} --> {format_time(word.end)}\n{word.word.strip()}\n\n"
                            idx += 1
                    else:
                        gen_word += f"{idx}\n{format_time(segment.start)} --> {format_time(segment.end)}\n{segment.text.strip()}\n\n"
                        idx += 1

                # 3. Generate SRT Per Dua Kata
                idx_two = 1
                gen_two_words = ""
                for segment in segments_list:
                    if getattr(segment, 'words', None):
                        words = segment.words
                        for i in range(0, len(words), 2):
                            word1 = words[i]
                            if i + 1 < len(words):
                                word2 = words[i+1]
                                start_t = format_time(word1.start)
                                end_t = format_time(word2.end)
                                text_pair = f"{word1.word.strip()} {word2.word.strip()}"
                            else:
                                start_t = format_time(word1.start)
                                end_t = format_time(word1.end)
                                text_pair = word1.word.strip()
                            gen_two_words += f"{idx_two}\n{start_t} --> {end_t}\n{text_pair}\n\n"
                            idx_two += 1
                    else:
                        gen_two_words += f"{idx_two}\n{format_time(segment.start)} --> {format_time(segment.end)}\n{segment.text.strip()}\n\n"
                        idx_two += 1

                 # Tentukan srt_content yang aktif untuk dirender sekarang
                if caption_style == 'word_by_word':
                    srt_content = gen_word
                elif caption_style == 'two_words':
                    srt_content = gen_two_words
                else:
                    srt_content = gen_sentence
            
                # 4. Generate ASS Events (Animasi Pop & Highlight)
                gen_ass_events = ""
                for segment in segments_list:
                    if getattr(segment, 'words', None):
                        words = segment.words
                        chunk_size = 5 # Kelompokkan 5 kata per layar
                        for i in range(0, len(words), chunk_size):
                            chunk = words[i:i+chunk_size]
                            for j, active_word in enumerate(chunk):
                                w_start = format_ass_time(active_word.start)
                                w_end = format_ass_time(active_word.end)
                                line_text = ""
                                for k, w in enumerate(chunk):
                                    text_upper = w.word.strip().upper()
                                    if j == k:
                                        # Kata aktif membesar 120% dan disisipkan placeholder warna
                                        line_text += f"{{\\c[SUB_COLOR]\\fscx120\\fscy120}}{text_upper}{{\\r}} "
                                    else:
                                        line_text += f"{text_upper} "
                                anim_tag = get_ass_animation_tag(animation_style, active_word)
                                final_line = anim_tag + line_text.strip()
                                gen_ass_events += f"Dialogue: 0,{w_start},{w_end},Default,,0,0,0,,{final_line}\n"
                    else:
                        w_start = format_ass_time(segment.start)
                        w_end = format_ass_time(segment.end)
                        text_upper = segment.text.strip().upper()
                        anim_tag = get_ass_animation_tag(animation_style, segment)
                        final_line = anim_tag + f"{{\\c[SUB_COLOR]\\fscx120\\fscy120}}{text_upper}{{\\r}}"
                        gen_ass_events += f"Dialogue: 0,{w_start},{w_end},Default,,0,0,0,,{final_line}\n"

                # Tentukan srt_content yang aktif untuk dirender sekarang (termasuk animated)
                if caption_style == 'word_by_word':
                    srt_content = gen_word
                elif caption_style == 'two_words':
                    srt_content = gen_two_words
                elif caption_style == 'animated':
                    srt_content = gen_ass_events
                else:
                    srt_content = gen_sentence
            
                # Simpan TRIPLE SRT ke Job untuk dikembalikan ke React
                JOBS[job_id]['srt_sentence'] = gen_sentence
                JOBS[job_id]['srt_word'] = gen_word
                JOBS[job_id]['srt_two_words'] = gen_two_words
                JOBS[job_id]['srt_ass'] = gen_ass_events

            if srt_content:
                JOBS[job_id]['progress'] = 60
            
                if caption_style == 'animated':
                    ass_filename = f"sub_{uuid.uuid4().hex}.ass"
                    ass_path = os.path.join(app.config['UPLOAD_FOLDER'], ass_filename)
                
                    # Timpa placeholder warna dengan pilihan user
                    final_ass_events = srt_content.replace("[SUB_COLOR]", sub_color)
                
                    ass_header = f"""[Script Info]
    ScriptType: v4.00+
    PlayResX: 1080
    PlayResY: 1920

    [V4+ Styles]
    Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
    Style: Default,Arial,{sub_size},&H00FFFFFF,{sub_color},&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,3,2,80,80,{sub_margin_v},1

    [Events]
    Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
    """
                    with open(ass_path, 'w', encoding='utf-8') as f:
                        f.write(ass_header + final_ass_events)
                    
                    filters.append(f"ass='{ass_filename}'")
                    srt_path = ass_path
                else:
                    if text_style == 'hormozi':
                        lines = srt_content.split('\n')
                        for i, line in enumerate(lines):
                            if not line.isdigit() and '-->' not in line and line.strip() != '':
                                lines[i] = line.upper()
                        srt_content = '\n'.join(lines)
            
                    srt_filename = f"sub_{uuid.uuid4().hex}.srt"
                    srt_path = os.path.join(app.config['UPLOAD_FOLDER'], srt_filename)
                    with open(srt_path, 'w', encoding='utf-8') as f:
                        f.write(srt_content)
                
                    style = f"fontsdir=/:force_style='PlayResX=1080,PlayResY=1920,FontName=Arial,Bold=1,FontSize={sub_size},PrimaryColour={sub_color},OutlineColour=&H00000000,Outline=2,Shadow=1,Alignment=2,MarginV={sub_margin_v},MarginL=80,MarginR=80,WrapStyle=0'"
                    if text_style == 'hormozi':
                        style = f"fontsdir=/:force_style='PlayResX=1080,PlayResY=1920,FontName=Arial,Bold=1,FontSize={int(sub_size * 1.2)},PrimaryColour={sub_color},OutlineColour=&H00000000,BorderStyle=1,Outline=5,Shadow=3,Alignment=2,MarginV={sub_margin_v},MarginL=80,MarginR=80,WrapStyle=0'"
                    elif text_style == 'yellow_box':
                        style = f"fontsdir=/:force_style='PlayResX=1080,PlayResY=1920,FontName=Arial,Bold=1,FontSize={sub_size},PrimaryColour=&H00000000,OutlineColour={sub_color},BackColour={sub_color},BorderStyle=3,Outline=15,Shadow=0,Alignment=2,MarginV={sub_margin_v},MarginL=80,MarginR=80,WrapStyle=0'"
                    
                    filters.append(f"subtitles={srt_filename}:{style}")
            
            if watermark:
                # Jangan mengunci font ke path Windows. FFmpeg akan memilih font
                # sistem (Fontconfig/CoreText) yang tersedia di OS pengguna.
                filters.append(f"drawtext=text='{watermark}':fontsize={wm_size}:fontcolor={wm_color}:x={wm_x}:y={wm_y}:shadowcolor=black:shadowx=2:shadowy=2")
            
            cmd = [FFMPEG_PATH, '-y', '-i', filename]
            if filters:
                cmd.extend(['-vf', ",".join(filters)])

            # --- ENCODER: pakai GPU (NVENC/QSV/AMF) kalau benar-benar berfungsi
            # di device ini, kalau tidak fallback ke CPU (libx264) dengan preset
            # yang disesuaikan tier hardware.
            encoder_info = hardware.detect_video_encoder(FFMPEG_PATH)
            cmd.extend(['-c:v', encoder_info['codec']])
            if encoder_info['is_gpu']:
                cmd.extend(encoder_info['extra_args'])
                logger.info(f"[{job_id}] Render pakai GPU encoder: {encoder_info['codec']}")
            else:
                cmd.extend(['-preset', HW_TIER['cpu_preset'], '-crf', '18'])
                logger.info(f"[{job_id}] Render pakai CPU (libx264), preset={HW_TIER['cpu_preset']}")

            cmd.extend([
                '-pix_fmt', 'yuv420p', '-movflags', 'faststart', '-c:a', 'aac', '-b:a', '128k',
                output_filename
            ])
    
            startupinfo = hardware.get_startupinfo()
 
            JOBS[job_id]['progress'] = 80 # Info ke UI: Sedang Ekspor FFmpeg
            subprocess.run(
                cmd, check=True, cwd=app.config['UPLOAD_FOLDER'],
                startupinfo=startupinfo,
                creationflags=hardware.get_priority_creationflags(),
            )
        
            JOBS[job_id]['status'] = 'done'
            JOBS[job_id]['progress'] = 100
            JOBS[job_id]['result_url'] = f"/uploads/{output_filename}"
            JOBS[job_id]['srt_content'] = srt_content
            JOBS[job_id]['srt_sentence'] = JOBS[job_id].get('srt_sentence', srt_content)
            JOBS[job_id]['srt_word'] = JOBS[job_id].get('srt_word', srt_content)
            JOBS[job_id]['srt_two_words'] = JOBS[job_id].get('srt_two_words', srt_content)
            JOBS[job_id]['srt_ass'] = JOBS[job_id].get('srt_ass', srt_content)
        
            logger.info(f"[{job_id}] Render selesai sempurna.")
        
        except subprocess.CalledProcessError as e:
            logger.error(f"[{job_id}] FFmpeg gagal: {e}")
            JOBS[job_id]['status'] = 'failed'
            JOBS[job_id]['error'] = f"FFmpeg render failed: {e}"
        except Exception as e:
            logger.error(f"[{job_id}] Sistem gagal: {e}")
            JOBS[job_id]['status'] = 'failed'
            JOBS[job_id]['error'] = str(e)
        finally:
            if srt_path and os.path.exists(srt_path):
                try: os.remove(srt_path)
                except: pass


@app.route('/api/render-clip', methods=['POST'])
def render_clip():
    data = request.json
    clip_url = data.get('clip_url')
    settings = data.get('settings', {})
    
    if not clip_url:
        return jsonify({'error': 'Missing clip_url'}), 400

    import uuid
    job_id = uuid.uuid4().hex
    
    # Inisialisasi Job di memori
    JOBS[job_id] = {'status': 'pending', 'progress': 0, 'result_url': None, 'srt_content': None, 'error': None}
    
    # Lempar tugas berat ke background thread agar API merespons instan
    import threading
    t = threading.Thread(target=process_render_clip, args=(job_id, clip_url, settings))
    t.daemon = True
    t.start()
    
    # Langsung kembalikan job_id ke React (UI)
    return jsonify({'job_id': job_id})

@app.route('/api/transcribe', methods=['POST'])
def transcribe():
    wmodel = get_whisper_model()
    if not wmodel:
         return jsonify({'error': 'Whisper model failed to load.'}), 500

    if 'audio' not in request.files:
        return jsonify({'error': 'No audio file provided'}), 400
        
    audio_file = request.files['audio']
    if audio_file.filename == '':
        return jsonify({'error': 'No selected file'}), 400

    try:
        fd, temp_path = tempfile.mkstemp(suffix=".mp4")
        with os.fdopen(fd, 'wb') as f:
            audio_file.save(f)

        segments, info = wmodel.transcribe(temp_path, beam_size=5, vad_filter=True)

        srt_content = ""
        for i, segment in enumerate(segments):
            start_time = format_time(segment.start)
            end_time = format_time(segment.end)
            text = segment.text.strip()
                
            srt_content += f"{i + 1}\n{start_time} --> {end_time}\n{text}\n\n"

        os.remove(temp_path)
        return srt_content, 200, {'Content-Type': 'text/plain; charset=utf-8'}
    except Exception as e:
        print(f"Error during transcription: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/', defaults={'path': ''})
@app.route('/<path:path>')
def serve(path):
    if path != "" and os.path.exists(app.static_folder + '/' + path):
        return send_from_directory(app.static_folder, path)
    else:
        return send_from_directory(app.static_folder, 'index.html')

# ==========================================
# 5. ROUTE: MANAJEMEN PROJECT (SAVE/LOAD)
# ==========================================
PROJECTS_FILE = os.path.join(BASE_DIR, 'projects.json')

def load_projects_data():
    if os.path.exists(PROJECTS_FILE):
        try:
            with open(PROJECTS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return []
    return []

def save_projects_data(data):
    with open(PROJECTS_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4)

@app.route('/api/projects', methods=['GET'])
def get_projects():
    return jsonify(load_projects_data())

@app.route('/api/projects', methods=['POST'])
def save_project():
    data = request.json
    project_id = data.get('id')
    
    if not project_id:
        import uuid
        project_id = uuid.uuid4().hex
        data['id'] = project_id
        
    projects = load_projects_data()
    
    # Cari apakah project sudah ada (Update) atau baru (Insert)
    existing_idx = next((i for i, p in enumerate(projects) if p.get('id') == project_id), None)
    
    if existing_idx is not None:
        projects[existing_idx] = data
    else:
        projects.insert(0, data) # Taruh di paling atas
        
    save_projects_data(projects)
    return jsonify({"success": True, "id": project_id, "message": "Project berhasil disimpan!"})

@app.route('/api/projects/<project_id>', methods=['DELETE'])
def delete_project(project_id):
    projects = load_projects_data()
    project_to_delete = next((p for p in projects if p.get('id') == project_id), None)
    
    if project_to_delete:
        # Hapus file fisik terkait
        for clip in project_to_delete.get('clips', []):
            for key in ['url', 'raw_url']:
                file_url = clip.get(key)
                if file_url and file_url.startswith('/uploads/'):
                    filename = file_url.replace('/uploads/', '')
                    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                    if os.path.exists(filepath):
                        try: os.remove(filepath)
                        except: pass
                        
    projects = [p for p in projects if p.get('id') != project_id]
    save_projects_data(projects)
    return jsonify({"success": True, "message": "Project beserta file fisiknya berhasil dihapus!"})
    
import threading
import os
import socket
import time
import webbrowser
if os.name == 'nt':
    import winreg

# Fungsi untuk mencari port kosong secara dinamis
def get_free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def is_webview2_installed():
    """
    Cek keberadaan Microsoft Edge WebView2 Runtime lewat Windows Registry --
    cara resmi yang direkomendasikan Microsoft (dan dipakai pywebview sendiri
    secara internal) untuk deteksi, jauh lebih bisa diandalkan daripada
    menunggu exception dari webview.start() yang kadang gagal diam-diam.
    """
    # macOS memakai backend native pywebview, bukan Microsoft WebView2.
    if os.name != 'nt':
        return True

    CLIENT_GUID = r"{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    registry_paths = [
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{CLIENT_GUID}"),
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{CLIENT_GUID}"),
        (winreg.HKEY_CURRENT_USER, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{CLIENT_GUID}"),
    ]
    for hive, path in registry_paths:
        try:
            key = winreg.OpenKey(hive, path)
            winreg.QueryValueEx(key, "pv")
            winreg.CloseKey(key)
            return True
        except Exception:
            continue
    return False


if __name__ == '__main__':
    # HANYA SATU server Flask, di port dinamis -- dipakai baik oleh jendela
    # webview MAUPUN oleh fallback browser. Sebelumnya di sini ada server
    # KEDUA yang dibuat khusus untuk fallback (port 5000, terpisah), padahal
    # server pertama sudah jalan dan tidak pernah dimatikan -- itu sebabnya
    # muncul dua "Running on http://..." di log app.log tiap kali WebView2
    # tidak tersedia, dan aplikasi jadi tidak pernah menampilkan UI apapun
    # (server kedua itu jalan blocking tanpa pernah membuka jendela/browser).
    safe_port = get_free_port()

    def start_server():
        # PENTING: pakai logger, BUKAN print(). Di build --windowed/--noconsole,
        # sys.stdout bisa jadi None -- print() bisa melempar AttributeError dan
        # mematikan thread ini diam-diam.
        logger.info(f"Menjalankan Mesin Flask ClipOi di Port {safe_port}...")
        app.run(host='127.0.0.1', port=safe_port, debug=False, use_reloader=False, threaded=True)

    server_thread = threading.Thread(target=start_server)
    server_thread.daemon = True
    server_thread.start()

    time.sleep(0.5)  # beri waktu Flask benar-benar siap sebelum webview/browser connect

    webview2_ok = is_webview2_installed()

    if webview2_ok:
        try:
            import webview
            webview.settings['ALLOW_DOWNLOADS'] = True
            webview.create_window(
                title='ClipOi - AI Viral Video Generator',
                url=f'http://127.0.0.1:{safe_port}',
                width=1200,
                height=800,
                min_size=(800, 600)
            )
            webview.start()
        except Exception as e:
            logger.error(f"WebView2 terdeteksi ada tapi gagal dijalankan ({e}). Mengalihkan ke browser.")
            webview2_ok = False  # jatuh ke fallback browser di bawah

    if not webview2_ok:
        logger.warning("Microsoft Edge WebView2 Runtime tidak ditemukan/gagal. Membuka ClipOi di browser bawaan.")
        webbrowser.open(f'http://127.0.0.1:{safe_port}')
        try:
            while True:
                time.sleep(100)
        except KeyboardInterrupt:
            pass
