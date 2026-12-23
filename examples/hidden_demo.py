"""看懂原理用的示範，不需要 KEYENCE 的軟體：在看不到的桌面打開 Windows 的「字元對應表」，點三個字、擷一張圖。

用法：python -X utf8 hidden_demo.py [圖檔.png]
執行時螢幕上什麼都不會出現，滑鼠也不會動。說明見 HOW_IT_WORKS.md
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'kvstudio'))
from hiddenwin import *

png = sys.argv[1] if len(sys.argv) > 1 else 'hidden_demo.png'
with HiddenApp(r'C:\Windows\System32\charmap.exe', '') as app:
    top = app.wait(10, lambda: next(iter(app.windows()), None))      # 等視窗出現
    app.wait(1)
    kids = children(top)
    print('視窗：', text(top), '｜裡面有', len(kids), '個控制項')
    find = lambda name: next(c for c in kids if cls(c).startswith(name))
    grid, pick, box = find('CharGrid'), find('Button'), find('RICHEDIT')      # 字元方格、「選取」、輸入框
    x0, y0 = rect(grid)[0] - rect(top)[0], rect(grid)[1] - rect(top)[1]
    for x in (30, 50, 70):
        app.click(top, x0 + x, y0 + 30)                 # 點方格裡的一個字（送滑鼠訊息）
        U.PostMessageW(pick, 0xF5, 0, 0)                # 按「選取」（BM_CLICK）
        app.idle()
    print('輸入框現在是：', text(box))                    # 讀回來，確認真的有按到
    screenshot(top, png, (0, 0, 490, 440))
    print('擷圖：', os.path.abspath(png))
