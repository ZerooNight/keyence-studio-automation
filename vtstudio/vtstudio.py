"""自己另開一個 VT STUDIO 檢查 .vfx：打得開嗎、每一頁每種狀態長什麼樣、元件真的接到哪裡。

只看，不存檔。開的是複本，開在看不到的桌面，不影響使用者正在用的 VT STUDIO。
**不要用程式送存檔指令，會存成 0 位元組。**

    python -X utf8 vtstudio.py open  檔案.vfx …                    打得開嗎，跳了什麼視窗
    python -X utf8 vtstudio.py check 檔案.vfx [頁…]                 VT STUDIO 自己的「数据校验」，不給頁號就查全部
    python -X utf8 vtstudio.py sweep 檔案.vfx 輸出資料夾 [頁…]      每頁擷五張，見下面
    python -X utf8 vtstudio.py lamps 檔案.vfx 輸出資料夾 頁,頁 狀態,狀態   多狀態燈切到第幾個狀態，擷編輯畫面
    python -X utf8 vtstudio.py props 檔案.vfx 頁,x,y …             開元件的屬性視窗，列出每個頁籤的內容

sweep 的檔名：00_頁＝燈滅、01_頁＝燈亮、10_頁＝按著燈滅、11_頁＝按著燈亮、win_頁＝滑動標籤和視窗都拉出來。
視窗畫面的頁號是 G 開頭。sweep 和 lamps 可以加：
    --lang 1     先切到第 1 種語言（0 是第一種），結束會切回來。**不能跟別的 sweep 同時跑**，語言是共用的設定
    --part 1/3   只做三分之一，分三個一起跑比較快。再多會漏畫面

座標是 VT STUDIO Ver.8G、簡體中文介面、VT5 1024×768、縮放 100% 量的。換機種或版本要重量。
"""
import os, shutil, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'kvstudio'))
from hiddenwin import *

