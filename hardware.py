"""
hardware.py
===========
Deteksi kapabilitas hardware PC user (CPU cores, GPU encoder yang BENAR-BENAR
bisa dipakai) supaya render bisa auto-adaptif: cepat kalau ada GPU, tetap
lancar (tidak freeze) kalau modal CPU pas-pasan.

PRINSIP PEMBAGIAN:
- Yang boleh diturunkan demi kecepatan/stabilitas di PC kentang: preset
  FFmpeg, jumlah thread, prioritas proses, jumlah job render paralel.
- Yang TIDAK diturunkan di tier manapun: model Whisper tetap 'small' --
  itu memengaruhi akurasi subtitle, bukan sekadar kecepatan.

Catatan soal deteksi GPU: `ffmpeg -encoders` cuma menunjukkan encoder yang
DIKOMPILASI ke dalam binary ffmpeg, BUKAN yang benar-benar bisa jalan di
hardware saat ini (build "full" dari gyan.dev misalnya, selalu menyertakan
nvenc/qsv/amf sekaligus terlepas dari GPU yang benar-benar terpasang).
Makanya di sini kita coba encode dummy super pendek untuk tiap kandidat
encoder, dan hanya pakai yang beneran berhasil.
"""

import os
import subprocess
import logging

logger = logging.getLogger(__name__)

_ENCODER_CACHE = {}


def _startupinfo():
    if os.name != 'nt':
        return None
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    return info


def get_startupinfo():
    """Informasi startup subprocess yang aman dipakai lintas-platform.

    Windows memakai STARTUPINFO agar jendela console FFmpeg tidak muncul.
    macOS/Linux tidak memiliki API tersebut, sehingga harus mengembalikan
    None (bukan mencoba mengakses subprocess.STARTUPINFO).
    """
    return _startupinfo()


def get_priority_creationflags():
    """
    Flag untuk menjalankan subprocess (FFmpeg dkk) di prioritas "below normal"
    di Windows, supaya PC tetap responsif dipakai untuk hal lain selagi
    render jalan di background. Tidak berefek di OS lain.
    """
    if os.name == 'nt':
        return subprocess.BELOW_NORMAL_PRIORITY_CLASS
    return 0


def lower_current_thread_priority():
    """
    Turunkan prioritas thread Python saat ini (khusus Windows). Dipakai di
    awal background thread yang menjalankan kerja berat murni-Python seperti
    Whisper transcribe, supaya tidak berebut CPU dengan UI/Flask.
    Aman dipanggil di OS lain -- langsung no-op.
    """
    if os.name != 'nt':
        return
    try:
        import ctypes
        THREAD_PRIORITY_BELOW_NORMAL = -1
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetCurrentThread()
        kernel32.SetThreadPriority(handle, THREAD_PRIORITY_BELOW_NORMAL)
    except Exception as e:
        logger.warning(f"Gagal menurunkan prioritas thread: {e}")


def _test_encoder(ffmpeg_path, encoder_name):
    """
    Coba encode video dummy super pendek (0.1 detik, 64x64) dengan encoder
    tertentu. Kalau berhasil (returncode 0), encoder itu benar-benar bisa
    dipakai di hardware ini -- bukan cuma "dikompilasi mendukung".
    """
    cmd = [
        ffmpeg_path, '-y',
        '-f', 'lavfi', '-i', 'color=black:s=64x64:d=0.1',
        '-frames:v', '2',
        '-c:v', encoder_name,
        '-f', 'null', '-'
    ]
    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
            startupinfo=_startupinfo(),
        )
        return result.returncode == 0
    except Exception:
        return False


def detect_video_encoder(ffmpeg_path):
    """
    Cari encoder video terbaik yang BENAR-BENAR bisa dipakai di PC ini.
    Urutan prioritas: NVIDIA NVENC > Intel QuickSync > AMD AMF > CPU (libx264).
    Hasil di-cache di memori (hardware tidak berubah selama app berjalan).

    Return: dict {'codec': str, 'extra_args': list[str] | None, 'is_gpu': bool}
    """
    if 'result' in _ENCODER_CACHE:
        return _ENCODER_CACHE['result']

    candidates = [
        ('h264_nvenc', ['-preset', 'p4', '-rc', 'vbr', '-cq', '19']),
        ('h264_qsv', ['-preset', 'medium', '-global_quality', '19']),
        ('h264_amf', ['-quality', 'balanced', '-rc', 'cqp', '-qp_i', '19', '-qp_p', '19']),
    ]

    for codec, extra_args in candidates:
        if _test_encoder(ffmpeg_path, codec):
            logger.info(f"GPU encoder terdeteksi & berfungsi: {codec}")
            result = {'codec': codec, 'extra_args': extra_args, 'is_gpu': True}
            _ENCODER_CACHE['result'] = result
            return result

    logger.info("Tidak ada GPU encoder yang berfungsi di device ini, pakai CPU (libx264).")
    result = {'codec': 'libx264', 'extra_args': None, 'is_gpu': False}
    _ENCODER_CACHE['result'] = result
    return result


def detect_tier():
    """
    Tentukan 'tier' PC berdasarkan jumlah core CPU, dipakai untuk memutuskan:
    - preset FFmpeg kalau fallback ke CPU (libx264)
    - jumlah thread Whisper
    - jumlah job render paralel maksimum (supaya PC kentang tidak dipaksa
      render 2-3 video sekaligus sampai freeze)
    """
    cores = os.cpu_count() or 4

    if cores <= 4:
        tier = {
            'name': 'low',
            'cpu_preset': 'ultrafast',
            'whisper_threads': max(1, cores - 1),
            'max_concurrent_jobs': 1,
        }
    elif cores <= 8:
        tier = {
            'name': 'mid',
            'cpu_preset': 'veryfast',
            'whisper_threads': max(2, cores - 2),
            'max_concurrent_jobs': 2,
        }
    else:
        tier = {
            'name': 'high',
            'cpu_preset': 'fast',
            'whisper_threads': min(8, cores - 2),
            'max_concurrent_jobs': 3,
        }

    logger.info(f"Hardware tier terdeteksi: {tier['name']} ({cores} core CPU) -> {tier}")
    return tier
