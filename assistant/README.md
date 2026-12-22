# 共用助理路由

## 這是什麼

把使用者有的每款錶面的客戶端打成一份 `WristTools.py`，讓同一個 Muse 排程投遞到使用者目前戴的錶面。`use <錶面>` 決定日常投遞目的地，`observe` 把所有錶面的回答合併到 `inbox`，寫入前必須先對同一份 JSON 執行 `preview`。

## 檔案

| 檔案 | 內容 |
|---|---|
| `router.py` | 指令 `faces`、`use`、`pair`、`catalog`、`preview`、`observe`、`turn`、`hook`、`results`、`get`、`ack` 與寫入指令。狀態存在 `~/.config/wrist-assistant` |
| `build.py` | 把本 repo 的 `python/` 核心、各錶面的客戶端與轉接層（`wrist/*_adapter.py`）和 `router.py` 打成單檔。名稱從客戶端的 `REF` 或 `FACE` 讀。任一錶面的 `wrist_core.py`、`wrist_tools.py` 副本和核心不同時拒絕建置 |
| `sample_face.py` | 用 Wink 的中轉產生第三款測試錶面：九個動作、沒有獨立表情 |
| `test.py` | 啟動每款錶面的本機示範中轉，輪流測切換、收件、ack、離線與配對保護 |
| `Muse.txt` | 給 Muse 的安裝與共同排程說明。錶面名稱、資料夾與最後一行的 SHA-256 由 `build.py` 填入 |

## 建置與測試

從本 repo 根目錄執行，Wink 位於 `../pacepal-wink`，Jolly 位於 `../musewrist`：

```sh
python3 -B assistant/build.py private/assistant/WristTools.py ../pacepal-wink ../musewrist
python3 -B assistant/test.py private/assistant/WristTools.py ../pacepal-wink ../musewrist
```

預設的 Jolly 客戶端指向佔位網址 `musewrist.invalid`。要連到私人服務，寫成 `../musewrist=<客戶端>`，客戶端用已設定的 `wink_muse.py` 或打包好的 `WristTools.py`。輸出含各錶面的服務位址，只放在被忽略的 `private/`。發給 Muse、停用舊排程或重新配對都需要使用者授權。
