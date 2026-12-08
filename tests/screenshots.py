"""README 截圖：假 Seerr 頁＋仿 Seerr 配色的樣式＋腳本原文，2 倍解析度。改版後重跑：python3 tests/screenshots.py"""
import os, sys, json
sys.path.insert(0, os.path.dirname(__file__))
import fake_servers as F
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, '..', 'docs', 'img')
SRC = open(os.path.join(HERE, '..', 'embyToLocalPlayer-Seerr.user.js'), encoding='utf-8').read()
import run_tests as R  # 共用 GM 替身與 gmx（run_tests 用 __name__ 判斷是否執行 main）

# 仿 Seerr 3.5.1 實機量到的樣式（2026-12-08）：按鈕 38 高、邊框 #4B5563、選單底 #1F2937、日期標籤 20 高
CSS = '''body{background:#111827;color:#e5e7eb;font:14px/1.5 "Noto Sans TC","Inter",sans-serif;margin:0;padding:24px 32px 24px 240px}
.media-actions{display:flex;gap:8px;align-items:flex-start;margin-bottom:180px}
.media-actions>button{height:38px;width:38px;border:1px solid #4b5563;border-radius:6px;background:transparent;color:#fcd34d}
#grp{display:inline-flex;position:relative}
#grp>a{display:inline-flex;align-items:center;height:38px;padding:8px 16px;border:1px solid #4b5563;border-radius:6px 0 0 6px;color:#fff;text-decoration:none;box-sizing:border-box}
#grp>span{position:relative;margin-left:-1px;display:block}
#dd{height:38px;width:38px;border:1px solid #4b5563;border-radius:0 6px 6px 0;background:transparent;color:#fff;font-size:0}
#dd::after{content:"⌄";font-size:16px}
.menu{position:absolute;right:0;top:44px;width:214px;background:rgba(31,41,55,.95);border:1px solid #374151;border-radius:6px;padding:4px;z-index:5}
.menu .py-1>*{display:flex;padding:8px 16px;border-radius:4px;color:#fff;text-decoration:none;font-size:14px}
.menu .py-1>*:first-child{background:#4f46e5}
.flex-col.space-y-2{display:flex;flex-direction:column;gap:8px}
.sbtn{text-align:left;height:46px;padding:8px 16px;background:#1f2937;border:1px solid #374151;border-radius:6px;color:#e5e7eb;font-size:16px}
.panel{border:1px solid #374151;border-top:0;border-radius:0 0 6px 6px;padding:0 16px}
.panel>div{display:flex;gap:16px;align-items:center;padding:16px 0;border-top:1px solid #1f2937}
.panel .flex-1{flex:1}.panel h3{display:inline;font-size:18px;font-weight:400;color:#fff;margin:0}
.panel .flex.items-center{display:inline-flex;gap:8px;margin-left:8px;vertical-align:middle}
.badge{display:inline-flex;align-items:center;height:20px;padding:0 8px;border-radius:9999px;background:#374151;color:#d1d5db;font-size:12px}
.panel p{color:#9ca3af;margin:6px 0 0}
.aspect-video{border-radius:8px;overflow:hidden;background:linear-gradient(135deg,#334155,#1e293b 60%,#475569)}
.aspect-video img{opacity:0}'''

def main():
    F.start()
    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context(viewport={'width': 1000, 'height': 700}, device_scale_factor=2)
        ctx.expose_function('__gmx', R.gmx); ctx.expose_function('__gmset', lambda k, v: R.STORE.__setitem__(k, v))
        # 先在假 Jellyfin 頁存登入資料
        pg = R.new_page(ctx); pg.goto('http://127.0.0.1:8096/web/index.html'); R.inject(pg)
        for _ in range(30):
            if 'etlps:servers' in R.STORE: break
            pg.wait_for_timeout(200)
        pg.close()
        pg = R.new_page(ctx); pg.goto('http://127.0.0.1:5055/tv/62560'); pg.add_style_tag(content=CSS); R.inject(pg)
        pg.wait_for_selector('.etlps-tag')
        # ① 頁首＋選單
        pg.click('#dd'); pg.wait_for_selector('.etlps-menuitem'); pg.mouse.move(900, 650)
        u = pg.evaluate('''() => { const rs = [...document.querySelectorAll('.media-actions > *, .menu')].map(e => e.getBoundingClientRect());
          const x = Math.min(...rs.map(r => r.left)), y = Math.min(...rs.map(r => r.top)), R = Math.max(...rs.map(r => r.right)), B = Math.max(...rs.map(r => r.bottom));
          return [x - 16, y - 16, R - x + 32, B - y + 32]; }''')
        pg.screenshot(path=os.path.join(OUT, 'header.png'), clip={'x': u[0], 'y': u[1], 'width': u[2], 'height': u[3]})
        pg.click('#dd')
        # ② 逐集清單，第 2 集滑鼠停在縮圖上
        pg.hover('div.flex-col:has(h3:text-matches("^2 - 1[.]1")) > .etlps-thumb', force=True); pg.wait_for_timeout(300)
        box = pg.eval_on_selector('.panel', 'e => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }')
        pg.screenshot(path=os.path.join(OUT, 'episodes.png'), clip={'x': box[0] - 8, 'y': box[1] - 54, 'width': box[2] + 16, 'height': box[3] + 62})
        # ③ 播放卡片
        pg.mouse.move(900, 20); pg.click('a.etlps-play'); pg.wait_for_selector('.etlps-playcard'); pg.wait_for_timeout(700)
        r = pg.eval_on_selector('.etlps-playcard', 'e => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }')
        pg.screenshot(path=os.path.join(OUT, 'playcard.png'), clip={'x': r[0] - 20, 'y': r[1] - 20, 'width': r[2] + 40, 'height': r[3] + 40})
        br.close()
    print('ok')

main()
