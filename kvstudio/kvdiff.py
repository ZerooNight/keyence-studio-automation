"""比較兩份 kvparse.py 的輸出，不看行號，只列真正改到的地方。

用法：python -X utf8 kvdiff.py <舊資料夾> <新資料夾>
"""
import difflib, os, re, sys
from pathlib import Path


def norm(line):
    return re.sub(r'^(== )?\s*\[?\d{4,6}\]?', r'\1[N]', line)


def compare(old, new):
    """回傳 (只在舊, 只在新, 一樣的數量, {檔名: [(-／+, 那一行)]})"""
    read = lambda d, f: Path(d, f).read_text('utf-8').split('\n')
    a, b = ({f for f in os.listdir(d) if f.endswith('.txt')} for d in (old, new))
    same, changed = 0, {}
    for f in sorted(a & b):
        x, y = read(old, f), read(new, f)
        p, q = list(map(norm, x)), list(map(norm, y))
        if p == q:
            same += 1
            continue
        out = changed[f] = []
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, p, q, autojunk=False).get_opcodes():
            if tag != 'equal':
                out += [('-', l) for l in x[i1:i2]] + [('+', l) for l in y[j1:j2]]
    return sorted(a - b), sorted(b - a), same, changed


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    gone, added, same, changed = compare(*sys.argv[1:3])
    print('只在舊的：', gone)
    print('只在新的：', added)
    for f, lines in changed.items():
        print('\n##', f)
        for sign, l in lines:
            print('  ' + sign, l)
    print('\n一樣的：', same)
