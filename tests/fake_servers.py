"""測試用的假 Seerr（:5055）、假 Jellyfin（:8096）、假本機程式（:58000）。
DOM 與 API 欄位照 2026-12-08 在使用者 Seerr 3.5.1／Jellyfin 頁面量到的結構。"""
import json, threading, time, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

STATE = {'cors': True, 'local_status': 200, 'token': 'TOK', 'nextup': 'E12', 'delay': 0.0, 'local_posts': [], 'jf_auth_seen': []}

EPISODES = [  # Jellyfin 裡有的集：S02E02 刻意沒有
    {'Id': 'E11', 'Name': 'ep1.1.mkv', 'ParentIndexNumber': 1, 'IndexNumber': 1, 'SeasonId': 'S1', 'SeriesId': 'SR1'},
    {'Id': 'E12', 'Name': 'ep1.2.mkv', 'ParentIndexNumber': 1, 'IndexNumber': 2, 'SeasonId': 'S1', 'SeriesId': 'SR1'},
    {'Id': 'E21', 'Name': 'ep2.1.mkv', 'ParentIndexNumber': 2, 'IndexNumber': 1, 'SeasonId': 'S2', 'SeriesId': 'SR1'},
]
SEERR_NAMES = {1: ['一季一集', '一季二集'], 2: ['二季一集', '二季二集']}

def item(i):
    base = {'Path': f'/media/{i}.mkv', 'UserData': {'PlaybackPositionTicks': 12345, 'Played': False},
            'MediaSources': [{'Id': 'MS' + i, 'Path': f'/media/{i}.mkv'}]}
    if i == 'MV1':
        return {**base, 'Id': 'MV1', 'Name': '範例電影', 'Type': 'Movie', 'ProductionYear': 2024}
    ep = next(e for e in EPISODES if e['Id'] == i)
    return {**base, **ep, 'Type': 'Episode', 'SeriesName': SERIES_NAME}

SPLIT = '''<div class="media-actions">
 <button class="inline-flex items-center justify-center border font-medium rounded-md">★</button>
 <div class="z-20"><div class="relative z-10 inline-flex" id="grp">
  <a class="relative z-10 inline-flex h-full items-center px-4 py-2 text-sm font-medium" style="border:1px solid #4b5563;border-radius:6px 0 0 6px;color:#fff;height:38px;box-sizing:border-box"
     href="http://127.0.0.1:8096/web/index.html#/details?id={jf}&context=home&serverId=SID" target="_blank"><svg width="16" height="16"><rect width="16" height="16" fill="#fff"/></svg><span>Play on Jellyfin</span></a>
  <span class="relative -ml-px block"><button id="dd" style="height:38px;width:38px">v</button></span>
 </div></div>
</div>'''

DATE = '2015年6月24日'
SERIES_NAME = '範例影集'
LANG = 'zh-TW'; DESC = '簡介'; TRAILER = '觀看預告片'
SEASON = '<span>第 {n} 季</span><span class="cnt">{c} 集可觀看</span>'  # 實機是兩段文字串在一起

def row(ep, name, has_img=True):
    img = '<img class="rounded-lg object-contain" src="data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 width=%22228%22 height=%22128%22/%3E" width="228" height="128">' if has_img else ''
    return f'''<div class="flex flex-col space-y-4 py-4 xl:flex-row xl:space-x-4"><div class="flex-1">
 <div class="flex flex-col space-y-2 xl:flex-row xl:items-center"><h3 class="text-lg">{ep} - {name}</h3>
 <div class="flex items-center space-x-2"><span class="badge">{DATE}</span></div></div><p>{DESC}</p></div>
 <div class="relative aspect-video xl:h-32" style="width:228px;height:128px">{img}</div></div>'''

def seerr_page(kind):
    jf = 'MV1' if kind == 'movie' else 'SR1'
    seasons = ''
    if kind == 'tv':
        rows1 = ''.join(row(i + 1, n) for i, n in enumerate(SEERR_NAMES[1]))
        # 照實機結構（2026-12-08 量）：季的 button 與展開內容是同一層的兄弟，內容緊接在自己那一季的 button 後面
        seasons = f'''<div class="flex w-full flex-col space-y-2"><button class="sbtn" data-s="2">{SEASON.format(n=2, c=1, s='')}</button>
<button class="sbtn" data-s="1">{SEASON.format(n=1, c=2, s='s')}</button><div><div class="panel">{rows1}</div></div></div>'''
    rows2 = json.dumps(''.join(row(i + 1, n) for i, n in enumerate(SEERR_NAMES[2])))
    return f'''<!doctype html><html lang="{LANG}"><head><title>測試 - Jellyseerr</title></head>
<body style="background:#111827;color:#fff;font:14px sans-serif"><div id="__next">{SPLIT.format(jf=jf)}{seasons}</div>
<script>
// 模擬 React：按箭頭才生成選單節點，再按一次整個拿掉
document.getElementById('dd').addEventListener('click',()=>{{const sp=document.getElementById('dd').parentElement;const m=sp.querySelector('.menu');
 if(m){{m.remove();return}} setTimeout(()=>{{const d=document.createElement('div');d.className='menu';d.innerHTML='<div class="py-1"><a class="mitem px-4 py-2" href="#trailer">{TRAILER}</a></div>';sp.appendChild(d);}},0)}});
document.querySelectorAll('.sbtn').forEach(b=>b.addEventListener('click',()=>{{if(b.dataset.s!=='2'||b.nextElementSibling?.tagName==='DIV')return;
 setTimeout(()=>{{const w=document.createElement('div');w.innerHTML='<div class="panel"></div>';w.firstChild.innerHTML={rows2};b.after(w)}},300)}}));
</script></body></html>'''

