// ==UserScript==
// @name         embyToLocalPlayer-Seerr
// @namespace    https://github.com/bgtsai/embyToLocalPlayer-Seerr
// @version      0.2.0
// @description:en Play Jellyfin videos from Seerr pages in your local player (needs the embyToLocalPlayer local program)
// @description  在 Seerr 頁面直接用本機播放器播放 Jellyfin 影片（需要 embyToLocalPlayer 的本機程式）
// @author       bgtsai
// @homepageURL  https://github.com/bgtsai/embyToLocalPlayer-Seerr
// @supportURL   https://github.com/bgtsai/embyToLocalPlayer-Seerr/issues
// @downloadURL  https://raw.githubusercontent.com/bgtsai/embyToLocalPlayer-Seerr/main/embyToLocalPlayer-Seerr.user.js
// @updateURL    https://raw.githubusercontent.com/bgtsai/embyToLocalPlayer-Seerr/main/embyToLocalPlayer-Seerr.user.js
// @include      /^https?:\/\/[^\/]+:5055\//
// @include      /^https?:\/\/[^\/]+:8096\/web\//
// @grant        GM_xmlhttpRequest
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        unsafeWindow
// @connect      127.0.0.1
// @connect      self
// @connect      *
// @run-at       document-idle
// @license      MIT
// ==/UserScript==

/*
 * 兩種頁面各做一件事：
 * - Jellyfin 網頁：把目前登入的權杖、裝置資料存進 GM 儲存（Seerr 讀不到 Jellyfin 的 localStorage）。
 * 啟動範圍用 @include 正規表示式限定埠號（Seerr 5055、Jellyfin 8096）：瀏覽器的 @match 規則不支援埠號
 * （Firefox 忽略、Chrome 拒絕），v0.1.0 寫 *://*:5055/* 結果完全沒載入。
 * - Seerr 網頁：加「▶ 播放」，向 Jellyfin 取播放資料，交給 embyToLocalPlayer 的本機程式（127.0.0.1:58000）。
 * 送給本機程式的資料格式照 embyToLocalPlayer 腳本 deailWithItemInfo() 與本機程式 data_parser.py
 * parse_received_data_emby() 實際讀的欄位組成；Jellyfin 路徑不能含 /emby/（本機程式靠它分辨 Emby）。
 */
