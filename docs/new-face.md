# 接入新錶面

新錶面只改自己的 repo：同步共用檔、寫一份 `FACE`、畫錶面、架自己的中轉。不用改 Wrist Core，已經裝好工具的使用者也不用重裝。角色要會什麼、怎麼命名，依 [角色表情規範](expression-spec.md)。

## 1. 同步共用檔

比照 pacepal-wink 的 `tools/sync_core.py` 寫同步腳本與 lock 檔，不要手改副本。

| 來源 | 放到 |
|---|---|
| `python/wrist_core.py`、`wrist_tools.py`、`wrist_faces.py`、`wrist_pack.py` | `backend/` |
| `watch/Sync.mc`、`watch/WristController.mc`、`watch/WristInteraction.mc` | 錶面原始碼；`Sync.mc` 的佔位網址換成自己的中轉 |

## 2. 寫 FACE

放在 `backend/wink_muse.py`（檔名固定，中轉從這裡讀），和 `BASE`、`HOME`、`REF` 並列。`HOME` 用自己的資料夾，例如 `~/.config/my-face`，不能和別的錶面相同。內容只能是資料，不能呼叫函式。可直接照抄的例子在 [`assistant/sample_face.py`](../assistant/sample_face.py)：九個動作、沒有獨立表情。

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
| `button` | 否 | `True`：單句旁能畫一個按鈕 |
| `more` | 否 | `90`：能長按展開長文 |
| `hold` | 否 | 心情附帶的長按反應組數，最多 8 |
| `looks`、`lookHours` | 否 | 造型名稱與說明、依時間換造型的時段 |
| `since` | 否 | 名稱從哪一級錶面開始支援，見 [能力等級](tools.md#能力等級有心情的錶面) |

沒做的功能就不要列。工具不會提供給 Muse，中轉也會拒絕。

## 3. 錶面

- 繼承 `WristController`，只寫熱區、素材、動畫與台詞。
- 用 `item["action"]` 決定畫哪個動作。沒有列 `expressions` 時，訊息與心情都不帶 `expression`。
- `resolve(expression, action)` 在心情開始與換段時呼叫，錶面要保持那個動作到下一次呼叫。訊息顯示時暫停，結束後回到心情。
- 配對用手錶自己產生的六位碼，見 [手錶產生的配對碼](tools.md#手錶產生的配對碼)。

## 4. 中轉

每款錶面有自己的中轉、資料庫與金鑰，不借用別款錶面的。中轉讀同一份 `FACE`，並在 `/face.json` 公開給 Muse 的工具讀。用 [`relay/`](../relay) 的 Cloudflare Worker，不用自己寫：

```sh
python3 -B relay/build.py ../my-face private/my-face-relay
python3 -B relay/test.py ../my-face
```

第一行產生 `worker.mjs`、`face.mjs`、`schema.sql` 與 `wrangler.toml`。第二行把同一串請求送給 `backend/` 的 Python 中轉與這個 Worker，回應要完全相同。部署時在產生的資料夾執行：

1. `wrangler d1 create <名稱>-relay`，把得到的 `database_id` 填進 `wrangler.toml`。
2. `wrangler d1 execute <名稱>-relay --remote --file schema.sql`
3. `wrangler deploy`
4. `wrangler secret put PAIRING_SECRET`，輸入 32 字以上的隨機字串。換掉它，手錶就要重新配對。
5. 把網址填進錶面的 `Sync.mc`，重新建置。

改了 `FACE` 時重跑 `build.py` 再部署，`wrangler.toml` 會保留。Muse 的工具每天重讀一次，不用重裝。

## 5. 驗收

在 wrist-core 執行，`../my-face` 換成自己的路徑。它把你的錶面當成工具沒見過的新錶面，測加入、配對、自動切換與問答：

```sh
python3 -B assistant/test.py ../pacepal-wink ../musewrist ../my-face
```

第三個參數也可以是 `relay/build.py` 產生的資料夾，這時測的是要部署的 Worker。

通過後，錶面自己還要驗：每個動作的畫面、訊息與兩個選項、心情保持與暫停、離線後恢復。

## 6. 讓使用者能配對

中轉部署後，在 pacepal-wink 的 `backend/faces.json` 加一行並更新它的中轉：

```json
{"lulu": {"label": "水豚嚕嚕", "url": "https://中轉網址"}}
```

之後使用者只要裝錶面，再把六位碼告訴 Muse。沒列進去的錶面，由使用者給 Muse 網址執行 `add`。
