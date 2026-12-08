"""反證：把腳本逐條改壞，每個改壞版都要讓 run_tests.py 失敗（01 第 ⑤ 條）。
每條只改一處，先確認替換次數是 1。用法：python3 tests/mutants.py [--browser chromium]"""
import subprocess, sys, os, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.join(HERE, '..', 'embyToLocalPlayer-Seerr.user.js')
MUTANTS = [
  ('季數讀整顆按鈕文字（英文會變第 12 季）', "for (let n = w.nextNode(); n && !m; n = w.nextNode()) m = n.data.match(/\\d+/);", "m = panelBtn.textContent.match(/\\d+/);"),
  ('介面語言寫死中文', "const ZH = /^zh/i.test(", "const ZH = true || /^zh/i.test("),
  ('playbackUrl 走 /emby/', "playbackUrl: `${c.base}/Items/", "playbackUrl: `${c.base}/emby/Items/"),
  ('按「開啟 Jellyfin」不關提示框', "a.addEventListener('click', () => { t.remove(); action.run(); });", "a.addEventListener('click', () => { action.run(); });"),
  ('Jellyfin 沒有的集也放按鈕', "if (!itemId) return; // Jellyfin", "if (false) return; // Jellyfin"),
  ('沒有接著看時不退回第 1 集', "return eps[0] || null;", "return null;"),
  ('季數一律當第 1 季', "return m ? Number(m[0]) : 0;", "return 1;"),
  ('修飾鍵點擊也攔截', "if (!a || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;", "if (!a || e.button !== 0) return;"),
  ('小標籤圖示變形', 'aria-hidden="true"><path d="M7 4v16l13-8z"/></svg>\';\n  const EXT_SVG', 'aria-hidden="true"><path d="M7 4v10l13-8z"/></svg>\';\n  const EXT_SVG'),
  ('401 不記成失效', "markInvalid(creds);\n        toast", "toast"),
  ('「開啟 Jellyfin」放選單最後', "menu.insertBefore(it, menu.firstChild);", "menu.appendChild(it);"),
  ('播放卡片不寫集名', "s.className = 'etlps-pc-s'; s.textContent = sub;", "s.className = 'etlps-pc-s'; s.textContent = '';"),
  ('Jellyfin 一律走 Tampermonkey 請求', "      r = await fetch(url, {", "      throw new Error('x'); r = await fetch(url, {"),
  ('fetch 失敗不退回 Tampermonkey', "      return gmJson({ ...opts, url, headers });", "      throw Object.assign(e, { kind: 'network' });"),
  ('播放卡片不會消失', "      n.classList.add('etlps-out');\n      setTimeout(() => n.remove(), PLAYCARD_ANIM_MS);", ""),
  ('拿資料時不轉圈', "setBusy: (b) => a.classList.toggle('etlps-busy', b),", "setBusy: () => {},"),
  ('本機程式失敗也當成功', "if (r.status >= 400) throw", "if (false) throw"),
  ('啟動範圍改回 @match 埠號', "// @include      /^https?:\\/\\/[^\\/]+:5055\\//", "// @match        *://*:5055/*"),
  ('Seerr 埠號比對不錨定開頭（15055 也會中）', "[^\\/]+:5055", "[^\\/]*5055"),
  ('逐集清單查詢失敗不提示', "else reportJfError('episodes', e);", ";"),
  ('同一頁重複跳提示', "if (jfErrPath === location.pathname) return;", ""),
]
browser = sys.argv[sys.argv.index('--browser') + 1] if '--browser' in sys.argv else 'chromium'
src = open(SRC, encoding='utf-8').read(); bad = 0
for name, a, b in MUTANTS:
    n = src.count(a)
    if n != 1: print(f'⚠ {name}：原文出現 {n} 次，反證本身要修'); bad += 1; continue
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as f: f.write(src.replace(a, b))
    r = subprocess.run([sys.executable, '-u', os.path.join(HERE, 'run_tests.py'), '--script', f.name, '--browser', browser], capture_output=True, text=True, timeout=300)
    caught = [l.strip() for l in r.stdout.splitlines() if l.strip().startswith('✗')]
    crashed = 'Traceback' in r.stderr
    print(('✓ 抓到' if r.returncode and caught else '✗ 沒抓到'), name, '—', caught[0] if caught else ('測試中斷' if crashed else ''))
    if not (r.returncode and caught): bad += 1
    os.unlink(f.name)
sys.exit(1 if bad else 0)
