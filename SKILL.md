---
name: keyence-studio-automation
description: Use when working on a KEYENCE PLC or HMI project - KV STUDIO (.kpr, KV-8000, 階梯圖, ST, 功能塊, 變數表) or VT STUDIO (.vfx, VT5, 人機畫面, 觸控面板) - to read, change, compare, simulate or check it, before downloading to the machine, or when seeing 12143, COM Runtime Internal Error, 无法读取文件, 图像数据损坏, Internal Error, or panel numbers that are blank or belong to another variable.
---

# 操作 KV STUDIO 和 VT STUDIO

兩套軟體都沒有公開的 API。這個資料夾裡的工具在看不到的桌面上開**複本**來操作，不佔使用者的螢幕和滑鼠。工具都做好、測過了，**先用現成的，不要重寫，也不要用滑鼠去點使用者的視窗**。

下面的指令都在這個資料夾裡執行，`-X utf8` 不能省。

## 開始之前先弄清楚

1. **底是哪一版。** 從最後交出去的、或現場帶回來的那一版改。拿錯版本，轉換一樣沒有錯，但前面改好的會整批不見。不確定就問。
2. **有沒有人機，人機接幾台 PLC。** 決定最後要查什麼。
3. **使用者正開著哪些。** 開著的 KV STUDIO、VT STUDIO 不要碰，只關自己開的（記下處理序編號）。

## 要做什麼，用哪個

| 要做的事 | 用 | 先看 |
|---|---|---|
| 讀懂程式、找問題 | 匯出成文字（`KvStudio.export_text`），搜尋文字 | [kvstudio/README.md](kvstudio/README.md) |
| 重現問題、試改法 | `kvstudio/ladder_sim.py`、`st_sim.py` | [kvstudio/SIMULATION.md](kvstudio/SIMULATION.md) |
| 改 PLC 程式 | `kvstudio/kvbatch.py`，改法照 `examples/edit_ladder.py` 寫 | [kvstudio/README.md](kvstudio/README.md) |
| 比兩版程式 | `kvstudio/kvdiff.py` | |
| 看人機檔裡有什麼、改靜態文字 | `vtstudio/vfx.py` | [vtstudio/VFX_FORMAT.md](vtstudio/VFX_FORMAT.md) |
| 看人機畫面、切語言、多狀態燈 | `vtstudio/vtstudio.py` | [vtstudio/README.md](vtstudio/README.md) |
| **燒之前** | `examples/check_release.py` | 下一段 |

## 燒之前一定要跑

```powershell
python -X utf8 examples/check_release.py 結果資料夾 --plc 新專案 --old-plc 放舊版的資料夾 --panel 新.vfx --old-panel 舊.vfx
```

| 這台 | 給什麼 |
|---|---|
| PLC 和人機都有 | 全部都給，**只改了其中一個也一樣**。PLC 加過、刪過變數，人機就要重新匯入變數再一起燒 |
| 沒有人機 | `--plc`、`--old-plc` |
| 人機接兩台以上的 PLC | `--plc` 每台寫一次 |

最後會列「過／沒過／沒查」。**沒查的要告訴使用者**，不可以說成過了。這幾個工具查不到的（聯鎖方向、按住幾秒、每一種語言、多狀態燈），看 [vtstudio/README.md](vtstudio/README.md) 另外做。

## 不可以做的

| | 為什麼 |
|---|---|
| 傳送到 PLC、監視、線上編輯、連線模擬 | 會讓真的機台動。由使用者在機台旁邊做 |
| 解功能塊或專案的密碼 | 一律按取消，告訴使用者哪幾個看不到 |
| 寫到原本的專案、蓋掉交出去過的檔 | 每一版存成新資料夾，舊的要留著，出錯才能傳回去 |
| 在現有結構的中間或後面加成員 | 人機記的是號，後面全部移位。放新的結構，加在變數表最後 |
| 同時開三個以上的 STUDIO | 會漏畫面。最多兩個 |
| 只憑「轉換 0 錯誤」就說改好了 | 要看列出來的差異只有要改的那幾行，再用新的文字模擬一次 |

## 遇到問題

先照看到的現象查表，大部分都遇過：

- KV STUDIO 上的 → [kvstudio/README.md](kvstudio/README.md)
- VT STUDIO 上的、畫面怪怪的 → [vtstudio/README.md](vtstudio/README.md)
- 電腦上都正常，**傳不進去（12143）、機台上才跳錯、動作不對** → [ON_MACHINE.md](ON_MACHINE.md)
- 點不到、位置不對（換了版本、語言、螢幕） → 重量座標：`kvstudio/layout.py`、`vtstudio/vtstudio.py` 最上面，再跑 `tests/live_kv.py`、`tests/live_vt.py`

表裡沒有的：查出原因以後，把「現象、原因、做法」加進對應的那張表。工具有錯就改這裡的工具，先在 `tests/` 加一個會失敗的測試，不要在別的地方另外做一份。

**這個資料夾是公開的倉庫。** 寫進來的東西不可以有任何專案的變數、模組、IO 名稱、機台照片或密碼。推上去之前要先問使用者。
