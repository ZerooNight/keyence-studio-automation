"""自己另開一個 VT STUDIO 檢查 .vfx：打得開嗎、每一頁每種狀態長什麼樣、元件真的接到哪裡。

只看，不存檔。開的是複本，開在看不到的桌面，不影響使用者正在用的 VT STUDIO。
**不要用程式送存檔指令，會存成 0 位元組。**

    python -X utf8 vtstudio.py open  檔案.vfx …                 打得開嗎，跳了什麼視窗
    python -X utf8 vtstudio.py sweep 檔案.vfx 輸出資料夾 [頁…]   每頁擷四張：燈滅、燈亮、按著燈滅、按著燈亮。視窗畫面是 G 開頭
    python -X utf8 vtstudio.py props 檔案.vfx 頁,x,y …          開元件的屬性視窗，列出每個頁籤的內容

座標是 VT STUDIO Ver.8G、簡體中文介面、VT5 1024×768、縮放 100% 量的。換機種或版本要重量。
"""
import os, shutil, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'kvstudio'))
from hiddenwin import *

EXE = r'C:\Program Files (x86)\KEYENCE\VTS8G\VT5\VTS.exe'
SIZE = 1880, 1060                    # 主視窗固定成這個大小，下面的座標才對
CANVAS = 297, 142                    # 編輯畫面左上角在主視窗的位置
PREVIEW = dict(switch=245, all_on=297, all_off=320, windows=(533, 558, 582, 605, 628))      # 預覽視窗工具列的 x
BAD = '无法读取', '损坏', '不正确', '失败'

U.SendMessageW.restype = C.c_ssize_t
U.SendMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, C.c_void_p]
U.GetParent.restype = W.HWND
U.GetParent.argtypes = [W.HWND]
U.GetDlgCtrlID.argtypes = [W.HWND]
U.SetWindowPos.argtypes = [W.HWND, C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_int, W.UINT]


class OpenFailed(Exception):
    pass


