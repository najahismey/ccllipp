"""
manual_crop.py
================
Bangun filter FFmpeg untuk crop MANUAL berbasis keyframe yang diatur user
sendiri lewat Pro Editor (posisi X, Y, dan zoom di titik-titik waktu
tertentu, dibuat lewat tombol "+ Keyframe" atau drag langsung di preview).

Beda dengan face_tracker.py (yang mengatur posisi X mengikuti wajah secara
OTOMATIS lewat deteksi Mediapipe), modul ini menerima keyframe APA ADANYA
dari user -- tidak ada deteksi apapun -- lalu menginterpolasi linear antar
keyframe untuk X, Y, dan zoom sekaligus. Kalau user memilih mode manual,
ini TOTAL menggantikan face tracking untuk klip tersebut (bukan fallback).

Beda lain dari face_tracker: di sini crop dilakukan LANGSUNG di resolusi
video sumber (bukan setelah di-scale), supaya efek zoom akurat -- baru
di-scale ke ukuran output final (1080x1920) di akhir filter chain.

CATATAN PERFORMA STARTUP: cv2 diimport LAZY (baru saat fungsi di modul ini
dipanggil), bukan di level atas modul -- supaya app.py tidak nunggu import
cv2 dulu sebelum jendela aplikasi muncul.
"""

import logging

logger = logging.getLogger(__name__)


def _get_video_dimensions(video_path):
    import cv2
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return 0, 0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    cap.release()
    return w, h


def _piecewise_expr(keyframes, key, formatter):
    """
    Bangun ekspresi FFmpeg piecewise-linear terhadap waktu (variabel `t`
    bawaan FFmpeg) untuk salah satu komponen keyframe (x, y, atau zoom).
    `formatter` mengubah nilai mentah keyframe (mis. X ternormalisasi 0..1)
    jadi angka final yang dipakai di ekspresi (mis. posisi piksel).
    """
    if len(keyframes) == 1:
        return f"{formatter(keyframes[0][key]):.4f}"

    expr = f"{formatter(keyframes[-1][key]):.4f}"
    for i in range(len(keyframes) - 2, -1, -1):
        t_next, v_next = keyframes[i + 1]['time'], formatter(keyframes[i + 1][key])
        t_cur, v_cur = keyframes[i]['time'], formatter(keyframes[i][key])
        dt = max(1e-6, t_next - t_cur)
        lerp = f"({v_cur:.4f}+({v_next:.4f}-{v_cur:.4f})*(t-{t_cur:.3f})/{dt:.3f})"
        expr = f"if(lt(t,{t_next:.3f}),{lerp},{expr})"
    return expr


def get_manual_crop_filter(video_path, keyframes, crop_w=1080, crop_h=1920):
    """
    Entry point utama.

    keyframes: list of dict {time, x, y, zoom} dari frontend (belum tentu
    terurut -- diurutkan lagi di sini demi keamanan).

    Return: string filter FFmpeg siap pakai (crop + scale final), atau
    None kalau data tidak valid (video tidak terbaca / keyframes kosong).
    Caller WAJIB fallback (mis. ke center-crop) kalau ini None -- render
    tidak boleh gagal total hanya gara-gara data keyframe bermasalah.
    """
    if not keyframes:
        return None

    try:
        src_w, src_h = _get_video_dimensions(video_path)
        if src_w == 0 or src_h == 0:
            return None

        target_ratio = crop_w / crop_h  # 9:16 = 0.5625

        if (src_w / src_h) > target_ratio:
            # Sumber lebih "lebar" dari target -> dibatasi tinggi
            crop_h_base = float(src_h)
            crop_w_base = src_h * target_ratio
        else:
            # Sumber lebih "sempit"/portrait dari target -> dibatasi lebar
            crop_w_base = float(src_w)
            crop_h_base = src_w / target_ratio

        # Validasi & bersihkan tiap keyframe, urutkan berdasarkan waktu
        kfs = []
        for kf in keyframes:
            try:
                kfs.append({
                    'time': max(0.0, float(kf.get('time', 0))),
                    'x': min(max(float(kf.get('x', 0.5)), 0.0), 1.0),
                    'y': min(max(float(kf.get('y', 0.5)), 0.0), 1.0),
                    'zoom': max(1.0, float(kf.get('zoom', 1.0))),
                })
            except (TypeError, ValueError):
                continue
        kfs.sort(key=lambda k: k['time'])

        if not kfs:
            return None

        def fmt_w(zoom):
            z = max(1.0, float(zoom))
            return max(2.0, crop_w_base / z)

        def fmt_h(zoom):
            z = max(1.0, float(zoom))
            return max(2.0, crop_h_base / z)

        def fmt_x(norm_x):
            half = crop_w_base / 2
            x_px = float(norm_x) * src_w
            return min(max(x_px, half), max(half, src_w - half))

        def fmt_y(norm_y):
            half = crop_h_base / 2
            y_px = float(norm_y) * src_h
            return min(max(y_px, half), max(half, src_h - half))

        w_expr = _piecewise_expr(kfs, 'zoom', fmt_w)
        h_expr = _piecewise_expr(kfs, 'zoom', fmt_h)
        cx_expr = _piecewise_expr(kfs, 'x', fmt_x)
        cy_expr = _piecewise_expr(kfs, 'y', fmt_y)

        # crop filter butuh titik KIRI-ATAS, bukan titik tengah -> center - ukuran/2
        x_expr = f"({cx_expr})-({w_expr})/2"
        y_expr = f"({cy_expr})-({h_expr})/2"

        crop_part = f"crop=w='{w_expr}':h='{h_expr}':x='{x_expr}':y='{y_expr}'"
        return f"{crop_part},scale={crop_w}:{crop_h}:flags=lanczos"

    except Exception as e:
        logger.error(f"Manual crop gagal dibangun dari keyframe user, fallback ke center-crop: {e}")
        return None