(function () {
  'use strict';

  const VERSION = GM_info.script.version;
  const PAGE = typeof unsafeWindow !== 'undefined' ? unsafeWindow : window;
  const LOCAL_SERVER_URL = 'http://127.0.0.1:58000/embyToLocalPlayer/';
  const STORE_KEY = 'etlps:servers';           // { [serverId]: creds }
  const LOCAL_TIMEOUT_MS = 5000;                // 本機程式沒開時多久判定沒回應
  const TOOLTIP_DELAY_MS = 500;                 // 滑鼠停留多久才顯示集數（03 號 hover-intent）
  const SCAN_THROTTLE_MS = 400;                 // 整頁監看用節流，不用防手震（22 號第 ③ 節）
  const NEXTUP_CACHE_MS = 30000;
  const EPISODE_RETRY_MS = 30000;              // 逐集清單查詢失敗後多久再試
  const log = (...a) => console.log('[etlps]', ...a);
  log(`v${VERSION} 已載入`);

  // 介面語言跟 Seerr 頁面（<html lang>），中文顯示中文，其他一律英文
  const ZH = /^zh/i.test(document.documentElement.lang || navigator.language || '');
  const STR = {
    play: ['播放', 'Play'], close: ['關閉', 'Close'], openJf: ['開啟 Jellyfin', 'Open in Jellyfin'],
    nowPlaying: ['正在播放', 'Now playing'],
    timeout: ['連線逾時：Jellyfin 伺服器沒有回應', 'Timed out: the Jellyfin server did not respond'],
    httpErr: ['Jellyfin 回應錯誤（HTTP {0}）', 'Jellyfin returned an error (HTTP {0})'],
    netErr: ['連不到 Jellyfin：{0}。可能是 Tampermonkey 擋下了跨來源請求，或伺服器沒開', 'Cannot reach Jellyfin: {0}. Tampermonkey may have blocked the cross-origin request, or the server is down'],
    epFail: ['無法向 Jellyfin 取得集數', 'Could not get episodes from Jellyfin'],
    authTitle: ['Jellyfin 登入已失效，請重新登入', 'Jellyfin login has expired, please log in again'],
    authSub: ['登入後回到這裡再按一次播放', 'Then come back here and press Play again'],
    notFound: ['在 Jellyfin 找不到這部影片', 'This video was not found in Jellyfin'],
    localTitle: ['本機播放程式沒有回應', 'The local player program is not responding'],
    localSub: ['請確認 embyToLocalPlayer 已經開著', 'Make sure embyToLocalPlayer is running'],
    playFail: ['播放失敗', 'Playback failed'], noJf: ['連不到 Jellyfin 伺服器', 'Cannot reach the Jellyfin server'],
  };
  const L = (k, ...a) => STR[k][ZH ? 0 : 1].replace(/\{(\d)\}/g, (_, i) => a[i]);

  // ── GM 請求 ───────────────────────────────────────────────
  function gmRequest({ method = 'GET', url, headers = {}, body, timeout = 15000 }) {
    return new Promise((resolve, reject) => {
      GM_xmlhttpRequest({
        method, url, timeout,
        headers: body !== undefined ? { 'Content-Type': 'application/json', ...headers } : headers,
        data: body !== undefined ? JSON.stringify(body) : undefined,
        onload: (r) => resolve(r),
        // Tampermonkey 擋下跨來源請求（@connect 不允許）時也走 onerror，原因在 r.error 裡
        onerror: (r) => reject(Object.assign(new Error((r && (r.error || r.statusText)) || 'network'), { kind: 'network' })),
        onabort: () => reject(Object.assign(new Error('aborted'), { kind: 'network' })),
        ontimeout: () => reject(Object.assign(new Error('timeout'), { kind: 'timeout' })),
      });
    });
  }
  async function gmJson(opts) {
    const r = await gmRequest(opts);
    if (r.status === 401 || r.status === 403) throw Object.assign(new Error('auth'), { kind: 'auth' });
    if (r.status < 200 || r.status >= 300) throw Object.assign(new Error('HTTP ' + r.status), { kind: 'http', status: r.status });
    return r.responseText ? JSON.parse(r.responseText) : null;
  }

  const loadServers = () => { try { return JSON.parse(GM_getValue(STORE_KEY, '{}')) || {}; } catch (e) { return {}; } };
  const saveServers = (s) => GM_setValue(STORE_KEY, JSON.stringify(s));

  // ── Jellyfin 頁面：存權杖 ─────────────────────────────────
  function isJellyfinPage() {
    return /\/web\/(index\.html)?$/.test(location.pathname) && !!document.querySelector('#reactRoot, .skinHeader, .mainAnimatedPages, body');
  }

  function captureJellyfinCreds() {
    const A = PAGE.ApiClient;
    if (!A || typeof A.accessToken !== 'function') return false;
    const token = A.accessToken();
    const userId = typeof A.getCurrentUserId === 'function' ? A.getCurrentUserId() : null;
    const serverId = (A._serverInfo && A._serverInfo.Id) || (typeof A.serverId === 'function' ? A.serverId() : null);
    if (!token || !userId || !serverId) return false;
    const base = (typeof A.serverAddress === 'function' ? A.serverAddress() : A._serverAddress) || location.origin;
    const servers = loadServers();
    const prev = servers[serverId] || {};
    const next = {
      serverId, userId, token,
      base: base.replace(/\/+$/, ''),
      origin: location.origin,
      deviceId: A._deviceId || A.deviceId?.() || prev.deviceId || '',
      deviceName: A._deviceName || A.deviceName?.() || 'Browser',
      appName: A._appName || A.appName?.() || 'Jellyfin Web',
      appVersion: A._appVersion || A.appVersion?.() || '',
      serverVersion: A._serverVersion || A._serverInfo?.Version || prev.serverVersion || '',
      mountDiskEnable: localStorage.getItem('mountDiskEnable'),
      invalid: false,
      savedAt: Date.now(),
    };
    const changed = ['token', 'userId', 'base', 'deviceId', 'serverVersion', 'mountDiskEnable', 'invalid']
      .some((k) => prev[k] !== next[k]);
    if (changed) { servers[serverId] = next; saveServers(servers); log('已存 Jellyfin 登入資料', serverId); }
    return true;
  }

  function initJellyfin() {
    // ApiClient 與登入狀態都是頁面載入後才就緒，登入也可能晚一點才發生，所以重複嘗試。
    let n = 0;
    const t = setInterval(() => { n++; try { captureJellyfinCreds(); } catch (e) { log('存登入資料失敗', e); } if (n > 120) clearInterval(t); }, 2000);
    try { captureJellyfinCreds(); } catch (e) { log('存登入資料失敗', e); }
    document.addEventListener('visibilitychange', () => { if (!document.hidden) try { captureJellyfinCreds(); } catch (e) { /* 下一輪再試 */ log(e); } });
  }

  // ── Jellyfin API（在 Seerr 頁面呼叫）────────────────────
  const clean = (s) => String(s || '').replace(/[",=]/g, ' ').trim();
  function authHeader(c) {
    // 本機程式用「,」與「=」切這串，值裡不能有這兩個字元（data_parser.py 的 jellyfin_auth）。
    return `MediaBrowser Client="${clean(c.appName)}", Device="${clean(c.deviceName)}", DeviceId="${clean(c.deviceId)}", Version="${clean(c.appVersion)}", Token="${clean(c.token)}"`;
  }
  // 先用一般 fetch：Jellyfin 伺服器本身允許跨來源（2026-12-08 在使用者的 Seerr 頁實測），不經過 Tampermonkey
  // 的跨來源請求，就不需要使用者授權。Firefox 版 Tampermonkey 遇到 @connect * 不跳詢問、直接擋（v0.1.2 實機），
  // 所以 GM_xmlhttpRequest 只當備援：fetch 本身丟例外（CORS 被擋、連不上）才改用它。
  async function jf(c, path, opts = {}) {
    const url = c.base + path;
    const headers = { Authorization: authHeader(c) };
    let r;
    try {
      r = await fetch(url, {
        method: opts.method || 'GET', credentials: 'omit',
        headers: opts.body !== undefined ? { ...headers, 'Content-Type': 'application/json' } : headers,
        body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      });
    } catch (e) {
      log('fetch 失敗，改用 Tampermonkey 請求', String(e));
      return gmJson({ ...opts, url, headers });
    }
    if (r.status === 401 || r.status === 403) throw Object.assign(new Error('auth'), { kind: 'auth' });
    if (!r.ok) throw Object.assign(new Error('HTTP ' + r.status), { kind: 'http', status: r.status });
    const text = await r.text();
    return text ? JSON.parse(text) : null;
  }

  function pickCreds(media) {
    const servers = loadServers();
    const ids = Object.keys(servers);
    let sid = null;
    try { sid = new URL(media.mediaUrl).hash.match(/serverId=([0-9a-f]+)/i)?.[1] || null; } catch (e) { /* 沒有網址就用下面的備援 */ }
    let c = sid && servers[sid];
    if (!c && media.mediaUrl) { try { const o = new URL(media.mediaUrl).origin; c = ids.map((k) => servers[k]).find((s) => s.origin === o || s.base === o); } catch (e) { log(e); } }
    if (!c && ids.length === 1) c = servers[ids[0]];
    return { creds: c || null, jellyfinUrl: media.mediaUrl || (c ? c.base + '/web/' : null) };
  }
  function markInvalid(c) {
    const s = loadServers();
    if (s[c.serverId]) { s[c.serverId].invalid = true; saveServers(s); }
  }

  const ITEM_FIELDS = 'MediaSources,Path,ProviderIds';
  const getItem = (c, id) => jf(c, `/Items/${id}?userId=${c.userId}&Fields=${ITEM_FIELDS}`);
  const getSeasonEpisodes = (c, seriesId, seasonId) =>
    jf(c, `/Shows/${seriesId}/Episodes?userId=${c.userId}&seasonId=${seasonId}&Fields=${ITEM_FIELDS}`).then((r) => r?.Items || []);
  const getAllEpisodes = (c, seriesId) =>
    jf(c, `/Shows/${seriesId}/Episodes?userId=${c.userId}`).then((r) => r?.Items || []);

  async function getNextUp(c, seriesId) {
    const r = await jf(c, `/Shows/NextUp?seriesId=${seriesId}&userId=${c.userId}&limit=1&enableResumable=true&enableRewatching=false`);
    if (r?.Items?.[0]) return r.Items[0];
    // 全部看完或沒有接著看：從第 1 季第 1 集開始（使用者定案）。
    const eps = (await getAllEpisodes(c, seriesId)).filter((e) => (e.ParentIndexNumber || 0) >= 1)
      .sort((a, b) => (a.ParentIndexNumber - b.ParentIndexNumber) || (a.IndexNumber - b.IndexNumber));
    return eps[0] || null;
  }

  async function buildPayload(c, itemId) {
    const main = await getItem(c, itemId);
    const ticks = main?.UserData?.PlaybackPositionTicks || 0;
    const [pb, eps] = await Promise.all([
      jf(c, `/Items/${itemId}/PlaybackInfo?UserId=${c.userId}`, { method: 'POST', body: { UserId: c.userId, StartTimeTicks: ticks, IsPlayback: true, AutoOpenLiveStream: true } }),
      main.Type === 'Episode' && main.SeriesId && main.SeasonId ? getSeasonEpisodes(c, main.SeriesId, main.SeasonId) : Promise.resolve([]),
    ]);
    const q = new URLSearchParams({ UserId: c.userId, StartTimeTicks: String(ticks), IsPlayback: 'true', AutoOpenLiveStream: 'true' });
    return {
      ApiClient: {
        _serverAddress: c.base, _serverVersion: c.serverVersion, _deviceId: c.deviceId,
        _deviceName: c.deviceName, _appName: c.appName, _appVersion: c.appVersion,
        _serverInfo: { Id: c.serverId, UserId: c.userId, AccessToken: c.token },
      },
      playbackData: pb,
      playbackUrl: `${c.base}/Items/${itemId}/PlaybackInfo?${q}`,
      request: { headers: { Authorization: authHeader(c) } },
      mountDiskEnable: c.mountDiskEnable,
      extraData: {
        mainEpInfo: main, episodesInfo: eps, playlistInfo: [],
        gmInfo: { script: { version: VERSION, name: GM_info.script.name }, scriptHandler: GM_info.scriptHandler, version: GM_info.version },
        userAgent: navigator.userAgent,
      },
      fistTime: true,
    };
  }

  // ── Seerr：資料 ──────────────────────────────────────────
  const pageInfo = () => { const m = location.pathname.match(/^\/(movie|tv)\/(\d+)/); return m ? { type: m[1], tmdbId: m[2] } : null; };
  const seerrCache = new Map();
  function seerrMedia(type, tmdbId) {
    const k = type + tmdbId;
    if (!seerrCache.has(k)) {
      seerrCache.set(k, gmJson({ url: `${location.origin}/api/v1/${type}/${tmdbId}` })
        .then((d) => ({ jfId: d?.mediaInfo?.jellyfinMediaId || null, mediaUrl: d?.mediaInfo?.mediaUrl || null }))
        .catch((e) => { seerrCache.delete(k); throw e; }));
    }
    return seerrCache.get(k);
  }
  const seasonNameCache = new Map();
  function seerrEpisodeName(tmdbId, season, ep) {
    const k = tmdbId + ':' + season;
    if (!seasonNameCache.has(k)) {
      seasonNameCache.set(k, gmJson({ url: `${location.origin}/api/v1/tv/${tmdbId}/season/${season}` })
        .then((d) => d?.episodes || []).catch(() => []));
    }
    return seasonNameCache.get(k).then((list) => list.find((e) => e.episodeNumber === ep)?.name || '');
  }
  const episodeFailAt = new Map();
  const episodeMapCache = new Map(); // seriesId → Promise<Map("s:e" → itemId)>
  function episodeMap(c, seriesId) {
    if (!episodeMapCache.has(seriesId)) {
      episodeMapCache.set(seriesId, getAllEpisodes(c, seriesId)
        .then((list) => new Map(list.map((e) => [`${e.ParentIndexNumber}:${e.IndexNumber}`, e.Id])))
        .catch((e) => { episodeMapCache.delete(seriesId); throw e; }));
    }
    return episodeMapCache.get(seriesId);
  }

  // ── Seerr：介面 ──────────────────────────────────────────
  // 小標籤用的 ▶。注意不要用 replace(/16/g) 從 16px 版本改尺寸：path 裡的「v16」也會被換掉，三角形變形（v0.1.0 開發時踩過）。
  const PLAY_SVG_SMALL = '<svg width="10" height="10" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 4v16l13-8z"/></svg>';
  const EXT_SVG = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M14 3h7v7M21 3l-9 9M19 14v6H4V5h6"/></svg>';
  const PLAY_MASK = `url("data:image/svg+xml,${encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M7 4v16l13-8z"/></svg>')}")`;

  function addStyle() {
    const el = document.createElement('style');
    el.textContent = `
      a.etlps-play{display:inline-flex!important;align-items:center;gap:8px!important}
      a.etlps-play>*{display:none!important}
      a.etlps-play::before{content:"";width:16px;height:16px;background:currentColor;-webkit-mask:${PLAY_MASK} center/16px 16px no-repeat;mask:${PLAY_MASK} center/16px 16px no-repeat;flex:none}
      a.etlps-play::after{content:"${L('play')}"}
      a.etlps-play.etlps-busy::before{-webkit-mask:none;mask:none;background:none;box-sizing:border-box;border:2px solid #6b7280;border-top-color:#fff;border-radius:50%;animation:etlps-spin .8s linear infinite}
      @keyframes etlps-spin{to{transform:rotate(360deg)}}
      @keyframes etlps-in{from{transform:translateX(400px);opacity:0}to{transform:translateX(0);opacity:1}}
      @keyframes etlps-outk{from{transform:translateX(0);opacity:1}to{transform:translateX(400px);opacity:0}}
      @keyframes etlps-pulse{0%,100%{opacity:1}50%{opacity:.6}}
      .etlps-playcard{position:fixed;bottom:30px;right:30px;z-index:999999;background:linear-gradient(135deg,#0296beff 0%,#008a51ff 100%);border-radius:12px;padding:20px 25px;color:#fff;box-shadow:0 10px 30px rgba(0,0,0,.3);display:flex;align-items:center;gap:15px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;animation:etlps-in .5s ease-out}
      .etlps-playcard.etlps-out{animation:etlps-outk .5s ease-in forwards}
      .etlps-playcard-ico{animation:etlps-pulse 1.5s ease-in-out infinite;flex-shrink:0}
      .etlps-pc-t{font-weight:600;font-size:16px}
      .etlps-pc-s{font-size:13px;opacity:.9}
      .etlps-menuitem{cursor:pointer;display:flex!important;align-items:center;gap:8px}
      .etlps-tag{display:inline-flex;align-items:center;gap:4px;height:20px;padding:0 8px;border-radius:9999px;background:#4f46e5;color:#fff;font-size:12px;line-height:20px;cursor:pointer;border:0;font-family:inherit;white-space:nowrap}
      .etlps-tag:hover{background:#6366f1}
      .etlps-tag .etlps-spin{width:10px;height:10px;box-sizing:border-box;border:1.5px solid rgba(255,255,255,.5);border-top-color:#fff;border-radius:50%;animation:etlps-spin .8s linear infinite}
      .etlps-thumb{position:relative}
      .etlps-ov{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;background:rgba(0,0,0,.35);border-radius:8px;opacity:0;transition:opacity .15s;cursor:pointer;z-index:1}
      @media (hover:hover){.etlps-thumb:hover .etlps-ov{opacity:1}}
      .etlps-ov span{width:52px;height:52px;box-sizing:border-box;border-radius:9999px;background:rgba(17,24,39,.85);border:2px solid #fff;display:flex;align-items:center;justify-content:center;color:#fff}
      .etlps-tip{position:fixed;z-index:2147483646;white-space:nowrap;background:#1f2937;border:1px solid #4b5563;border-radius:6px;padding:4px 10px;font-size:13px;line-height:20px;color:#e5e7eb;pointer-events:none;font-family:inherit}
      .etlps-tip small{color:#9ca3af;font-size:12px;margin-left:6px}
      .etlps-toasts{position:fixed;right:16px;bottom:16px;z-index:2147483647;display:flex;flex-direction:column;gap:10px;align-items:flex-end;font-family:inherit}
      .etlps-toast{width:360px;box-sizing:border-box;background:#1f2937;border:1px solid #6b7280;border-radius:8px;padding:12px 14px;display:flex;gap:10px;align-items:flex-start;box-shadow:0 10px 15px -3px rgba(0,0,0,.3);color:#e5e7eb;font-size:14px;line-height:20px}
      .etlps-toast .etlps-t{color:#fff}
      .etlps-toast .etlps-s{color:#9ca3af;font-size:13px;display:block}
      .etlps-toast .etlps-act{margin-top:8px;display:inline-flex;height:30px;padding:0 12px;align-items:center;border-radius:6px;background:#4f46e5;color:#fff;font-size:13px;border:0;cursor:pointer;font-family:inherit}
      .etlps-toast .etlps-x{margin-left:auto;color:#9ca3af;background:none;border:0;font-size:16px;line-height:20px;cursor:pointer;padding:0 2px;font-family:inherit}
      .etlps-toast svg{flex:none;margin-top:0}
    `;
    (document.head || document.documentElement).appendChild(el);
  }

  // 提示框
  const ICONS = {
    ok: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#22c55e" stroke-width="2.5"><circle cx="12" cy="12" r="10"/><path d="M7 12l3 3 7-7"/></svg>',
    warn: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#f59e0b" stroke-width="2.5"><path d="M12 3l10 18H2z"/><path d="M12 10v4M12 17v.5"/></svg>',
    err: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#ef4444" stroke-width="2.5"><circle cx="12" cy="12" r="10"/><path d="M15 9l-6 6M9 9l6 6"/></svg>',
  };
  function toast({ kind, title, sub, action, autoMs, closable }) {
    let box = document.querySelector('.etlps-toasts');
    if (!box) { box = document.createElement('div'); box.className = 'etlps-toasts'; document.body.appendChild(box); }
    // 同一種常駐提示只留一個，重按不會疊一堆。
    box.querySelectorAll(`.etlps-toast[data-kind="${kind}"]`).forEach((n) => n.remove());
    const t = document.createElement('div');
    t.className = 'etlps-toast'; t.dataset.kind = kind; t.setAttribute('role', 'status');
    t.innerHTML = ICONS[kind === 'auth' ? 'warn' : kind === 'local' || kind === 'fail' || kind === 'jferr' ? 'err' : 'ok'];
    const body = document.createElement('div');
    const b = document.createElement('span'); b.className = 'etlps-t'; b.textContent = title; body.appendChild(b);
    if (sub) { const s = document.createElement('span'); s.className = 'etlps-s'; s.textContent = sub; body.appendChild(s); }
    if (action) {
      const a = document.createElement('button'); a.className = 'etlps-act'; a.textContent = action.label;
      a.addEventListener('click', () => { t.remove(); action.run(); }); // 按下就完成了，提示框一起關（使用者定案）
      body.appendChild(a);
    }
    t.appendChild(body);
    if (closable) {
      const x = document.createElement('button'); x.className = 'etlps-x'; x.textContent = '✕'; x.title = L('close');
      x.addEventListener('click', () => t.remove()); t.appendChild(x);
    }
    box.appendChild(t);
    if (autoMs) setTimeout(() => t.remove(), autoMs);
    return t;
  }

  // 背景查 Jellyfin（逐集按鈕、頁首提示）失敗時：同一頁只跳一次提示，原因寫出來；不默默不出按鈕（v0.1.1 的問題）。
  const errors = [];
  let jfErrPath = null;
  function reportJfError(where, e) {
    const info = { where, kind: e.kind || 'error', status: e.status || null, msg: String(e.message || e).slice(0, 200), at: new Date().toISOString() };
    errors.push(info); if (errors.length > 10) errors.shift();
    log('查 Jellyfin 失敗', info);
    if (jfErrPath === location.pathname) return;
    jfErrPath = location.pathname;
    const sub = e.kind === 'timeout' ? L('timeout')
      : e.kind === 'http' ? L('httpErr', e.status)
      : L('netErr', info.msg);
    toast({ kind: 'jferr', title: L('epFail'), sub, closable: true });
  }

  // 播放成功提示：照 embyToLocalPlayer 的 playNotifiy()（漸層卡片、閃動的 ▶、右下滑入、3 秒後滑出），使用者要求同樣式。
  const PLAYCARD_MS = 3000;
  const PLAYCARD_ANIM_MS = 500;
  function playCard(title, sub) {
    document.querySelectorAll('.etlps-playcard').forEach((n) => n.remove());
    const n = document.createElement('div');
    n.className = 'etlps-playcard'; n.dataset.kind = 'ok'; n.setAttribute('role', 'status');
    n.innerHTML = '<svg width="40" height="40" viewBox="0 0 24 24" class="etlps-playcard-ico"><circle cx="12" cy="12" r="10" stroke="white" stroke-width="2" fill="none" opacity="0.3"/><path d="M9 8L17 12L9 16V8Z" fill="white"/></svg>';
    const box = document.createElement('div');
    const t = document.createElement('div'); t.className = 'etlps-pc-t'; t.textContent = title;
    const s = document.createElement('div'); s.className = 'etlps-pc-s'; s.textContent = sub;
    box.append(t, s); n.appendChild(box);
    document.body.appendChild(n);
    setTimeout(() => {
      n.classList.add('etlps-out');
      setTimeout(() => n.remove(), PLAYCARD_ANIM_MS);
    }, PLAYCARD_MS);
  }

  const epLabel = (s, e) => `S${String(s).padStart(2, '0')}E${String(e).padStart(2, '0')}`;

  // 播放：每次按下當場重抓頁面與資料，不用建立按鈕當下記住的值（04 號第 ⑦ 節）。
  async function play({ itemId, resolveItem, label, setBusy }) {
    const info = pageInfo();
    if (!info) return;
    setBusy(true);
    let media, creds, jellyfinUrl;
    try {
      media = await seerrMedia(info.type, info.tmdbId);
      ({ creds, jellyfinUrl } = pickCreds(media));
      const openJf = () => window.open(jellyfinUrl || (creds ? creds.base + '/web/' : '/'), '_blank', 'noopener');
      if (!creds || creds.invalid) {
        toast({ kind: 'auth', title: L('authTitle'), sub: L('authSub'), action: { label: L('openJf'), run: openJf }, closable: true });
        return;
      }
      const id = itemId || (resolveItem ? await resolveItem(creds, media) : media.jfId);
      if (!id) { toast({ kind: 'fail', title: L('notFound'), closable: true }); return; }
      const payload = await buildPayload(creds, id);
      try {
        const r = await gmRequest({ method: 'POST', url: LOCAL_SERVER_URL, body: payload, timeout: LOCAL_TIMEOUT_MS });
        if (r.status >= 400) throw Object.assign(new Error('HTTP ' + r.status), { kind: 'local' });
      } catch (e) {
        toast({ kind: 'local', title: L('localTitle'), sub: L('localSub'), closable: true });
        return;
      }
      // 標題與副標照 embyToLocalPlayer：標題＝影集名或片名，副標＝集名（我們加上 SxxExx、用 Seerr 的集名）或年份。
      const m = payload.extraData.mainEpInfo;
      const isEp = m.Type === 'Episode';
      const title = (isEp ? m.SeriesName : m.Name) || label || L('nowPlaying');
      const sub = isEp
        ? `${epLabel(m.ParentIndexNumber, m.IndexNumber)} ${await seerrEpisodeName(info.tmdbId, m.ParentIndexNumber, m.IndexNumber) || m.Name || ''}`.trim()
        : String(m.ProductionYear || '');
      playCard(title, sub);
    } catch (e) {
      if (e.kind === 'auth' && creds) {
        markInvalid(creds);
        toast({ kind: 'auth', title: L('authTitle'), sub: L('authSub'), action: { label: L('openJf'), run: () => window.open(jellyfinUrl || creds.base + '/web/', '_blank', 'noopener') }, closable: true });
      } else {
        log('播放失敗', e);
        toast({ kind: 'fail', title: L('playFail'), sub: e.kind === 'network' || e.kind === 'timeout' ? L('noJf') : String(e.message || e), closable: true });
      }
    } finally {
      setBusy(false);
    }
  }

  // 頁首分割按鈕：只在 React 的 <a> 上加 class，用 CSS 換外觀，不動它的子節點（22 號第 ⑥ 節）。
  function findHeaderAnchor(jfId) {
    return [...document.querySelectorAll('.media-actions a[href]')].find((a) => a.href.includes(jfId) && !/4k/i.test(a.textContent)) || null;
  }

  let tipEl = null, tipTimer = null, curAnchor = null;
  function hideTip() { clearTimeout(tipTimer); tipTimer = null; if (tipEl) { tipEl.remove(); tipEl = null; } }
  const nextUpCache = new Map();
  async function nextUpLabel(info) {
    const hit = nextUpCache.get(info.tmdbId);
    if (hit && Date.now() - hit.at < NEXTUP_CACHE_MS) return hit.p;
    const p = (async () => {
      const media = await seerrMedia(info.type, info.tmdbId);
      const { creds } = pickCreds(media);
      if (!creds || creds.invalid) return null;
      const ep = await getNextUp(creds, media.jfId);
      if (!ep) return null;
      const name = await seerrEpisodeName(info.tmdbId, ep.ParentIndexNumber, ep.IndexNumber);
      return { code: epLabel(ep.ParentIndexNumber, ep.IndexNumber), name: name || ep.Name || '' };
    })().catch((e) => { if (e.kind !== 'auth') reportJfError('nextUp', e); nextUpCache.delete(info.tmdbId); return null; });
    nextUpCache.set(info.tmdbId, { at: Date.now(), p });
    return p;
  }

  function wireHeader(a, info) {
    if (!a.classList.contains('etlps-play')) a.classList.add('etlps-play'); // React 重繪可能蓋掉 className，每次掃描補回
    if (a.dataset.etlpsWired === '1') return;
    a.dataset.etlpsWired = '1';
    a.dataset.etlpsHref = a.getAttribute('href');
    curAnchor = a;
    if (info.type === 'tv') {
      a.addEventListener('pointerenter', (e) => {
        if (e.pointerType !== 'mouse') return;
        hideTip();
        tipTimer = setTimeout(async () => {
          const cur = pageInfo();
          if (!cur || cur.type !== 'tv') return;
          const lab = await nextUpLabel(cur);
          if (!tipTimer || !lab || !a.isConnected) return;
          tipEl = document.createElement('div'); tipEl.className = 'etlps-tip';
          tipEl.textContent = lab.code;
          if (lab.name) { const s = document.createElement('small'); s.textContent = lab.name; tipEl.appendChild(s); }
          document.body.appendChild(tipEl);
          const r = a.getBoundingClientRect();
          tipEl.style.left = Math.round(r.left) + 'px';
          tipEl.style.top = Math.round(r.bottom + 6) + 'px';
        }, TOOLTIP_DELAY_MS);
      });
      a.addEventListener('pointerleave', hideTip);
    }
  }

  // 點擊攔在 document 捕獲階段：React 重建 <a> 時不用重綁。
  function onDocClick(e) {
    const a = e.target.closest && e.target.closest('a.etlps-play');
    if (!a || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault(); e.stopPropagation();
    hideTip();
    if (a.classList.contains('etlps-busy')) return;
    const info = pageInfo();
    if (!info) return;
    play({
      resolveItem: info.type === 'tv' ? async (c, media) => (await getNextUp(c, media.jfId))?.Id : null,
      setBusy: (b) => a.classList.toggle('etlps-busy', b),
    });
  }

  // 下拉選單打開時，把「開啟 Jellyfin」放第一項。
  function wireMenu(a) {
    const grp = a.parentElement;
    if (!grp) return;
    const toggle = a.nextElementSibling?.querySelector('button') || null;
    const items = [...grp.querySelectorAll('a,button')].filter((x) => x !== a && x !== toggle && !x.closest('.etlps-menuitem') && x.textContent.trim());
    const first = items.find((x) => x.parentElement && x.parentElement !== grp);
    if (!first) return;
    const menu = first.parentElement;
    if (menu.querySelector('.etlps-menuitem')) return;
    const it = document.createElement('div');
    it.className = first.className + ' etlps-menuitem';
    it.setAttribute('role', 'menuitem');
    it.innerHTML = EXT_SVG;
    it.appendChild(document.createTextNode(L('openJf')));
    it.addEventListener('click', (e) => {
      e.preventDefault(); e.stopPropagation();
      const href = a.dataset.etlpsHref || a.getAttribute('href');
      if (a.target === '_blank') window.open(href, '_blank', 'noopener'); else location.href = href;
    });
    menu.insertBefore(it, menu.firstChild);
  }

  // 逐集清單
  function seasonOf(panelBtn) {
    // 季名和「N 集可觀看」是分開的文字節點；英文介面串起來是「Season 12 Episodes」，所以只看第一個含數字的節點
    const w = document.createTreeWalker(panelBtn, NodeFilter.SHOW_TEXT);
    let m = null;
    for (let n = w.nextNode(); n && !m; n = w.nextNode()) m = n.data.match(/\d+/);
    return m ? Number(m[0]) : 0; // 特別篇沒有數字＝第 0 季
  }
  async function wireEpisodes(info) {
    const media = await seerrMedia(info.type, info.tmdbId).catch(() => null);
    if (!media?.jfId) return;
    const { creds } = pickCreds(media);
    if (!creds || creds.invalid) return; // 沒有登入資料就不知道 Jellyfin 有哪幾集，不放鈕
    // 失敗後 30 秒內不重試：每次 DOM 變動都會掃描，不擋的話連不上時會一直重送請求。
    if (Date.now() - (episodeFailAt.get(media.jfId) || 0) < EPISODE_RETRY_MS) return;
    let map;
    try { map = await episodeMap(creds, media.jfId); } catch (e) {
      episodeFailAt.set(media.jfId, Date.now());
      if (e.kind === 'auth') markInvalid(creds); else reportJfError('episodes', e);
      return;
    }
    if (pageInfo()?.tmdbId !== info.tmdbId) return;
    document.querySelectorAll('h3').forEach((h3) => {
      const m = h3.textContent.match(/^\s*(\d+)\s*-\s/);
      if (!m || h3.dataset.etlpsEp) return;
      // Seerr 3.5.1 的季清單是扁平的：[第 4 季 button][第 3 季 button]…[第 N 季 button][展開的 div]…，
      // 展開的內容緊接在自己那一季的 button 後面。所以往上找「前一個兄弟是 button」的祖先，那顆就是這一季。
      // 不能找「子元素裡有 button」的祖先：那會找到整個季清單、拿到第一顆（第 4 季）（v0.1.0 實機檢查抓到）。
      let btn = null;
      for (let p = h3.parentElement; p && !btn; p = p.parentElement) btn = p.previousElementSibling?.tagName === 'BUTTON' ? p.previousElementSibling : null;
      if (!btn) return;
      const season = seasonOf(btn), ep = Number(m[1]);
      h3.dataset.etlpsEp = `${season}:${ep}`;
      const itemId = map.get(`${season}:${ep}`);
      if (!itemId) return; // Jellyfin 沒有這一集：兩個按鈕都不放（區塊 3-2）
      const row = h3.parentElement?.parentElement?.parentElement;
      const doPlay = (busyTarget) => play({ itemId, setBusy: busyTarget });
      // 小標籤
      const wrap = h3.nextElementSibling;
      if (wrap) {
        const tag = document.createElement('button');
        tag.type = 'button'; tag.className = 'etlps-tag'; tag.innerHTML = PLAY_SVG_SMALL + '<span>' + L('play') + '</span>';
        tag.addEventListener('click', (e) => {
          e.preventDefault(); e.stopPropagation();
          if (tag.dataset.busy) return;
          doPlay((b) => {
            if (b) { tag.dataset.busy = '1'; tag.firstElementChild.replaceWith(Object.assign(document.createElement('span'), { className: 'etlps-spin' })); }
            else { delete tag.dataset.busy; const sp = tag.querySelector('.etlps-spin'); if (sp) sp.outerHTML = PLAY_SVG_SMALL; }
          });
        });
        wrap.appendChild(tag);
      }
      // 縮圖上的圓形 ▶（滑鼠移上去才出現）
      const thumb = row?.querySelector('.aspect-video');
      if (thumb && thumb.querySelector('img')) {
        thumb.classList.add('etlps-thumb');
        const ov = document.createElement('div');
        ov.className = 'etlps-ov';
        ov.innerHTML = '<span><svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg></span>';
        ov.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); wrap?.querySelector('.etlps-tag')?.click(); });
        thumb.appendChild(ov);
      }
    });
  }

  let scanTimer = null, lastScan = 0, lastPath = '';
  function scan() {
    lastScan = Date.now(); scanTimer = null;
    const info = pageInfo();
    if (location.pathname !== lastPath) { lastPath = location.pathname; hideTip(); }
    if (!info) return;
    seerrMedia(info.type, info.tmdbId).then((media) => {
      if (!media.jfId || pageInfo()?.tmdbId !== info.tmdbId) return;
      const a = findHeaderAnchor(media.jfId);
      if (a) { try { wireHeader(a, info); wireMenu(a); } catch (e) { log('頁首按鈕失敗', e); } }
      if (info.type === 'tv') wireEpisodes(info).catch((e) => log('逐集按鈕失敗', e));
    }).catch((e) => log('讀 Seerr 資料失敗', e));
  }
  function scheduleScan() {
    if (scanTimer) return; // 節流：已在倒數就不重設
    scanTimer = setTimeout(scan, Math.max(0, SCAN_THROTTLE_MS - (Date.now() - lastScan)));
  }

  function initSeerr() {
    addStyle();
    document.addEventListener('click', onDocClick, true);
    new MutationObserver(() => {
      // 下拉選單一打開就補「開啟 Jellyfin」，不等節流的掃描（否則會晚 0.4 秒才冒出來）。
      if (curAnchor && curAnchor.isConnected) { try { wireMenu(curAnchor); } catch (e) { log('選單失敗', e); } }
      scheduleScan();
    }).observe(document.body, { childList: true, subtree: true });
    scheduleScan();
  }

  function isSeerrPage() {
    return !!document.querySelector('#__next') || /seerr/i.test(document.title);
  }

  try {
    if (isSeerrPage()) initSeerr();
    else if (isJellyfinPage()) initJellyfin();
  } catch (e) { log('初始化失敗', e); }

  PAGE.__etlps = { version: VERSION, servers: () => Object.keys(loadServers()), errors: () => errors.slice() }; // 給除錯讀，不含權杖
})();
