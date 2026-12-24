# 接入新錶面

新錶面只改自己的 repo：說明自己、寫一份 `FACE`、畫錶面，再把 `FACE` 放進共用中轉。不用改 Wrist Core，已經裝好工具的使用者也不用重裝。角色要會什麼、怎麼命名，依[角色表情規範](expression-spec.md)；在錶面上怎麼說話和回應，依[錶面上的互動](interaction.md)，這部分不用寫。

## 1. 同步共用檔

在錶面放一份 `tools/core.json`：

```json
{
  "name": "My Face",
  "endpoint": "BASE_URL",
  "install": "side",
  "languages": ["eng", "zht", "zhs"],
  "folders": {"source": "source", "resources": "resources", "tests": "tests"}
}
```

| 鍵 | 內容 |
|---|---|
| `name` | 給使用者看的名稱，出現在配對步驟 |
| `endpoint` | 以 `/v1/muse/watch/` 結尾的 https 網址，或一個 `(:background)` 常數的名稱。用常數時，把它放在不進 Git 的 `Config.mc`，值是 `https://中轉網址/<名稱>` |
| `install` | `store` 從手機的 Connect IQ 設定開始配對；`side` 是直接裝檔案的錶面，從 Muse 開始 |
| `languages` | 從 eng、zht、zhs、jpn、fre 選，前三個必備 |
| `folders` | 三個必備。加 `backend` 會放入 Muse 的工具，加 `relay` 會放入中轉，給自己部署的錶面用 |

再執行：

```sh
python3 -B tools/sync_face.py ../my-face
```

它放入錶端模組、固定文字、共用測試、工具，並寫下 `tools/core.lock.json`。這些檔案不要手改。錶面自己執行 `python3 -B tools/sync_core.py` 可以檢查有沒有被改過。`FACE` 或 `core.json` 改了要重新同步，`FACE` 不合規時會拒絕。

## 2. 寫 FACE

放在 `backend/wink_muse.py`（檔名固定），和 `REF` 並列。內容只能是資料。可直接照抄的例子在 [`assistant/sample_face.py`](../assistant/sample_face.py)：九個動作、沒有獨立表情。

