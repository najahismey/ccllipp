import re

with open('app.py', 'r') as f:
    content = f.read()

# Add import urllib.parse if not present
if 'import urllib.parse' not in content:
    content = 'import urllib.parse\n' + content

replacement_code = """@app.route('/api/trim-video', methods=['POST'])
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
            'ffmpeg', '-y',
            '-ss', str(start),
            '-i', input_path,
            '-t', str(duration),
            '-vf', 'crop=ih*(9/16):ih',
            '-c:v', 'libx264',
            '-crf', '18',
            '-preset', 'ultrafast',
            '-movflags', 'faststart',
            '-b:v', '2M',
            '-c:a', 'copy',
            output_path
        ]
        subprocess.run(cmd, check=True)
        return jsonify({'download_url': f"/uploads/{output_filename}"})
    except subprocess.CalledProcessError as e:
        return jsonify({'error': f"FFmpeg trim failed: {e}"}), 500
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/render-clip', methods=['POST'])
def render_clip():
    data = request.json
    clip_url = data.get('clip_url')
    settings = data.get('settings', {})
    
    if not clip_url:
        return jsonify({'error': 'Missing clip_url'}), 400

    # PERBAIKAN: Bersihkan URL dari enkripsi
    decoded_url = urllib.parse.unquote(clip_url)
    filename = decoded_url.split('/uploads/')[-1].split('?')[0]
    filename = os.path.basename(filename)
    
    input_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    
    import uuid, subprocess
    output_filename = f"rendered_{uuid.uuid4().hex}.mp4"
    output_path = os.path.join(app.config['UPLOAD_FOLDER'], output_filename)
    
    filters = []
    srt_path = None
    
    visual = settings.get('visual', {})
    zoom = visual.get('zoom', 1.0)
    pan = visual.get('pan', 0)
    
    crop_w = f"(iw/{zoom})"
    crop_h = f"(ih/{zoom})"
    x_offset = f"(iw-{crop_w})/2 + ({pan}/50)*(iw-{crop_w})/2"
    y_offset = f"(ih-{crop_h})/2"
    filters.append(f"crop={crop_w}:{crop_h}:{x_offset}:{y_offset}")
    filters.append("scale=1080:1920")
    
    try:
        teks = settings.get('teks', {})
        if teks.get('autoSubtitle') and whisper_model:
            segments, info = whisper_model.transcribe(input_path, beam_size=5)
            srt_content = ""
            for i, segment in enumerate(segments):
                start_time = format_time(segment.start)
                end_time = format_time(segment.end)
                text = segment.text.strip()
                srt_content += f"{i + 1}\\n{start_time} --> {end_time}\\n{text}\\n\\n"
            
            srt_filename = f"sub_{uuid.uuid4().hex}.srt"
            srt_path = os.path.join(app.config['UPLOAD_FOLDER'], srt_filename)
            
            with open(srt_path, 'w', encoding='utf-8') as f:
                f.write(srt_content)
            
            style = "fontsdir=/:force_style='PlayResX=1080,PlayResY=1920,FontSize=60,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,Alignment=2,MarginV=150,WrapStyle=1'"
            text_style = teks.get('textStyle', '')
            if text_style == 'hormozi':
                style = "fontsdir=/:force_style='PlayResX=1080,PlayResY=1920,FontName=Arial,FontSize=80,PrimaryColour=&H0000FFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=5,Shadow=2,Alignment=2,MarginV=200,WrapStyle=1'"
            elif text_style == 'yellow_box':
                style = "fontsdir=/:force_style='PlayResX=1080,PlayResY=1920,FontName=Arial,FontSize=60,PrimaryColour=&H00000000,BackColour=&H0000FFFF,BorderStyle=3,Outline=0,Shadow=0,Alignment=2,MarginV=150,WrapStyle=1'"
            
            filters.append(f"subtitles={srt_path}:{style}")
            
        watermark = teks.get('watermark')
        if watermark:
            filters.append(f"drawtext=fontfile=/usr/share/fonts/truetype/freefont/FreeSans.ttf:text='{watermark}':fontsize=40:fontcolor=white:x=20:y=20:shadowcolor=black:shadowx=2:shadowy=2")
            
        cmd = [
            'ffmpeg', '-y',
            '-i', input_path,
        ]
        if filters:
            cmd.extend(['-vf', ",".join(filters)])
            
        cmd.extend([
            '-c:v', 'libx264',
            '-preset', 'ultrafast',
            '-crf', '20',
            '-movflags', 'faststart',
            '-b:v', '2M',
            '-c:a', 'copy',
            output_path
        ])
    
        subprocess.run(cmd, check=True)
        return jsonify({'download_url': f"/uploads/{output_filename}"})
        
    except subprocess.CalledProcessError as e:
        return jsonify({'error': f"FFmpeg render failed: {e}"}), 500
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if srt_path and os.path.exists(srt_path):
            try: 
                os.remove(srt_path)
                print(f"🗑️ File sementara dihapus: {os.path.basename(srt_path)}")
            except: 
                pass
"""

start_trim = content.find("@app.route('/api/trim-video'")
end_transcribe = content.find("@app.route('/api/transcribe'", start_trim)

if start_trim != -1 and end_transcribe != -1:
    content = content[:start_trim] + replacement_code + "\n" + content[end_transcribe:]

with open('app.py', 'w') as f:
    f.write(content)

print("Applied patch")
