"""用程式操作 KV STUDIO：讀、改、轉換、存檔、匯出。

只碰複本：建立 KvStudio 時會先把整個專案資料夾複製到暫存區，開的是那一份，原本的專案不會被寫到。
沒有做、也請不要加：傳送到 PLC、監視、線上編輯、解除密碼保護。

    with KvStudio(r'D:\\專案\\MyPlc') as kv:
        kv.open_module('Main')
        kv.replace_rung(12, 'LD MR000\\nOUT MR100', 'LD MR001\\nOUT MR100')
        r = kv.convert()
        if r.ok:
            kv.save()
            kv.copy_to(r'D:\\專案\\MyPlc_改好')

座標是 KV STUDIO Ver.12G 繁體中文、1920×1080、縮放 100% 量的。換版本或語言要重量（見 README）。
"""
import glob, os, shutil, struct, tempfile, time
from collections import namedtuple
from hiddenwin import *

EXE = r'C:\Program Files (x86)\KEYENCE\KVS12G\KVS11\KVS\Kvs.exe'
Result = namedtuple('Result', 'ok steps messages')      # messages：錯誤和警告，每一行一個

MENU_FILE, MENU_EDIT, MENU_CONVERT = 36, 89, 330        # 主選單的 x；y 都是 43
VK = dict(enter=0x0D, esc=0x1B, back=8, end=0x23, home=0x24, left=0x25, up=0x26, right=0x27, down=0x28, pgdn=0x22, f2=0x71, space=0x20)


def crlf(s):
    return s.strip('\n').replace('\r', '').replace('\n', '\r\n')


def indent_level(s):
    w = s[:len(s) - len(s.lstrip(' \t'))]
    return w.count('\t') + w.count(' ') // 4


