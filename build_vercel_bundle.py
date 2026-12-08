import os
import shutil
import json

SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DST = os.path.join(os.path.dirname(SRC), 'dlbl-quanlykythuat')
os.makedirs(DST, exist_ok=True)

def read_text(rel):
    with open(os.path.join(SRC, rel), encoding='utf-8') as f:
        return f.read()

html = read_text('index.html')
css = read_text(r'css\styles.css')
js_files = [r'js\utils.js', r'js\sync.js', r'js\dashboard.js', r'js\modules.js', r'js\map.js', r'js\app.js']
bundled_js = '\n\n'.join(f'/* === {p} === */\n' + read_text(p) for p in js_files)

# Enable autoSync by default on Vercel online deployment so users always get latest Google Sheets updates silently
bundled_js = bundled_js.replace('autoSync: false,', 'autoSync: true,')

# Inline CSS into index.html
html = html.replace(
    '<link rel="stylesheet" href="css/styles.css" />',
    '<style>\n' + css + '\n</style>'
)

# Replace snapshot & modular JS script tags with flat ./snapshot.js + inlined app bundle
old_scripts = """  <!-- Embedded Instant-Load Snapshot + App Modules -->
  <script src="data/snapshot.js"></script>
  <script src="js/utils.js"></script>
  <script src="js/sync.js"></script>
  <script src="js/dashboard.js"></script>
  <script src="js/modules.js"></script>
  <script src="js/map.js"></script>
  <script src="js/app.js"></script>"""

new_scripts = """  <!-- Embedded Instant-Load Snapshot + Bundled App -->
  <script src="./snapshot.js"></script>
  <script>
""" + bundled_js + """
  </script>"""

assert old_scripts in html, "Could not find script block in index.html"
html = html.replace(old_scripts, new_scripts)

# 1. index.html
with open(os.path.join(DST, 'index.html'), 'w', encoding='utf-8') as f:
    f.write(html)

# 2. snapshot.js
shutil.copy2(os.path.join(SRC, 'data', 'snapshot.js'), os.path.join(DST, 'snapshot.js'))

# 3. vercel.json (matching dlbl-thuvienvanban security + no-cache + OSM-friendly referrer)
vercel_cfg = {
    "$schema": "https://openapi.vercel.sh/vercel.json",
    "cleanUrls": True,
    "headers": [
        {
            "source": "/(.*)",
            "headers": [
                {"key": "X-Robots-Tag", "value": "noindex, nofollow, noarchive"},
                {"key": "X-Frame-Options", "value": "DENY"},
                {"key": "X-Content-Type-Options", "value": "nosniff"},
                {"key": "Referrer-Policy", "value": "strict-origin-when-cross-origin"}
            ]
        },
        {
            "source": "/index.html",
            "headers": [
                {"key": "Cache-Control", "value": "no-store, no-cache, must-revalidate, max-age=0"}
            ]
        },
        {
            "source": "/snapshot.js",
            "headers": [
                {"key": "Cache-Control", "value": "no-store, no-cache, must-revalidate, max-age=0"}
            ]
        }
    ]
}
with open(os.path.join(DST, 'vercel.json'), 'w', encoding='utf-8') as f:
    json.dump(vercel_cfg, f, ensure_ascii=False, indent=2)
    f.write('\n')

# 4. package.json
pkg = {
    "name": "dlbl-quanlykythuat",
    "version": "1.0.0",
    "private": True,
    "description": "Hệ thống Quản lý Kỹ thuật Lưới điện Online - Đội Quản lý Điện lực khu vực Bình Lục"
}
with open(os.path.join(DST, 'package.json'), 'w', encoding='utf-8') as f:
    json.dump(pkg, f, ensure_ascii=False, indent=2)
    f.write('\n')

# 5. robots.txt
with open(os.path.join(DST, 'robots.txt'), 'w', encoding='utf-8') as f:
    f.write('User-agent: *\nDisallow: /\n')

# Helper local launcher (not needed on GitHub)
with open(os.path.join(DST, 'CHAY_THU_LOCAL.bat'), 'w', encoding='utf-8') as f:
    f.write('@echo off\r\nchcp 65001 >nul\r\nstart "" http://localhost:8089\r\npython -m http.server 8089\r\n')

print('=== VERCEL BUNDLE CREATED ===')
for name in sorted(os.listdir(DST)):
    sz = os.path.getsize(os.path.join(DST, name))
    print(f'  {name:22s} {sz/1024:8.1f} KB')
