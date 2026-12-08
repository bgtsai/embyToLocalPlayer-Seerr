[Switch to English](README.md)

# embyToLocalPlayer-Seerr

在 [Seerr](https://github.com/seerr-team/seerr)（Jellyseerr）的影片頁面直接按「▶ 播放」，用本機播放器播放 Jellyfin 裡的影片，效果跟在 Jellyfin 網頁裡按播放一樣。

這支腳本**只負責 Seerr 這一端**，真正開播放器、回傳觀看進度的是 [kjtsune/embyToLocalPlayer](https://github.com/kjtsune/embyToLocalPlayer) 的本機程式。請先把 embyToLocalPlayer 裝好、在 Jellyfin 網頁上能正常用本機播放器播放，再裝這支。

## 功能

![頁首：播放與開啟 Jellyfin](docs/img/zh-TW/header.png)


- **電影頁、影集頁頁首**：原本的「Play on Jellyfin」換成「▶ 播放」；「開啟 Jellyfin」移到旁邊箭頭打開的選單第一項（原本的「觀看預告片」還在）。
- **影集頁頁首的播放**：播 Jellyfin「接著看」的那一集；滑鼠停在按鈕上會顯示是哪一集（例如「S02E05 集名」，集名跟 Seerr 頁面一致）。全部看完時從第 1 季第 1 集開始。
- **介面語言**：跟著 Seerr 頁面的語言，中文 Seerr 顯示中文，其他語言一律顯示英文。
- **逐集清單**：每一集的日期旁邊有「▶ 播放」小標籤（觸控也點得到）；滑鼠移到縮圖上，縮圖中間會出現圓形 ▶。Jellyfin 裡沒有的集數不會出現按鈕。
![逐集清單：第 1 集 Jellyfin 有，有「▶ 播放」小標籤，滑鼠停在縮圖上出現圓形 ▶；第 2 集 Jellyfin 沒有，不出現按鈕](docs/img/zh-TW/episodes.png)

- **提示**：播放時右下角跳出跟 embyToLocalPlayer 同樣式的卡片（影集名＋集數集名，或片名＋年份）；Jellyfin 登入失效、本機程式沒開、連不到 Jellyfin 時也會告訴你原因。

![播放卡片](docs/img/zh-TW/playcard.png)

## 安裝

1. 瀏覽器裝 [Tampermonkey](https://www.tampermonkey.net/)。
2. 點這裡安裝腳本：[embyToLocalPlayer-Seerr.user.js](https://raw.githubusercontent.com/bgtsai/embyToLocalPlayer-Seerr/main/embyToLocalPlayer-Seerr.user.js)
3. **打開一次你的 Jellyfin 網頁並登入**。腳本會在 Jellyfin 頁面把登入資料存起來給 Seerr 用（Seerr 的網頁讀不到 Jellyfin 的登入狀態）。
4. 回到 Seerr 按「▶ 播放」。

> [!IMPORTANT]
> 腳本只在兩個埠上啟動：**5055**（Seerr 的預設埠）與 **8096 的 /web/**（Jellyfin 網頁的預設埠，存登入資料用）。如果你的 Seerr 或 Jellyfin 用網域或其他埠（例如 `https://seerr.example.com`），到 Tampermonkey → 這支腳本 →「設定」→「使用者包括（User includes）」加上你的網址（例如 `https://seerr.example.com/*`）。
>
> 埠號用 `@include` 正規表示式限定，因為瀏覽器的 `@match` 規則不支援埠號。

## 怎麼運作

1. 在 Jellyfin 網頁上：讀目前登入的權杖、使用者、裝置代號，存進 Tampermonkey 的儲存空間。
2. 在 Seerr 網頁上：用 Seerr 自己的 API 查這部影片在 Jellyfin 的代號（`jellyfinMediaId`），向 Jellyfin 取播放資料（直接用網頁的 fetch，Jellyfin 本身允許跨來源，所以不需要 Tampermonkey 的跨來源授權；不行時才改用 Tampermonkey 的請求），照 embyToLocalPlayer 腳本的格式送到本機程式（`http://127.0.0.1:58000/embyToLocalPlayer/`）。
3. 播完的進度由本機程式回報給 Jellyfin，跟在 Jellyfin 網頁裡播放一樣。

用的是你在 Jellyfin 登入的權杖，所以播放進度、已看標記會記在你的帳號下。**不使用 Jellyfin 的 API 金鑰**：實測 API 金鑰不屬於任何使用者，本機程式用它回報進度時，進度不會記到你的帳號。

## 常見狀況

| 看到的提示 | 原因與處理 |
|---|---|
| Jellyfin 登入已失效，請重新登入 | 還沒在這個瀏覽器開過 Jellyfin，或 Jellyfin 的登入失效了。按提示框裡的「開啟 Jellyfin」登入一次，再回 Seerr 按播放。 |
| 本機播放程式沒有回應 | embyToLocalPlayer 的本機程式沒開。 |
| 播放失敗（HTTP 404） | Seerr 記錄的 Jellyfin 代號已經不存在（例如影片在 Jellyfin 被刪除後重新加入）。在 Seerr 重新同步媒體庫。 |
| 播放失敗（連不到 Jellyfin 伺服器） | Jellyfin 沒開，或 Tampermonkey 詢問能不能連到 Jellyfin 時選了拒絕。 |
| 無法向 Jellyfin 取得集數 | 逐集按鈕與頁首提示要向 Jellyfin 查資料，這一步失敗了，提示會寫原因（逾時、HTTP 錯誤碼、連不到）。腳本會先直接連 Jellyfin（Jellyfin 預設允許跨來源，不需要任何授權），連不上才改用 Tampermonkey 的請求；常見原因是 Jellyfin 沒開，或 Seerr 記錄的 Jellyfin 網址跟你瀏覽器連得到的不同。 |
| 沒有出現「▶ 播放」 | Seerr 不在 5055 埠（見上面的「使用者包括」），或這部影片 Seerr 還沒對應到 Jellyfin（頁首沒有「Play on Jellyfin」時就不會有）。 |

## 測試

`tests/` 裡是端到端測試：假的 Seerr、Jellyfin 與本機程式，加上 Tampermonkey API 的替身。

```
pip install playwright && python3 -m playwright install chromium
python3 tests/run_tests.py            # 可加 --browser firefox
python3 tests/mutants.py              # 反證：把腳本逐條改壞，每條都要讓測試失敗
python3 tests/screenshots.py          # 重拍 README 截圖
```

## 授權

MIT。送給本機程式的資料格式參考 [kjtsune/embyToLocalPlayer](https://github.com/kjtsune/embyToLocalPlayer)（Apache-2.0）的腳本與本機程式；本 repo 沒有包含它的程式碼。
