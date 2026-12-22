"""Stamp a content hash on every asset URL so browsers never mix old and new files."""
import hashlib
import pathlib
import re

root = pathlib.Path(__file__).resolve().parents[1]
files = [root / n for n in ('style.css', 'engine.js', 'app.js')] + sorted((root / 'data').glob('*.json'))
version = hashlib.sha256(b''.join(f.read_bytes() for f in files)).hexdigest()[:10]
page = root / 'index.html'
html = re.sub(r'(style\.css|engine\.js|app\.js)(\?v=\w+)?"', rf'\1?v={version}"', page.read_text(encoding='utf-8'))
page.write_text(html, encoding='utf-8')
print('version', version)
