"""傳到 PLC 之前，檢查有沒有跟舊程式撞名。

用法：python -X utf8 nameclash.py <要傳的專案> <放舊版本的資料夾>…

普通傳送不會刪掉 PLC 裡的舊程式。專案裡已經拿掉的模組、功能塊會留在 PLC，不執行，但名字還在。
新專案如果有「結構」跟它同名（反過來也一樣），就傳不進去。轉換沒有錯誤，也看不出來。
看電腦裡每一個舊版本，因為不知道 PLC 裡留著哪一版的。有撞名會列出來，結束代碼是 1。
"""
import os, sys, unicodedata

PROGRAM, STRUCT = ('.mod', '.kfb'), ('.kst',)       # 模組、功能塊；結構
norm = lambda s: unicodedata.normalize('NFKC', s).casefold()      # 大小寫、全形半形算同一個名字


def names(project):
    """({比對用的名字: 原本的名字} 程式和功能塊, 同樣的 結構)"""
    out = {}, {}
    for f in os.listdir(project):
        name, ext = os.path.splitext(f)
        for d, kinds in zip(out, (PROGRAM, STRUCT)):
            if ext.lower() in kinds:
                d[norm(name)] = name
    return out


def projects(folder):
    """資料夾底下所有的專案"""
    return sorted(d for d, _, files in os.walk(folder) if any(f.lower().endswith('.kpr') for f in files))


def clashes(new, olds):
    """{(名字, 新的是什麼, 舊的是什麼): [哪些舊專案]}"""
    prog, struct = names(new)
    out = {}
    for old in olds:
        p, s = names(old)
        for a, b, kinds in ((struct, p, ('結構', '程式')), (prog, s, ('程式', '結構'))):
            for n in sorted(set(a) & set(b)):
                out.setdefault((a[n], *kinds), []).append(old)
    return out


def main(new, *folders):
    olds = [p for f in folders for p in projects(f) if os.path.abspath(p) != os.path.abspath(new)]
    if not olds:
        print('沒有找到舊專案，等於沒有查：', *folders)
        return 1
    bad = clashes(new, olds)
    for (name, a, b), where in bad.items():
        print('「%s」現在是%s，以前是%s。例如 %s（共 %d 個）' % (name, a, b, where[-1], len(where)))
    print('比了 %d 個舊專案，撞名 %d 個' % (len(olds), len(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
