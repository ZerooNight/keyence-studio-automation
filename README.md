# keyence-studio-automation

用 Python 操作 KV STUDIO 和 VT STUDIO：讀程式、改階梯圖和 ST、轉換、匯出、比對，還有自動檢查人機畫面。兩套軟體都沒有公開的 API，這裡是直接送視窗訊息，像有人在按一樣，但是在一個看不到的桌面上做，不佔你的螢幕和滑鼠。原理見 [HOW_IT_WORKS.md](HOW_IT_WORKS.md)。

*Drive KEYENCE KV STUDIO and VT STUDIO from Python on a hidden Windows desktop: read and edit ladder/ST on a copy of the project, convert, export, diff, simulate without a PLC, and screenshot every HMI page in every lamp/press state. Coordinates are for KV STUDIO Ver.12G (Traditional Chinese) and VT STUDIO Ver.8G (Simplified Chinese). Not affiliated with KEYENCE.*

**非官方。** 跟 KEYENCE 沒有關係，裡面沒有 KEYENCE 的任何檔案。要自己有合法安裝的軟體。

## 能做什麼

| | 工具 | 做什麼 |
|---|---|---|
| KV STUDIO | `kvstudio/kvstudio.py` | 改迴路、改 ST、加結構／變數／模組、轉換、存檔、匯出 HTML |
| | `kvstudio/kvparse.py` | 匯出的 HTML → 「IF 條件 THEN 動作」文字，好搜尋、好比對、可以放 git |
| | `kvstudio/kvdiff.py` | 比兩版程式，不看行號 |
| | `kvstudio/ladder_sim.py`、`st_sim.py` | 直接跑匯出的文字，不用 PLC 就能重現問題 |
| VT STUDIO | `vtstudio/vtstudio.py` | 打得開嗎、每頁燈滅／燈亮／按著都擷圖、讀元件的屬性視窗 |
| | `vtstudio/imgdiff.py` | 比兩批擷圖，確認只有改的那頁變 |

## 開始用

Windows、Python 3（用 3.12 測過），不用裝其他套件。

```powershell
python -X utf8 examples/hidden_demo.py
python -X utf8 tests/test_sim.py
python -X utf8 examples/edit_ladder.py D:\專案\MyPlc D:\專案\MyPlc_改好
python -X utf8 examples/check_panel.py 舊.vfx 新.vfx 比對資料夾
```

第一行是示範，不需要 KEYENCE 的軟體，跑完看它擷的 `hidden_demo.png`。

`-X utf8` 不能省，不然中文檔名會出錯。

## 安全

會動到機台的東西，寧可少做：

- **只碰複本。** 開檔前先複製，原本的專案不會被寫到。結果要存到新資料夾，不會覆蓋。
- **不連 PLC。** 沒有做傳送、監視、線上編輯，請不要加。
- **不解密碼。** 有密碼保護的功能塊一律按取消。
- **改之前先核對。** `replace_rung` 要給原本的內容，對不上就停。
- **轉換沒有錯誤，不代表程式是對的。** 下載前要有人看過、在機台上照順序試。

## 座標

KV STUDIO 繁體中文 Ver.12G、VT STUDIO 簡體中文 Ver.8G、1920×1080、縮放 100%。其他版本、語言要自己重量：用 `hiddenwin.screenshot()` 擷一張，改程式最上面的數字和按鈕文字。

做法和踩過的雷：[KV STUDIO](kvstudio/README.md)、[VT STUDIO](vtstudio/README.md)。

## 授權

[MIT](LICENSE)。只包含這裡的程式和說明；KV STUDIO 和 VT STUDIO 是 KEYENCE 的軟體，照它們自己的使用許可。
