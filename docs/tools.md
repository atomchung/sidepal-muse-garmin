# Wrist 工具指令

Muse 用一個單檔工具操作錶面：只用金魚時是 `WinkTools.py`，只用 Jolly 時是 Jolly 的 `WristTools.py`，兩者都用時是本 repo `assistant/` 建出的路由版 `WristTools.py`。三者的指令相同，路由版多了選錶面的指令。所有輸出都是 JSON。

本文件的「有心情的錶面」指 `FACE` 的 `moods` 為 `True` 的錶面：Wink 與之後的新錶面。Jolly 沒有持續心情，只有場景。各錶面的字數、動作與功能寫在自己的 `FACE`，見 [接入新錶面](new-face.md)。

## 指令

| 指令 | 用途 | 寫入手錶 |
|---|---|---|
| `catalog` | 離線列出 target、協定、指令、限制與角色能力 | 否 |
| `turn` | 每輪唯一要跑的讀取：下一步與原因、結果、手錶狀態、可用選項、最近紀錄 | 否 |
| `observe` | 舊版讀取，欄位比 turn 少 | 否 |
| `say`／`ask`／`act` | 一句話、二選一、表演；標準輸入傳 JSON | 是 |
| `preview <操作>` | 用同一份 JSON 在本機檢查，回 `sent: false` | 否 |
| `skip` | 刻意沉默，標準輸入 `{"reason":"…"}`，最多 200 字。必給的動作還沒給時拒絕 | 否 |
| `hook` | 給每 60 秒的 hook 執行：有新事件時印一行 `{"wake":[…]}`，沒有新事件或連不上時不輸出 | 否 |
| `history`／`history <日期>` | 只有有心情的錶面。最近 500 則訊息與各自的結果；加日期（`2026-12-22`）時列到那一天為止 | 否 |
| `results`／`get <ID>` | 待處理結果、單則狀態 | 否 |
| `ack <ID>` | 處理完一個結果後確認 | 否 |
| `settings`／`settings set` | 讀取或設定安靜時段 | 否 |
| `pair` | 從標準輸入讀六位配對碼 | 否 |

`hook` 的事件有四種：新的結果、新的長按招呼、現在必須給的（`mood_due`、`message_due`、`reply_due`、`scene_due`）、每 15 分鐘一次的查看（`check_due`，只有 Wink）。前兩種只印一次；必須給的還沒給時每 5 分鐘再印一次，`scene_due` 每 30 分鐘。

- 查看從 Muse 上次執行 `turn`、`skip` 或送出內容起算，時間記在配對憑證旁的 `looked`。喚醒後沒有執行就 15 分鐘後再印。
- 有心情的錶面只有使用者的回答會立刻喚醒，過期的題目等下次查看處理。安靜時段先在本機判斷，不連中轉也不印，期間的回答等時段結束。
- 有 hook 時不需要另外的決策排程。

路由版另有 `faces`（列出已配對錶面與 active）、`use <錶面>`（切換投遞目的地）、`pair <錶面>`（已有憑證時拒絕；手錶重新配對後用 `pair <錶面> replace`）。路由版的 `hook` 事件加上錶面名稱，招呼與必給的動作只看 active 錶面，以及 `--target <錶面>` 指定單次指令的錶面。日常發送不用 `--target`，只送到 active 錶面。

## turn

| 欄位 | 內容 |
|---|---|
| `next`、`why` | `next` 為 `process_results`、`perform`、`speak`、`ready` 或 `wait`。`why` 為 `results_pending`、`mood_due`、`scene_due`、`message_due`、`reply_due`、`ready`、`message_waiting`、`message_open`、`quiet_hours`、`state_unknown`；路由版另有 `face_unavailable` |
| `required` | 現在必須給的：`mood`、`message`、`reply`（有心情的錶面）、`scene`（Jolly）或 null |
| `steps` | 這個狀態下該做的事，短句 |
| `results` | 回答或過期。只有 `answer.label` 是使用者的選擇 |
| `history` | 有心情的錶面，`next` 為 `speak` 或 `ready` 時才有。最近 500 則訊息，每則一行，見「歷史」 |
| `greeting` | 使用者長按錶面後，可用來回應的 `requestId` |
| `quiet` | 安靜時段、時區、中轉時鐘的當地時間與是否生效 |
| `watch` | `busy`、`lastQuestion`、`secondsSinceAnswer`、`lastTickle`、`performance`；有心情的錶面另有 `lastMessage`（上一則訊息的時間、有沒有顯示過、是否還開著）、`look`（Muse 選的造型，沒選時為 `auto`）與 `shows`（這支錶現在會的表情、動作與說明、造型、字數與組數上限） |
| `can` | `replies`、`reactions`：手錶最近一次同步回報的能力 |
| `limits` | 這個錶面的文字與選項長度上限 |
| `options` | 可直接改寫的 JSON：`say`、`ask`、`act`，能力許可時加 `ask_with_follow_up`；有心情的錶面加 `mood` 與 `scenes`，Jolly 加 `scene`。有獨立表情的錶面，`say`、`ask` 帶 `expression`。`next` 為 `perform` 或 `speak` 時只列能滿足 `required` 的項目 |
| `recent` | 最近 8 筆行為紀錄 |

