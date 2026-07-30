import sys
content = """import os
import json
import tempfile
from flask import Flask, request, jsonify, send_from_directory, Response
from flask_cors import CORS
import yt_dlp
import requests
from google import genai
from faster_whisper import WhisperModel

app = Flask(__name__)
CORS(app)

# ==========================================
# 1. INISIALISASI AI WHISPER (OFFLINE MODE)
# ==========================================
model_size = "small"
try:
    whisper_model = WhisperModel(
        model_size, 
        device="cpu", 
        compute_type="int8",
        cpu_threads=1, 
        num_workers=1
    )
    print(f"Whisper Model '{model_size}' siap tempur!")
except Exception as e:
    print(f"Failed to load WhisperModel: {e}")
    whisper_model = None

# ==========================================
# 2. UTILITY FUNCTIONS
# ==========================================
def format_time(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    seconds_remaining = seconds % 60
    milliseconds = int((seconds_remaining - int(seconds_remaining)) * 1000)
    return f"{hours:02d}:{minutes:02d}:{int(seconds_remaining):02d},{milliseconds:03d}"

# Konfigurasi Uploads
app.config['UPLOAD_FOLDER'] = os.path.join(os.getcwd(), 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16 MB max
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

@app.route('/uploads/<path:filename>')
def serve_upload(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# ==========================================
# 3. ROUTE: VERIFIKASI LISENSI
# ==========================================
@app.route('/api/verify-license', methods=['POST'])
def verify_license():
    data = request.json
    license_key = data.get('license_key')
    
    if not license_key:
         return jsonify({'error': 'Lisensi kosong!'}), 400
         
    # SEMENTARA UNTUK TESTING LOKAL: Kita buat lisensi "TRIAL123" sebagai kunci master
    if license_key == "TRIAL123":
        return jsonify({'success': True, 'message': 'Lisensi Valid! Selamat datang.'}), 200
    else:
        return jsonify({'error': 'Lisensi tidak valid atau kedaluwarsa!'}), 401

# ==========================================
# 4. ROUTE: CORE AI & VIDEO GENERATOR
# ==========================================
@app.route('/api/get-video', methods=['POST'])
def get_video():
    data = request.json
    url = data.get('url')
    if not url:
        return jsonify({'error': 'URL wajib diisi'}), 400

    ydl_opts = {
        'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
        'merge_output_format': 'mp4',
        'outtmpl': os.path.join(app.config['UPLOAD_FOLDER'], '%(id)s.%(ext)s'),
        'quiet': True,
        'no_warnings': True
    }
        
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if 'entries' in info:
                info = info['entries'][0]
                
            video_id = info.get('id')
            return jsonify({
                'title': info.get('title', 'Unknown Title'),
                'duration': info.get('duration', 0),
                'download_url': f"/uploads/{video_id}.mp4" 
            })
    except Exception as e:
        return jsonify({'error': f'Gagal memproses URL: {str(e)}'}), 500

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
        with tempfile.NamedTemporaryFile(suffix='.m4a', delete=False) as tmp_file:
            audio_path = tmp_file.name
                
        ydl_opts = {
            'format': 'bestaudio[ext=m4a]/bestaudio/best',
            'outtmpl': audio_path,
            'quiet': True,
            'no_warnings': True
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        if not api_key:
            # OFFLINE FALLBACK using pydub
            from pydub import AudioSegment
            audio = AudioSegment.from_file(audio_path)
            
            chunk_length_ms = duration * 1000
            chunks = []
            
            for i in range(0, max(1, len(audio) - chunk_length_ms + 1), chunk_length_ms):
                chunk = audio[i:i+chunk_length_ms]
                chunks.append({
                    'start': i // 1000,
                    'end': (i + len(chunk)) // 1000,
                    'rms': chunk.rms
                })
                
            chunks = sorted(chunks, key=lambda x: x['rms'], reverse=True)[:clip_count]
            chunks = sorted(chunks, key=lambda x: x['start'])
            
            result = []
            for i, chunk in enumerate(chunks):
                result.append({
                    'start': chunk['start'],
                    'end': chunk['end'],
                    'title': f"Offline Auto Clip {i+1}",
                    'caption': f"High activity segment detected from {chunk['start']}s to {chunk['end']}s."
                })
                
            return jsonify(result)

        client = genai.Client(api_key=api_key)
        gemini_file = client.files.upload(file=audio_path)
        
        prompt = f\"\"\"You are an expert video editor. I have provided an audio track of a video.
Please find the {clip_count} most interesting or viral moments in the video.
Each clip should be around {duration} seconds long.
Return the result in pure JSON format containing an array of objects.
Do NOT wrap the JSON in markdown code blocks like ```json. Just output the raw JSON array.
Each object must have the following keys:
- "start": the start time in seconds (number)
- "end": the end time in seconds (number)
- "title": a catchy title for the clip
- "caption": a brief caption or summary for the clip
\"\"\"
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

@app.route('/api/transcribe', methods=['POST'])
def transcribe():
    if not whisper_model:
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

        segments, info = whisper_model.transcribe(temp_path, beam_size=5)

        srt_content = ""
        for i, segment in enumerate(segments):
            start_time = format_time(segment.start)
            end_time = format_time(segment.end)
            text = segment.text.strip()
                
            srt_content += f"{i + 1}\\n{start_time} --> {end_time}\\n{text}\\n\\n"

        os.remove(temp_path)
        return srt_content, 200, {'Content-Type': 'text/plain; charset=utf-8'}
    except Exception as e:
        print(f"Error during transcription: {e}")
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    print("🚀 Backend Desktop App berjalan di port 5000...")
    app.run(host='0.0.0.0', port=5000, debug=True)
"""

with open('app.py', 'w') as f:
    f.write(content)
