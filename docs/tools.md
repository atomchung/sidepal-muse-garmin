# Wrist 工具指令

Muse 用一個單檔工具 `WristTools.py` 操作使用者的所有錶面。中轉在 `/wrist_tools.py` 提供它，內建該中轉的錶面，其他錶面之後再加入，不用重裝工具。所有輸出都是 JSON。

所有錶面用同一套指令與規則。各錶面的字數、動作與功能寫在自己的 `FACE`，見 [接入新錶面](new-face.md)；使用者在錶上怎麼操作，見 [錶面上的互動](interaction.md)。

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
| `history`／`history <日期>` | 最近 60 則訊息與各自的結果；加日期（`2026-12-22`）時列到那一天為止 | 否 |
| `note` | 記下一件發生過的事，標準輸入 `{"text":"…"}`，最多 80 字。任何聊天室都能執行，不必先配對，見「今天的事」 | 否 |
| `results`／`get <ID>` | 待處理結果、單則狀態 | 否 |
| `ack <ID>` | 處理完一個結果後確認 | 否 |
| `settings`／`settings set` | 讀取或設定安靜時段 | 否 |
| `faces` | 列出已加入的錶面、有沒有配對、目前戴哪款（`active`），以及可以加入的錶面（`available`） | 否 |
| `pair <錶面>` | 從標準輸入讀六位配對碼。`available` 裡的錶面會先自動加入。新碼成功才取代舊配對 | 否 |
| `add <https 網址>` | 加入目錄裡沒有的錶面，例如自架的中轉。已有憑證時直接能用 | 否 |
| `use <錶面>` | 手動指定戴哪款，等它連線後恢復自動判斷，最多等 15 分鐘。平常不需要 | 否 |

`hook` 的事件前面加錶面名稱，例如 `wink:check_due`，有六種：新的結果、新的長按招呼、換了錶面（`on-<時間>`）、現在必須給的（`mood_due`、`message_due`、`reply_due`）、每 15 分鐘一次的查看（`check_due`），以及連線出了問題（`pairing_expired`、`relay:unreachable`）。結果、招呼、換錶面與連線問題只印一次；必須給的還沒給時每 5 分鐘再印一次，`check_due` 每 15 分鐘。招呼、必給與查看只看戴著的錶面，結果看所有錶面。

- 查看從 Muse 上次執行 `turn`、`skip` 或送出內容起算，時間記在配對憑證旁的 `looked`。喚醒後沒有執行就 15 分鐘後再印。
- 只有使用者的回答會立刻喚醒，過期的題目等下次查看處理。安靜時段先在本機判斷，不連中轉也不印，期間的回答等時段結束。
- 手錶超過 45 分鐘沒有取件，就當成沒戴或離線：查看、心情與說話都不喚醒，使用者的回答和招呼照舊。手錶再次取件後，下一次 `hook` 就恢復。
- 配對失效時印 `<錶面>:pairing_expired`，所有中轉連續 30 分鐘連不上時印 `relay:unreachable`。各印一次，恢復後再發生才會再印。`next` 寫明要告訴使用者什麼。
- 有 hook 時不需要另外的決策排程。

## 多款錶面

一款錶面是一份純資料：中轉網址、`ref`，以及它會什麼。工具從中轉的 `/face.json` 讀，存在 `~/.config/wrist-assistant/faces/`，每天重讀一次，所以錶面學會新動作時不用重裝工具。

- **戴著哪款**：只有顯示中的錶面會向自己的中轉取件。中轉在 `results` 回 `watchSeenAt`（最近一次取件的時間），工具每次讀取時選最新的那款。手錶約每 5 分鐘取件一次，換錶面後幾分鐘內就會跟上。依據是 FR570 47 mm 的實測，其他型號未驗。
- **換錶面時**：`hook` 印出 `<錶面>:on-<時間>`，15 分鐘內 `turn` 帶 `faceChanged`（`from`、`to`、`at`）。Muse 在每款上是同一個角色，接著原本的話題說。
- **剛配對時**：六位碼來自手錶，所以剛配對的錶面立刻當成戴著的那款。它第一次連線後恢復自動判斷，最多等 15 分鐘。
- **不會送錯**：換過錶面後，要先對新的錶面執行 `turn` 才能寫入，否則回 `Read this watch face first`。
- **共用**：安靜時段、歷史與行為紀錄。配對憑證各自獨立。社群版錶面共用一個中轉與資料庫，各有自己的路徑；金魚有自己的中轉。
- **可以加入的錶面**：提供工具的中轉在 `/faces.json` 列出其他官方錶面的名稱、顯示名稱與網址。網址帶路徑時代表共用中轉，工具再從它的 `/faces.json` 找到同一處的其他錶面。使用者說「配對水豚嚕嚕」加六位碼，Muse 執行 `pair lulu` 就完成。

