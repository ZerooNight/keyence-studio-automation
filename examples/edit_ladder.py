"""改一條迴路的完整流程：匯出 → 改 → 轉換 → 存檔 → 再匯出 → 比對 → 存成新資料夾。

用法：python -X utf8 edit_ladder.py <專案資料夾> <新資料夾>
先把下面三個值改成你的。OLD 要跟現在的內容一樣，不一樣會停下來，並印出現在的內容。
"""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'kvstudio'))
import kvdiff
from kvstudio import KvStudio

MODULE, LINE = 'Main', 1
OLD = 'LD MR000\nOUT MR100'
NEW = 'LD MR000\nANB MR001\nOUT MR100'


def to_text(src, dst):
    subprocess.run([sys.executable, '-X', 'utf8', os.path.join(HERE, '..', 'kvstudio', 'kvparse.py'), src, dst], check=True, stdout=subprocess.DEVNULL)


def main(project, result):
    if os.path.exists(result):
        sys.exit('已經有這個資料夾，換一個名字：' + result)
    with tempfile.TemporaryDirectory() as d, KvStudio(project) as kv:
        p = lambda s: os.path.join(d, s)
        first = kv.convert()                                  # 先轉換一次，才知道哪些警告是原本就有的
        kv.save()
        kv.export_html(p('html1'))
        kv.open_module(MODULE)
        kv.replace_rung(LINE, OLD, NEW)
        r = kv.convert()
        fresh = [m for m in r.messages if m not in first.messages]
        if not r.ok or fresh:
            sys.exit('沒有存檔。新的錯誤或警告：\n' + '\n'.join(fresh or r.messages))
        kv.save()
        kv.export_html(p('html2'))
        to_text(p('html1'), p('text1'))
        to_text(p('html2'), p('text2'))
        for f, lines in kvdiff.compare(p('text1'), p('text2'))[3].items():
            print('##', f)
            for sign, line in lines:
                print(' ', sign, line)
        kv.copy_to(result)
    print('存好了：', result)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
