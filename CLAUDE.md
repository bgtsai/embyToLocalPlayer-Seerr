# embyToLocalPlayer-Seerr 工作守則

- 單一檔案 userscript：`embyToLocalPlayer-Seerr.user.js`，沒有打包步驟。改完 bump `@version`（major.minor.patch，01 第 ⑤ 條）。
- 改完一定跑：`python3 tests/run_tests.py`（Chromium、Firefox 各一次）與 `python3 tests/mutants.py`；新加的檢查要在 mutants.py 加一條改壞版。
- 測試坑：Playwright sync API 的 expose_function 回呼只在主執行緒呼叫 Playwright 時處理，測試裡等待一律 `pg.wait_for_timeout`，不能 `time.sleep`。
- 實機結構（Seerr 3.5.1，2026-12-08 量）：頁首「Play on Jellyfin」是 `.media-actions` 裡的分割按鈕，選單在 `a` 旁邊的 `span` 裡、打開才生成；季清單是扁平的兄弟節點 `[button 第4季][button 第3季]…[展開的 div]`，展開內容緊接在自己那一季的 button 後面。逐集列：`h3「N - 集名」`＋日期標籤 div＋`div.aspect-video > img`。
- 送給本機程式的欄位照 embyToLocalPlayer `data_parser.py parse_received_data_emby()` 實際讀的；Jellyfin 的 playbackUrl 不能含 `/emby/`；Authorization 值裡不能有「,」「=」。
- 定案（使用者）：只用 Jellyfin 頁面存下的登入權杖，失效時提示回 Jellyfin 重新登入；不用 API 金鑰（不記進度）、不存帳密。影集頁首播「接著看」，全部看完從 S01E01。
- 介面 mockup：claude.ai artifact「Seerr 本機播放 mockup」v2。
- 向 Jellyfin 的請求先用一般 fetch（Jellyfin 允許跨來源，實測），fetch 丟例外才退回 GM_xmlhttpRequest；Firefox 的 Tampermonkey 遇到 `@connect *` 不跳授權、直接擋（v0.1.2 實機）。本機程式 127.0.0.1:58000 用 GM（`@connect 127.0.0.1` 明寫，不跳詢問）。
- Jellyfin 頁面剛載入幾秒 `ApiClient._loggedIn` 為 false、`accessToken()` 回 null，存權杖要定時重試。
- embyToLocalPlayer 腳本會改寫 Jellyfin 頁面的 fetch：網址含 `/Playing/Stopped` 的請求直接丟掉（回 undefined）；在 Jellyfin 頁測 Sessions API 要用隱藏 iframe 的乾淨 fetch。
- Jellyfin API 金鑰不屬於任何使用者：用它走 `/Sessions/Playing(/Stopped)` 回報進度會回 204 但不記到使用者（2026-12-08 實測，含登入權杖對照組）。
- 播放成功提示照 embyToLocalPlayer `playNotifiy()` 樣式（使用者要求，標題粗體照抄）；錯誤類提示維持 Seerr 風格。
- 通則（啟動範圍、跨來源、測試盲區）見知識庫 33_Userscript開發通則。
- 狀態（2026-12-08）：v0.2.0 加中英文介面（跟 `<html lang>`，zh 以外一律英文）；v0.1.3 Chrome、Firefox 使用者實測可用，v0.2.0 尚未實機。待辦：無。實際播放後進度回寫 Jellyfin 尚未特別驗證。
- README 雙語（README.md 英文、README.zh-TW.md 中文）；截圖用 `python3 tests/screenshots.py` 重拍（假 Seerr 頁＋仿 Seerr 配色），中英各一套在 docs/img/zh-TW、docs/img/en，英文 README 的截圖要全英文。截圖不能出現任何真實劇名、集名、日期（使用者要求），季標題的可觀看集數要跟畫面上有按鈕的集數對得上。
- 季標題是「季名＋N 集可觀看」兩段文字串在一起，英文會成「Season 12 Episodes」，季數只讀第一個含數字的文字節點。
