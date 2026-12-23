# 原理：為什麼看不到也能操作

一句話：**Windows 的程式不是在看滑鼠，是在等訊息。** 訊息從哪裡來它不管，視窗有沒有顯示在螢幕上它也不管。所以把程式開在一個看不到的桌面，用 Python 直接把「有人點了這裡」的訊息送給它，它就會照做；要看結果，就叫它把畫面畫到記憶體裡，再存成圖檔。

```mermaid
flowchart LR
    subgraph A["你的桌面：螢幕顯示的這一個"]
        M["滑鼠、鍵盤"] --> U["你正在用的程式"]
    end
    subgraph B["另一個桌面：沒有顯示"]
        K["KV STUDIO 開複本"]
    end
    P["Python"] -- "點這裡、打這個字" --> K
    K -- "視窗上的文字、畫面" --> P
```

想先看它動：`python -X utf8 examples/hidden_demo.py`。它在看不到的桌面打開 Windows 內建的「字元對應表」，點三個字、讀回結果、擷一張圖，不需要 KEYENCE 的軟體。

## 1. 看不到的桌面

Windows 可以同時有好幾個桌面，鎖定畫面和 UAC 的確認視窗就是另外的桌面。同一時間只有一個會顯示在螢幕上，滑鼠和鍵盤也只送給那一個。其他桌面上的程式照常執行，只是沒人看得到。

`HiddenApp` 做兩件事：

1. `CreateDesktopW` 建一個新桌面。
2. `CreateProcessW` 開程式時，在啟動資料裡寫明「開在這個桌面」。

程式從第一個視窗開始就在那邊，不會閃一下，也不會搶焦點。

| | 兩個桌面 |
|---|---|
| 螢幕、滑鼠、鍵盤、視窗清單 | 分開 |
| 檔案、登錄檔、**剪貼簿**、暫存資料夾 | **共用** |

共用的部分要自己避開，所以這裡從頭到尾不碰剪貼簿、給程式自己的 `TEMP`、只開專案的複本。

**為什麼不縮到最小就好？** 縮到最小的視窗只剩一條標題列的大小（實測 160×28），裡面點不到也擷不到，而且打開的瞬間還是會搶焦點。

## 2. 沒有滑鼠，怎麼按

真的滑鼠按下去，Windows 做的是把一則訊息放進那個程式的佇列，內容是「左鍵按下，位置 (120, 45)」。程式有一個迴圈，一直從佇列拿訊息出來處理。我們跳過滑鼠，自己把同樣的訊息放進去：

| 要做的事 | 送的訊息 |
|---|---|
| 點一下 | `WM_MOUSEMOVE`、`WM_LBUTTONDOWN`、`WM_LBUTTONUP` |
| 點兩下 | 上面三個，再加 `WM_LBUTTONDBLCLK`、`WM_LBUTTONUP` |
| 按方向鍵、Enter、Esc | `WM_KEYDOWN`、`WM_KEYUP` |
| 打字 | 一個字一則 `WM_CHAR` |
| 按按鈕 | `BM_CLICK`，不用算座標 |
| 讀、寫文字框 | `WM_GETTEXT`、`WM_SETTEXT` |
| 右鍵選單 | `WM_CONTEXTMENU` |
| 下拉選單 | `CB_SETCURSEL`，再送 `WM_COMMAND` 通知它「選項變了」 |

送法有兩種，差別很重要：

- **`PostMessage`**：放進佇列就走，不等。點擊和打字用這個。按鈕如果會跳出視窗，用等回應的送法會一直卡到那個視窗關掉。
- **`SendMessage`**：等對方處理完，拿到回傳值。讀文字用這個，而且用有時限的版本（`SendMessageTimeout`），對方當掉時才不會跟著卡死。

**pyautogui 這類工具不能用在這裡。** 它們是模擬真的滑鼠，只會送到螢幕上那個桌面，也就是會搶走你的滑鼠。在隱藏桌面呼叫 `SendInput`，實測直接被拒絕（錯誤碼 5）。

## 3. 怎麼知道要按哪裡

每個視窗、按鈕、文字框都有一個編號（handle），送訊息時就是寄給這個編號。找編號的方法，由可靠到不可靠：

1. **看文字和類別**：列出視窗裡所有控制項，找「類別是按鈕、文字是『替換塊』」的那一個。按鈕換位置也找得到。
2. **問控制項本身**：專案樹、下拉選單可以直接問「第一項是誰、下一項是誰、叫什麼名字」，不用看畫面。
3. **算座標**：選單和工具列是軟體自己畫的，沒有獨立編號，只能事先擷圖量好位置。版面要固定才會準，所以 KV STUDIO 開成最大化，VT STUDIO 固定成 1880×1060。

選單為什麼要用座標？標準的 Windows 選單每一項都有代號，送代號就能執行。這兩套的選單不是標準選單（實測 `GetMenu` 是空的），沒有代號可以送。

用座標點的時候，`click()` 會先找出那個位置最小的控制項，把座標換算成從它的左上角算起，再把訊息寄給它。真的滑鼠點下去時，這一步是 Windows 做的。

## 4. 怎麼知道它做完了

這是最容易出錯的地方。訊息放進佇列就回來，對方可能還沒開始做。三種等法：

- **等東西出現或消失**：等「轉換結果」視窗出現、等標題列的 `*` 不見。能用就用這個，比固定等幾秒快，也不會漏。
- **等它不忙**（`idle()`）：連續 0.3 秒幾乎沒有用 CPU，就當它處理完了。打很多字之後用這個。
- **讀回來對**：寫進文字框之後再讀一次，不一樣就停。