路由版的 `turn` 另有 `active`、`inbox`（各錶面的結果）與 `unavailable`；`recent` 合併所有錶面。

## 每輪流程

1. 跑 `turn`。
2. 有結果時，按錶面與事件 ID 去重，在對話裡接話，再 `ack` 該 ID（路由版加 `--target` 來源錶面），然後重跑 `turn`。
3. `next` 為 `perform` 時先給一個動作，再重跑 `turn`。做法見「必給的動作」。
4. `next` 為 `speak` 時送一則 `say` 或 `ask`。`next` 為 `wait` 就不寫入。安靜時段仍可處理結果。
5. `ready` 時可以沉默、`skip` 留下理由，或送一則：從 `options` 挑一個 JSON，替換所有 `<…>`，先 `preview`，再把完全相同的 JSON 交給同一個操作。含 `<…>` 的 JSON 會被拒絕。
6. 每則新互動用新的 `requestId`（1–80 個英數或 `_ : -`）。重試沿用原 ID、原錶面與原內容。`accepted` 只代表中轉收件，`shown` 代表畫出，`hidden` 代表收起。

## 必給的動作

角色在安靜時段以外不能沒有動作，有心情的錶面也不能在話被看過之後一直不說話。這兩條由工具檢查，不靠說明文字：

| 錶面 | 什麼時候必給 | 給什麼才算 |
|---|---|---|
| 有心情的錶面 | 沒有心情，或心情在 10 分鐘內結束 | `act` 送 `mood` 或 `scenes`，總長至少 1800 秒 |
| 有心情的錶面 | 沒有訊息在等著被看到（上一則已顯示、已過期，或從沒說過），而且距離上一則滿 1800 秒（`message_due`）；或使用者點了選項還沒接話（`reply_due`） | `say` 或 `ask` |
| Jolly | 4 小時沒有換場景（依行為紀錄），且沒有開著的訊息 | `act` 送 `action` 或 `gesture` |

缺心情或場景時，`skip` 與其他寫入都會被拒，錯誤碼為 `mood_due` 或 `scene_due`。該說話時只拒絕 `skip`。兩者同時到期時先給心情。心情與訊息分開傳，題目還開著時照樣可送。待處理的結果排在必給的動作之前。安靜時段內沒有必給的動作，有心情的錶面的 `say` 與 `ask` 會被拒（`quiet_hours`）。

說話的規則看中轉回報的 `lastMessage` 與 `lastAnsweredAt`。中轉沒回報時（Jolly），維持原行為：訊息開著就等它結束，也不催說話。上一則還沒顯示時，`why` 是 `message_waiting`，可以留著或換掉。

## 替換（有心情的錶面）

- 任何一則 `say` 或 `ask` 都會替換開著的訊息，`busy` 為真時照樣可送。使用者正在看的那一則等下次抬腕才換。
- 沒有文字的短動作不能替換開著的訊息，錯誤碼 `message_waiting`；這時 `options` 不列 `act`，改用 `mood` 或 `scenes`。
- 工具只用 `requestId` 去重。沒回答的題目可以用新的 ID 再問一次，文字相同也收。
- 每次呼叫都是獨立的程序，任何聊天室都能發問。發問的聊天室可以用 `get <ID>` 直接讀答案，別處先 `ack` 也讀得到。

## 歷史（有心情的錶面）

每則一行：時間、文字、`[選項]`、結果。結果以這則訊息為準，有五種：`→ 選項`（點了）、`(shown, not tapped)`（顯示過沒點）、`(shown)`（顯示過，沒有選項）、`(not shown)`（沒有顯示過）、`(waiting)`（還在等第一次顯示）。顯示過但沒點，可以當成對話題不太感興趣的參考，同類累積幾次才算；沒有顯示過、沒有選項的都不算訊號。欄位 `key` 附說明，`older` 是沒列出的則數。

紀錄存在配對憑證旁的 `history.jsonl`，不設上限。每次讀取都向中轉補上最近一天的變化，因為手錶可能晚很久才回報顯示。重新配對或更新工具都保留。


## 能力等級（有心情的錶面）

`FACE` 的 `expressions`、`actions`、`looks` 是這款錶面會的全部名稱，金魚的寫在 `python/wrist_core.py`。`since` 記下每個名稱從哪一級錶面開始支援，沒列的每一級都會。

- 手錶每次同步帶 `level`。中轉記住最後一次回報，不設期限；同步時沒帶就是 0 級。
- `turn` 的 `options` 與 `watch.shows` 只列這支錶會的項目。送出不支援的項目時，工具與中轉都拒絕，錯誤帶 `allowed` 清單。
- 錶面學會新名稱時，`LEVEL`、`since` 與 `watch/Sync.mc` 的 `level` 一起加一。

## 長按反應（有心情的錶面）

