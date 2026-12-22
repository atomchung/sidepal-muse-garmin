# Wrist Core

## 這是什麼

讓 Meta Muse 操作 Garmin 錶面的共用核心：Wrist/1 決策規則與 Muse 工具指令（Python）、錶端共用模組（Monkey C）、一個 Muse 排程投遞多個錶面的路由，以及規格文件。PacePal Wink、MuseWrist Jolly 與之後的錶面從這裡同步共用檔；造型、熱區、角色反應與中轉部署由各錶面維護。

## 給誰用

開發錶面的人與 agent。Muse 使用各錶面打包出的單檔工具，不直接讀這個 repo。

這裡沒有可以直接安裝的錶面，也沒有角色圖與中轉服務。Wink 與 Jolly 的錶面和中轉目前沒有公開，所以路由的建置與往返測試要有它們的程式碼才能跑；單元測試與控制器檢查可以單獨執行。非官方專案，與 Meta、Garmin 無關。

## 內容

| 路徑 | 內容 |
|---|---|
| `python/` | `wrist_core.py` 決策規則、`wrist_tools.py` Muse 工具指令、測試 |
| `watch/` | `WristController.mc`、`WristInteraction.mc`、`Sync.mc`、`tests/Delivery.mc` |
| `tools/check-controller.cjs` | 在 Garmin 執行環境外測控制器 |
| `assistant/` | 一個 Muse 排程投遞多個錶面的路由 |
| `docs/` | 接入新錶面（`new-face.md`）、角色表情規範（`expression-spec.md`）、工具指令（`tools.md`）、整合說明（`integration.md`） |

## 錶面怎麼同步

每個錶面有自己的同步腳本與 lock 檔：Wink 在 `tools/sync_core.py`、`tools/core.lock.json`，Jolly 在 `wrist/sync_core.py`、`wrist/core.lock.json`。核心提交後，在錶面執行：

```sh
python3 -B <同步腳本> --repo ../wrist-core --revision <commit>
```

再跑該錶面的驗收。不帶參數執行同步腳本只檢查副本有沒有漂移。

`watch/Sync.mc` 的服務網址是佔位 `https://wrist.invalid/v1/muse/watch/`。同步腳本在複製時換成該錶面的端點與設定鍵：Wink 換回自己的中轉網址，Jolly 改成 `Config.mc` 的 `BASE_URL`。

## 給 Muse 的工具

`python3 -B assistant/build.py private/assistant/WristTools.py ../pacepal-wink ../musewrist` 建出路由版工具，可以列任意幾款錶面，旁邊寫出填好校驗碼的 `Muse.txt`。`private/` 不進版本庫。指令見 [docs/tools.md](docs/tools.md)。

## 驗收

需要 Python 3.11 以上與 Node.js，不用安裝套件：

```sh
python3 -B -m unittest discover -s python
node tools/check-controller.cjs
```

路由要有兩款以上錶面的程式碼：

```sh
python3 -B assistant/sample_face.py ../pacepal-wink private/test/sample
python3 -B assistant/build.py private/test/WristTools.py ../pacepal-wink ../musewrist private/test/sample
python3 -B assistant/test.py private/test/WristTools.py ../pacepal-wink ../musewrist private/test/sample
```

## 授權

程式碼與文件採 [MIT](LICENSE)。
