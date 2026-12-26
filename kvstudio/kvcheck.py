"""只看不改：這個專案轉換得過嗎。給了資料夾，就再把變數表匯出來，給 pair.py 比人機。

用法：python -X utf8 kvcheck.py <專案> [放變數表的資料夾]

開的是複本，原本的專案不會動。轉換有錯誤，結束代碼是 1；警告只列出來。
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kvstudio import KvStudio


def main(project, out=None):
    with KvStudio(project) as kv:
        r = kv.convert()
        for m in r.messages:
            print(m)
        if not r.ok:
            print('轉換失敗')
            return 1
        print('轉換沒有錯誤')
        if out and '結構' not in kv.names(0):
            print('這個專案是用「標號」寫的，沒有變數表')
        elif out:
            print('變數表：%d 個檔，在 %s' % (len(kv.export_vars(out)), out))
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
