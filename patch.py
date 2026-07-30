import re

with open('app.py', 'r') as f:
    content = f.read()

get_video_target = """@app.route('/api/get-video', methods=['POST'])
def get_video():
    data = request.json
    url = data.get('url')
    if not url:
        return jsonify({'error': 'URL wajib diisi'}), 400

    # Menggunakan kode 22 untuk memaksa 720p (Kualitas tajam, aman untuk di-crop vertikal)
    ydl_opts = {
        'format': '22/best[ext=mp4]',
        'quiet': True,
        'no_warnings': True
    }
        
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if 'entries' in info:
                info = info['entries'][0]
                
            return jsonify({
                'title': info.get('title', 'Unknown Title'),
                'duration': info.get('duration', 0),
                'download_url': info.get('url') # Sering gagal diekstrak jika bukan format gabungan (22)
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

    try:
        req = requests.get(video_url, headers=headers, stream=True, timeout=10)"""

get_video_replacement = """@app.route('/api/get-video', methods=['POST'])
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
        req = requests.get(video_url, headers=headers, stream=True, timeout=10)"""

analyze_target = """@app.route('/api/analyze-video', methods=['POST'])
def analyze_video():
    data = request.json
    url = data.get('url')
    clip_count = data.get('clip_count', 3)
    duration = data.get('duration', 60)
        
    if not url:
        return jsonify({'error': 'URL wajib diisi'}), 400

    api_key = os.environ.get('GEMINI_API_KEY')
    if not api_key:
        return jsonify({'error': 'Gemini API key is not set.'}), 500
        
    client = genai.Client(api_key=api_key)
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
        if gemini_file:
            try: client.files.delete(name=gemini_file.name)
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
            except: pass"""

if get_video_target in content:
    content = content.replace(get_video_target, get_video_replacement)
else:
    print("Failed to replace get_video")

if analyze_target in content:
    content = content.replace(analyze_target, analyze_replacement)
else:
    print("Failed to replace analyze_video")
    
with open('app.py', 'w') as f:
    f.write(content)

