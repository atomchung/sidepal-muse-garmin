# 多錶面往返測試

一個 Muse 用一份工具操作使用者的每款錶面。工具本身在 `python/wrist_faces.py` 與 `python/wrist_pack.py`，指令見 [工具指令](../docs/tools.md)；這裡只放測試。給 Muse 的安裝與每輪說明是 [SKILL.md](../SKILL.md)。

| 檔案 | 內容 |
|---|---|
| `test.py` | 啟動每款錶面的本機示範中轉，測加入、配對、自動判斷戴哪款、turn、問答、ack、hook、安靜時段與離線。第一款是工具內建的 Sidepal，第二款是用網址加入的 Jolly，第三款當成工具沒見過的新錶面從目錄加入 |
| `worker.mjs` | 參數是中轉的資料夾時，由 `test.py` 用它在本機執行該 Worker，不連網路 |
| `sample_face.py` | 用 Wink 的中轉產生測試用的新錶面：九個動作、沒有獨立表情 |

平常用 [`tools/check_faces.py`](../docs/interaction.md#改一次每款都換)，它會準備好中轉再執行這裡的測試。單獨執行約 20 秒：

```sh
python3 -B assistant/sample_face.py ../pacepal-wink private/test/sample
python3 -B assistant/test.py ../pacepal-wink ../musewrist/cloudflare private/test/sample
```

第三個參數可換成 `relay/build.py` 產生的資料夾，用裡面的第一款。