class VtStudio(HiddenApp):
    def __init__(self, vfx, exe=EXE):
        self.work = tempfile.mkdtemp(prefix='vtcopy_')
        self.name0 = os.path.splitext(os.path.basename(vfx))[0]
        self.file = os.path.join(self.work, os.path.basename(vfx))
        shutil.copyfile(vfx, self.file)
        super().__init__(exe, self.file)
        self.lists = {}
        try:
            self.main = self.wait(120, self._opened)
            if not self.main:
                raise OpenFailed('等太久')
            self.wait(2.5)                       # 標題出現後，錯誤視窗可能晚一點才跳
            self._opened()
            U.ShowWindow(self.main, 9)
            U.SetWindowPos(self.main, None, 0, 0, *SIZE, 0x14)
            self.wait(1)
            self.idle()
        except BaseException:
            self.close()
            raise

    def close(self):
        super().close()
        shutil.rmtree(self.work, ignore_errors=True)

    def _opened(self):
        for h in self.windows():
            t = text(h, 300)
            if cls(h) == '#32770':
                s = ' / '.join(x for x in (text(c, 400) for c in children(h)) if x)
                if any(b in s for b in BAD):
                    raise OpenFailed(s)
            elif self.name0 in t and '页号' in t:
                return h

    def _items(self, box):
        """{頁號: 清單裡第幾個}"""
        if box not in self.lists:
            d = self.lists[box] = {}
            for i in range(U.SendMessageW(box, 0x146, 0, None)):
                b = C.create_unicode_buffer(300)
                U.SendMessageW(box, 0x148, i, C.cast(b, C.c_void_p))
                d[b.value.strip().split(' ')[0]] = i
        return self.lists[box]

    def _pick(self, box, owner, page):
        """在下拉清單裡選「<頁號> …」那一項"""
        U.SendMessageW(box, 0x14E, self._items(box)[str(page)], None)
        i = U.GetDlgCtrlID(box)
        for w in {U.GetParent(box), owner}:
            U.SendMessageW(w, 0x111, i | 1 << 16, C.c_void_p(box))

    def goto(self, page):
        """編輯畫面換到某一頁"""
        box = next(c for c in children(self.main) if cls(c) == 'ComboBox' and U.GetDlgCtrlID(c) == 1300)
        self._pick(box, self.main, page)
        assert self.wait(8, lambda: '页号%s ' % page in text(self.main, 300) + ' '), '換不到 %s' % page
        self.wait(.2)

    # ---------- 預覽模式 ----------
    def preview(self):
        popup = lambda: [h for h in self.windows() if cls(h) == 'XTPPopupBar']
        for _ in range(4):                       # 電腦忙的時候，第一下可能沒反應
            if not popup():
                self.click(self.main, 158, 43, kind='XTPToolBar')      # 顯示選單
            if self.wait(3, popup):
                break
        self.click(popup()[0], 100, 515)
        self.pv = self.wait(8, lambda: next((h for h in self.windows() if text(h, 50) == '预览模式'), None))
        assert self.pv, '預覽模式沒開'
        self.wait(.6)
        k = children(self.pv)
        self.bar = next(c for c in k if cls(c) == 'ToolbarWindow32')
        self.canvas = next(c for c in k if cls(c).startswith('AfxFrameOrView'))
        self.box = next(c for c in k if cls(c) == 'ComboBox' and '件' not in text(c, 50) and U.SendMessageW(c, 0x146, 0, None) > 3)
        self.pressed = self.on = False
        self._button(PREVIEW['all_off'])
        for x in PREVIEW['windows']:             # 把蓋在上面的視窗畫面都關掉
            self._button(x)

    def _button(self, x):
        p = (x - 8) | 13 << 16
        for m, w in ((0x200, 0), (0x201, 1), (0x202, 0)):
            U.PostMessageW(self.bar, m, w, p)
        self.wait(.4)

    def state(self, pressed, on):
        """所有開關按著沒有、所有位元亮不亮"""
        if pressed != self.pressed:
            self._button(PREVIEW['switch'])
            self.pressed = pressed
        if on != self.on:
            self._button(PREVIEW['all_on' if on else 'all_off'])
            self.on = on

    def preview_goto(self, page):
        self._pick(self.box, self.pv, page)
        self.wait(.5)

    def snapshot(self, path, size=(1024, 768)):
        screenshot(self.canvas, path, (2, 2, *size))

    # ---------- 屬性視窗 ----------
    def _visible(self, h):
        """[(類別, 文字, 有沒有勾)]"""
        return [(cls(c), text(c, 200), bool(U.SendMessageW(c, 0xF0, 0, None)) if cls(c) == 'Button' else None) for c in children(h) if text(c, 200)]

    def properties(self, page, x, y):
        """對 (x, y) 的元件點兩下，讀屬性視窗每個頁籤，再關掉（等於按取消）。回傳 (標題, [每個頁籤的內容])

        畫面上看不出元件接錯變數，新做的元件一定要用這個核對。"""
        if '页号%s ' % page not in text(self.main, 300) + ' ':
            self.goto(page)
        self.click(self.main, CANVAS[0] + x, CANVAS[1] + y, double=True, kind='AfxFrameOrView')
        d = self.wait(5, lambda: next((h for h in self.windows() if cls(h) == '#32770' and text(h, 100)), None))
        if not d:
            return None
        self.wait(.3)
        name, out = text(d, 100), []
        tab = next((c for c in children(d) if cls(c) == 'SysTabControl32'), None)
        for i in range(max(1, U.SendMessageW(tab, 0x1304, 0, None) if tab else 1)):
            if tab:
                U.SendMessageW(tab, 0x1330, i, None)
                self.wait(.25)
            out.append(self._visible(d))
        U.PostMessageW(d, 0x10, 0, 0)
        self.wait(4, lambda: d not in self.windows())
        return name, out


def main(mode, vfx, *rest):
    if mode == 'open':
        ok = True
        for f in (vfx, *rest):
            t = time.time()
            try:
                with VtStudio(f):
                    r = '能開'
            except OpenFailed as e:
                r, ok = '打不開：%s' % e, False
            print(os.path.basename(f), '→', r, '%.1f 秒' % (time.time() - t), flush=True)
        return 0 if ok else 1
    with VtStudio(vfx) as vt:
        if mode == 'props':
            for a in rest:
                page, x, y = a.split(',')
                r = vt.properties(page, int(x), int(y))
                print('==', a, r[0] if r else '點不到元件')
                for i, items in enumerate(r[1] if r else []):
                    print('  頁籤', i, ' | '.join(s + ('✓' if on else '') for _, s, on in items))
            return 0
        assert mode == 'sweep', mode
        out, pages = rest[0], rest[1:]
        os.makedirs(out, exist_ok=True)
        vt.preview()
        pages = pages or sorted((p for p in vt._items(vt.box) if p.lstrip('G').isdigit()), key=lambda p: (p[0] == 'G', int(p.lstrip('G'))))
        n = 0
        for pressed in (False, True):
            for on in (False, True):
                vt.state(pressed, on)
                for p in pages:
                    vt.preview_goto(p)
                    vt.snapshot(os.path.join(out, '%d%d_%s.png' % (pressed, on, p)))
                    n += 1
        print('擷了', n, '張')
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
