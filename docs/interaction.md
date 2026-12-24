# 錶面上的互動

每款角色錶面都照這份規則說話和回應，程式只有一份：`watch/WristController.mc`、`WristInteraction.mc`、`WristText.mc` 與 `Sync.mc`。錶面只決定長相、動作、排版和觸控範圍。要改規則就改這裡，再同步到每一款，見[同步](#改一次每款都換)。

## 長按

| 長按 | 結果 | 測試 |
|---|---|---|
| 配對的泡泡 | 開始或繼續配對。按角色不會配對 | `sharedPairing` |
| 角色 | 角色立刻做一個動作，並通知 Muse 使用者打了招呼。有訊息等著時先打開訊息 | `sharedGreeting` |
| 沒有選項的一句話 | 代表看到了，不再出現。有更多內容時先翻頁 | `sharedLineIsRead`、`sharedPages` |
| 選項 | 回答。同一題只收一次。按在選項和題目的交界算選項；題目有更多內容時，先翻開內容 | `sharedQuestionTakesOneAnswer`、`sharedChoiceComesFirst` |
| 題目本身 | 先不回答，題目收到 ⋯ 後面，長按角色或時間可以找回 | `sharedQuestionWaits` |
| 心率、電量等數字 | 開啟 Garmin 的對應頁面。畫面上有訊息時不開 | 各款自己的測試 |
| 配對後的時間 | 沒有作用 | `sharedPairing` |

暗屏時長按沒有作用。選完答案後的演出不會被長按打斷；其他演出能不能打斷，由錶面的 `busy()` 決定。

## 訊息

- 一句話沒有選項。問題一定有兩個不同的選項，其他數量由工具和中轉拒絕。錶面萬一收到，只當成一句話，不畫按鈕。
- 一次只有一則訊息，新的換掉舊的。使用者正在看的那則先看完。
- 一句話顯示約 8 秒，結束後收到 ⋯ 後面。使用者打開三次又放掉之後就退場。
- 沒回答的題目在抬腕時最多自動出現兩次，之後收到 ⋯ 後面。
- 使用者打開後三秒內被暗屏切斷的不算打開過。打開後 45 秒內再抬腕，會接著顯示。
- 較長的內容（`more`）長按翻頁，頁碼在右下角。單句看完最後一頁算看到了；題目看完回到時間，從 ⋯ 回答。
- 「長按回應」「長按翻頁」用過三次後消失，兩週沒用再出現。
- 選完立刻演出 Muse 預先寫好的接話和反應，不顯示「已送出」。
- Muse 的心情在訊息出現時暫停，結束後恢復。

## 配對

1. 還沒配對時，泡泡說「嘿，長按配對 Muse」。長按後角色問「要和 Muse 配對嗎？」，選「好啊」或「晚點」。
2. 選「晚點」後泡泡消失，長按時間可以再開始。
3. 選「好啊」後先列出手機上要做的事，使用者準備好再長按產生六位碼。碼有效 10 分鐘。
4. 手錶每 5 分鐘連線一次。憑證到了之後，下一次抬腕說「配對好了！」。
5. 碼過期時泡泡直說，長按就換新的一組，不重問一次。剛過期的六分鐘內先不換，因為 Muse 可能已經用了這組碼，等下一次連線確認。

`tools/core.json` 的 `install` 決定第 3 步的內容：`store` 從手機的 Connect IQ 設定複製說明，`side` 從 Muse 開始。

## 離線與重送

- 回答先鎖定並存在手錶上，再等下一次背景連線送出。斷線、失敗或額度用完都會保留。
- 回答比取件和顯示回執優先。
- 同一個回答重送不會變成兩個。

測試在 `watch/tests/Delivery.mc`。

## 省電

手錶可能在省電狀態下顯示錶面，這時啟動計時器會讓錶面當掉。核心接管 `onShow`、`onHide`、`onEnterSleep`、`onExitSleep`，錶面只在 `awake()` 開始動、在 `asleep()` 停止所有計時器，而且一律用 `startTimer()` 啟動。手錶進入省電卻還沒通知的那一刻，它不會讓錶面當掉，恢復後會再呼叫 `awake()`。`neverMovesInTheDark` 對每款錶面測 40 次亮暗。

## 錶面自己寫的部分

| 方法 | 內容 | 沒寫時 |
|---|---|---|
| `zone(x,y)` | 這一點是 `:header`、`:character`、`:footerArea` 或 null | 不認得任何位置 |
| `hitChoice(x,y)` | 0 或 1 是選項，-2 是中間的角色，-1 是其他 | 無法回答 |
| `hitMore(x,y)`、`hitWords(x,y)` | 是不是按在訊息、按在小泡泡 | 否 |
| `metricAt(x,y)` | 這個數字對應的 Garmin 頁面 | 不開頁面 |
| `newPerformance()` | `WristPlan` 的子類別，把動作與表情名稱變成畫面。`resolve` 每秒會被呼叫，不能在裡面開始動作 | 不演心情 |
| `react(free)` | 長按角色時的動作 | 沒有動作 |
| `onChosen(index)`、`finishLine(x)` | 選完、看完時的演出。`finishLine` 要呼叫 `takeLine()` | 直接收起 |
| `onMoment(moment)` | 配對每一步的姿勢 | 不變 |
| `busy()` | 演出中，長按不能打斷 | 可以打斷 |
| `awake()`、`asleep()` | 開始動、停止所有計時器 | 沒有動畫 |
| `pageRows()` | 長文一頁幾行 | 6 |
| `shownLook()` | 角色目前的場景，`looks` 裡的名稱，見[使用者上次看到的場景](tools.md#使用者上次看到的場景) | `null`，不回報 |
| `resetReaction()`、`presentCue(item)` | 清掉上一個反應、取出訊息的表情與動作 | 不處理 |
| `footerPress()` | 底部自己的功能 | 沒有作用 |

只能寫這張表的方法。`initialize`、`onShow`、`applySettings`、`pairingHint` 可以加東西，但要呼叫核心的同名方法。其他同名方法會蓋掉核心的規則，編譯器不會提醒，由 `addsNoRuleOfItsOwn` 擋下。手錶的長按只能原樣交給 `press(x,y)`，由 `passesEveryHoldOn` 檢查。

在 `onUpdate` 先呼叫 `checkPower()`，亮屏時再呼叫 `updateSession(now,time)`，最後呼叫 `drewCue()`。要畫的內容由核心給：`words` 是小泡泡，`holdHint()` 是訊息上方的提示，`displayText()` 是訊息，`shownCode()` 是配對碼，`page`、`onLeaf()` 是長文。

## 改一次，每款都換

```sh
python3 -B tools/check_faces.py --sync ../pacepal-wink ../lulu ../musewrist
```

先提交核心，再執行這一行。錶面裡的副本被直接改過時，它什麼都不寫，並列出是哪些檔案。它把這個提交同步到每一款，用每款的每種語言跑全部測試，比對兩種中轉，再用同一份 Muse 工具操作三款。任何一款沒跟上版本、少跑測試或行為不同都會失敗。三款沒有一起給，就只有部分檢查，結束碼是 2。畫面、模擬器與真錶仍由各款自己驗收。