`act` 的心情或多段表演可以附 `hold`：1 到 8 組 `{"action":…,"expression":…}`，名稱與心情相同。手錶先存下來，使用者每長按一次就當場演下一組，演完最後一組從頭開始，離線也能用。多段表演共用一組 `hold`。心情結束或沒附時，錶面用自己的七種反應。範本 JSON 帶兩組佔位，組數由 Muse 決定；不想指定就拿掉這個欄位。

## 造型（有心情的錶面）

`act` 的心情與每一段 `stages` 可以多帶一個 `look`，一個名稱同時決定背景、魚色和配件：`day`、`night`、`pool`、`vinyl`。各造型的使用時機寫在 `wrist_core.LOOKS`，由 `options.mood.look` 交給 Muse。

- 預設不帶。手錶依自己的時鐘換造型，時段寫在 `wrist_core.LOOK_HOURS`。
- 造型和心情一起開始、一起結束，沒有另外的時長。短動作不能帶。
- 帶造型要指得出它回應的是哪句對話或哪個回答。範本 JSON 不含 `look`，避免每段心情都換。
- `watch.look` 只回報 Muse 自己選的造型。錶面若依本機健康資料改變畫面，不得回報，也不得併入這個欄位。

## 更多說明（有心情的錶面）

say 與 ask 可選填 `more`，最多 90 字，用來放一個畫面裝不下的內容。錶面在對話框右下角顯示 ⋯，使用者長按對話框展開，再長按翻頁，最多兩頁，之後回到時間畫面並留下 ⋯。長按 ⋯ 可以重看，題目也從那裡回答。不能和 `duration`、`stages` 併用。展開只發生在錶上，不回報給助理。`options` 只列出欄位與字數，不指定使用時機。

## 單句的按鈕（有心情的錶面）

`say` 可帶一個 `choices`，錶面在右側畫成一個按鈕，上限 5 字。寫使用者會接著說的話，例如 `Go on`。按下等同回答，出現在 `results`；`replies` 與 `reactions` 也可以各帶一項。不計入提問頻率。兩個真的不同的答案用 `ask`。0 級錶面不畫按鈕，錯誤碼 `unsupported_button`。

## 手錶產生的配對碼

錶面可以自己產生六位碼，存成 `ownCode`，`pair/poll` 會一起送出。中轉回 409 代表這組碼已被占用，錶面要換一組。沒有 `ownCode` 時由中轉發碼。

## 錯誤

失敗時以非零狀態結束，標準錯誤輸出一個 JSON：

| 欄位 | 內容 |
|---|---|
| `error` | 中轉的錯誤碼（例如 `message_waiting`、`question_frequency_limit`、`request_id_conflict`）；中轉沒給時為 `http_<狀態>`。本機錯誤為 `not_paired`、`invalid_input`、`invalid_input_json`、`network`、`unexpected` |
| `status` | HTTP 狀態 |
| `retryAfter` | 中轉要求等待的秒數 |
| `detail` | 本機檢查的訊息 |
| `allowed` | 這支錶支援的名稱，只在 `unsupported_*` 錯誤出現 |
| `next` | 下一步該做什麼 |

Jolly 的 Worker 目前只回 `request_rejected`，所以 `next` 依 HTTP 狀態給出。

## 安靜時段

`settings set` 從標準輸入讀 `{"quiet":"23:00-07:00","timezone":"+08:00"}`。時區用 IANA 名稱或 `+08:00` 這類偏移；`{}` 清除。判斷用中轉回傳的時間。生效時 `turn` 回 `next: wait`、`why: quiet_hours`，不提供招呼，結果照常處理。路由版的 `settings set` 寫入每個錶面。

## 行為紀錄

已配對時，工具在配對憑證旁的 `journal.jsonl` 記下每次送出（`requestId` 與內容摘要）、被拒（加 `error`）、`ack`、第一次看到的結果與 `skip` 的理由，每筆含時間與錶面，保留最近 2000 筆。紀錄寫入失敗不影響指令結果。這是產品行為紀錄；使用者的偏好與關係記憶留在 Muse 自己的記憶檔。

## 角色映射

五種共用反應的意思與各錶面對應見 [角色表情規範](expression-spec.md)。

通用寫法只傳 gesture。也可改用錶面支援的 action 與 expression，兩種寫法不混用。金魚隨時可送持續表演與多段表演，手錶下次同步時取得。

## 建置與離線驗收

- Wink：在 pacepal-wink 執行 `python3 -B backend/pack_tools.py backend/wink_muse.py <輸出>`。
- Jolly：在 musewrist 執行 `python3 -B wrist/pack_tools.py <客戶端> <輸出>`；配對說明由 `configure.py` 從 `Pair.template` 產生。
- 路由版：在本 repo 執行 `python3 -B assistant/build.py private/assistant/WristTools.py ../pacepal-wink ../musewrist`，列出要接的錶面。客戶端含真實網址時寫成 `../musewrist=<客戶端>`。輸出旁會寫出填好校驗碼的 `Muse.txt`，並印出校驗碼。

以下應回 `sent: false`，不需配對：

```sh
echo '{"requestId":"check-1","gesture":"tease","text":"你確定？","choices":["當然","再想想"]}' |
  python3 WristTools.py --target wink preview ask
```

含真實網址的建置只供自用，不放進版本庫。
