# 接入新錶面

新錶面只改自己的 repo：同步共用檔、寫一份 `FACE`、畫錶面、架自己的中轉。不用改 Wrist Core，也不用改路由。角色要會什麼、怎麼命名，依 [角色表情規範](expression-spec.md)。

## 1. 同步共用檔

比照 pacepal-wink 的 `tools/sync_core.py` 寫同步腳本與 lock 檔，不要手改副本。

| 來源 | 放到 |
|---|---|
| `python/wrist_core.py`、`python/wrist_tools.py` | `backend/` |
| `watch/Sync.mc`、`watch/WristController.mc`、`watch/WristInteraction.mc` | 錶面原始碼；`Sync.mc` 的佔位網址換成自己的中轉 |

## 2. 寫 FACE

放在 `backend/wink_muse.py`（檔名固定，路由從這裡讀），和 `BASE`、`HOME`、`REF` 並列。`HOME` 用自己的資料夾，例如 `~/.config/my-face`，不能和別的錶面相同。內容只能是資料，不能呼叫函式。可直接照抄的例子在 [`assistant/sample_face.py`](../assistant/sample_face.py)：九個動作、沒有獨立表情。

| 鍵 | 必填 | 內容 |
|---|---|---|
| `target` | 是 | 英文名稱，大寫開頭。路由用它的小寫當錶面名稱 |
| `ref` | 是 | 和 `REF` 相同，以 `-main` 結尾 |
| `moods` | 是 | 固定 `True`：錶面會保持一段心情，新訊息替換舊訊息 |
| `text`、`choice` | 是 | 一句話與一個選項的字數上限，至少 20 與 3，最多 32 與 12。以錶上放得下為準 |
| `actions` | 是 | 動作名稱與一句英文說明，Muse 靠說明挑動作。第一個是沒有指定時的預設動作 |
| `gestures` | 是 | `greet`、`tease`、`celebrate`、`relax`、`leave` 各對應一個不同的畫面，五個都要有 |
| `label` | 否 | 給使用者看的名稱，用在 Muse 的安裝訊息 |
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

沿用 pacepal-wink 的 `backend/`，它讀同一份 `FACE`。部署、資料庫、金鑰與配對都用自己的，不借用別款錶面的。

## 5. 驗收

在 wrist-core 執行，`../my-face` 換成自己的路徑：

```sh
python3 -B assistant/build.py private/test/WristTools.py ../pacepal-wink ../my-face
python3 -B assistant/test.py private/test/WristTools.py ../pacepal-wink ../my-face
```

建置會檢查 `FACE`、共用檔版本，以及名稱與資料夾有沒有重複。所有錶面要同步到同一個核心提交。通過後，錶面自己還要驗：每個動作的畫面、訊息與兩個選項、心情保持與暫停、離線後恢復。
