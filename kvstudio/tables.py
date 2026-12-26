"""結構和變數的表格：加、刪、改名、勾「保持」、匯出。KvStudio 會繼承這裡的動作，不用自己建立。

只有用「變數」寫的專案有這些表。用「標號」寫的舊專案，專案樹裡沒有「結構」和「變數」。
"""
import os, shutil, time
from hiddenwin import *
from layout import *

GRID = 'kvVariableGrid1'                # 變數表、區域變數表
ARGS = 'funcBlockParamVariableGrid1'    # 功能塊的引數表


class Tables:
    # ---------- 一格 ----------
    def _edits(self, grid, root):
        return [c for c in children(root) if (cls(c) == 'Edit' or '.Edit.' in cls(c)) and U.IsChild(W.HWND(grid), W.HWND(c))]

    def _cell(self, grid, root, s):
        """在目前這一格打字。電腦忙的時候第一次可能寫不進去，讀回來不一樣就再寫"""
        f = lambda: self._edits(grid, root)
        for _ in range(6):
            if not f():
                key(grid, VK['f2'])
            e = self.wait(3, f)
            assert e, '沒有輸入框：' + s
            set_text(e[0], s)
            self.idle()
            e = f()
            if e and text(e[0]) == s:
                break
        else:
            raise RuntimeError('寫不進去：' + s)
        key(e[0], VK['enter'])
        self.wait(.8)

    def _cell_text(self, grid, root=None):
        f = lambda: self._edits(grid, root or self.main)
        key(grid, VK['f2'])
        e = self.wait(1.2, f)
        if not e:
            return None
        t = text(e[0])
        key(e[0], VK['esc'])
        self.wait(2, lambda: not f())
        return t

    def _move(self, grid, name, n=1):
        key(grid, VK[name], n, .1)
        self.wait(.15)

    # ---------- 找到那一列 ----------
    def _named(self, name, root=None):
        return [c for c in children(root or self.main) if text(c, 60) == name and U.IsWindowVisible(W.HWND(c))]

    def _focus(self, grid):
        """鍵盤要先進到表格裡，不然按鍵會跑去階梯圖"""
        l, t, _, _ = rect(grid)
        x, y, _, _ = rect(self.main)
        send(grid, 0x07)
        self.click(self.main, l - x + 60, t - y + 30)
        self.wait(.4)

    def _seek(self, grid, name, root=None):
        """從第一列往下找，停在名稱是 name 的那一列"""
        for k, n in (('pgup', 60), ('up', 60), ('left', 10)):
            key(grid, VK[k], n, .01)
        self.idle()
        last = None
        while True:
            t = self._cell_text(grid, root)
            if t == name:
                return
            if not t or t == last:
                raise LookupError('表裡沒有「%s」' % name)
            last = t
            key(grid, VK['down'])

    def _delete_row(self, grid, name, root=None):
        """找到 name 那一列，刪掉。用鍵盤叫出右鍵選單，游標才不會換列"""
        self._seek(grid, name, root)
        base = set(self.windows())
        for _ in range(4):
            U.PostMessageW(grid, 0x7B, grid, -1)
            m = self.wait(2, lambda: [h for h in self.new_windows(base) if rect(h)[3] - rect(h)[1] > 200])
            if m:
                break
        assert m, '右鍵選單沒有出來'
        time.sleep(.2)
        high = rect(m[0])[3] - rect(m[0])[1]
        assert high in ROW_DELETE, '沒看過的右鍵選單，高 %d。量「刪除行」的位置，加進 layout.py 的 ROW_DELETE' % high
        self.click(m[0], 60, ROW_DELETE[high])
        d = self.wait(3, lambda: self.dialogs('KV STUDIO'))
        said = ' '.join(self.describe(d[0])[1]) if d else ''
        assert '要刪除所選行' in said or '是否刪除' in said, '按到別的選項：%r' % said
        self.press(d[0], '確定' if '要刪除所選行' in said else '是')
        self.wait(3, lambda: not self.dialogs('KV STUDIO'))
        self.wait(.4)
        assert not self.dialogs(), [self.describe(h) for h in self.dialogs()]

    # ---------- 結構 ----------
    def _open_grid(self, name):
        self.open_module(name)
        self.no_popup()
        g = self._view(*STRUCT_OPEN)
        send(g, 0x07)
        return g

    def add_struct(self, name, members):
        """新增結構型別。members：[(名稱, 型別)]。這只是型別，還要 add_global 才有變數"""
        m = self._context('結構')
        self.click(m, *TREE_STRUCT_NEW)
        f = lambda: [h for h in self.windows() if text(h, 100) == '創建一個新結構']
        d = self.wait(4, f)[0]
        time.sleep(.5)
        e = next(c for c in children(d) if text(c, 100) == 'NewStructure')
        set_text(e, name)
        time.sleep(.3)
        self.press(d, 'OK')
        self.wait(2.5)
        self.no_popup()
        g = self._view(*STRUCT_NEW)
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

    def rename_member(self, struct_name, old, new):
        """改成員名稱。用到它的程式和變數會自己跟著改"""
        g = self._open_grid(struct_name)
        self._seek(g, old)
        self._cell(g, self.main, new)
        self.wait(1.2)
        self.no_popup()

    def delete_member(self, struct_name, name):
        """刪成員。後面的成員位址會往前移，人機的變數表要重新匯入"""
        g = self._open_grid(struct_name)
        self._delete_row(g, name)

    def rename_struct(self, old, new):
        """改結構名稱。變數表和程式會自己跟著改，位址不變。

        結構剛加、剛改過，沒轉換就改名，KV STUDIO 會跳 Internal Error，之後什麼都不能做。所以先轉換"""
        if '*' in self.title():
            r = self.convert()
            assert r.ok, ('結構改名之前要先轉換，但是轉換有錯', r.messages)
        d = self._item_menu(old, TREE_STRUCT_RENAME)
        e = [c for c in children(d) if (cls(c) == 'Edit' or '.Edit.' in cls(c)) and text(c, 100) == old]
        assert len(e) == 1, self.describe(d)
        set_text(e[0], new)
        time.sleep(.3)
        assert text(e[0], 100) == new
        self.press(d, 'OK')
        self.wait(1.5)
        self.no_popup()

    def delete_struct(self, name):
        self._item_menu(name, TREE_STRUCT_DELETE, '確定要永久刪除[%s]結構' % name)

    # ---------- 全域變數 ----------
    def _globals(self, act):
        """打開變數編輯視窗，做完 act(表格, 視窗) 就關掉"""
        self.open_module('變數')
        w = self.wait(5, lambda: [h for h in self.windows() if text(h, 100) == '變數編輯'])[0]
        g = self._named(GRID, w)[0]
        send(g, 0x07)
        self.wait(.4)
        try:
            act(g, w)
        finally:
            U.PostMessageW(w, 0x10, 0, 0)
            self.wait(.8)
        self.no_popup()

    def add_global(self, name, typ, retain=False):
        """在全域變數表最後面加一個。retain＝勾「保持」，斷電還在"""
        def act(g, w):
            self._move(g, 'pgdn', 12)
            self._move(g, 'down', 6)
            assert self._cell_text(g, w) == '', '最後一列不是空的'
            self._cell(g, w, name)
            self._cell(g, w, typ)
            if retain:
                self._retain(g, w, name)
        self._globals(act)

    def set_retain(self, name):
        """勾或取消「保持」，按一次換一次。結果用 export_vars 看，畫面上看不準"""
        self._globals(lambda g, w: self._retain(g, w, name))

    def _retain(self, g, w, name):
        self._seek(g, name, w)
        self._move(g, 'right', 4)
        key(g, VK['space'])                       # 用滑鼠點這一格不準，要用鍵盤
        self.wait(.6)

    def delete_global(self, name):
        def act(g, w):
            self._delete_row(g, name, w)
        self._globals(act)

    # ---------- 區域變數、功能塊 ----------
    def _locals(self, act, fb=False):
        """展開目前這個模組上面的變數表，做完 act(表格) 就收起來"""
        shown = lambda: self._named(GRID) or self._named(ARGS)
        for _ in range(4):
            if shown():
                break
            self.click(self.main, *VARS)
            self.wait(4, shown)
        if fb:
            self.click(self.main, *VARS_TAB)       # 功能塊有「引數」和「變數」兩頁，這是「變數」
        g = self.wait(4, lambda: self._named(GRID))
        assert g, '區域變數表沒有打開'
        try:
            self._focus(g[0])
            act(g[0])
        finally:
            for _ in range(3):
                if not shown():
                    break
                self.click(self.main, *VARS)
                self.wait(1.5, lambda: not shown())
        self.no_popup()

    def add_local(self, name, typ, fb=False):
        """在目前打開的模組加一個區域變數。打開的是功能塊就給 fb=True。先 open_module"""
        def act(g):
            self._move(g, 'pgdn', 8)
            self._move(g, 'left', 3)
            for _ in range(3):
                t = self._cell_text(g)
                if t == '':
                    break
                self._move(g, 'down')
            assert t == '', '最後一列不是空的：%r' % t
            self._cell(g, self.main, name)
            self._cell(g, self.main, typ)
        for n in range(3):
            try:
                return self._locals(act, fb)
            except AssertionError:                # 按鍵偶爾會跑到階梯圖，跳出「直接輸入」視窗
                bad = [h for h in self.windows() if text(h, 60) == 'DirectInput']
                if n == 2 or not bad:
                    raise
                for h in bad:
                    self.press(h, '取消')
                self.wait(.8)

    def delete_local(self, name, fb=False):
        """刪目前打開的模組的區域變數"""
        def act(g):
            self._delete_row(g, name)
        self._locals(act, fb)

    def add_fb(self, name, args=()):
        """新增功能塊。args：[(名稱, 'IN'／'OUT'／'IN_OUT', 型別)]"""
        m = self._context('功能塊')
        self.click(m, *TREE_FB_NEW)
        d = self.wait(5, lambda: self.dialogs('新建程式'))[0]
        time.sleep(.5)
        assert any(cls(c) == 'ComboBox' and text(c, 40) == '功能塊' for c in children(d)), self.describe(d)
        set_text(next(c for c in children(d) if cls(c) == 'Edit'), name)
        time.sleep(.3)
        self.press(d, 'OK')
        self.wait(2.5)
        self.no_popup()
        if not args:
            return
        self.open_module(name)
        if not self._named(ARGS):
            self.click(self.main, *VARS)
        g = self.wait(4, lambda: self._named(ARGS))[0]
        self._focus(g)
        box = lambda: [c for c in children(self.main) if 'ComboBox' in cls(c) and U.IsChild(W.HWND(g), W.HWND(c))]
        for n, (a, way, typ) in enumerate(args):
            if n:
                self._move(g, 'down')
                self._move(g, 'left', 3)
            self._cell(g, self.main, a)
            if not box():
                key(g, VK['f2'])
            c = self.wait(2, box)[0]
            for _ in range(4):
                if text(c, 20) == way:
                    break
                key(c, VK['down'])
                time.sleep(.15)
            assert text(c, 20) == way, text(c, 20)
            key(c, VK['enter'])
            self.wait(.4)
            self._cell(g, self.main, typ)
        self.click(self.main, *VARS)
        self.wait(.8)
        self.no_popup()

    # ---------- 匯出 ----------
    def export_vars(self, out):
        """匯出變數和結構，每個一份文字檔（UTF-16、用 Tab 分開）。回傳檔名。

        Variable.txt 是全部的變數，其他是結構。人機用到的變數對不對得上，就比這個。"""
        out = os.path.abspath(out)
        os.makedirs(out, exist_ok=True)
        assert not os.listdir(out), '資料夾要是空的：已經有同名的檔會跳視窗停住'
        name = os.path.join(out, 'Variable.txt')

        def ask(path):
            base = set(self.windows())
            self.menu(FILE, *path)
            time.sleep(1)
            w = self.wait(8, lambda: [h for h in self.new_windows(base) if cls(h) == '#32770'])[0]
            time.sleep(.6)
            return base, w

        def done(base, w, until):
            for _ in range(80):
                q = [h for h in self.new_windows(base) if cls(h) == '#32770' and h != w]
                for h in q:
                    self.press(h, '確定')
                if q or until():
                    return self.wait(1)
                time.sleep(.5)
            raise RuntimeError('匯出沒有結束')
        base, w = ask(FILE_EXPORT_VARS)
        e = [c for c in children(w) if cls(c) == 'Edit' and text(c, 60) == 'Variable.txt'][0]
        set_text(e, name)
        assert text(e, 300) == name
        self.press(w, '存檔')
        done(base, w, lambda: os.path.exists(name))
        here = lambda: {f: os.path.getmtime(os.path.join(self.project, f)) for f in os.listdir(self.project) if f.endswith('.txt')}
        before = here()
        base, w = ask(FILE_EXPORT_STRUCTS)       # 固定匯到專案資料夾，做完沒有任何視窗，只能看檔案
        self.press(w, '確定')
        fresh, last = (lambda: {f: t for f, t in here().items() if before.get(f) != t}), None
        for _ in range(40):
            self.wait(1)
            now = fresh()
            if now and now == last:
                break
            last = now
        assert last, '結構沒有匯出來'
        for f in last:
            shutil.copy2(os.path.join(self.project, f), out)
            if f not in before:
                os.remove(os.path.join(self.project, f))
        self.no_popup()
        return sorted(os.listdir(out))

