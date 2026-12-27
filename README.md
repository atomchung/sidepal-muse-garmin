# Sidepal

Let Meta Muse live on your Garmin watch face: it acts, talks and asks you things, and you answer with a long press. Unofficial, not affiliated with Meta or Garmin.

## 這是什麼

讓 Meta Muse 住進 Garmin 錶面上的金魚。牠會演出心情、說話、問問題，你在手錶上長按回答。非官方作品，與 Meta、Garmin 無關。

## 給誰用

戴著 Sidepal 錶面、也用 Muse 的人。

## 開始

1. 把手錶的錶面換成 Sidepal，長按金魚的泡泡，手錶會顯示 QR Code，10 分鐘內有效。
2. 用手機相機掃描，在打開的頁面按「複製並打開 Muse」，貼上並送出。若頁面提供多種安裝方式，先選下載端對端加密版。
3. 手機放在手錶附近，幾分鐘內金魚會說「配對好了！」。

不能掃描時，再長按一次手錶，把六位數字輸入 `paceandstaystrong.com/pair`。

Muse 第一次連 GitHub 和 Sidepal 時會各問一次，選「這個網站一律允許」。

## 自動更新

Muse 裝好的工具每天向這個公開 repo 檢查一次並更新自己（`git pull`，只接受往前的版本）。指令有變時，Muse 會重讀 `SKILL.md`。本機檔案被改過就不更新。

## 訊息怎麼加密

Muse 在送出前就把訊息加密，只有你的 Muse 和手錶解得開，我們的伺服器只負責轉送。加密的程式公開在這裡，可以自己檢查：

- `python/wrist_seal.py`：Muse 這一端。`scripts/sidepal.py` 裡執行的是同一份。
- `watch/Seal.mc`：手錶這一端。

伺服器仍看得到連線時間、金魚的表情和動作，以及你選了第幾個答案。手錶不會把心率、步數等健康資料傳給 Muse。見[隱私說明](https://paceandstaystrong.com/privacy.html#sidepal-privacy)。

## 內容

| 路徑 | 內容 |
|---|---|
| `SKILL.md` | 給 Muse 的安裝與使用說明 |
| `scripts/sidepal.py` | Muse 執行的工具，需要 Python 3.11 以上，不用安裝套件 |
| `python/wrist_seal.py`、`watch/Seal.mc` | 加密的程式 |

## 授權

保留所有權利。你可以下載來連接自己的 Muse 和手錶，也可以閱讀加密的程式，見 [LICENSE](LICENSE)。