| 鍵 | 必填 | 內容 |
|---|---|---|
| `target` | 是 | 英文名稱，大寫開頭。工具用它的小寫當錶面名稱，例如 `pair lulu` |
| `ref` | 是 | 和 `REF` 相同，以 `-main` 結尾 |
| `moods` | 是 | 固定 `True`：錶面會保持一段心情，新訊息替換舊訊息 |
| `text`、`choice` | 是 | 一句話與一個選項的字數上限，至少 20 與 3，最多 32 與 12。以錶上放得下為準 |
| `actions` | 是 | 動作名稱與一句英文說明，Muse 靠說明挑動作。第一個是沒有指定時的預設動作 |
| `gestures` | 是 | `greet`、`tease`、`celebrate`、`relax`、`leave` 各對應一個不同的畫面，五個都要有 |
| `label` | 否 | 給使用者看的名稱，例如「水豚嚕嚕」。省略時用 `target` |
| `expressions` | 否 | 表情與動作分開畫時才列，名稱從共用清單選。省略時 Muse 只指定動作 |
| `replies` | 否 | `True`：點選項後能立刻顯示預寫的接話 |
| `more` | 否 | `90`：能長按展開長文 |
| `hold` | 否 | 心情附帶的長按反應組數，最多 8 |
| `looks`、`lookHours` | 否 | 造型或場景的名稱與說明、依時間更換的時段。說明的第一句寫畫面上看到什麼，後面才寫何時選它。錶面覆寫 `shownLook()` 就能[回報目前場景](tools.md#使用者上次看到的場景) |
| `since` | 否 | 名稱從哪一級錶面開始支援，見 [能力等級](tools.md#能力等級) |

沒做的功能就不要列。工具不會提供給 Muse，中轉也會拒絕。

## 3. 錶面

- View 繼承 `WristController`，App 把 `onBackgroundData`、`onSettingsChanged` 交給它。要寫哪些方法見[錶面自己寫的部分](interaction.md#錶面自己寫的部分)。說話、配對與長按的規則不要另寫。
- 用 `item["action"]` 決定畫哪個動作。沒有列 `expressions` 時，訊息與心情都不帶 `expression`。
- `WristPlan` 子類別的 `resolve(expression, action)` 在心情開始與換段時呼叫，錶面要保持那個動作到下一次呼叫。
- 心情可以持續幾小時。走路、揮手這類特殊動作演一次就回到平時的姿勢，不要整段循環。
- `tests/Face.mc` 告訴共用測試怎麼開這款錶面、每個位置在哪裡：`newFace()` 與 `spot(name)`，名稱是 `:character`、`:header`、`:left`、`:right`、`:middle`、`:words` 和訊息本身。自己的測試檔名不能和原始碼相同。

## 4. 中轉

社群版錶面共用一個中轉、一個資料庫與一把金鑰。每款有自己的路徑 `https://中轉網址/<名稱>`，名稱是 `target` 的小寫。配對屬於單一錶面：配對碼、手錶與兩邊的憑證換到別款的路徑都無效。金魚是正式服務，留在自己的 Python 中轉。Jolly 可以放在這裡，也可以由使用者用同一個 Worker 自己部署。

部署檔在 `private/community/`，由 [`relay/`](../relay) 產生，不要手改：

```sh
python3 -B relay/build.py private/community ../my-face
python3 -B relay/test.py ../my-face
python3 -B relay/test.py private/test/sample
```

第一行加入或更新一款，其他款保留；`--remove <名稱>` 移除一款。後兩行把同一串請求送給 `backend/` 的 Python 中轉與這個 Worker，回應要完全相同，並確認兩款之間不互通。更新會影響所有共用的錶面，部署前要全部通過。

在 `private/community/` 執行 `wrangler deploy`。`FACE` 的改動由 Muse 的工具每天重讀，不用重裝。錶面的網址填 `https://中轉網址/<名稱>`，重新建置。

自己架一個時：

1. `wrangler d1 create community-relay`，把得到的 `database_id` 填進 `wrangler.toml`。
2. `wrangler d1 execute community-relay --remote --file schema.sql`
3. `wrangler deploy`
4. `wrangler secret put PAIRING_SECRET`，輸入 32 字以上的隨機字串。換掉它，所有共用的錶面都要重新配對。

## 5. 驗收

每次改動，不開模擬器：

```sh
FACE_LANG=zht node --expose-internals tools/face-runtime.cjs test
FACE_LANG=zht python3 -B tools/draw_face.py private/screens
```

`face-runtime.cjs` 認得圖檔、`jsonData`、`module`、裁切、先畫在暫存圖再放大的文字，以及錶面自己的點陣字型（放 `resources-round-454x454/` 或 `resources/`）。用到它還沒有的手錶功能時補在這裡，不要在錶面裡繞開。

第一行跑共用測試與自己的測試，並確認 `FACE` 列的每個動作與表情都真的畫得出來、暗屏時沒有計時器。第二行把共用的 20 個對話畫面和自己的 `tests/scenes.json` 畫成圖，中文與英文都要看過。

提交或上錶前，在 Connect IQ 模擬器跑同一批測試，`--compile` 只編譯：

```sh
SIGNING_KEY=<金鑰> python3 -B tools/watch_sim.py --device fr57047mm
```

和其他錶面一起檢查，在 wrist-core 執行。它用你的 `FACE` 啟動要部署的 Worker，測加入、配對、自動切換與問答：

```sh
python3 -B tools/check_faces.py --sync ../pacepal-wink ../musewrist ../my-face
```

這些都不能代替真錶。

## 6. 讓使用者能配對

使用者裝錶面，再把六位碼告訴 Muse。Muse 的工具從兩個地方知道有哪些錶面：金魚中轉的 `/faces.json`（pacepal-wink 的 `backend/faces.json`），以及共用中轉的 `/faces.json`。前者只要列出共用中轉上的任一款，工具就會找到同一個中轉上的其他款，所以加新錶面不用再改金魚：

```json
{"lulu": {"label": "水豚嚕嚕", "url": "https://中轉網址/lulu"}}
```

自架的中轉由使用者給 Muse `https://中轉網址/<名稱>`，執行 `add`。