EXE = r'C:\Program Files (x86)\KEYENCE\VTS8G\VT5\VTS.exe'
SIZE = 1880, 1060                    # 主視窗固定成這個大小，下面的座標才對
CANVAS = 297, 142                    # 編輯畫面左上角在主視窗的位置
PREVIEW = dict(switch=245, all_on=297, all_off=320, windows=(533, 558, 582, 605, 628))      # 預覽視窗工具列的 x
LAMP_STATE = 215, 84, 275, 100       # 工具列上「第幾個狀態」的輸入框，左上角會落在這個範圍
PAGE_BOX, LANG_BOX = 1300, 1313      # 工具列下拉清單的代號：頁、語言
CHECK_PAGE, CHECK_ALL = 1151, 1150   # 「数据校验」的指令代號
BAD = '无法读取', '损坏', '不正确', '失败'
STATES = '00', '01', '10', '11', 'win'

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
        self.lists, self.lang0, self.box = {}, None, None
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
        try:
            if self.lang0 is not None and self.alive():
                self.language(self.lang0)        # VT STUDIO 會記住語言，不切回來，使用者下次打開就變了
        finally:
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

    def _combo(self, i):
        return next(c for c in children(self.main) if cls(c) == 'ComboBox' and U.GetDlgCtrlID(c) == i)

    def goto(self, page):
        """編輯畫面換到某一頁"""
        self._pick(self._combo(PAGE_BOX), self.main, page)
        assert self.wait(8, lambda: '页号%s ' % page in text(self.main, 300) + ' '), '換不到 %s' % page
        self.wait(.2)

    def language(self, k=None):
        """現在是第幾種語言；給 k 就切過去"""
        box = self._combo(LANG_BOX)
        now = U.SendMessageW(box, 0x147, 0, None)
        if k is None or k == now:
            return now
        if self.lang0 is None:
            self.lang0 = now
        U.SendMessageW(box, 0x14E, k, None)
        U.SendMessageW(self.main, 0x111, LANG_BOX | 1 << 16, C.c_void_p(box))
        self.wait(1)
        assert U.SendMessageW(box, 0x147, 0, None) == k, '語言切不過去'
        return k

    def lamps(self, n):
        """編輯畫面的多狀態燈顯示第 n 個狀態。預覽模式只停在第 0 個，常常是空白，字錯了也看不到"""
        l, t, _, _ = rect(self.main)
        x0, y0, x1, y1 = LAMP_STATE
        box = next(c for c in children(self.main) if cls(c) == 'Edit' and x0 <= rect(c)[0] - l <= x1 and y0 <= rect(c)[1] - t <= y1)
        set_text(box, str(n))
        key(box, 0x0D)
        self.wait(.7)

    def check(self, page=None):
        """VT STUDIO 的「数据校验」。回傳 (正不正常, 結果視窗上的字)。第一次要等 70～100 秒，不是當掉"""
        if page is not None:
            self.goto(page)
        found = lambda: next((h for h in self.windows() if cls(h) == '#32770' and text(h, 50) == '数据校验' and rect(h)[2] - rect(h)[0] > 50 and
                              any('正常' in text(c, 100) or '异常' in text(c, 100) for c in children(h))), None)
        U.PostMessageW(self.main, 0x111, CHECK_ALL if page is None else CHECK_PAGE, 0)
        d = self.wait(240, found)
        assert d, '校驗沒有結果'
        self.wait(.5)
        said = [text(c, 200) for c in children(d) if text(c, 200)]
        for _ in range(4):                       # 不關掉的話，下一頁會讀到這一次的結果
            for c in [c for c in children(d) if text(c, 20) in ('OK', '确定', '关闭')][:1]:
                U.PostMessageW(c, 0xF5, 0, 0)
            if self.wait(1, lambda: not found()):
                break
            U.PostMessageW(d, 0x10, 0, 0)
            if self.wait(1, lambda: not found()):
                break
        return not any('异常' in s or '无效' in s for s in said), said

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
        self.pressed, self.on, self.shown = False, False, True
        self._button(PREVIEW['all_off'])
        self.show_windows(False)

    def _button(self, x):
        p = (x - 8) | 13 << 16
        for m, w in ((0x200, 0), (0x201, 1), (0x202, 0)):
            U.PostMessageW(self.bar, m, w, p)
        self.wait(.4)

    def pages(self):
        """所有頁號，視窗畫面（G 開頭，預覽模式才有）排後面"""
        return sorted((p for p in self._items(self.box or self._combo(PAGE_BOX)) if p.lstrip('G').isdigit()), key=lambda p: (p[0] == 'G', int(p.lstrip('G'))))

    def show_windows(self, on):
        """蓋在上面的視窗、滑動標籤要不要顯示"""
        if on != self.shown:
            self.preview_goto(self.pages()[0])   # 停在視窗畫面時，這幾個開關按不到
            for x in PREVIEW['windows']:
                self._button(x)
            self.shown = on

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

    def sweep(self, out, pages=(), states=STATES):
        """每頁每種狀態擷一張。回傳 (張數, 跟前一頁一模一樣的檔)。

        跟前一頁一樣，多半是還沒換過去就擷了，會等久一點再擷一次；還是一樣就列出來給人看。"""
        os.makedirs(out, exist_ok=True)
        pages, n, same = [str(p) for p in pages] or self.pages(), 0, []
        gone = [p for p in pages if p not in self._items(self.box)]
        assert not gone, '沒有這幾頁：%s' % ' '.join(gone)
        for s in states:
            self.show_windows(s == 'win')
            if s != 'win':
                self.state(s[0] == '1', s[1] == '1')
            else:
                self.state(False, False)
            before = None
            for p in pages:
                f = os.path.join(out, '%s_%s.png' % (s, p))
                self.preview_goto(p)
                self.snapshot(f)
                now = open(f, 'rb').read()
                if now == before:
                    self.wait(1.5)
                    self.snapshot(f)
                    now = open(f, 'rb').read()
                    if now == before:
                        same.append(os.path.basename(f))
                before, n = now, n + 1
        self.show_windows(False)
        return n, same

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
    lang, part, args = None, None, []
    rest = list(rest)
    while rest:
        a = rest.pop(0)
        if a == '--lang':
            lang = int(rest.pop(0))
        elif a == '--part':
            part = [int(x) for x in rest.pop(0).split('/')]
        else:
            args.append(a)
    with VtStudio(vfx) as vt:
        if lang is not None:
            vt.language(lang)
        if mode == 'props':
            for a in args:
                page, x, y = a.split(',')
                r = vt.properties(page, int(x), int(y))
                print('==', a, r[0] if r else '點不到元件')
                for i, items in enumerate(r[1] if r else []):
                    print('  頁籤', i, ' | '.join(s + ('✓' if on else '') for _, s, on in items))
            return 0
        if mode == 'check':
            bad = 0
            for p in args or [None]:
                ok, said = vt.check(p)
                bad += not ok
                print(p or '全部', '正常' if ok else '異常：' + ' / '.join(said), flush=True)
            return 1 if bad else 0
        out, *pages = args
        if mode == 'lamps':
            os.makedirs(out, exist_ok=True)
            try:
                for p in pages[0].split(','):
                    vt.goto(p)
                    for n in pages[1].split(','):
                        vt.lamps(int(n))
                        screenshot(vt.main, os.path.join(out, '%s_%s.png' % (p, n)), (*CANVAS, 1026, 770))
            finally:
                vt.lamps(0)
            return 0
        assert mode == 'sweep', mode
        vt.preview()
        pages = pages or vt.pages()
        if part:
            pages = pages[part[0] - 1::part[1]]
        n, same = vt.sweep(out, pages)
        want = len(pages) * len(STATES)
        print('擷了', n, '張，應該要', want, '張')
        if same:
            print('跟前一頁一模一樣，看一下是不是真的：', ' '.join(same))
    return 0 if n == want else 1


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
