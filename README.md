[切換中文](README.zh-TW.md)

# embyToLocalPlayer-Seerr

Press "▶ Play" on a [Seerr](https://github.com/seerr-team/seerr) (Jellyseerr) movie or series page and the video from your Jellyfin server opens in your local media player, exactly like pressing Play in the Jellyfin web UI.

This userscript **only handles the Seerr side**. Opening the player and reporting watch progress back to Jellyfin is done by the local helper program of [kjtsune/embyToLocalPlayer](https://github.com/kjtsune/embyToLocalPlayer). Install embyToLocalPlayer first and make sure local playback works from the Jellyfin web UI, then install this script.

The script's interface text is in Traditional Chinese.

## Features

![Header: Play and Open Jellyfin](docs/img/en/header.png)

- **Movie and series header**: the original "Play on Jellyfin" button becomes "▶ Play". "Open in Jellyfin" moves to the first item of the dropdown next to it; "Watch Trailer" is still there.
- **Series header Play**: plays Jellyfin's "Next Up" episode. Hovering over the button shows which one (for example "S02E05 <episode title>", using the same episode title Seerr shows). When everything has been watched, it starts from S01E01.
- **Interface language**: follows the Seerr page language. Chinese Seerr shows Chinese, anything else shows English.
- **Episode list**: every episode gets a small "▶ Play" tag next to its air date (works on touch screens), and a round ▶ appears over the thumbnail on mouse hover. Episodes that are not in Jellyfin get no buttons.

![Episode list: episode 1 is in Jellyfin, so it has the play tag and the round ▶ on hover; episode 2 is not in Jellyfin, so it has no buttons](docs/img/en/episodes.png)

- **Notifications**: a card in the same style as embyToLocalPlayer's own notification (series or movie title, plus episode or year). Expired Jellyfin login, the local program not running, or Jellyfin being unreachable are reported with the reason.

![Playback card](docs/img/en/playcard.png)

## Install

1. Install [Tampermonkey](https://www.tampermonkey.net/) in your browser.
2. Install the script: [embyToLocalPlayer-Seerr.user.js](https://raw.githubusercontent.com/bgtsai/embyToLocalPlayer-Seerr/main/embyToLocalPlayer-Seerr.user.js)
3. **Open your Jellyfin web UI once while logged in** and stay a few seconds. The script saves your login there for Seerr to use (a Seerr page cannot read Jellyfin's login).
4. Go back to Seerr and press "▶ Play".

> [!IMPORTANT]
> The script only runs on two ports: **5055** (Seerr's default) and **8096 `/web/`** (Jellyfin web's default, used to save the login). If your Seerr or Jellyfin uses a domain name or another port (for example `https://seerr.example.com`), add your address in Tampermonkey → this script → Settings → "User includes" (for example `https://seerr.example.com/*`).
>
> Ports are matched with `@include` regular expressions because browser `@match` patterns do not support port numbers.

## How it works

1. On the Jellyfin web UI: read the current login token, user and device ID, and save them in Tampermonkey's storage.
2. On Seerr: ask Seerr's own API for the item's Jellyfin ID (`jellyfinMediaId`), fetch playback info from Jellyfin, and send it to the local program (`http://127.0.0.1:58000/embyToLocalPlayer/`) in the same format the embyToLocalPlayer userscript uses. Jellyfin is called with a plain `fetch` (Jellyfin allows cross-origin requests, so no Tampermonkey permission prompt is needed); Tampermonkey's request is only a fallback.
3. The local program reports progress back to Jellyfin when playback ends, just like playing from the Jellyfin web UI.

Your own Jellyfin login token is used, so watch progress and played status go to your account. **Jellyfin API keys are not used**: tested, an API key belongs to no user, so progress reported with it is not recorded to your account.

## Troubleshooting

| Message | Cause and fix |
|---|---|
| Jellyfin login has expired, please log in again | You have not opened Jellyfin in this browser yet, or the login expired. Press "Open in Jellyfin" in the notification, log in, then press Play on Seerr again. |
| The local player program is not responding | The embyToLocalPlayer local program is not running. |
| Could not get episodes from Jellyfin | Looking up episodes or Next Up failed; the notification gives the reason (timeout, HTTP error, unreachable). Common causes: Jellyfin is down, or the Jellyfin address Seerr has is not reachable from your browser. |
| Playback failed (HTTP 404) | The Jellyfin ID Seerr has no longer exists (for example the item was removed and re-added in Jellyfin). Re-sync the library in Seerr. |
| No "▶ Play" button | Seerr is not on port 5055 (see "User includes" above), or Seerr has not matched this item to Jellyfin yet (no "Play on Jellyfin" in the header means no Play button either). |

## Tests

`tests/` contains end-to-end tests with fake Seerr, Jellyfin and local program servers, plus stand-ins for the Tampermonkey APIs.

```
pip install playwright && python3 -m playwright install chromium
python3 tests/run_tests.py            # add --browser firefox for Firefox
python3 tests/mutants.py              # mutation check: every deliberately broken copy must fail the tests
python3 tests/screenshots.py          # retake the README screenshots
```

## License

MIT. The data format sent to the local program follows the userscript and local program of [kjtsune/embyToLocalPlayer](https://github.com/kjtsune/embyToLocalPlayer) (Apache-2.0); no code from it is included in this repo.
