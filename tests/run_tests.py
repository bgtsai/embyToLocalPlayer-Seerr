"""端到端測試：假 Seerr／Jellyfin／本機程式＋GM 替身，直接注入腳本原文。
用法：python3 tests/run_tests.py [--script 路徑] [--browser chromium|firefox]
沙盒、@match、@run-at 這幾件事測不到（無頭瀏覽器直接注入），要實機確認。"""
import sys, os, json, time, argparse, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(__file__))
import fake_servers as F
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser(); ap.add_argument('--script', default=os.path.join(os.path.dirname(__file__), '..', 'embyToLocalPlayer-Seerr.user.js'))
ap.add_argument('--browser', default='chromium'); ap.add_argument('--shots', default='')
A = ap.parse_args()
SRC = open(A.script, encoding='utf-8').read()
STORE = {}; FLAGS = {'local_down': False, 'jf_down': False, 'gm_jf_calls': 0}
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
FAILS = []; PASSES = 0
def check(name, cond, detail=''):
    global PASSES
    if cond: PASSES += 1; print('  ✓', name)
    else: FAILS.append(name); print('  ✗', name, detail)

def gmx(req):
    if FLAGS['local_down'] and ':58000' in req['url']: return {'error': 'network'}
    if ':8096' in req['url']: FLAGS['gm_jf_calls'] += 1
    if FLAGS['jf_down'] and ':8096' in req['url']: return {'error': 'Refused to connect to "127.0.0.1": URL is not permitted'}
    r = urllib.request.Request(req['url'], method=req.get('method', 'GET'), headers=req.get('headers') or {},
                               data=req['data'].encode() if req.get('data') is not None else None)
    try:
        with OPENER.open(r, timeout=10) as resp: return {'status': resp.status, 'text': resp.read().decode()}
    except urllib.error.HTTPError as e: return {'status': e.code, 'text': e.read().decode()}
    except Exception as e: return {'error': str(e)}

SHIM = '''
window.unsafeWindow = window; window.__opened = [];
window.open = (u, t) => { window.__opened.push([u, t]); return null; };
window.GM_info = {script:{version:'test', name:'embyToLocalPlayer-Seerr'}, scriptHandler:'Test', version:'0'};
window.__GM = %s;
window.GM_getValue = (k, d) => (k in window.__GM ? window.__GM[k] : d);
window.GM_setValue = (k, v) => { window.__GM[k] = v; window.__gmset(k, v); };
window.GM_xmlhttpRequest = (o) => { window.__gmx({url:o.url, method:o.method, headers:o.headers, data:o.data}).then(r => {
  if (r.error) (o.onerror||(()=>{}))(r); else o.onload({status:r.status, responseText:r.text}); }); };
'''

def new_page(ctx):
    pg = ctx.new_page()
    pg.add_init_script(SHIM % json.dumps(STORE))
    pg.set_default_timeout(4000)
    return pg

def inject(pg):
    pg.wait_for_load_state('load'); pg.evaluate(SRC)

# 注意：expose_function 的回呼只在主執行緒正在呼叫 Playwright 時才會被處理，
# 等待一律用 pg.wait_for_timeout，不能用 time.sleep（否則 GM 請求整個卡住）。
def last_post(pg, n_before):
    for _ in range(40):
        if len(F.STATE['local_posts']) > n_before: return F.STATE['local_posts'][-1]
        pg.wait_for_timeout(100)
    return None

def toast_text(pg, kind):
    if kind == 'ok':  # 播放成功是原作者樣式的卡片
        try: pg.wait_for_selector('.etlps-playcard', timeout=4000); return pg.inner_text('.etlps-playcard')
        except Exception: return None
    try:
        pg.wait_for_selector(f'.etlps-toast[data-kind="{kind}"]', timeout=4000)
        return pg.inner_text(f'.etlps-toast[data-kind="{kind}"]')
    except Exception: return None

