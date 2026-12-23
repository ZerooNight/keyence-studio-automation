"""逐點比較兩個資料夾裡同名的 PNG（vtstudio.py sweep 擷的圖），列出不一樣的範圍。

用法：python -X utf8 imgdiff.py <舊資料夾> <新資料夾>
改過人機檔後，應該只有你改的那幾頁不一樣。只讀自己擷的圖（8 位元、沒有濾波），不是通用的 PNG 程式。
"""
import os, struct, sys, zlib
from pathlib import Path


def read(path):
    b, p, z = Path(path).read_bytes(), 8, b''
    while p < len(b):
        n, t = struct.unpack('>I', b[p:p + 4])[0], b[p + 4:p + 8]
        if t == b'IHDR':
            w, h = struct.unpack('>II', b[p + 8:p + 16])
        if t == b'IDAT':
            z += b[p + 8:p + 8 + n]
        p += 12 + n
    d = zlib.decompress(z)
    s = w * 3 + 1
    rows = [d[i * s:(i + 1) * s] for i in range(h)]
    assert len(d) == s * h and not any(r[0] for r in rows), '不是 sweep 擷的圖：%s' % path
    return w, h, [r[1:] for r in rows]


def diff(a, b):
    """不一樣的外框 (左, 上, 右, 下)，一樣就回傳 None"""
    (w, h, p), (w2, h2, q) = read(a), read(b)
    if (w, h) != (w2, h2):
        return 0, 0, max(w, w2), max(h, h2)
    ys = [y for y in range(h) if p[y] != q[y]]
    if not ys:
        return None
    xs = [i // 3 for y in ys for i in (next(i for i in range(w * 3) if p[y][i] != q[y][i]), next(i for i in reversed(range(w * 3)) if p[y][i] != q[y][i]))]
    return min(xs), ys[0], max(xs), ys[-1]


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    a, b = sys.argv[1:3]
    A, B = ({f for f in os.listdir(d) if f.endswith('.png')} for d in (a, b))
    print('只在舊的：', sorted(A - B), '\n只在新的：', sorted(B - A))
    same = 0
    for f in sorted(A & B):
        r = diff(os.path.join(a, f), os.path.join(b, f))
        if r:
            print(f, '不一樣，範圍', r)
        else:
            same += 1
    print('一樣', same, '張，不一樣', len(A & B) - same, '張')