class KvStudio(HiddenApp):
    def __init__(self, project, exe=EXE):
        project = os.path.abspath(project)
        kpr = glob.glob(os.path.join(glob.escape(project), '*.kpr'))
        assert len(kpr) == 1, '資料夾裡要剛好有一個 .kpr：%s' % project
        self.work = tempfile.mkdtemp(prefix='kvcopy_')
        self.project = os.path.join(self.work, os.path.basename(project))
        shutil.copytree(project, self.project)
        super().__init__(exe, os.path.join(self.project, os.path.basename(kpr[0])))
        self.main = None
        try:
            self.main = self.wait(90, lambda: next((h for h in self.windows() if 'KV STUDIO -[' in text(h, 300)), None))
            assert self.main, 'KV STUDIO 沒有開起來'
            self.wait(4)
            self.mem = K.VirtualAllocEx(self.hp, None, 8192, 0x3000, 4)      # 讀樹狀清單要用對方的記憶體
            w = C.c_int(0)
            K.IsWow64Process(self.hp, C.byref(w))
            self.is32 = bool(w.value)
            trees = [c for c in children(self.main) if 'SysTreeView32' in cls(c)]
            self.tree = max(trees, key=lambda c: rect(c)[3] - rect(c)[1])
        except BaseException:
            self.close()
            raise

    def close(self):
        super().close()
        shutil.rmtree(self.work, ignore_errors=True)

    # ---------- 視窗 ----------
    def title(self):
        return text(self.main, 300)

    def dialogs(self, name=None):
        return [h for h in self.windows() if cls(h) == '#32770' and rect(h)[2] - rect(h)[0] > 50 and (name is None or name in text(h, 200))]

    def popups(self):
        return [h for h in self.windows() if h != self.main and rect(h)[2] - rect(h)[0] > 50 and 'Shadow' not in cls(h)]

    def describe(self, h):
        return text(h, 200), [text(c, 200) for c in children(h) if text(c, 200)]

    def no_popup(self):
        bad = [self.describe(h) for h in self.popups()]
        assert not bad, bad

    @staticmethod
    def button(h, label):
        return next(c for c in children(h) if 'button' in cls(c).lower() and text(c, 100).replace('&', '').startswith(label))

    def press(self, h, label):
        U.PostMessageW(self.button(h, label), 0xF5, 0, 0)

    def new_windows(self, base):
        return [h for h in self.windows() if h not in base and 'Shadow' not in cls(h) and rect(h)[3] - rect(h)[1] > 20]

    def menu(self, x, *path):
        """點主選單，再依序點 path 裡每一層的 (x, y)（從那一層選單的左上角算）。

        WM_COMMAND 對這個程式沒有作用，所以是真的點選單。"""
        for _ in range(4):
            base = set(self.windows())
            self.click(self.main, x, 43)
            m = self.wait(1.5, lambda: self.new_windows(base))
            for n, (px, py) in enumerate(path):
                if not m:
                    break
                time.sleep(.15)
                base = set(self.windows())
                self.click(m[0], px, py)
                if n < len(path) - 1:
                    m = self.wait(1.5, lambda: self.new_windows(base))
            if m:
                return
            self.click(self.main, 1500, 20)      # 點標題列，把選單收起來
            time.sleep(.5)
        raise RuntimeError('選單打不開')

    # ---------- 專案樹 ----------
    def _put(self, b, off=0):
        assert K.WriteProcessMemory(self.hp, self.mem + off, b, len(b), None)

    def _get(self, n, off=0):
        b = C.create_string_buffer(n)
        K.ReadProcessMemory(self.hp, self.mem + off, b, n, None)
        return b.raw

    def item_text(self, tree, item):
        if self.is32:
            it = struct.pack('<IIIIIiiiii', 0x1D, item & 0xFFFFFFFF, 0, 0, (self.mem + 1024) & 0xFFFFFFFF, 500, 0, 0, 0, 0)
        else:
            it = struct.pack('<IIQIIQiiiiQ', 0x1F, 0, item, 0, 0, self.mem + 1024, 500, 0, 0, 0, 0)
        self._put(it)
        send(tree, 0x113E, 0, self.mem)
        return self._get(1000, 1024).decode('utf-16le', 'replace').split('\0')[0]

    def walk(self, tree=None, depth=4):
        """[(深度, 名稱, 項目)]"""
        tree, out = tree or self.tree, []

        def go(i, d):
            while i:
                out.append((d, self.item_text(tree, i), i))
                if d < depth:
                    c = send(tree, 0x110A, 4, i)
                    if c:
                        go(c, d + 1)
                i = send(tree, 0x110A, 1, i)
        go(send(tree, 0x110A, 0, 0), 0)
        return out

    def _item(self, name):
        q = [i for _, t, i in self.walk() if t == name]
        assert q, '專案樹裡沒有「%s」' % name
        i = q[0]
        send(self.tree, 0x1114, 0, i)
        send(self.tree, 0x110B, 9, i)
        self.wait(.5)
        self._put(struct.pack('<I', i & 0xFFFFFFFF) if self.is32 else struct.pack('<Q', i))
        send(self.tree, 0x1104, 1, self.mem)
        l, t, r, b = struct.unpack('<4i', self._get(16))
        return (l + r) // 2, (t + b) // 2

    def open_module(self, name):
        """打開模組、結構或「變數」"""
        x, y = self._item(name)
        lp = y << 16 | x
        for m, w in ((0x200, 0), (0x201, 1), (0x202, 0), (0x203, 1), (0x202, 0)):
            U.PostMessageW(self.tree, m, w, lp)
            time.sleep(.05)
        self.wait(2.5)

    def _context(self, name):
        x, y = self._item(name)
        send(self.tree, 0x07)
        self.wait(.4)
        p = W.POINT(x, y)
        U.ClientToScreen(self.tree, C.byref(p))
        base = set(self.windows())
        U.PostMessageW(self.tree, 0x7B, self.tree, (p.y & 0xFFFF) << 16 | (p.x & 0xFFFF))
        m = self.wait(3, lambda: self.new_windows(base))
        assert m, '右鍵選單沒有出來'
        time.sleep(.2)
        return m[0]

    # ---------- 階梯圖 ----------
    def _view(self, x=620, y=400):
        l, t, _, _ = rect(self.main)
        return self.deepest(self.main, l + x, t + y)

    def goto(self, line):
        """跳到行編號。編輯區用滑鼠點不動游標，只能走選單「跳轉」。"""
        f = lambda: self.dialogs('跳到指定行')
        if not f():
            self.menu(MENU_EDIT, (90, 366), (90, 14))
        d = self.wait(4, f)[0]
        time.sleep(.1)
        e = next(c for c in children(d) if cls(c) == 'Edit')
        set_text(e, str(line))
        self.press(d, 'OK')
        assert self.wait(4, lambda: not f())
        time.sleep(.15)
        v = self._view()
        send(v, 0x07)
        key(v, VK['home'])

    def _rung(self, fn):
        """編輯→編輯列表：游標那一條的助記符。fn(現在的內容) 回傳新內容，None＝只看"""
        self.menu(MENU_EDIT, (90, 594))
        d = self.wait(5, lambda: self.dialogs('編輯列表'))[0]
        time.sleep(.15)
        e = next(c for c in children(d) if cls(c) == 'Edit')
        now = text(e).replace('\r', '')
        try:
            new = fn(now)
            if new is not None:
                set_text(e, crlf(new))
                assert text(e) == crlf(new)
        except BaseException:
            self.press(d, '取消')
            raise
        self.press(d, '取消' if new is None else '替換塊')
        self.wait(20, lambda: not self.dialogs('編輯列表') or len(self.popups()) > 1)
        time.sleep(.25)
        self.no_popup()
        return now

    def read_rung(self, line):
        """第 line 行那一條的助記符"""
        self.goto(line)
        return self._rung(lambda now: None)

    def replace_rung(self, line, old, new):
        """內容和 old 完全一樣才換成 new，不一樣就丟例外、什麼都不改"""
        def f(now):
            assert crlf(now) == crlf(old), '不是這一條：%r' % now
            return new
        self.goto(line)
        self._rung(f)

    def insert_rung(self, line, new):
        """在第 line 行上面插入一條或好幾條"""
        def f(now):
            assert now == '', '不是空行：%r' % now
            return new
        self.goto(line)
        self.menu(MENU_EDIT, (90, 394), (90, 36))
        time.sleep(.35)
        self._rung(f)

    # ---------- ST ----------
    def _editing(self):
        return 'ST/腳本編輯中' in self.title()

    def _leave_st(self, e):
        q = lambda: self.dialogs('KV STUDIO')
        self.idle()
        for _ in range(8):                      # 自動完成清單會吃掉一次 Esc
            key(e, VK['esc'])
            self.idle()
            if self.wait(3, q):
                break
        d = q()[0]
        assert any('是否保存編輯內容' in s for s in self.describe(d)[1]), self.describe(d)
        self.press(d, '是(Y)')
        assert self.wait(60, lambda: not self._editing())
        time.sleep(.3)

    def _type_lines(self, e, level, lines, first=False):
        """Enter 後編輯器會沿用上一行的縮排：不夠就補 4 格，太多就按倒退鍵（一次退一層）"""
        for n, l in enumerate(lines):
            l = l.rstrip()
            body, lv = l.lstrip(' \t'), indent_level(l) if l.strip() else level
            if n or not first:
                key(e, VK['enter'], delay=.004)
            if lv > level:
                body = '    ' * (lv - level) + body
            elif lv < level:
                key(e, VK['back'], level - lv, .004)
            type_chars(e, body)
            level = lv

    def insert_st(self, line, code):
        """在第 line 行插入一段整格寬的 ST。字越多越慢：2,500 字約 45 秒"""
        self.goto(line)
        v = self._view()
        base, kids = set(self.windows()), set(children(self.main))
        l, t, _, _ = rect(self.main)
        U.PostMessageW(v, 0x7B, v, (t + 250) << 16 | (l + 620))
        m = self.wait(3, lambda: self.new_windows(base))[0]
        time.sleep(.3)
        base = set(self.windows())
        self.click(m, 80, 507)
        m = self.wait(3, lambda: self.new_windows(base))[0]
        time.sleep(.3)
        self.click(m, 90, 66)
        f = lambda: [c for c in children(self.main) if c not in kids and rect(c)[2] - rect(c)[0] > 1000 and rect(c)[3] - rect(c)[1] > 22]
        assert self.wait(5, lambda: self._editing() and f()), self.title()
        time.sleep(.4)
        e = f()[-1]
        self._type_lines(e, 0, code.split('\n'), first=True)
        self._leave_st(e)

    def edit_st(self, line, current, changes, right=0):
        """改第 line 行、往右 right 格的那個 ST／腳本框裡的幾行，其他行不動。

        current：框裡現在的全文（從匯出的 HTML 拿，見 kvparse.st_blocks）
        changes：[(動作, 原本那一行, 新的文字)]，動作是 replace／after／before／delete。
                 「原本那一行」在 current 裡要剛好出現一次；新的文字照原行的縮排往下算"""
        src = current.replace('\r', '').split('\n')
        todo = []
        for act, anchor, *new in changes:
            q = [i for i, s in enumerate(src) if s.strip() == anchor.strip()]
            assert len(q) == 1, '「%s」出現 %d 次' % (anchor, len(q))
            todo.append((q[0], act, new[0] if new else ''))
        assert all(i or act != 'before' for i, act, _ in todo), '第一行前面不能用 before，改用 replace 帶兩行'
        self.goto(line)
        v = self._view()
        send(v, 0x07)
        if right:
            key(v, VK['right'], right)
        kids = set(children(self.main))
        key(v, VK['enter'])
        assert self.wait(5, self._editing), (self.title(), [self.describe(h) for h in self.popups()])
        time.sleep(.5)
        e = [c for c in children(self.main) if c not in kids and rect(c)[2] - rect(c)[0] > 300 and rect(c)[3] - rect(c)[1] > 22][-1]
        at = 0
        for i, act, new in sorted(todo, key=lambda z: -z[0]):      # 從下往上改，上面的行號才不會變
            go = i - 1 if act == 'before' else i
            key(e, VK['down' if go > at else 'up'], abs(go - at), .006)
            key(e, VK['end'])
            self.idle()
            at, s, lv = go, src[go], indent_level(src[i])
            lines = [('    ' * lv + x) if x.strip() else x for x in new.split('\n')]
            if act in ('replace', 'delete'):
                key(e, VK['back'], len(s.strip()) + len(s) - len(s.rstrip()), .006)
                self.idle()
            if act == 'replace':
                type_chars(e, lines[0].strip())
                self._type_lines(e, lv, lines[1:])
                at += len(lines) - 1
            elif act == 'delete':
                key(e, VK['back'], indent_level(s) + 1, .006)
                at = max(0, i - 1)
            else:
                self._type_lines(e, indent_level(s), lines)
                at += len(lines)
            self.idle()
        self._leave_st(e)

    # ---------- 表格（結構、變數） ----------
    def _edits(self, grid, root):
        return [c for c in children(root) if (cls(c) == 'Edit' or '.Edit.' in cls(c)) and U.IsChild(W.HWND(grid), W.HWND(c))]

    def _cell(self, grid, root, s):
        f = lambda: self._edits(grid, root)
        if not f():
            key(grid, VK['f2'])
        e = self.wait(2, f)
        assert e, '沒有輸入框：' + s
        set_text(e[0], s)
        time.sleep(.2)
        assert text(e[0]) == s
        key(e[0], VK['enter'])
        self.wait(.6)

    def _cell_text(self, grid):
        f = lambda: self._edits(grid, self.main)
        key(grid, VK['f2'])
        e = self.wait(1, f)
        if not e:
            return None
        t = text(e[0])
        key(e[0], VK['esc'])
        self.wait(.3)
        return t

    def _move(self, grid, name, n=1):
        key(grid, VK[name], n, .1)
        self.wait(.15)

    def _open_grid(self, name):
        self.open_module(name)
        self.no_popup()
        g = self._view(530, 300)
        send(g, 0x07)
        return g

    def add_struct(self, name, members):
        """新增結構。members：[(名稱, 型別)]"""
        m = self._context('結構')
        self.click(m, 60, 83)
        f = lambda: [h for h in self.windows() if text(h, 100) == '創建一個新結構']
        d = self.wait(4, f)[0]
        time.sleep(.5)
        e = next(c for c in children(d) if text(c, 100) == 'NewStructure')
        set_text(e, name)
        time.sleep(.3)
        self.press(d, 'OK')
        self.wait(2.5)
        self.no_popup()
        g = self._view(530, 182)
        send(g, 0x07)
        for n, (a, b) in enumerate(members):
            if n:
                self._move(g, 'down')
                self._move(g, 'left', 2)
            self._cell(g, self.main, a)
            self._cell(g, self.main, b)

    def add_member(self, struct_name, name, typ):
        """在現有結構最後面加一個成員。加在中間會讓別的程式（例如人機）記的位址移位"""
        g = self._open_grid(struct_name)
        self._move(g, 'pgdn', 8)
        self._move(g, 'left', 3)
        for _ in range(3):
            t = self._cell_text(g)
            if t == '':
                break
            self._move(g, 'down')
        assert t == '', '最後一列不是空的：%r' % t
        self._cell(g, self.main, name)
        self.wait(1.2)
        g = self._open_grid(struct_name)          # 填完一格畫面會跳到別的模組，要重新打開，不然會出 ASSERT
        self._move(g, 'pgdn', 8)
        self._move(g, 'left', 3)
        for _ in range(4):
            if self._cell_text(g) == name:
                break
            self._move(g, 'up')
        else:
            raise RuntimeError('找不到剛加的 ' + name)
        self._move(g, 'right')
        if self._cell_text(g) != typ:
            self._cell(g, self.main, typ)
            self.wait(1.2)
        self.no_popup()

    def add_global(self, name, typ):
        """在全域變數表最後面加一個"""
        self.open_module('變數')
        w = next(h for h in self.windows() if text(h, 100) == '變數編輯')
        g = next(c for c in children(w) if text(c, 60) == 'kvVariableGrid1')
        send(g, 0x07)
        self.wait(.4)
        self._move(g, 'pgdn', 12)
        self._move(g, 'down', 6)
        key(g, VK['f2'])
        e = self.wait(2, lambda: self._edits(g, w))
        assert e and text(e[0]) == '', '最後一列不是空的'
        self._cell(g, w, name)
        self._cell(g, w, typ)
        U.PostMessageW(w, 0x10, 0, 0)
        self.wait(.8)

    def add_module(self, name, local_vars=()):
        """新增「每次掃描執行型模組」。local_vars：[(名稱, 型別)]"""
        m = self._context('每次掃描執行型模組')
        self.click(m, 60, 128)
        d = self.wait(4, lambda: self.dialogs('新建程式'))[0]
        time.sleep(.4)
        e = next(c for c in children(d) if cls(c) == 'Edit')
        set_text(e, name)
        time.sleep(.3)
        self.press(d, 'OK')
        self.wait(2.5)
        self.no_popup()
        if local_vars:
            self.click(self.main, 1919, 140)      # 展開變數區塊
            f = lambda: [c for c in children(self.main) if text(c, 60) == 'kvVariableGrid1']
            g = self.wait(4, f)[0]
            self.wait(.5)
            send(g, 0x07)
            for n, (a, b) in enumerate(local_vars):
                if n:
                    self._move(g, 'down')
                    self._move(g, 'left', 2)
                self._cell(g, self.main, a)
                self._cell(g, self.main, b)
            self.click(self.main, 1919, 140)
            self.wait(1)

    # ---------- 轉換、存檔、匯出 ----------
    def convert(self):
        """轉換整個專案，回傳 Result。ok＝沒有錯誤（警告看 messages）"""
        self.menu(MENU_CONVERT, (60, 13))
        d = self.wait(90, lambda: self.dialogs('轉換結果'))[0]
        time.sleep(.4)
        lines = self.describe(d)[1]
        self.press(d, 'OK')
        self.wait(1.2)
        msgs = []
        for c in children(self.main):
            if 'SysTreeView32' in cls(c) and c != self.tree:
                msgs += [t for depth, t, _ in self.walk(c, 1) if depth and '■' not in t]
        return Result(any('轉換成功' in s for s in lines), next((s for s in lines if '步數' in s), ''), msgs)

    def save(self):
        """存到複本裡（不是原本的專案）"""
        self.click(self.main, 77, 69)
        assert self.wait(10, lambda: '*' not in self.title()), '沒有存成功'
        self.wait(1.5)
        self.no_popup()

    def copy_to(self, dst):
        """把存好的複本放到新資料夾。資料夾不能已經存在"""
        assert '*' not in self.title(), '還沒存檔'
        shutil.copytree(self.project, dst)

    def export_html(self, out):
        """全部匯出 HTML，給 kvparse.py 用。回傳 (檔案數, 跳過的功能塊)。

        有密碼的功能塊一律按取消，不會匯出"""
        out = os.path.abspath(out)
        os.makedirs(out, exist_ok=True)
        named = lambda t: [h for h in self.windows() if text(h, 100) == t]
        self.menu(MENU_FILE, (84, 379), (60, 13))
        d = self.wait(5, lambda: self.dialogs('HTML'))[0]
        time.sleep(.5)
        e = next(c for c in children(d) if cls(c) == 'Edit')
        set_text(e, out)
        assert text(e) == out
        self.press(d, 'OK')
        d = self.wait(8, lambda: named('HTML匯出'))[0]
        time.sleep(.6)
        self.press(d, 'OK')
        skipped, count, still, end = [], -1, time.time(), time.time() + 600
        while time.time() < end and time.time() - still < 30:
            p = named('密碼解除')
            if p:
                skipped.append(self.describe(p[0])[1][0])
                self.press(p[0], '取消')
                time.sleep(.5)
            n = len(os.listdir(out))
            if p or n != count:
                count, still = n, time.time()
            done = self.dialogs('KV STUDIO')          # 有跳過的就會說「HTML匯出失敗」，正常
            if done:
                self.press(done[0], '確定')
                break
            time.sleep(.1)
        return len(os.listdir(out)), skipped