## turn

| 欄位 | 內容 |
|---|---|
| `next`、`why` | `next` 為 `process_results`、`perform`、`speak`、`ready` 或 `wait`。`why` 為 `results_pending`、`mood_due`、`message_due`、`reply_due`、`ready`、`message_waiting`、`message_open`、`quiet_hours`、`state_unknown`、`face_unavailable`（讀不到中轉，和手錶有沒有連線無關）、`tool_error`（工具自己出錯） |
| `required` | 現在必須給的：`mood`、`message`、`reply` 或 null |
| `steps` | 這個狀態下該做的事，短句 |
| `active`、`faceChanged` | 戴著的錶面；剛換過時的前後兩款，否則為 null |
| `inbox` | 各錶面待處理的回答或過期，以錶面名稱分組。只有 `answer.label` 是使用者的選擇 |
| `unavailable`、`expired` | 這次讀不到的錶面；配對已失效的錶面。沒戴著的錶面有問題不影響戴著的那款 |
| `problems` | `unavailable` 裡每款錶面讀不到的原因：`error`，有的話加 `status` 與 `detail`。`network` 是連不出去或逾時，`http_403` 多半是執行環境擋住連線，`http_5xx` 與中轉回的錯誤碼是中轉的問題，`tool_error` 是工具的問題。遇到斷線或 5xx 時，每隔 1 秒重試，最多共試 4 次；逾時不重試。同一次執行裡已經試滿或逾時的中轉，之後的請求只試一次 |
| `history` | `next` 為 `speak` 或 `ready` 時才有。最近 60 則訊息，每則一行，見「歷史」 |
| `today` | `next` 不是 `wait` 時才有。今天與昨天 18:00 之後記下的事，每件一行，最多 12 件，見「今天的事」 |
| `greeting` | 使用者長按錶面後，可用來回應的 `requestId` |
| `quiet` | 安靜時段、時區、中轉時鐘的當地時間與是否生效 |
| `watch` | `busy`、`lastQuestion`、`secondsSinceAnswer`、`lastTickle`、`performance`、`lastMessage`（上一則訊息的時間、有沒有顯示過、是否還開著）、`look`（Muse 選的造型，沒選時為 `auto`）、`lastSeen`（使用者上次在錶上看到的場景，見[使用者上次看到的場景](#使用者上次看到的場景)）與 `shows`（這支錶現在會的表情、動作與說明、造型、字數與組數上限） |
| `can` | `replies`、`reactions`：手錶最近一次同步回報的能力 |
| `limits` | 這個錶面的文字與選項長度上限 |
| `options` | 可直接改寫的 JSON：`say`、`ask`、`act`，`mood` 與 `scenes`，能力許可時加 `ask_with_follow_up`。有獨立表情的錶面，`say`、`ask` 帶 `expression`。`next` 為 `perform` 或 `speak` 時只列能滿足 `required` 的項目 |
| `recent` | 所有錶面合併的最近 8 筆行為紀錄 |

## 每輪流程

1. 跑 `turn`。
2. 有結果時，按事件 ID 去重，在對話裡接話，再 `ack` 該 ID（工具自己找來源錶面），然後重跑 `turn`。
3. `next` 為 `perform` 時先給一個動作，再重跑 `turn`。做法見「必給的動作」。
4. `next` 為 `speak` 時送一則 `say` 或 `ask`。`next` 為 `wait` 就不寫入。安靜時段仍可處理結果。
5. `ready` 時可以沉默、`skip` 留下理由，或送一則：從 `options` 挑一個 JSON，替換所有 `<…>`，先 `preview`，再把完全相同的 JSON 交給同一個操作。含 `<…>` 的 JSON 會被拒絕。
6. 每則新互動用新的 `requestId`（1–80 個英數或 `_ : -`）。斷線或 5xx 時工具會自己用同一份內容重送，中轉只收一次；仍失敗再由你重試，沿用原 ID 與原內容。`accepted` 只代表中轉收件，`shown` 代表畫出，`hidden` 代表收起。

## 必給的動作

角色在安靜時段以外不能沒有動作，話被看過之後也不能一直不說話。這兩條由工具檢查，不靠說明文字：

| 什麼時候必給 | 給什麼才算 |
|---|---|
| 沒有心情，或心情在 25 分鐘內結束（`mood_due`）。hook 只在剩 10 分鐘時為它喚醒，其餘等查看時一起換 | `act` 送 `mood` 或 `scenes`，總長至少 5400 秒 |
| 沒有訊息在等著被看到（上一則已顯示、已過期，或從沒說過），而且距離上一則滿 1800 秒（`message_due`）；或使用者點了選項還沒接話（`reply_due`） | `say` 或 `ask` |

缺心情時，`skip` 與其他寫入都會被拒，錯誤碼為 `mood_due`。該說話時只拒絕 `skip`。兩者同時到期時先給心情。心情與訊息分開傳，題目還開著時照樣可送。待處理的結果排在必給的動作之前。安靜時段內沒有必給的動作，`say` 與 `ask` 會被拒（`quiet_hours`）。

說話的規則看中轉回報的 `lastMessage` 與 `lastAnsweredAt`。上一則還沒顯示時，`why` 是 `message_waiting`，可以留著或換掉。

## 替換

- 任何一則 `say` 或 `ask` 都會替換開著的訊息，`busy` 為真時照樣可送。使用者正在看的那一則等下次抬腕才換。
- 沒有文字的短動作不能替換開著的訊息，錯誤碼 `message_waiting`；這時 `options` 不列 `act`，改用 `mood` 或 `scenes`。
- 工具只用 `requestId` 去重。沒回答的題目可以用新的 ID 再問一次，文字相同也收。
- 每次呼叫都是獨立的程序，任何聊天室都能發問。發問的聊天室可以用 `get <ID>` 直接讀答案，別處先 `ack` 也讀得到。

## 歷史

每則一行：時間、文字、`[選項]`、結果。結果以這則訊息為準，有六種：`→ 選項`（點了）、`(seen)`（長按單句表示看到了）、`(shown, not tapped)`（顯示過沒點）、`(shown)`（顯示過，沒有選項）、`(not shown)`（沒有顯示過）、`(waiting)`（還在等第一次顯示）。顯示過但沒點，可以當成對話題不太感興趣的參考，同類累積幾次才算；沒有顯示過、沒有選項的都不算訊號。欄位 `key` 附說明，`older` 是沒列出的則數。

紀錄存在配對憑證旁的 `history.jsonl`，不設上限。每次讀取都向中轉補上最近一天的變化，因為手錶可能晚很久才回報顯示。重新配對或更新工具都保留。


## 今天的事

每個聊天室看不到彼此的對話，所以 Muse 在得知一件事的當下用 `note` 記一行，下一次 `turn` 就帶出來。時間由工具加上，日期依安靜時段的時區判斷，昨天的行前面標 `yesterday`。所有錶面共用一份，存在 `~/.config/wrist-assistant/facts.jsonl`，保留最近 200 件。沒有記到的事不算沒發生。

## 每輪的用量

`turn` 每 15 分鐘就可能執行一次，加進去的每個字一天要付約 60 次，所以固定帶的內容都有上限：歷史 60 則、今天的事 12 件。較早的歷史用 `history <日期>` 讀。connector 的回應可能有數萬字元，不放進每輪，讀過後只把結論記成一行。

## 能力等級

`FACE` 的 `expressions`、`actions`、`looks` 是這款錶面會的全部名稱，金魚的寫在 `python/wrist_core.py`。`since` 記下每個名稱從哪一級錶面開始支援，沒列的每一級都會。

- 手錶每次同步帶 `level`。中轉記住最後一次回報，不設期限；同步時沒帶就是 0 級。
- `turn` 的 `options` 與 `watch.shows` 只列這支錶會的項目。送出不支援的項目時，工具與中轉都拒絕，錯誤帶 `allowed` 清單。
- 錶面學會新名稱時，`LEVEL`、`since` 與 `watch/Sync.mc` 的 `level` 一起加一。

## 長按反應

`act` 的心情或多段表演可以附 `hold`：1 到 8 組 `{"action":…,"expression":…}`，名稱與心情相同。手錶先存下來，使用者每長按一次就當場演下一組，演完最後一組從頭開始，離線也能用。多段表演共用一組 `hold`。心情結束或沒附時，錶面用自己的七種反應。範本 JSON 帶兩組佔位，組數由 Muse 決定；不想指定就拿掉這個欄位。

## 造型

`act` 的心情與每一段 `stages` 可以多帶一個 `look`，一個名稱同時決定背景、魚色和配件：`day`、`night`、`pool`、`vinyl`。各造型的使用時機寫在 `wrist_core.LOOKS`，由 `options.mood.look` 交給 Muse。

- 預設不帶。手錶依自己的時鐘換造型，時段寫在 `wrist_core.LOOK_HOURS`。
- 造型和心情一起開始、一起結束，沒有另外的時長。短動作不能帶。
- 帶造型要指得出它回應的是哪句對話或哪個回答。範本 JSON 不含 `look`，避免每段心情都換。
- `watch.look` 只回報 Muse 自己選的造型。手錶自己換到哪裡，看 `watch.lastSeen`。

## 使用者上次看到的場景

有 `looks` 的錶面可以回報角色在哪個場景，讓 Muse 從使用者剛看到的畫面接話。這是選用能力：沒有 `looks` 或不回報的錶面沒有 `watch.lastSeen`，其他功能不變。

- 內容是 `look`（場景名稱）、`what`（畫面上看到什麼，取自該名稱說明的第一句）與 `minutesAgo`（使用者上次看到是幾分鐘前）。
- 錶面以 `shownLook()` 回答目前的場景。螢幕變暗時由核心記下名稱和時間，同一個場景 5 分鐘內只記一次，隨下一次例行取件的 `look` 與 `lookAt` 送出，不另外連線。所以 Muse 看到的場景會晚一次同步。
- 場景只能由時鐘、日曆、天氣或 Muse 決定。由心率、步數、睡眠或 Body Battery 決定的畫面回 `null`，不送出，也不換成別的名稱代替。
- 跟著天氣換的場景會讓 Muse 知道使用者那裡的天氣。隱私說明寫了不送天氣的錶面，這種場景回 `null`。
- 只回報場景，不回報動作。動作幾秒就換，送到時已經不是那個動作。
- 中轉只收該錶面 `looks` 裡的名稱。不認得的名稱或時間當成沒有回報，訊息照常送達。
- 它不說明使用者在做什麼，不能用來推測作息、睡眠或活動。

## 更多說明

say 與 ask 可選填 `more`，最多 90 字，用來放一個畫面裝不下的內容。錶面標出後面還有內容，使用者長按對話框展開，再長按翻頁，最多兩頁。單句看完最後一頁算「看到了」；題目看完回到時間畫面並留下 ⋯，從那裡回答。不能和 `duration`、`stages` 併用。展開本身不回報給助理。`options` 只列出欄位與字數，不指定使用時機。

## 看到了

使用者長按沒有選項的單句，代表看過了。錶面結束這次顯示時一併送出（`view` 帶 `read=1`），中轉在歷史標成 `read`，`history` 寫 `(seen)`。這不是回答也不是意見，不進 `results`，也不喚醒助理；要不要接著說由助理決定。

## 手錶產生的配對碼

錶面可以自己產生六位碼，存成 `ownCode`，`pair/poll` 會一起送出。中轉回 409 代表這組碼已被占用，錶面要換一組。沒有 `ownCode` 時由中轉發碼。

## 錯誤

失敗時以非零狀態結束，標準錯誤輸出一個 JSON：

| 欄位 | 內容 |
|---|---|
| `error` | 中轉的錯誤碼（例如 `message_waiting`、`question_frequency_limit`、`request_id_conflict`）；中轉沒給時為 `http_<狀態>`。本機錯誤為 `not_paired`（沒有任何錶面配對）、`invalid_input`、`invalid_input_json`、`network`、`unexpected` |
| `status` | HTTP 狀態 |
| `retryAfter` | 中轉要求等待的秒數 |
| `detail` | 本機檢查的訊息 |
| `allowed` | 這支錶支援的名稱，只在 `unsupported_*` 錯誤出現 |
| `next` | 下一步該做什麼 |

## 安靜時段

`settings set` 從標準輸入讀 `{"quiet":"23:00-07:00","timezone":"+08:00"}`。時區用 IANA 名稱或 `+08:00` 這類偏移；`{}` 清除。判斷用中轉回傳的時間。生效時 `turn` 回 `next: wait`、`why: quiet_hours`，不提供招呼，結果照常處理。所有錶面共用同一組。

## 行為紀錄

已配對時，工具在配對憑證旁的 `journal.jsonl` 記下每次送出（`requestId` 與內容摘要）、被拒（加 `error`）、`ack`、第一次看到的結果與 `skip` 的理由，每筆含時間與錶面，保留最近 2000 筆。紀錄寫入失敗不影響指令結果。這是產品行為紀錄；使用者的偏好與關係記憶留在 Muse 自己的記憶檔。

## 角色映射

五種共用反應的意思與各錶面對應見 [角色表情規範](expression-spec.md)。

通用寫法只傳 gesture。也可改用錶面支援的 action 與 expression，兩種寫法不混用。持續表演與多段表演隨時可送，手錶下次同步時取得。

## 建置與離線驗收

中轉用 `wrist_pack.assemble` 產生 `/wrist_tools.py`。也可以從執行中的中轉打包：

```sh
python3 -B python/wrist_pack.py private/WristTools.py https://中轉網址
```

以下應回 `sent: false`，不需配對：

```sh
echo '{"requestId":"check-1","gesture":"tease","text":"你確定？","choices":["當然","再想想"]}' |
  python3 private/WristTools.py preview ask
```

含真實網址的建置只供自用，不放進版本庫。
