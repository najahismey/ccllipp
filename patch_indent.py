import re

with open('app.py', 'r') as f:
    content = f.read()

content = content.replace("                if teks.get('autoSubtitle'):", "        if teks.get('autoSubtitle'):")

with open('app.py', 'w') as f:
    f.write(content)
