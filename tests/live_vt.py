"""真的開 VT STUDIO，把每種檢查跑一次，確認座標和代號還是對的。

用法：python -X utf8 live_vt.py <檔.vfx>

只動複本。換了版本、機種、螢幕大小，先跑這個。大約 3 分鐘，校驗的第一次本來就慢。
"""
import os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'vtstudio'))
import imgdiff
from vtstudio import CANVAS, STATES, VtStudio, screenshot


def main(vfx):
    start = time.time()
    step = lambda *a: print('%4d 秒' % (time.time() - start), *a, flush=True)
    with tempfile.TemporaryDirectory() as tmp, VtStudio(vfx) as vt:
        p = lambda s: os.path.join(tmp, s)
        step('打開')
        first = vt.language()
        ok, said = vt.check(vt.pages()[0])
        assert said, '讀不到校驗的結果'
        step('校驗一頁：', '正常' if ok else said)
        vt.lamps(1)
        screenshot(vt.main, p('1.png'), (*CANVAS, 1026, 770))
        vt.lamps(0)
        step('多狀態燈切換')
        try:
            vt.language(1 - min(first, 1))
            step('切語言')
        except AssertionError:
            step('只有一種語言，沒有切')
        vt.language(first)
        assert vt.language() == first
        vt.preview()
        pages = vt.pages()[:2]
        for d in 'ab':
            n, same = vt.sweep(p(d), pages)
            assert n == len(pages) * len(STATES), n
        step('擷了', n, '張', ('兩頁長得一樣：%s' % same) if same else '')
        r = imgdiff.compare(p('a'), p('b'))
        assert not (r.gone or r.added or any(k for _, k in r.changed.values())), r
        step('再擷一次，每一張都一樣')
        lit = [f for f in os.listdir(p('a')) if f.startswith('00_') and imgdiff.diff(p('a/' + f), p('a/01_' + f[3:]))]
        assert lit, '燈亮和燈滅的圖一樣，按鈕可能沒按到'
        step('燈亮、燈滅看得出不同')
    print('全部都對')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