有一個陷阱：送一則空訊息，等它回應，不代表前面的都做完了。`SendMessage` 會插隊。實測連續打 6,000 個字再送空訊息，它回應時只處理了 62 個字。這個工具原本就是這樣寫的，打 3,500 字的 ST 會中途失敗，改用 `idle()` 才好。

## 5. 沒有顯示，怎麼截圖

一般的截圖是**抄螢幕**。隱藏桌面不在螢幕上，抄不到，實測直接失敗。

這裡改成**抄視窗**。Windows 替每個視窗各自保留一份畫面，再把它們疊起來變成你看到的螢幕。所以就算沒有顯示、或被別的視窗蓋住，那一份還是在。步驟：

1. 在記憶體裡開一張跟視窗一樣大的空白圖（`CreateCompatibleBitmap`）。
2. `PrintWindow` 把視窗的畫面畫到這張圖上。
3. `GetDIBits` 把圖的每一點讀成位元組。
4. 每點 4 個位元組，順序是藍、綠、紅、空，換成紅、綠、藍，壓縮後寫成 PNG。

`PrintWindow` 的旗標用 2，是給用顯示卡畫圖的程式用的，微軟的說明頁沒有寫。KV STUDIO 和 VT STUDIO 用 0 或 2，內容都一樣，只有標題列和邊框的畫法不同。

**剛開完不要馬上擷。** KV STUDIO 的視窗出現之後，過一下才會捲到上次的位置。太早擷，會拿到另一段程式，看起來像擷錯。

擷圖用來**看**和**比對**。要判斷做到哪裡了，用讀文字的，又快又準，不用辨識圖片。

## 6. Python 怎麼控制 Windows

Python 沒有連進 KV STUDIO，它做的事就是呼叫 Windows 本身的功能。Windows 的功能放在 DLL 檔裡（`user32.dll` 管視窗、`gdi32.dll` 管畫圖、`kernel32.dll` 管程序），Python 內建的 `ctypes` 可以直接呼叫它們，不用裝套件：

```python
import ctypes
user32 = ctypes.WinDLL('user32')
user32.PostMessageW(按鈕編號, 0xF5, 0, 0)      # 0xF5 = BM_CLICK
```

有三個地方要小心：

- **要先寫好參數型別。** `ctypes` 預設把回傳值當 32 位元整數。在 64 位元的 Python，編號和位址可能被切掉一半，有時候對、有時候當掉。`hiddenwin.py` 開頭那一長串 `argtypes`、`restype` 就是在做這件事。
- **列出視窗要給它一個函式。** `EnumDesktopWindows` 每找到一個視窗就回頭呼叫一次你的函式。`WINFUNCTYPE` 負責把 Python 函式包成 Windows 能呼叫的樣子。
- **兩個程式的記憶體是分開的。** 讀文字框時，Windows 會自動幫忙把文字搬過來。讀專案樹的名稱就不會，要自己來：在對方的記憶體借一小塊（`VirtualAllocEx`，8 KB），請它把名稱寫在那裡，再讀回來（`ReadProcessMemory`）。這兩套都是 32 位元的程式，資料的排法也要照 32 位元。

借的那 8 KB 只放問題和答案，不會改到 KV STUDIO 的程式或專案資料。

## 7. 全部串起來：換掉一條迴路

`replace_rung(12, 舊, 新)` 實際做的事：

1. 點「編輯 → 跳轉」，等「跳到指定行」視窗出現，寫入 `12`，按 OK，等它消失。
2. 點「編輯 → 編輯列表」，等視窗出現，讀出這一條現在的助記符。
3. **跟「舊」比。不一樣就按取消、停下來。** 一樣才寫入「新」，再讀回來確認。
4. 按「替換塊」，等視窗關掉。如果跳出別的視窗，就把上面的字記下來，停下來。

接著 `convert()` 點轉換，等「轉換結果」，讀出有沒有成功和每一條警告。最後匯出成文字，跟改之前比。

所以它不是「看著畫面猜」，每一步都有讀回來對。

## 做不到的事

- **組合鍵**：送 Ctrl 再送 A，程式會當成打了一個字母 a（實測）。程式是另外去查「Ctrl 現在有沒有按著」，查的是真的鍵盤。所以全部走選單。
- **用系統管理員身分開的程式**：Windows 不讓一般權限的程式送訊息過去。
- **換版本、語言、縮放比例**：座標會跑掉，要重量。
- **不靠訊息的程式**：例如很多遊戲，直接讀滑鼠的硬體訊號。

## 查證

標「實測」的是在 Windows 11、Python 3.12（64 位元）量的。

微軟文件寫，視窗訊息只能在同一個桌面的程式之間送。實測只要拿到編號，從別的桌面也送得到；真正隔開的是視窗清單和滑鼠鍵盤。這裡還是照文件做，讓執行緒先換到那個桌面（`SetThreadDesktop`），不依賴沒寫在文件上的行為。

- [Desktops](https://learn.microsoft.com/en-us/windows/win32/winstation/desktops)、[Window Stations](https://learn.microsoft.com/en-us/windows/win32/winstation/window-stations)
- [Messages and Message Queues](https://learn.microsoft.com/en-us/windows/win32/winmsg/about-messages-and-message-queues)
- [PostMessage](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-postmessagew)、[SendMessage](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendmessage)、[PrintWindow](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-printwindow)
- [Python ctypes](https://docs.python.org/3/library/ctypes.html)
