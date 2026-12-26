"""改法的寫法：把一條迴路加上一個條件，再插入一條。

    python -X utf8 kvstudio/kvbatch.py D:\\專案\\MyPlc D:\\專案\\結果 v2=examples/edit_ladder.py

先把模組名稱和內容改成你的。舊的內容要跟現在一樣，不一樣會停下來，並印出現在的內容。
同一個模組從後面往前改，前面的行號才不會跑掉。
"""


def edit(kv):
    kv.open_module('Main')
    kv.insert_rung(5, ';這一條是用程式加的\nLD MR002\nOUT MR101')
    kv.replace_rung(1, 'LD MR000\nOUT MR100',
                       'LD MR000\nANB MR001\nOUT MR100')
