"""
face_tracker.py
================
Modul analisis wajah untuk crop dinamis (auto-reframe) memakai Mediapipe.

Kenapa pendekatan ini (bukan re-encode frame-by-frame di OpenCV)?
Supaya crop dinamis ini tetap 1x proses render lewat FFmpeg (tidak nambah
pass encoding terpisah), sehingga GPU encoder (NVENC/QSV/AMF) yang dipilih
oleh hardware.py tetap kepakai penuh untuk output final -- kita cuma
"menyuntikkan" koordinat crop yang mengikuti wajah ke filter FFmpeg yang
sudah ada.

Alur kerja:
1. Sampling frame video pada interval tertentu (BUKAN semua frame, demi
   performa -- 1 video 60 detik cukup ~150 sample @ 0.4s).
2. Deteksi wajah paling dominan per frame sampel (Mediapipe Face Detection).
3. Isi celah (frame tanpa wajah terdeteksi) dengan forward-fill.
4. Haluskan jalur pergerakan wajah dengan Exponential Moving Average (EMA)
   supaya crop tidak "nyentak-nyentak" tiap kali wajah sedikit bergeser.
5. Sederhanakan jalur jadi beberapa titik kunci (breakpoints) supaya
   ekspresi FFmpeg tidak jadi raksasa / lambat di-parse.
6. Bangun ekspresi filter `crop` FFmpeg (piecewise-linear terhadap waktu)
   yang meng-crop mengikuti wajah sepanjang video.

PENTING: kalau wajah tidak terdeteksi sama sekali di sepanjang klip, atau
Mediapipe/OpenCV tidak tersedia/gagal dengan alasan apapun, fungsi utama
`get_dynamic_crop_filter()` mengembalikan None. Caller (app.py) WAJIB
fallback ke center-crop statis saat menerima None -- video tidak boleh
gagal render hanya gara-gara face tracking bermasalah.

CATATAN PERFORMA STARTUP: cv2 & mediapipe DIIMPORT LAZY (baru di-import saat
fungsi di modul ini benar-benar dipanggil pertama kali), BUKAN di level atas
modul. Import mediapipe itu berat (beberapa detik, bisa lebih di build .exe)
-- kalau di-import langsung saat `app.py` start, jendela aplikasi jadi lama
kebuka karena nunggu itu selesai duluan. Dengan lazy-import, jendela muncul
duluan, cv2/mediapipe baru kena biayanya nanti pas ada render pertama
(di background thread, tidak blocking UI).
"""

import logging

logger = logging.getLogger(__name__)

_cv2 = None
_mp_face_detection = None
FACE_TRACKING_AVAILABLE = None  # None = belum dicoba di-import


def _ensure_loaded():
    """Import cv2 & mediapipe sekali saja, saat pertama kali benar-benar dibutuhkan."""
    global _cv2, _mp_face_detection, FACE_TRACKING_AVAILABLE
    if FACE_TRACKING_AVAILABLE is not None:
        return FACE_TRACKING_AVAILABLE
    try:
        import cv2 as cv2_module
        import mediapipe as mp
        _cv2 = cv2_module
        _mp_face_detection = mp.solutions.face_detection
        FACE_TRACKING_AVAILABLE = True
        logger.info("Face tracking siap (cv2 & mediapipe berhasil di-load).")
    except Exception as e:
        logger.warning(f"Face tracking dinonaktifkan (opencv/mediapipe tidak tersedia): {e}")
        FACE_TRACKING_AVAILABLE = False
    return FACE_TRACKING_AVAILABLE


def _detect_face_centers(video_path, sample_every_sec=0.4, max_samples=400):
    """
    Sampling video pada interval sample_every_sec dan deteksi posisi wajah
    paling dominan (bounding box terbesar) di tiap sample.

    Return: (samples, src_w, src_h, duration)
      samples = list of (timestamp_detik, center_x_normalized 0..1 atau None)
    """
    cv2 = _cv2
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return [], 0, 0, 0

    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    src_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    duration = (total_frames / fps) if fps else 0

    if src_w == 0 or src_h == 0 or total_frames == 0:
        cap.release()
        return [], src_w, src_h, duration

    frame_interval = max(1, int(round(fps * sample_every_sec)))
    results = []

    with _mp_face_detection.FaceDetection(
        model_selection=1, min_detection_confidence=0.5
    ) as detector:
        frame_idx = 0
        samples_taken = 0
        while samples_taken < max_samples and frame_idx < total_frames:
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ok, frame = cap.read()
            if not ok:
                break

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            detection_result = detector.process(rgb)

            t = frame_idx / fps
            center_x = None

            if detection_result.detections:
                # Pilih wajah dengan bounding box terbesar (paling dominan di frame)
                best = max(
                    detection_result.detections,
                    key=lambda d: d.location_data.relative_bounding_box.width
                    * d.location_data.relative_bounding_box.height,
                )
                bbox = best.location_data.relative_bounding_box
                center_x = bbox.xmin + (bbox.width / 2)
                center_x = min(max(center_x, 0.0), 1.0)

            results.append((t, center_x))
            frame_idx += frame_interval
            samples_taken += 1

    cap.release()
    return results, src_w, src_h, duration


