# Sidepal

Let Meta Muse live on your Garmin watch face: it acts, talks and asks you things, and you answer with a long press. Unofficial, not affiliated with Meta or Garmin.

## 這是什麼

讓 Meta Muse 住進 Garmin 錶面。它會用角色演出心情、說話、問問題，你在手錶上長按回答。第一款錶面是金魚，還在私人 Beta，尚未在 Connect IQ 商店公開。非官方專案，與 Meta、Garmin 無關。

## 給誰用

- **戴錶的人**：把下面的開始訊息貼給你的 Muse，它會照 [SKILL.md](SKILL.md) 安裝，再問你手錶上的六位配對碼。
- **做錶面的人**：從 [接入新錶面](docs/new-face.md) 開始。

## 開始

1. 把手錶的錶面換成 Sidepal。
2. 在手機的 Connect IQ App 進入「我的裝置」>「錶面」> Sidepal for Muse >「設定」，複製第 1 欄貼給 Muse。內容就是這段，錶面設成哪種語言就是哪種語言：

```text
請用 Git 下載 Sidepal，照裡面的 SKILL.md 和我的 Garmin 手錶配對，並設定排程，讓你能在手錶上跟我說話。需要手錶上的六位數字時再問我。 https://github.com/atomchung/sidepal-muse-garmin
```

3. Muse 問六位數字時，在手錶上長按金魚的泡泡。第一次先選「好啊」，再長按步驟卡片，數字就會出現，10 分鐘內有效。把數字告訴 Muse，手機放在手錶附近。

Muse 第一次連 GitHub 和 Sidepal 的中轉服務時會各問一次，選「這個網站一律允許」。訊息經過中轉服務傳到手錶，錶面不會把心率、步數等健康資料傳給 Muse。

## 內容

| 路徑 | 內容 |
|---|---|
| `SKILL.md` | 給 Muse 的安裝與每輪說明 |
| `scripts/sidepal.py` | Muse 執行的單檔工具，由 `python/` 打包產生，不要手改 |
| `python/` | `wrist_core.py` 決策規則、`wrist_tools.py` 單款錶面的指令、`wrist_faces.py` 多款錶面與自動切換、`wrist_pack.py` 打包成單檔、測試 |
| `watch/` | `WristController.mc`、`WristInteraction.mc`、`Sync.mc`、`tests/Delivery.mc` |
| `tools/check-controller.cjs` | 在 Garmin 執行環境外測控制器 |
| `relay/` | 新錶面共用的 Cloudflare Worker 中轉、產生設定的 `build.py`、與 Python 中轉逐一比對的 `test.py` |
| `assistant/` | 三款錶面一起的往返測試與範例錶面 |
| `docs/` | 接入新錶面（`new-face.md`）、角色表情規範（`expression-spec.md`）、工具指令（`tools.md`）、整合說明（`integration.md`） |

## 錶面怎麼同步

每個錶面有自己的同步腳本與 lock 檔：Wink 在 `tools/sync_core.py`、`tools/core.lock.json`，Jolly 在 `wrist/sync_core.py`、`wrist/core.lock.json`。核心提交後，在錶面執行：

```sh
python3 -B <同步腳本> --repo ../wrist-core --revision <commit>
```

再跑該錶面的驗收。不帶參數執行同步腳本只檢查副本有沒有漂移。

`watch/Sync.mc` 的服務網址是佔位 `https://wrist.invalid/v1/muse/watch/`。同步腳本在複製時換成該錶面的端點與設定鍵：Wink 換回自己的中轉網址，Jolly 改成 `Config.mc` 的 `BASE_URL`。

## 給 Muse 的工具

`scripts/sidepal.py` 一份就能操作使用者的每款錶面，並自己判斷目前戴哪款。它內建金魚，其他錶面從中轉讀取。指令見 [docs/tools.md](docs/tools.md)。改了 `python/` 或金魚的能力後重新產生：

```sh
python3 -B python/wrist_pack.py scripts/sidepal.py https://sidepal.paceandstaystrong.com
```

這裡沒有錶面原始碼與角色圖，所以多錶面往返測試要有錶面的程式碼才能跑；單元測試與控制器檢查可以單獨執行。

## 驗收

需要 Python 3.11 以上與 Node.js，不用安裝套件：

```sh
python3 -B -m unittest discover -s python
node tools/check-controller.cjs
```

多錶面往返測試要有兩款以上錶面的程式碼，見 [assistant/README.md](assistant/README.md)：

```sh
python3 -B assistant/sample_face.py ../pacepal-wink private/test/sample
python3 -B assistant/test.py ../pacepal-wink ../musewrist private/test/sample
```

## 授權

程式碼與文件採 [MIT](LICENSE)。錶面與角色圖不在本 repo，也不在授權範圍內。