def header_check():
    """@include 的正規表示式照 Tampermonkey 的寫法（/…/）取出，逐一比對網址；不能有 @match（埠號在 @match 無效）。"""
    import re
    head = SRC.split('==/UserScript==')[0]
    check('標頭沒有 @match（@match 不支援埠號）', '@match' not in head)
    pats = [re.compile(m.group(1)) for m in re.finditer(r'@include\s+/(.+)/\s*$', head, re.M)]
    hit = lambda u: any(p.search(u) for p in pats)
    for u, want in [('http://192.168.0.10:5055/tv/2002', True), ('https://seerr.local:5055/movie/1', True),
                    ('http://192.168.0.10:8096/web/index.html#/details?id=x', True), ('http://192.168.0.10:8096/web/', True),
                    ('http://192.168.0.10:8096/Items/x', False), ('http://192.168.0.10/web/', False),
                    ('https://example.com/web/index.html', False), ('http://192.168.0.10:15055/', False)]:
        check(f'啟動範圍 {u} → {"啟動" if want else "不啟動"}', hit(u) == want)

def main():
    header_check()
    F.start()
    with sync_playwright() as p:
        br = getattr(p, A.browser).launch()
        ctx = br.new_context(viewport={'width': 1280, 'height': 900})
        ctx.expose_function('__gmx', gmx)
        ctx.expose_function('__gmset', lambda k, v: STORE.__setitem__(k, v))

        print('① 沒開過 Jellyfin 就在 Seerr 按播放 → 登入失效提示')
        pg = new_page(ctx); pg.goto('http://127.0.0.1:5055/movie/1001'); inject(pg)
        pg.wait_for_selector('a.etlps-play')
        pg.click('a.etlps-play')
        t = toast_text(pg, 'auth'); check('提示「Jellyfin 登入已失效」', t and '登入已失效' in t, t)
        check('沒有送到本機程式', not F.STATE['local_posts'])
        pg.click('.etlps-toast[data-kind="auth"] .etlps-act')
        check('按「開啟 Jellyfin」後提示框關閉', pg.query_selector('.etlps-toast[data-kind="auth"]') is None)
        check('按「開啟 Jellyfin」會開 Jellyfin 網址', pg.evaluate('window.__opened.length') == 1 and '8096' in pg.evaluate('window.__opened[0][0]'))
        pg.close()

        print('② Jellyfin 頁面存下登入資料')
        pg = new_page(ctx); pg.goto('http://127.0.0.1:8096/web/index.html'); inject(pg)
        for _ in range(30):
            if 'etlps:servers' in STORE: break
            pg.wait_for_timeout(1000*0.2)
        s = json.loads(STORE.get('etlps:servers', '{}')).get('SID', {})
        check('存了 token／userId／deviceId', s.get('token') == 'TOK' and s.get('userId') == 'U1' and s.get('deviceId') == 'DEV1', s)
        check('存了伺服器位址與版本', s.get('base') == 'http://127.0.0.1:8096' and s.get('serverVersion') == '10.11.0', s)
        check('存了 mountDiskEnable', s.get('mountDiskEnable') == 'false', s)
        pg.close()

        print('③ 電影頁：頁首按鈕、選單、播放')
        pg = new_page(ctx); pg.goto('http://127.0.0.1:5055/movie/1001'); inject(pg)
        pg.wait_for_selector('a.etlps-play')
        after = pg.evaluate("getComputedStyle(document.querySelector('a.etlps-play'),'::after').content")
        check('主動作文字換成「播放」', after == '"播放"', after)
        check('原本的文字藏起來', pg.evaluate("getComputedStyle(document.querySelector('a.etlps-play span')).display") == 'none')
        if A.shots: pg.screenshot(path=os.path.join(A.shots, 'movie.png'), clip={'x': 0, 'y': 0, 'width': 500, 'height': 160})
        pg.click('#dd'); pg.wait_for_selector('.etlps-menuitem')
        items = pg.eval_on_selector_all('.menu a, .menu .etlps-menuitem', 'els => els.map(e => e.textContent.trim())')
        check('下拉選單第一項是「開啟 Jellyfin」、第二項是「觀看預告片」', items[:2] == ['開啟 Jellyfin', '觀看預告片'], items)
        if A.shots: pg.screenshot(path=os.path.join(A.shots, 'menu.png'), clip={'x': 0, 'y': 0, 'width': 500, 'height': 200})
        pg.click('.etlps-menuitem')
        op = pg.evaluate('window.__opened')
        check('「開啟 Jellyfin」開原本的 Jellyfin 連結（新分頁）', op and 'id=MV1' in op[-1][0] and op[-1][1] == '_blank', op)
        pg.click('#dd')  # 關選單
        n = len(F.STATE['local_posts']); F.STATE['delay'] = 0.6
        pg.click('a.etlps-play')
        pg.wait_for_timeout(1000*0.25)
        check('拿資料期間按鈕轉圈', pg.evaluate("document.querySelector('a.etlps-play').classList.contains('etlps-busy')"))
        d = last_post(pg, n); F.STATE['delay'] = 0
        check('送到本機程式', d is not None)
        if d:
            from urllib.parse import urlparse, parse_qs
            u = urlparse(d['playbackUrl']); q = parse_qs(u.query)
            check('playbackUrl 是 Jellyfin 路徑（不含 /emby/）且 Items 後面是影片 ID', '/emby/' not in u.path and u.path.split('/')[u.path.split('/').index('Items') + 1] == 'MV1', d['playbackUrl'])
            check('playbackUrl 帶 StartTimeTicks＝續看位置', q.get('StartTimeTicks') == ['12345'], q)
            auth = d['request']['headers']['Authorization']
            parsed = dict(i.replace("'", '').replace('"', '').strip().split('=') for i in auth.split(',') if len(i.split('=')) == 2)
            check('Authorization 照本機程式的切法拿得到 Token 與 DeviceId', parsed.get('Token') == 'TOK' and parsed.get('DeviceId') == 'DEV1', parsed)
            check('ApiClient 帶伺服器位址與版本', d['ApiClient']['_serverAddress'] == 'http://127.0.0.1:8096' and d['ApiClient']['_serverVersion'] == '10.11.0')
            check('playbackData 有 MediaSources 與 PlaySessionId', d['playbackData']['MediaSources'] and d['playbackData']['PlaySessionId'] == 'PS1')
            check('mainEpInfo 有 Path', d['extraData']['mainEpInfo'].get('Path'))
            check('mountDiskEnable 帶過去', d['mountDiskEnable'] == 'false')
        t = toast_text(pg, 'ok'); check('播放卡片：片名＋年份', t and '範例電影' in t and '2024' in t, t)
        bg = pg.evaluate("getComputedStyle(document.querySelector('.etlps-playcard')).backgroundImage")
        check('播放卡片是原作者的漸層', 'linear-gradient' in bg and 'rgb(2, 150, 190)' in bg, bg)
        check('Jellyfin 允許跨來源時不經過 Tampermonkey 請求', FLAGS['gm_jf_calls'] == 0, FLAGS['gm_jf_calls'])
        pg.wait_for_timeout(3800)
        check('播放卡片約 3.5 秒後消失', pg.query_selector('.etlps-playcard') is None)
        check('按完按鈕不再轉圈', not pg.evaluate("document.querySelector('a.etlps-play').classList.contains('etlps-busy')"))
        if A.shots: pg.screenshot(path=os.path.join(A.shots, 'toast_ok.png'))
        print('   本機程式沒開')
        FLAGS['local_down'] = True; pg.click('a.etlps-play')
        t = toast_text(pg, 'local'); check('提示「本機播放程式沒有回應」', t and '沒有回應' in t, t)
        check('沒有自動消失、有 ✕', pg.query_selector('.etlps-toast[data-kind="local"] .etlps-x') is not None)
        pg.click('.etlps-toast[data-kind="local"] .etlps-x'); check('按 ✕ 關閉', pg.query_selector('.etlps-toast[data-kind="local"]') is None)
        FLAGS['local_down'] = False
        F.STATE['local_status'] = 500; pg.click('a.etlps-play')
        t = toast_text(pg, 'local'); check('本機程式回錯誤碼也提示沒有回應', t and '沒有回應' in t, t)
        pg.click('.etlps-toast[data-kind="local"] .etlps-x'); F.STATE['local_status'] = 200
        print('   權杖失效')
        F.STATE['token'] = 'NEW'; pg.click('a.etlps-play')
        t = toast_text(pg, 'auth'); check('401 → 登入失效提示', t and '登入已失效' in t, t)
        check('記成失效', json.loads(STORE['etlps:servers'])['SID'].get('invalid') is True)
        F.STATE['token'] = 'TOK'
        pg.close()

        print('④ 失效後重開 Jellyfin 會覆蓋')
        pg = new_page(ctx); pg.goto('http://127.0.0.1:8096/web/index.html'); inject(pg)
        for _ in range(30):
            if not json.loads(STORE['etlps:servers'])['SID'].get('invalid'): break
            pg.wait_for_timeout(1000*0.2)
        check('重新存下、失效標記清掉', json.loads(STORE['etlps:servers'])['SID'].get('invalid') is False)
        pg.close()

        print('⑤ 影集頁：頁首提示、逐集按鈕')
        pg = new_page(ctx); pg.goto('http://127.0.0.1:5055/tv/2002'); inject(pg)
        pg.wait_for_selector('.etlps-tag')
        tags = pg.eval_on_selector_all('.etlps-tag', 'els => els.map(e => e.closest("div.flex-1").querySelector("h3").textContent)')
        check('第 1 季兩集都有小標籤', len(tags) == 2, tags)
        check('小標籤的 ▶ 圖示沒被改壞（path 與大圖示相同）', pg.evaluate("document.querySelector('.etlps-tag path').getAttribute('d')") == 'M7 4v16l13-8z')
        check('縮圖上有圓形 ▶', pg.eval_on_selector_all('.etlps-ov', 'e => e.length') == 2)
        check('圓形 ▶ 平常看不到', pg.evaluate("getComputedStyle(document.querySelector('.etlps-ov')).opacity") == '0')
        pg.hover('.etlps-thumb', force=True); pg.wait_for_timeout(1000*0.3)
        check('滑鼠移到縮圖上 ▶ 出現', pg.evaluate("getComputedStyle(document.querySelector('.etlps-ov')).opacity") == '1')
        pg.click('button.sbtn[data-s="2"]'); pg.wait_for_timeout(1000*1.2)
        h = pg.eval_on_selector_all('h3', 'els => els.map(e => [e.textContent, !!e.parentElement.querySelector(".etlps-tag")])')
        check('第 2 季：Jellyfin 有的 S02E01 有按鈕、沒有的 S02E02 沒有', ['1 - 二季一集', True] in h and ['2 - 二季二集', False] in h, h)
        pg.mouse.move(5, 5); pg.hover('a.etlps-play'); 
        try: pg.wait_for_selector('.etlps-tip', timeout=3000); tip = pg.inner_text('.etlps-tip')
        except Exception: tip = None
        check('頁首提示「S01E02＋Seerr 的中文集名」', tip and 'S01E02' in tip and '一季二集' in tip, tip)
        if A.shots: pg.screenshot(path=os.path.join(A.shots, 'tv.png'), full_page=True)
        pg.mouse.move(5, 5)
        check('滑鼠離開提示消失', pg.query_selector('.etlps-tip') is None)
        n = len(F.STATE['local_posts']); pg.click('a.etlps-play'); d = last_post(pg, n)
        check('頁首播放播「接著看」那一集 E12、附同季清單', d and d['extraData']['mainEpInfo']['Id'] == 'E12' and len(d['extraData']['episodesInfo']) == 2, d and d['extraData']['mainEpInfo'].get('Id'))
        t = toast_text(pg, 'ok'); check('播放卡片：影集名＋S01E02 中文集名', t and '範例影集' in t and 'S01E02 一季二集' in t, t)
        n = len(F.STATE['local_posts']); pg.click('div.flex-1:has(h3:text-matches("^1 - 一季一集")) .etlps-tag'); d = last_post(pg, n)
        check('小標籤播第 1 集 E11', d and d['extraData']['mainEpInfo']['Id'] == 'E11')
        n = len(F.STATE['local_posts']); pg.click('div.flex-col:has(h3:text-matches("^2 - 一季二集")) > .etlps-thumb .etlps-ov', force=True); d = last_post(pg, n)
        check('縮圖 ▶ 播第 2 集 E12', d and d['extraData']['mainEpInfo']['Id'] == 'E12')
        print('   全部看完 → 從 S01E01 開始')
        F.STATE['nextup'] = None; pg.evaluate('1')
        n = len(F.STATE['local_posts']); pg.wait_for_timeout(1000*0.1); pg.reload(); inject(pg); pg.wait_for_selector('a.etlps-play'); pg.click('a.etlps-play'); d = last_post(pg, n)
        check('沒有接著看時播 S01E01', d and d['extraData']['mainEpInfo']['Id'] == 'E11', d and d['extraData']['mainEpInfo'].get('Id'))
        F.STATE['nextup'] = 'E12'
        print('   修飾鍵點擊照原本開連結')
        n = len(F.STATE['local_posts']); pg.click('a.etlps-play', modifiers=['Control']); pg.wait_for_timeout(1000*0.8)
        check('Ctrl＋點擊不攔截', len(F.STATE['local_posts']) == n)
        pg.close()

        print('⑥ 連不到 Jellyfin：明講原因、同一頁只跳一次')
        FLAGS['jf_down'] = True; F.STATE['cors'] = False  # fetch 被 CORS 擋 → 退回 Tampermonkey 請求 → 也被擋
        pg = new_page(ctx); pg.goto('http://127.0.0.1:5055/tv/2002'); inject(pg)
        t = toast_text(pg, 'jferr')
        check('提示「無法向 Jellyfin 取得集數」＋原因', t and '無法向 Jellyfin 取得集數' in t and 'not permitted' in t, t)
        pg.click('.etlps-toast[data-kind="jferr"] .etlps-x')
        pg.mouse.move(5, 5); pg.hover('a.etlps-play'); pg.wait_for_timeout(1500)
        check('關掉後同一頁不再跳出（頁首提示又失敗一次也一樣）', pg.query_selector('.etlps-toast[data-kind="jferr"]') is None)
        errs = pg.evaluate('window.__etlps.errors()')
        check('錯誤記在 __etlps.errors（不含權杖）', errs and errs[0]['kind'] == 'network' and 'TOK' not in json.dumps(errs), errs)
        FLAGS['jf_down'] = False
        pg.close()

        print('⑦ Jellyfin 不允許跨來源 → 退回 Tampermonkey 請求照樣能播')
        n0 = FLAGS['gm_jf_calls']
        pg = new_page(ctx); pg.goto('http://127.0.0.1:5055/tv/2002'); inject(pg)
        pg.wait_for_selector('.etlps-tag')
        check('逐集按鈕照樣出現', pg.eval_on_selector_all('.etlps-tag', 'e => e.length') >= 2)
        check('有走 Tampermonkey 請求', FLAGS['gm_jf_calls'] > n0)
        n = len(F.STATE['local_posts']); pg.click('a.etlps-play'); d = last_post(pg, n)
        check('照樣送到本機程式', d and d['extraData']['mainEpInfo']['Id'] == 'E12')
        F.STATE['cors'] = True
        pg.close()

        print('⑧ 英文 Seerr：季名「Season 1」＋「2 Episodes」串在一起不能被讀成第 12 季；按鈕文字是英文')
        F.LANG, F.SEASON = 'en', '<span>Season {n}</span><span class="cnt">{c} Episode{s} Available</span>'
        pg = new_page(ctx); pg.goto('http://127.0.0.1:5055/tv/2002'); inject(pg)
        for _ in range(30):
            if pg.query_selector('.etlps-tag'): break
            pg.wait_for_timeout(200)
        check('英文頁：第 1 季兩集都有小標籤', len(pg.query_selector_all('.etlps-tag')) == 2)
        tag = pg.query_selector('.etlps-tag'); check('英文頁：小標籤寫 Play', tag and tag.inner_text().strip() == 'Play', tag and tag.inner_text())
        F.LANG, F.SEASON = 'zh-TW', '<span>第 {n} 季</span><span class="cnt">{c} 集可觀看</span>'
        pg.close(); br.close()
    print(f'\n通過 {PASSES}，失敗 {len(FAILS)}'); 
    for f in FAILS: print('  ✗', f)
    sys.exit(1 if FAILS else 0)

if __name__ == "__main__":
    main()
