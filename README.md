# keyence-studio-automation

用 Python 操作 KV STUDIO 和 VT STUDIO：讀程式、改階梯圖和 ST、轉換、匯出、比對，還有自動檢查人機畫面。兩套軟體都沒有公開的 API，這裡是直接送視窗訊息，像有人在按一樣，但是在一個看不到的桌面上做，不佔你的螢幕和滑鼠。原理見 [HOW_IT_WORKS.md](HOW_IT_WORKS.md)。

*Drive KEYENCE KV STUDIO and VT STUDIO from Python on a hidden Windows desktop: read and edit ladder/ST on a copy of the project, convert, export, diff, simulate without a PLC, and screenshot every HMI page in every lamp/press state. Coordinates are for KV STUDIO Ver.12G (Traditional Chinese) and VT STUDIO Ver.8G (Simplified Chinese). Not affiliated with KEYENCE.*

**非官方。** 跟 KEYENCE 沒有關係，裡面沒有 KEYENCE 的任何檔案。要自己有合法安裝的軟體。

## 能做什麼

| | 工具 | 做什麼 |
|---|---|---|
| KV STUDIO | `kvstudio/kvbatch.py` | **平常用這個。** 一次做好幾份：改 → 轉換 → 存檔 → 匯出 → 列出差在哪 → 存成新資料夾 |
| | `kvstudio/kvstudio.py` | 每個動作：迴路、ST、注釋、模組、功能塊、結構、變數、整個專案替換 |
| | `kvstudio/kvparse.py` | 匯出的 HTML → 「IF 條件 THEN 動作」文字，好搜尋、好比對、可以放 git |
| | `kvstudio/kvdiff.py` | 比兩版程式，不看行號 |
| | `kvstudio/nameclash.py` | 傳到 PLC 之前，查有沒有跟舊程式撞名 |
| | `kvstudio/ladder_sim.py`、`st_sim.py` | 直接跑匯出的文字，不用 PLC 就能重現問題 |
| VT STUDIO | `examples/check_panel.py` | **平常用這個。** 打開、校驗、每頁每種狀態擷圖、做成一頁前後對照 |
| | `vtstudio/vtstudio.py` | 上面的每一步單獨跑，還有切語言、多狀態燈、讀元件的屬性視窗 |
| | `vtstudio/imgdiff.py` | 比兩批擷圖 |

## 說明

- [KV STUDIO：怎麼改程式、遇過的問題](kvstudio/README.md)
- [VT STUDIO：檢查人機檔、遇過的問題](vtstudio/README.md)
- [不用 PLC 的模擬](kvstudio/SIMULATION.md)
- [電腦上沒問題，上機才會遇到的](ON_MACHINE.md)
- [原理：為什麼看不到也能操作](HOW_IT_WORKS.md)

## 開始用

Windows、Python 3（用 3.12 測過），不用裝其他套件。

先看它動。這個不需要 KEYENCE 的軟體，跑完看它擷的 `hidden_demo.png`：

```powershell
python -X utf8 examples/hidden_demo.py
```

改程式：

```powershell
python -X utf8 kvstudio/kvbatch.py D:\專案\MyPlc D:\專案\結果 v2=examples/edit_ladder.py
```

檢查人機檔：

```powershell
python -X utf8 examples/check_panel.py 舊.vfx 新.vfx D:\專案\比對
```

`-X utf8` 不能省，不然中文檔名會出錯。

## 測試

| | 要什麼 |
|---|---|
| `tests/test_sim.py`、`tests/test_tools.py` | 什麼都不用，幾秒鐘 |
| `tests/live_kv.py <專案>` | 真的開 KV STUDIO，把每個動作做一次再拆掉，確認專案沒有變 |
| `tests/live_vt.py <檔.vfx>` | 真的開 VT STUDIO，把每種檢查跑一次 |

換了版本、語言、螢幕大小，先跑後面兩個。

## 安全

會動到機台的東西，寧可少做：

- **只碰複本。** 開檔前先複製，原本的專案不會被寫到。結果要存到新資料夾，不會覆蓋。
- **不連 PLC。** 沒有做傳送、監視、線上編輯，請不要加。
- **不解密碼。** 有密碼保護的功能塊一律按取消。
- **改之前先核對。** `replace_rung` 要給原本的內容，對不上就停。
- **轉換沒有錯誤，不代表程式是對的。** 下載前要有人看過、在機台上照順序試。

## 座標

KV STUDIO 繁體中文 Ver.12G、VT STUDIO 簡體中文 Ver.8G、1920×1080、縮放 100%。其他版本、語言要自己重量：用 `hiddenwin.screenshot()` 擷一張，KV STUDIO 改 `kvstudio/layout.py`，VT STUDIO 改 `vtstudio/vtstudio.py` 最上面。

## 授權

[MIT](LICENSE)。只包含這裡的程式和說明；KV STUDIO 和 VT STUDIO 是 KEYENCE 的軟體，照它們自己的使用許可。