def _fill_and_smooth(samples, alpha=0.15, default_center=0.5, min_detection_ratio=0.35):
    """
    Isi None (frame tanpa wajah terdeteksi) dengan forward-fill dari posisi
    terakhir yang diketahui, lalu haluskan dengan Exponential Moving Average.

    Return None (sinyal fallback ke center-crop) kalau:
    - tidak ada satupun wajah terdeteksi di seluruh klip, ATAU
    - wajah cuma terdeteksi SESEKALI (di bawah min_detection_ratio dari total
      sample) -- ini penting untuk video yang BUKAN fokus ke wajah (bola,
      gameplay, dll), supaya 1-2 deteksi nyasar (penonton di tribun, avatar
      di HUD, komentator kecil di pojok) tidak membajak crop untuk seluruh
      durasi klip.
    """
    filled = []
    last_known = default_center
    detected_count = 0

    for t, cx in samples:
        if cx is not None:
            last_known = cx
            detected_count += 1
        filled.append((t, last_known))

    detection_ratio = detected_count / len(samples) if samples else 0
    if detection_ratio < min_detection_ratio:
        return None

    smoothed = []
    ema = filled[0][1]
    for t, cx in filled:
        ema = alpha * cx + (1 - alpha) * ema
        smoothed.append((t, ema))

    return smoothed


def _simplify_path(path, max_points=40, min_delta=0.01):
    """
    Kurangi jumlah titik kunci supaya ekspresi FFmpeg tidak terlalu panjang.
    Titik baru hanya disimpan kalau pergerakannya cukup signifikan
    (min_delta, dalam skala 0..1) atau sudah terlalu lama dari titik
    terakhir (max 2 detik), lalu di-downsample lagi kalau masih kebanyakan.
    """
    if not path:
        return path

    simplified = [path[0]]
    for t, cx in path[1:]:
        last_t, last_cx = simplified[-1]
        if abs(cx - last_cx) >= min_delta or (t - last_t) >= 2.0:
            simplified.append((t, cx))

    if simplified[-1][0] != path[-1][0]:
        simplified.append(path[-1])

    if len(simplified) > max_points:
        step = len(simplified) / max_points
        downsampled = [simplified[int(i * step)] for i in range(max_points)]
        if downsampled[-1] != simplified[-1]:
            downsampled.append(simplified[-1])
        simplified = downsampled

    return simplified


def _build_crop_x_expr(path, scaled_w, crop_w):
    """
    Bangun ekspresi FFmpeg piecewise-linear untuk posisi x crop berdasarkan
    waktu (variabel `t` bawaan FFmpeg), sudah di-clamp supaya crop window
    tidak pernah keluar dari batas frame.

    `scaled_w` HARUS berupa lebar video SETELAH filter scale diterapkan
    (bukan resolusi asli), karena crop dieksekusi setelah scale di filter
    chain.
    """
    half_crop = crop_w / 2
    max_x = max(0, scaled_w - crop_w)

    def pixel_x(center_norm):
        x = (center_norm * scaled_w) - half_crop
        return max(0, min(x, max_x))

    if len(path) == 1:
        return f"{pixel_x(path[0][1]):.1f}"

    expr = f"{pixel_x(path[-1][1]):.1f}"
    for i in range(len(path) - 2, -1, -1):
        t_next, cx_next = path[i + 1]
        t_cur, cx_cur = path[i]
        x_cur = pixel_x(cx_cur)
        x_next = pixel_x(cx_next)
        dt = max(1e-6, t_next - t_cur)
        lerp = f"({x_cur:.1f}+({x_next:.1f}-{x_cur:.1f})*(t-{t_cur:.3f})/{dt:.3f})"
        expr = f"if(lt(t,{t_next:.3f}),{lerp},{expr})"

    return expr


def get_dynamic_crop_filter(video_path, crop_w=1080, crop_h=1920, sample_every_sec=0.4):
    """
    Entry point utama.

    Return: string filter FFmpeg siap pakai, misal:
        "crop=1080:1920:x='if(lt(t,1.200),...)':y=0"
    atau None kalau harus fallback ke center-crop statis (tidak ada wajah,
    video tidak terbaca, atau mediapipe/opencv tidak tersedia).
    """
    if not _ensure_loaded():
        return None

    try:
        samples, src_w, src_h, duration = _detect_face_centers(video_path, sample_every_sec)
        if not samples or src_w == 0 or src_h == 0:
            return None

        smoothed = _fill_and_smooth(samples)
        if smoothed is None:
            logger.info(
                "Face tracking: wajah tidak terdeteksi konsisten di klip ini "
                "(mungkin bukan video yang fokus ke wajah), fallback ke center-crop."
            )
            return None

        path = _simplify_path(smoothed)

        # Lebar video SETELAH di-scale ke crop_h (mengikuti filter "scale=-1:crop_h"
        # yang diterapkan sebelum crop di app.py). Tinggi asli dijaga aspect ratio-nya.
        scaled_w = round(src_w * (crop_h / src_h))

        x_expr = _build_crop_x_expr(path, scaled_w, crop_w)
        return f"crop={crop_w}:{crop_h}:x='{x_expr}':y=0"

    except Exception as e:
        logger.error(f"Face tracking gagal, fallback ke center-crop: {e}")
        return None
