import os
import subprocess
import shutil

def build_app():
    print("🚀 Memulai Proses Build Clipoi Pro (Custom Icon Edition)...")

    print("\n🔄 Mengupdate yt-dlp ke versi terbaru...")
    try:
        subprocess.run(["pip", "install", "-U", "yt-dlp[default]"], check=True)
        subprocess.run(["pip", "install", "-U", "yt-dlp-ejs"], check=True)
    except subprocess.CalledProcessError as e:
        print(f"⚠️ WARNING: Gagal update yt-dlp/yt-dlp-ejs otomatis: {e}")
        print("👉 Lanjutkan build dengan versi yang terpasang saat ini.")

    if not os.path.exists("deno.exe"):
        print("⚠️ WARNING: 'deno.exe' tidak ditemukan di folder utama!")
        print("👉 Download dari https://github.com/denoland/deno/releases (deno-x86_64-pc-windows-msvc.zip),")
        print("   extract deno.exe, taruh sejajar dengan app.py. Tanpa ini, download YouTube akan gagal terus")
        print("   dengan error 'Sign in to confirm you're not a bot' meskipun cookies sudah benar.")

    # 1. Validasi Aset Penting
    if not os.path.exists("dist"):
        print("❌ ERROR: Folder 'dist' tidak ditemukan. Jalankan 'npm run build' dulu untuk React-nya!")
        return
    if not os.path.exists("ffmpeg.exe"):
        print("❌ ERROR: File 'ffmpeg.exe' tidak ditemukan! Pastikan diletakkan sejajar dengan app.py")
        return
    
    # --- TAMBAHAN WAJIB: Validasi ffprobe.exe ---
    if not os.path.exists("ffprobe.exe"):
        print("❌ ERROR: File 'ffprobe.exe' tidak ditemukan! Pastikan diletakkan sejajar dengan app.py")
        return
    
    icon_name = "app_icon.ico"
    if not os.path.exists(icon_name):
        print(f"❌ ERROR: File ikon '{icon_name}' tidak ditemukan di folder utama!")
        print("👉 Silakan letakkan file .ico kamu di folder yang sama dengan app.py terlebih dahulu.")
        return

    # 2. Bersihkan sisa build sebelumnya
    for folder in ["dist_exe", "build", "dist_pyinstaller", "obfuscated_src"]:
        if os.path.exists(folder):
            shutil.rmtree(folder, ignore_errors=True)

    # 3. Build .EXE langsung dengan PyInstaller + Custom Icon
    print("\n📦 Membungkus aplikasi dengan PyInstaller...")
    sep = os.pathsep
    pyinstaller_cmd = [
        "pyinstaller",
        "--noconfirm",
        "--onedir",            
        "--windowed",          
        "--name", "Clipoi",
        "--icon", icon_name,
        "--add-data", f"dist{sep}dist",
        # --- PERBAIKAN: Gunakan --add-binary untuk file .exe ---
        "--add-binary", f"ffmpeg.exe{sep}.",
        "--add-binary", f"ffprobe.exe{sep}.", 
        # -------------------------------------------------------
        "--collect-data", "faster_whisper", 
        "--collect-data", "mediapipe",      
        "--collect-data", "yt_dlp_ejs",
        "--hidden-import", "webview",
        "--hidden-import", "pydub",
        "--hidden-import", "cv2",
        "--distpath", "dist_pyinstaller",
        "app.py" 
    ]
    
    if os.path.exists("deno.exe"):
        # --- PERBAIKAN: Gunakan --add-binary untuk deno.exe ---
        pyinstaller_cmd.insert(-1, "--add-binary")
        pyinstaller_cmd.insert(-1, f"deno.exe{sep}.")
    
    try:
        subprocess.run(pyinstaller_cmd, check=True)
    except subprocess.CalledProcessError as e:
        print(f"❌ PyInstaller Gagal: {e}")
        return
    
    # 4. Pindahkan hasil jadi ke folder luar yang bersih
    print("\n🚚 Merapikan hasil build...")
    os.makedirs("dist_exe", exist_ok=True)
    
    src_output = "dist_pyinstaller/Clipoi"
    if os.path.exists(src_output):
        shutil.move(src_output, "dist_exe/Clipoi")
        print("\n✅ BUILD SUKSES! IKON BERHASIL DITERAPKAN!")
        print("📂 Hasil akhir aplikasi kamu ada di dalam folder: dist_exe/Clipoi/")
        print("👉 Silakan buka folder tersebut, dan Clipoi.exe sudah menggunakan ikon kustom kamu!")
    else:
        print("❌ ERROR: PyInstaller sukses tapi folder output tidak ditemukan.")
    
    # 5. Bersihkan file sampah
    shutil.rmtree("dist_pyinstaller", ignore_errors=True)
    if os.path.exists("build"):
        shutil.rmtree("build", ignore_errors=True)
    if os.path.exists("Clipoi.spec"):
        os.remove("Clipoi.spec")

if __name__ == "__main__":
    build_app()