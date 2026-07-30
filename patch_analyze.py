import re

with open('app.py', 'r') as f:
    content = f.read()

analyze_target = """@app.route('/api/analyze-video', methods=['POST'])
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
            except: pass"""

analyze_replacement = """@app.route('/api/analyze-video', methods=['POST'])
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
        # PERBAIKAN: Gunakan UUID dan biarkan yt-dlp menentukan ekstensinya
        import uuid
        temp_id = uuid.uuid4().hex
        audio_outtmpl = os.path.join(app.config['UPLOAD_FOLDER'], f"temp_audio_{temp_id}.%(ext)s")
            
        ydl_opts = {
            'format': 'bestaudio/best', # Ambil audio terbaik bebas format (webm/m4a/dll)
            'outtmpl': audio_outtmpl,
            'quiet': True,
            'no_warnings': True
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            # PERBAIKAN: Ambil path asli dari file yang berhasil didownload
            audio_path = ydl.prepare_filename(info)

        if not api_key:
            # ==========================================
            # MODE OFFLINE (Tanpa API Key)
            # ==========================================
            from pydub import AudioSegment
            # Pydub + FFmpeg akan otomatis membaca apa pun ekstensi file-nya
            audio = AudioSegment.from_file(audio_path)
            
            chunk_length_ms = duration * 1000
            chunks = []
            
            # Deteksi energi suara untuk mencari momen paling heboh/menarik
            for i in range(0, max(1, len(audio) - chunk_length_ms + 1), chunk_length_ms):
                chunk = audio[i:i+chunk_length_ms]
                chunks.append({
                    'start': i // 1000,
                    'end': (i + len(chunk)) // 1000,
                    'rms': chunk.rms # RMS = Root Mean Square (Tingkat Energi Audio)
                })
                
            chunks = sorted(chunks, key=lambda x: x['rms'], reverse=True)[:clip_count]
            chunks = sorted(chunks, key=lambda x: x['start'])
            
            result = []
            for i, chunk in enumerate(chunks):
                result.append({
                    'start': chunk['start'],
                    'end': chunk['end'],
                    'title': f"Klip Otomatis {i+1} (Offline)",
                    'caption': f"Momen dengan aktivitas tinggi terdeteksi secara luring."
                })
                
            return jsonify(result)

        # ==========================================
        # MODE AI PREMIUM (Dengan Gemini)
        # ==========================================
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
        # Bersihkan file sampah agar hardisk tidak penuh
        if gemini_file and api_key:
            try: client.files.delete(name=gemini_file.name)
            except: pass
        if audio_path and os.path.exists(audio_path):
            try: os.remove(audio_path)
            except: pass"""

if analyze_target in content:
    content = content.replace(analyze_target, analyze_replacement)
    with open('app.py', 'w') as f:
        f.write(content)
    print("Success")
else:
    print("Failed to replace")