JF_PAGE = '''<!doctype html><html><head><title>Jellyfin</title></head><body><div class="skinHeader"></div><script>
setTimeout(()=>{window.ApiClient={accessToken:()=>window.__TOKEN||'TOK',getCurrentUserId:()=>'U1',_serverInfo:{Id:'SID'},serverAddress:()=>location.origin,
 _deviceId:'DEV1',_deviceName:'Chrome',_appName:'Jellyfin Web',_appVersion:'10.11.0',_serverVersion:'10.11.0'};localStorage.setItem('mountDiskEnable','false');},300);
</script></body></html>'''

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body, ctype='application/json'):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code); self.send_header('Content-Type', ctype)
        if STATE['cors'] and self.server.server_address[1] == 8096:  # 真的 Jellyfin 允許跨來源（2026-12-08 實測）
            self.send_header('Access-Control-Allow-Origin', '*'); self.send_header('Access-Control-Allow-Headers', 'Authorization, Content-Type'); self.send_header('Access-Control-Allow-Methods', 'GET, POST')
        self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def body(self):
        n = int(self.headers.get('Content-Length') or 0); return json.loads(self.rfile.read(n) or b'null') if n else None
    def route(self, method):
        port = self.server.server_address[1]; u = urlparse(self.path); q = parse_qs(u.query); p = u.path
        if port == 58000:
            if method == 'POST' and p == '/embyToLocalPlayer/':
                STATE['local_posts'].append(self.body()); return self.send(STATE['local_status'], 'ok', 'text/plain')
            return self.send(404, '')
        if port == 5055:
            if p in ('/movie/1001', '/tv/2002'): return self.send(200, seerr_page(p.split('/')[1]), 'text/html; charset=utf-8')
            if p == '/api/v1/movie/1001': return self.send(200, json.dumps({'mediaInfo': {'jellyfinMediaId': 'MV1', 'mediaUrl': 'http://127.0.0.1:8096/web/index.html#/details?id=MV1&serverId=SID'}}))
            if p == '/api/v1/tv/2002': return self.send(200, json.dumps({'mediaInfo': {'jellyfinMediaId': 'SR1', 'mediaUrl': 'http://127.0.0.1:8096/web/index.html#/details?id=SR1&serverId=SID'}}))
            m = re.match(r'/api/v1/tv/2002/season/(\d+)$', p)
            if m: return self.send(200, json.dumps({'episodes': [{'episodeNumber': i + 1, 'name': n} for i, n in enumerate(SEERR_NAMES.get(int(m[1]), []))]}))
            return self.send(404, '{}')
        # Jellyfin
        if p in ('/web/', '/web/index.html'): return self.send(200, JF_PAGE, 'text/html; charset=utf-8')
        auth = self.headers.get('Authorization', ''); STATE['jf_auth_seen'].append(auth)
        if f'Token="{STATE["token"]}"' not in auth: return self.send(401, '{}')
        time.sleep(STATE['delay'])
        m = re.match(r'/Items/(\w+)/PlaybackInfo$', p)
        if m and method == 'POST':
            b = self.body(); assert b['UserId'] == 'U1'
            return self.send(200, json.dumps({'MediaSources': item(m[1])['MediaSources'], 'PlaySessionId': 'PS1'}))
        m = re.match(r'/Items/(\w+)$', p)
        if m: return self.send(200, json.dumps(item(m[1])))
        if p == '/Shows/SR1/Episodes':
            eps = [e for e in EPISODES if not q.get('seasonId') or e['SeasonId'] == q['seasonId'][0]]
            return self.send(200, json.dumps({'Items': [item(e['Id']) for e in eps]}))
        if p == '/Shows/NextUp':
            return self.send(200, json.dumps({'Items': [item(STATE['nextup'])] if STATE['nextup'] else []}))
        return self.send(404, '{}')
    def do_OPTIONS(self): self.send(204, '')
    def do_GET(self): self.route('GET')
    def do_POST(self): self.route('POST')

def start(local=True):
    srvs = []
    for port in (5055, 8096) + ((58000,) if local else ()):
        s = ThreadingHTTPServer(('127.0.0.1', port), H); threading.Thread(target=s.serve_forever, daemon=True).start(); srvs.append(s)
    return srvs
