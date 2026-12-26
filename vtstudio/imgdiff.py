"""逐點比較兩個資料夾裡同名的 PNG（vtstudio.py sweep 擷的圖），列出哪幾張不一樣、在哪裡。

用法：python -X utf8 imgdiff.py <舊資料夾> <新資料夾> [前後對照.html]

改過人機檔後，應該只有你改的那幾頁不一樣。**先看「只在舊的」：少了幾張就是漏擷，不是一樣。**
只有字的邊緣深淺差一點的分開列，多半不用看。給第三個參數會做一頁前後對照，用瀏覽器打開。
只讀自己擷的圖（8 位元、沒有濾波），不是通用的 PNG 程式。
"""
import html, os, struct, sys, zlib
from collections import namedtuple
from pathlib import Path

FAINT = 12          # 每個顏色差不到這麼多，肉眼看不出來
Report = namedtuple('Report', 'gone added same changed')       # changed：{檔名: (外框, 明顯不同的點數)}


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
    """((左, 上, 右, 下), 明顯不同的點數)，一樣就回傳 None。

    有明顯不同的點，外框就只框那些；點數是 0 表示只有深淺差一點。"""
    (w, h, p), (w2, h2, q) = read(a), read(b)
    if (w, h) != (w2, h2):
        return (0, 0, max(w, w2) - 1, max(h, h2) - 1), max(w * h, w2 * h2)
    faint, clear = [], []
    for y in range(h):
        if p[y] == q[y]:
            continue
        r, s = p[y], q[y]
        for x in {i // 3 for i in range(w * 3) if r[i] != s[i]}:
            i = x * 3
            (clear if max(abs(r[i + k] - s[i + k]) for k in range(3)) > FAINT else faint).append((x, y))
    dots = clear or faint
    if not dots:
        return None
    xs, ys = [x for x, _ in dots], [y for _, y in dots]
    return (min(xs), min(ys), max(xs), max(ys)), len(clear)


def compare(old, new):
    A, B = ({f for f in os.listdir(d) if f.endswith('.png')} for d in (old, new))
    changed = {f: r for f in sorted(A & B) if (r := diff(os.path.join(old, f), os.path.join(new, f)))}
    return Report(sorted(A - B), sorted(B - A), len(A & B) - len(changed), changed)


def write_page(path, old, new, report):
    """前後對照：左邊舊的、右邊新的，紅框是不一樣的地方"""
    here = os.path.dirname(os.path.abspath(path))
    url = lambda d, f: html.escape(os.path.relpath(os.path.join(d, f), here).replace('\\', '/'))

    def pic(d, f, box):
        w, h, _ = read(os.path.join(d, f))
        l, t, r, b = box
        at = 'left:%.2f%%;top:%.2f%%;width:%.2f%%;height:%.2f%%' % (l * 100 / w, t * 100 / h, (r - l + 1) * 100 / w, (b - t + 1) * 100 / h)
        return '<div><img loading="lazy" src="%s"><i style="%s"></i></div>' % (url(d, f), at)
    body = ''.join('<h2>%s</h2><section>%s%s</section>' % (html.escape(f), pic(old, f, box), pic(new, f, box)) for f, (box, n) in report.changed.items() if n)
    body += ''.join('<h2>%s（只有%s的有）</h2><section><div><img loading="lazy" src="%s"></div></section>' % (html.escape(f), s, url(d, f))
                    for s, d, L in (('舊', old, report.gone), ('新', new, report.added)) for f in L)
    Path(path).write_text('<!DOCTYPE html><html lang="zh-Hant"><meta charset="utf-8"><title>前後對照</title><style>'
                          'body{font:16px sans-serif;margin:24px;background:#eee}section{display:grid;grid-template-columns:1fr 1fr;gap:12px}'
                          'div{position:relative}img{width:100%;display:block}i{position:absolute;outline:3px solid red}</style>'
                          '<h1>左邊舊的，右邊新的</h1>' + (body or '<p>每一張都一樣。</p>') + '</html>', 'utf-8')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    r = compare(*sys.argv[1:3])
    print('只在舊的：', r.gone, '\n只在新的：', r.added)
    faint = [f for f, (_, n) in r.changed.items() if not n]
    for f, (box, n) in r.changed.items():
        if n:
            print(f, '不一樣，%d 點，範圍 %s' % (n, box))
    print('只有深淺差一點：', faint)
    print('一樣', r.same, '張，不一樣', len(r.changed) - len(faint), '張，深淺差一點', len(faint), '張')
    if len(sys.argv) == 4:
        write_page(sys.argv[3], *sys.argv[1:3], r)
        print('前後對照：', sys.argv[3])
