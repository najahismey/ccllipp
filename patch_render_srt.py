import re

with open('app.py', 'r') as f:
    content = f.read()

replacement = """        if teks.get('autoSubtitle'):
            srt_content = teks.get('srtContent')
            if not srt_content and whisper_model:
                input_absolute_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                segments, info = whisper_model.transcribe(input_absolute_path, beam_size=5)
                
                srt_content = ""
                for i, segment in enumerate(segments):
                    start_time = format_time(segment.start)
                    end_time = format_time(segment.end)
                    text = segment.text.strip()
                    srt_content += f"{i + 1}\\n{start_time} --> {end_time}\\n{text}\\n\\n"
            
            if srt_content:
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
                
                # PERBAIKAN ULTIMATE: Kita cukup memanggil nama filenya saja!
                filters.append(f"subtitles={srt_filename}:{style}")
"""

start_str = "if teks.get('autoSubtitle') and whisper_model:"
end_str = "watermark = teks.get('watermark')"

start_idx = content.find(start_str)
end_idx = content.find(end_str)

if start_idx != -1 and end_idx != -1:
    # preserve indentation
    lines = content[:start_idx].split('\n')
    indent = len(lines[-1]) - len(lines[-1].lstrip())
    content = content[:start_idx] + replacement + "        " + content[end_idx:]

    with open('app.py', 'w') as f:
        f.write(content)
    print("Patched app.py successfully")
else:
    print("Could not find patch points")
