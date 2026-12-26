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

選單和按鈕的位置都在 layout.py。結構和變數的動作在 tables.py。
"""
import glob, os, shutil, struct, tempfile, time
from collections import namedtuple
from hiddenwin import *
from layout import *
from tables import Tables

Result = namedtuple('Result', 'ok steps messages')      # messages：錯誤和警告，每一行一個


def crlf(s):
    return s.strip('\n').replace('\r', '').replace('\n', '\r\n')


def indent_level(s):
    w = s[:len(s) - len(s.lstrip(' \t'))]
    return w.count('\t') + w.count(' ') // 4


class KvStudio(Tables, HiddenApp):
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
            self.wait(1)
            self.mem = K.VirtualAllocEx(self.hp, None, 8192, 0x3000, 4)      # 讀樹狀清單要用對方的記憶體
            w = C.c_int(0)
            K.IsWow64Process(self.hp, C.byref(w))
            self.is32 = bool(w.value)
            trees = [c for c in children(self.main) if 'SysTreeView32' in cls(c)]
            self.tree = max(trees, key=lambda c: rect(c)[3] - rect(c)[1])
            assert self.wait(60, lambda: any(t == '功能塊' for t in self.names(0))), '專案樹沒有載完'
            self.idle(1)                         # 還在載入的時候點，會沒有反應，讀到的都是空的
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
        self._leave_comment()
        for _ in range(4):
            base = set(self.windows())
            self.click(self.main, x, MENU_Y)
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
            self.click(self.main, *BLANK)        # 把選單收起來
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

    def names(self, depth=9):
        """專案樹裡所有的名稱"""
        return [t for _, t, _ in self.walk(depth=depth)]

    def _item(self, name):
        """樹上的位置。樹上會把模組的注釋接在名稱後面（名稱:注釋），只給名稱也找得到"""
        L = self.walk(depth=9)
        q = [i for _, t, i in L if t == name] or [i for _, t, i in L if t.startswith(name + ':')]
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
        self.wait(1.5)
        self.idle()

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

    def _item_menu(self, name, at, sure=''):
        """在樹上按右鍵，點 at 那一項，回傳跳出來的視窗。sure：視窗上要有這句話才按確定"""
        m = self._context(name)
        base = set(self.windows())
        self.click(m, *at)
        d = self.wait(5, lambda: [h for h in self.new_windows(base) if cls(h) != cls(m)])
        assert d, '選了沒有反應'
        self.wait(.4)
        if not sure:
            return d[0]
        said = self.describe(d[0])[1]
        assert any(sure in s for s in said), said
        self.press(d[0], '確定')
        self.wait(1.2)
        self.no_popup()

    def rename_module(self, old, new):
        d = self._item_menu(old, TREE_MODULE_RENAME)
        assert text(d, 60) == '程式屬性', self.describe(d)
        e = [c for c in children(d) if cls(c) == 'Edit' and text(c, 100) == old.split(':')[0]]
        assert e, self.describe(d)
        set_text(e[0], new)
        time.sleep(.2)
        assert text(e[0], 100) == new
        self.press(d, 'OK')
        self.wait(1.2)
        self.no_popup()

    def delete_module(self, name):
        """刪模組或功能塊"""
        self._item_menu(name, TREE_MODULE_DELETE, '可以將程式完全刪除嗎')

    # ---------- 階梯圖 ----------
    def _view(self, x=LADDER[0], y=LADDER[1]):
        l, t, _, _ = rect(self.main)
        return self.deepest(self.main, l + x, t + y)

    def goto(self, line):
        """跳到行編號。編輯區用滑鼠點不動游標，只能走選單「跳轉」。"""
        f = lambda: self.dialogs('跳到指定行')
        if not f():
            self.menu(EDIT, *EDIT_GOTO)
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
        self.menu(EDIT, *EDIT_LIST)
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
        """第 line 行那一條的助記符。注釋、書籤、ST 框讀到的是空字串"""
        self.goto(line)
        return self._rung(lambda now: None)

    def find_rung(self, line, must, span=24):
        """在第 line 行附近找助記符裡有 must 的那一條，回傳 (行號, 助記符)。

        畫面上的行號會跟匯出的差幾行（ST 框收起來只算一行），改之前用內容找比較保險。"""
        for d in [0] + [s * k for k in range(1, span + 1) for s in (1, -1)]:
            if line + d > 0:
                now = self.read_rung(line + d)
                if must in now:
                    return line + d, now
        raise LookupError('第 %d 行附近找不到「%s」' % (line, must))

    def delete_rung(self, line, old):
        """刪掉一整條。內容和 old 不一樣就不刪"""
        now = self.read_rung(line)
        assert crlf(now) == crlf(old), '不是這一條：%r' % now
        self.menu(EDIT, *EDIT_DELETE_ROW)
        self.wait(.6)
        for d in self.dialogs('KV STUDIO'):
            said = self.describe(d)[1]
            assert not any('不能' in s for s in said), said
            self.press(d, next(b for b in ('確定', '是') if any(s.replace('&', '').startswith(b) for s in said)))
            self.wait(.4)
        self.no_popup()

    def set_comment(self, line, old, new):
        """把第 line 行的注釋或書籤整段換掉。

        這個框讀不到內容，old 只用來算要刪幾個字；改完要匯出文字來對。"""
        self.goto(line)
        v = self._view()
        kids = set(children(self.main))
        key(v, VK['enter'])
        f = lambda: [c for c in children(self.main) if c not in kids and rect(c)[2] - rect(c)[0] > 300 and rect(c)[3] - rect(c)[1] > 22]
        assert self.wait(4, lambda: '注釋編輯中' in self.title() and f()), '第 %d 行不是注釋' % line
        self.wait(.4)
        e = f()[-1]
        key(e, VK['down'], old.count('\n') + 2, .01)
        key(e, VK['end'])
        self.idle()
        key(e, VK['back'], len(old) + 20, .006)
        self.idle()
        for n, s in enumerate(new.split('\n')):
            if n:
                key(e, VK['enter'])
            type_chars(e, s)
        self.idle()
        self._leave_comment()
        self.no_popup()

    def _leave_comment(self):
        """停在注釋裡的時候選單打不開，先按 Esc 離開（內容會留著）"""
        for _ in range(4):
            if '注釋編輯中' not in self.title():
                return
            size = lambda c: (rect(c)[2] - rect(c)[0], rect(c)[3] - rect(c)[1])
            wide = [c for c in children(self.main) if '.Window.8.' in cls(c) and size(c)[0] > 1000 and size(c)[1] > 22 and rect(c)[1] > 110]      # 110 以上是選單和工具列
            key(min(wide, key=lambda c: size(c)[0] * size(c)[1]), VK['esc'])      # 最小的那個就是注釋的框
            self.wait(.5)
        raise RuntimeError('離不開注釋')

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
        self.menu(EDIT, *EDIT_INSERT_ROW)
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
        l, t, _, _ = rect(v)                      # 照階梯圖算，上面的變數表展開時才不會按錯
        U.PostMessageW(v, 0x7B, v, (t + 90) << 16 | (l + 190))
        m = self.wait(3, lambda: self.new_windows(base))[0]
        time.sleep(.3)
        base = set(self.windows())
        up, sub = RUNG_ST
        self.click(m, 80, rect(m)[3] - rect(m)[1] + up)
        m = self.wait(3, lambda: self.new_windows(base))[0]
        time.sleep(.3)
        if rect(m)[3] - rect(m)[1] < 200:         # 這種專案的選單少兩項，照原本的位置會按到別的
            for _ in range(2):
                self.click(self.main, *BLANK)
                self.wait(.3)
            raise RuntimeError('這個專案是用「標號」寫的，沒有 ST，只有腳本')
        self.click(m, *sub)
        f = lambda: [c for c in children(self.main) if c not in kids and rect(c)[2] - rect(c)[0] > 1000 and rect(c)[3] - rect(c)[1] > 22]
        assert self.wait(5, lambda: self._editing() and f()), self.title()
        time.sleep(.4)
        e = f()[-1]
        self._type_lines(e, 0, code.split('\n'), first=True)
        self._leave_st(e)

    def edit_st(self, line, current, changes, right=0):
        """改第 line 行、往右 right 格的那個 ST／腳本框裡的幾行，其他行不動。

        current：框裡現在的全文（從匯出的 HTML 拿，見 kvparse.st_blocks）
        changes：[(動作, 原本那一行, 新的文字)]，動作是 replace／after／before／delete／append（接在那一行後面）。
                 「原本那一行」在 current 裡要剛好出現一次；新的文字照原行的縮排往下算

        框裡的字讀不到，這裡不會核對 current。行號算錯時會改到隔壁的框，轉換也不會報錯，
        所以改完一定要匯出，用 kvdiff.py 逐行看。"""
        src = current.replace('\r', '').split('\n')
        todo = []
        for act, anchor, *new in changes:
            q = [i for i, s in enumerate(src) if s.strip() == anchor.strip()]
            assert len(q) == 1, '「%s」出現 %d 次' % (anchor, len(q))
            todo.append((q[0], act, new[0] if new else ''))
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
            if act == 'before' and i == 0:                         # 第一行前面沒有行可以接，改成重打第一行
                act, new = 'replace', new + '\n' + src[0].strip()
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
            elif act == 'append':
                type_chars(e, new)
            else:
                self._type_lines(e, indent_level(s), lines)
                at += len(lines)
            self.idle()
        self._leave_st(e)

    def add_module(self, name, local_vars=()):
        """新增「每次掃描執行型模組」，放在最後一個。local_vars：[(名稱, 型別)]。裡面是空的，END 和 ENDH 要自己加"""
        m = self._context('每次掃描執行型模組')
        self.click(m, *TREE_MODULE_NEW)
        d = self.wait(4, lambda: self.dialogs('新建程式'))[0]
        time.sleep(.4)
        e = next(c for c in children(d) if cls(c) == 'Edit')
        set_text(e, name)
        time.sleep(.3)
        self.press(d, 'OK')
        self.wait(2.5)
        self.no_popup()
        if local_vars:
            self.open_module(name)
        for a, b in local_vars:
            self.add_local(a, b)

    # ---------- 整個專案替換 ----------
    def _replace_all(self, tab, pairs, options):
        """編輯→查找/替換→全部替換。回傳每一組跳出來的訊息"""
        self.menu(EDIT, *EDIT_FIND)
        d = self.wait(5, lambda: [h for h in self.windows() if text(h, 60) == '查找/替換'])
        assert d, '查找視窗沒有出來。先用 open_module 打開任何一個模組'
        d = d[0]
        self.wait(.6)
        if tab:
            self.click(d, *tab)
            self.wait(.7)
        seen = lambda kind: [c for c in children(d) if kind(cls(c)) and U.IsWindowVisible(W.HWND(c))]
        button = lambda s: next(c for c in seen(lambda k: '.Button.' in k) if text(c, 60).startswith(s))
        for name, on in options:
            c = button(name)
            if ticked(c) != on:
                U.PostMessageW(c, 0xF5, 0, 0)
                self.wait(.3)
            assert ticked(c) == on, name
        out = []
        for a, b in pairs:
            e = sorted((c for c in seen(lambda k: k == 'Edit' or '.Edit.' in k) if rect(c)[0] < rect(d)[0] + 450), key=lambda c: rect(c)[1])[:2]
            for c, s in zip(e, (a, b)):
                set_text(c, s)
            self.wait(.3)
            assert [text(c, 400) for c in e] == [a, b], [text(c, 400) for c in e]
            U.PostMessageW(button('全部替換'), 0xF5, 0, 0)
            self.wait(40, lambda: self.dialogs('KV STUDIO'))
            self.wait(.3)
            said = []
            for h in self.dialogs('KV STUDIO'):
                labels = [s.replace('&', '') for s in self.describe(h)[1]]
                said += labels
                self.press(h, next(b for b in ('確定', '是', 'OK') if any(s.startswith(b) for s in labels)))
            out.append((a, b, [s for s in said if s not in ('確定', '是(Y)', '否(N)', 'OK', '取消')]))
            self.wait(.5)
        U.PostMessageW(button('關閉'), 0xF5, 0, 0)
        self.wait(.6)
        self.no_popup()
        return out

    def replace_device(self, pairs):
        """整個專案的元件（變數、位址）換名。pairs：[(前, 後)]"""
        return self._replace_all(None, pairs, [('整個專案', True)])

    def replace_text(self, pairs):
        """整個專案的文字替換：行注釋、ST、腳本、字串一起換。不換程式名稱，大小寫要一樣"""
        return self._replace_all(FIND_TEXT_TAB, pairs, [('整個專案', True), ('替換為以下', True), ('程式名稱', False), ('區分大小寫', True)])

    # ---------- 轉換、存檔、匯出 ----------
    def convert(self):
        """轉換整個專案，回傳 Result。ok＝沒有錯誤（警告看 messages）"""
        self.menu(CONVERT, *CONVERT_ALL)
        failed = lambda: [h for h in self.dialogs() if any('轉換失敗' in s for s in self.describe(h)[1])]
        d = self.wait(120, lambda: self.dialogs('轉換結果') or failed())
        assert d, '轉換沒有反應'
        self.wait(.4)
        lines = self.describe(d[0])[1]
        self.press(d[0], 'OK' if any(s.replace('&', '') == 'OK' for s in lines) else '確定')
        self.wait(1.2)
        msgs = []
        for c in children(self.main):
            if 'SysTreeView32' in cls(c) and c != self.tree:
                msgs += [t for depth, t, _ in self.walk(c, 1) if depth and '■' not in t]
        ok = any('轉換成功' in s for s in lines) and not any('轉換失敗' in s for s in lines)
        return Result(ok, next((s for s in lines if '步數' in s), ''), msgs)

    def save(self):
        """存到複本裡（不是原本的專案）。

        存檔的瞬間標題會變成空白，只看「沒有 *」會以為存好了，拿到的還是舊檔。
        所以要等標題回來、沒有 *，而且檔案不再變。"""
        def files():
            L = [os.path.join(self.project, f) for f in os.listdir(self.project)]
            return sorted((f, os.path.getmtime(f), os.path.getsize(f)) for f in L)
        clean = lambda: '[' in self.title() and '*' not in self.title()
        self.click(self.main, *SAVE)
        assert self.wait(30, clean), '沒有存成功'
        before = None
        for _ in range(40):
            self.wait(1.5)
            now = files()
            if now == before and clean():
                return self.no_popup()
            before = now
        raise RuntimeError('檔案一直在變')

    def copy_to(self, dst):
        """把存好的複本放到新資料夾。資料夾不能已經存在"""
        assert '[' in self.title() and '*' not in self.title(), '還沒存檔'
        shutil.copytree(self.project, dst)

    def export_html(self, out):
        """全部匯出 HTML，給 kvparse.py 用。回傳 (檔案數, 跳過的功能塊)。

        有密碼的功能塊一律按取消，不會匯出"""
        out = os.path.abspath(out)
        os.makedirs(out, exist_ok=True)
        named = lambda t: [h for h in self.windows() if text(h, 100) == t]
        self.menu(FILE, *FILE_EXPORT_HTML)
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

    def export_text(self, out):
        """匯出 HTML 再轉成文字，放到 out（不能已經存在）。回傳跳過的功能塊"""
        import kvparse
        os.makedirs(out)
        tmp = tempfile.mkdtemp(prefix='kvhtml_')
        try:
            skipped = self.export_html(tmp)[1]
            kvparse.convert(tmp, out)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return skipped
