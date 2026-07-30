import re

with open('app.py', 'r') as f:
    content = f.read()

# Replace from @app.route('/api/render-clip' to @app.route('/api/transcribe'
render_clip_code = """@app.route('/api/render-clip', methods=['POST'])
def render_clip():
    data = request.json
    clip_url = data.get('clip_url')
    settings = data.get('settings', {})
    
    if not clip_url:
        return jsonify({'error': 'Missing clip_url'}), 400

    filename = clip_url.split('/uploads/')[-1]
    input_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    
    import uuid, subprocess
    output_filename = f"rendered_{uuid.uuid4().hex}.mp4"
    output_path = os.path.join(app.config['UPLOAD_FOLDER'], output_filename)
    
    filters = []
    srt_path = None  # 1. Inisialisasi variabel untuk melacak file temp SRT
    
    visual = settings.get('visual', {})
    zoom = visual.get('zoom', 1.0)
    pan = visual.get('pan', 0)
    
    crop_w = f"(iw/{zoom})"
    crop_h = f"(ih/{zoom})"
    x_offset = f"(iw-{crop_w})/2 + ({pan}/50)*(iw-{crop_w})/2"
    y_offset = f"(ih-{crop_h})/2"
    filters.append(f"crop={crop_w}:{crop_h}:{x_offset}:{y_offset}")
    filters.append("scale=1080:1920")
    
    try: # 2. Bungkus proses dengan Try-Finally agar file temp selalu dihapus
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
        # 3. PASTIKAN FILE SRT DIHAPUS SETELAH RENDER SELESAI / GAGAL
        if srt_path and os.path.exists(srt_path):
            try: 
                os.remove(srt_path)
                print(f"🗑️ File sementara dihapus: {srt_filename}")
            except: 
                pass
"""

main_code = """if __name__ == '__main__':
    # 4. SAPU BERSIH: Hapus sisa file sementara setiap kali aplikasi dinyalakan
    print("🧹 Membersihkan file sementara dari sesi sebelumnya...")
    if os.path.exists(app.config['UPLOAD_FOLDER']):
        for f in os.listdir(app.config['UPLOAD_FOLDER']):
            # Hanya hapus file hasil generate (jangan hapus video mentahan jika ingin disimpan)
            if f.endswith('.srt') or f.startswith('temp_audio_') or f.startswith('rendered_') or f.startswith('clip_'):
                try: 
                    os.remove(os.path.join(app.config['UPLOAD_FOLDER'], f))
                except: 
                    pass
                
    print("🚀 Backend Desktop App berjalan di port 5000...")
    app.run(host='0.0.0.0', port=5000, debug=True)
"""

# Replace render clip
start_render = content.find("@app.route('/api/render-clip'")
end_render = content.find("@app.route('/api/transcribe'", start_render)
if start_render != -1 and end_render != -1:
    content = content[:start_render] + render_clip_code + "\n" + content[end_render:]

# Replace main block
start_main = content.find("if __name__ == '__main__':")
if start_main != -1:
    content = content[:start_main] + main_code

with open('app.py', 'w') as f:
    f.write(content)

print("Patch applied successfully")
