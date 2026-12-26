"""KV STUDIO 的選單和按鈕在哪裡。**換版本、語言、螢幕大小，只要改這個檔。**

這裡是 Ver.12G 繁體中文、1920×1080、縮放 100% 量的，視窗最大化。
怎麼重量：用 hiddenwin.screenshot() 把主視窗和選單各擷一張，用小畫家看座標。
改完跑 tests/live_kv.py，每個動作都會真的做一次。
"""
EXE = r'C:\Program Files (x86)\KEYENCE\KVS12G\KVS11\KVS\Kvs.exe'

# 主視窗（從左上角算）
MENU_Y = 43
FILE, EDIT, CONVERT = 36, 89, 330           # 主選單的 x
SAVE = 77, 69                               # 工具列的磁片
BLANK = 1500, 20                            # 標題列空白的地方，點了會把選單收起來
LADDER = 620, 400                           # 階梯圖一定會蓋到的一點
VARS = 1919, 140                            # 階梯圖右上角的「＋」：展開、收起變數表
VARS_TAB = 455, 163                         # 功能塊的變數表：「變數」那一頁（另一頁是引數）
STRUCT_NEW, STRUCT_OPEN = (530, 182), (530, 300)      # 結構表一定會蓋到的一點：剛新增的、打開舊的

# 選單裡的位置（從那一層選單的左上角算，一層一個）
FILE_EXPORT_VARS = (84, 357), (60, 57)
FILE_EXPORT_STRUCTS = (84, 357), (60, 79)
FILE_EXPORT_HTML = (84, 379), (60, 13)
EDIT_FIND = (90, 179),
FIND_TEXT_TAB = 352, 42                     # 查找/替換視窗的「文本」那一頁
EDIT_GOTO = (90, 366), (90, 14)
EDIT_INSERT_ROW = (90, 394), (90, 36)
EDIT_DELETE_ROW = (90, 416),
EDIT_LIST = (90, 594),                      # 編輯列表：那一條的助記符
CONVERT_ALL = (60, 13),

# 專案樹的右鍵選單
TREE_MODULE_NEW = 60, 128                   # 在「每次掃描執行型模組」上
TREE_MODULE_RENAME = 60, 57
TREE_MODULE_DELETE = 60, 173
TREE_FB_NEW = 60, 122                       # 在「功能塊」上
TREE_STRUCT_NEW = 60, 83                    # 在「結構」上
TREE_STRUCT_RENAME = 60, 57
TREE_STRUCT_DELETE = 60, 128

# 階梯圖和表格的右鍵選單
RUNG_ST = -92, (90, 66)                     # 插入 ST：第一層從選單「下面」往上算，沒登錄的變數會讓選單變長
ROW_DELETE = {220: 106, 314: 106, 364: 135}      # 刪除行：{選單高度: 位置}，依序是結構、全域變數、區域變數的表
