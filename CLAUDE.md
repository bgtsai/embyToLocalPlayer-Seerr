# embyToLocalPlayer-Seerr 工作守則

- 單一檔案 userscript：`embyToLocalPlayer-Seerr.user.js`，沒有打包步驟。改完 bump `@version`（major.minor.patch，01 第 ⑤ 條）。
- 改完一定跑：`python3 tests/run_tests.py`（Chromium、Firefox 各一次）與 `python3 tests/mutants.py`；新加的檢查要在 mutants.py 加一條改壞版。
- 測試坑：Playwright sync API 的 expose_function 回呼只在主執行緒呼叫 Playwright 時處理，測試裡等待一律 `pg.wait_for_timeout`，不能 `time.sleep`。
- 實機結構（Seerr 3.5.1，2026-12-08 量）：頁首「Play on Jellyfin」是 `.media-actions` 裡的分割按鈕，選單在 `a` 旁邊的 `span` 裡、打開才生成；季清單是扁平的兄弟節點 `[button 第4季][button 第3季]…[展開的 div]`，展開內容緊接在自己那一季的 button 後面。逐集列：`h3「N - 集名」`＋日期標籤 div＋`div.aspect-video > img`。
- 送給本機程式的欄位照 embyToLocalPlayer `data_parser.py parse_received_data_emby()` 實際讀的；Jellyfin 的 playbackUrl 不能含 `/emby/`；Authorization 值裡不能有「,」「=」。
- 定案（使用者）：只用 Jellyfin 頁面存下的登入權杖，失效時提示回 Jellyfin 重新登入；不用 API 金鑰（不記進度）、不存帳密。影集頁首播「接著看」，全部看完從 S01E01。
- 介面 mockup：claude.ai artifact「Seerr 本機播放 mockup」v2。
