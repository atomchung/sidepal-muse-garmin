# Wrist / 1　雙產品整合

這份說明金魚與 Jolly 的整合。加第三款以後的錶面看 [接入新錶面](new-face.md)。

共用維護範圍包含決策順序、發話與回覆、動作語意、表情映射、能力檢查及回歸測試。個性、記憶和發話時機交由 Muse。造型、動畫、觸控區與本機節奏由各錶面實作。兩個產品使用同一份 wrist_core.py 與 wrist_tools.py。

## 交付方式

將四個 Python 檔放在一起，使用 Python 3 在各專案根目錄執行。先由專案配置自己的 backend/wink_muse.py。套件不含任何客戶端、服務網址或配對資料。

```sh
python3 -B -m unittest discover -s wrist -p 'test_wrist_core.py'
python3 -B wrist/pack_tools.py backend/wink_muse.py WristTools.py
python3 WristTools.py catalog
echo '{"requestId":"demo-1","gesture":"tease","text":"你確定？","choices":["當然","等等"]}' | python3 WristTools.py preview ask
```

MuseWrist 開源專案在使用者設定自己的服務之後產生單產品工具，catalog.target 應為 Jolly。PacePal Wink 公開產品使用自己發行環境的 client，應為 Wink。出包前核對端點與 target。各自單產品入口都不需傳 --target。不要把自用雙端點包、個人部署網址、測試服務或配對檔放進公開版。來源授權由各專案發行前確認。

## 每輪決策

1. 先 observe。若狀態不明，停止寫入。process_results 優先於 wait 和 ready。以產品、配對與事件 ID 去重，處理後才 ack，再查一次。安靜期間也能處理結果，禁止主動發送。quiet 由宿主傳給 next_step 或在排程層判斷，observe 本身不知道使用者時區。
2. wait 保留未結束對話。ready 允許沉默，或選擇一次 act、say、ask。act 只表演，say 有文字，ask 加兩個不同選項。通用文字上限 20 字，選項各 3 字。原生工具另有較寬限制，跨產品內容採共同上限。
3. 寫入使用唯一 requestId，重試沿用同一份內容與 ID。收到 409 重新 observe。accepted 為收件，shown 為錶面畫出，hidden 為本次收起。只有實際選項算回答，逾期、收起和沒看到都不能推定情緒。
4. 使用者主動喚起與 Muse 主動發話分開處理。已有問題先找回原題，不能把抬腕、喚起或重新顯示算作選擇。錶端有意圖事件才可判定使用者主動喚起。不同步時不假裝已回答。

## 對話能力

Muse 自選沉默、表演、單句或二選一。共用的 wrist_core.dialogue 驗證文字、選項及可選的後續台詞。工具讀取角色的 display 設定。Wink 中轉使用同一函式檢查一般訊息與表演附帶的文字。Jolly 目前只在共用工具端套用這套驗證，獨立錶面與服務仍依各自版本運作。

當 catalog.display.replyDepth 為 1 且 observe.canBranch 為真，一般 ask 可選填 replies，不能與 duration 混用。例如 choices 為 ["游","躺平"]，replies 為 ["行，你游。我數。",null]。只有選游才顯示第二句。兩邊都不接話時省略 replies。兩邊都可回傳答案，只有選中的一邊有預寫台詞才帶 plannedReply。該欄位不表示已讀。

## 錶端訊息生命週期

watchface/source/WristController.mc 是 Wrist Core 的輸入分派，繼承 WristFace。兩款錶面共用配對、選擇鎖、收件入口與本機提問流程。錶面提供熱區、離線行為、角色台詞與回答動作。Jolly 用 wrist/sync_core.py 從同一提交同步 WristController.mc、WristInteraction.mc、Sync.mc 和兩個 Python 檔，只有 Sync.mc 套用服務及能力設定。共用檔更新後用兩款錶面測試驗收。

WristInteraction.mc 的 WristFace 管理本機回看、未答題及分支。錶面每幀呼叫 expireCue(毫秒計時器, Unix 秒) 和 showInbox(false)，以 hasMore() 決定是否畫入口。長按入口呼叫 showInbox(true)，畫完呼叫 markShown()。回看不佔用 inbox。Sync 收到新訊息及失去配對時清除 lastText。顯示時保留原始有效期，不受中轉收件後縮短的展示時窗影響。

## 表演規格

五種共用反應的意思與對應見 [角色表情規範](expression-spec.md)。

情緒由表情和動作呈現。共用語意只傳 gesture，不混用 action、expression 或 duration。也可直接用角色支援的原生欄位。金魚短動作可獨立搭配 12 種表情，持續表演須先確認 canPerform。Jolly 讀取活動目錄，表情與穿搭跟著活動走。只說話不換裝時省略動作。catalog.gestures 只列有映射且活動可用的項目。未支援就退回純文字或沉默，不送未知動作。

待兩端補足資產再評估加入聆聽、等待、回應。新增表演時更新該錶面 FACE 的 actions、gestures 和測試。兩端都需驗證 preview 不寫入、選項順序不變、缺資產不誤演。真錶需另測離線、收起再抬腕、長按不跳位及重送。

## 選項手勢與拍一拍

一般 ask 在 observe.canReact 為真時可以附 reactions，順序對應兩個 choices，各邊使用支援的 gesture 或 null，兩邊都空就省略。replies 與 reactions 各自協商。WristFace.selectedGesture() 在回答鎖定後才提供選中手勢，角色自行演出。舊客戶端不會取得反應陣列。

greeting_offer 只在 ready 且有未處理、仍有效的 greet 時提供 requestId。回應用普通 say、ask 或短 act，沿用該 ID，重試不換 ID。Wink 中轉在寫入時重驗 revision，重複請求沿用原收據。長按不喚醒雲端排程，時效受背景同步和下次 observe 影響。

## 回答傳輸與角色邊界

Wrist Core 收到一次有效選擇就鎖定答案，先存入本機佇列，立即交給角色演出。新答案遇到進行中的取件、招呼或失敗的顯示回執，優先使用該輪剩餘請求額度。額度用完或離線時保留到下一個可用的背景事件。兩次排程事件最少相隔 300 秒。切換錶面、手機斷線和系統排程都可能延長等待。驗收用 tests/Delivery.mc，兩款產品同步同一份。

回傳成功後移除同題的顯示回執。因此已回答的題目可能沒有顯示回報。replyTiming 僅在錶上保留最後一筆結案的點選秒數、服務端 answeredAt、手錶收到回應的秒數及 HTTP 狀態。舊佇列的點選秒數與未成功的 answeredAt 為空，裝置與伺服器時鐘可能有差異。沒有上傳點選時間。未確認的回答保留在 events。

Muse 需獨立執行 observe，處理 results 後才 ack。ready 允許發話，不代表已有排程。角色層只定義熱區、素材、動作和文案。雙選題可預先附 replies 或 reactions，按下立即呈現，避免等待下一輪網路。未收到伺服器確認前不可提示已送達。
