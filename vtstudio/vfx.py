"""不開 VT STUDIO，直接讀寫 .vfx 人機檔。格式說明在 VFX_FORMAT.md。

**非官方**：格式是比對自己的檔看出來的。只處理複本；改完一定要用 examples/check_panel.py 真的打開檢查。

    doc = Vfx.open('panel.vfx')
    print(doc.pages())                        # {頁號: 頁名}
    for x in doc.links(): print(x)            # 第幾頁接到第幾台 PLC 的哪個號
    for t in doc.texts(100): print(t)
    doc.retext(100, '啟動', '開始')
    doc.save('panel_new.vfx')                 # 一定要存成新檔，不會覆蓋

壓縮和解壓縮靠 lzh.js，所以要裝 Node.js；其他只用 Python 標準函式庫。
"""
import bisect, itertools, os, re, struct, subprocess, tempfile, zlib
from collections import namedtuple
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
Element = namedtuple('Element', 'type start end name')
Text = namedtuple('Text', 'start x y w h text')
Var = namedtuple('Var', 'name number type struct strlen owner dims init')
Link = namedtuple('Link', 'page plc type number')               # page 是 None：不在頁裡，例如警報清單
BOOL, INT, DINT, UINT, UDINT, REAL, STRING, STRUCT = 0x12C, 0x12D, 0x12E, 0x12F, 0x130, 0x131, 0x133, 0x15E
UINT_BIT0 = 0x142                                                # UINT 的第 0 位，號跟那個 UINT 一樣
KINDS = {BOOL: 'BOOL', INT: 'INT', DINT: 'DINT', UINT: 'UINT', UDINT: 'UDINT', REAL: 'REAL'}
SIZES = {'BOOL': 1, 'REAL': 1, 'INT': 16, 'UINT': 16, 'DINT': 32, 'UDINT': 32}      # 佔幾個號；字串是 (長+2)//2

u16 = lambda b, p: struct.unpack_from('<H', b, p)[0]
u32 = lambda b, p: struct.unpack_from('<I', b, p)[0]
cells = lambda s: sum(1 if ord(c) < 0x2000 else 2 for c in s)      # 半形格數
NAME = re.compile(rb'\x89\x00....\x00\x00\x00\x00\x30\x00(..)\x01\x00\x09\x00', re.S)
LINK = re.compile(rb'(?=\x00([\x00-\x1f])\x00\x00(.\x01)(....)\x00\x00\x00\x00\x01\x00)', re.S)      # 第幾台、型別、號
# 每種元件第一個字：畫面上會用到的代號，見 VFX_FORMAT.md
KNOWN = {3, 4, 5, 6, 0x52, 0x54, 0x5A, 0x5B, 0x5C, 0x5F, 0x62, 0x68, 0x80, 0x81, 0x82, 0x83, 0x84, 0x86, 0xA0,
         0xB0, 0xB1, 0xB3, 0xB4, 0xB6, 0xB7, 0xBD, 0xBE, 0xBF, 0xC0, 0xC1, 0xC7}


def _lzh(*args):
    r = subprocess.run(['node', os.path.join(HERE, 'lzh.js'), *args], capture_output=True, text=True, encoding='utf-8')
    if r.returncode:
        raise RuntimeError(r.stdout + r.stderr)


def elements(c):
    """把一頁切成元件。每種元件長度不同，要從頭一個一個走；遇到不認得的就停下來丟例外，不要猜"""
    p, out, end = 132, [], len(c) - 2
    while p < end:
        t, s, nm = u16(c, p), p, ''
        if t == 0xEF: p += 16                                    # 呼叫共用頁
        elif t in (0x05, 0x06, 0x09, 0x63): p += 2               # 群組始／終、表格終、多語言文字終
        elif t == 0x62: p += 10                                  # 多語言文字始
        elif t == 0x12: p += 22                                  # 表格
        elif t == 0x81: p += 36
        elif t == 0x82: p += 38                                  # 方框
        elif t == 0x84: p += 36                                  # 圓
        elif t == 0x08 and c[p + 2:p + 6] == b'\0\0\7\0': p += 8 + u16(c, p + 6)
        elif t == 0x86 and c[p + 36:p + 38] == b'\x30\0':        # 文字
            n = u16(c, p + 38)
            nm = bytes(c[p + 44:p + 42 + n]).decode('utf-16le')
            p += 44 + n
        elif t == 0x80 and c[p + 26:p + 28] == b'\x30\0': p += 34 + u16(c, p + 28)
        elif t in (0xBD, 0xBE) and c[p + 22:p + 24] == b'\7\0': p += 26 + u16(c, p + 24)      # 圖
        else:                                                    # 其他的都以「名稱＋定位點」結尾
            m = NAME.search(c, p)
            if not m:
                raise ValueError('第 %d 位元組不認得：%s' % (p, bytes(c[p:p + 24]).hex(' ', 2)))
            q = m.end() + u16(m[1], 0)
            nm = bytes(c[m.end():q - 2]).decode('utf-16le')
            if c[q:q + 2] == b'\7\0': q += 4 + u16(c, q + 2)
            q += 4
            if u16(c, q) == 7: q += 4 + u16(c, q + 2)            # 數值：屬性在定位點後面
            k = u16(c, q) if q < len(c) - 1 else None
            if q >= end: pass
            elif k == 0: q += 2
            elif k == 2 and c[q + 3:q + 6] == b'\0\0\0': q += 6
            elif k == 5 and u16(c, q + 2) == 1: q += 8
            elif k not in KNOWN:
                raise ValueError('「%s」後面不認得：%s' % (nm, bytes(c[q:q + 24]).hex(' ', 2)))
            p = q
        out.append(Element(t, s, p, nm))
    if p != end:
        raise ValueError('長度對不上 %d／%d' % (p, end))
    return out


class VarTable:
    """人機檔裡的 PLC 變數表。元件記的是「號」，不是名稱：號 ＝ 全域變數的號 ＋ 每一層成員的號。

    所以在現有結構中間或後面加成員，後面所有變數的號都會移位，人機就會接到別的變數。
    新變數一律放在新的結構、加在表的最後面。"""

    def __init__(self, data):
        self.p, x = 4, data

        def s():
            n = u32(x, self.p)
            self.p += 4 + 2 * n
            return x[self.p - 2 * n:self.p - 2].decode('utf-16le') if n else ''

        def var(member):
            nm = s()
            num, ty, sid, sl = struct.unpack_from('<IHHH', x, self.p)
            self.p += 10
            own = None
            if member:
                own = u16(x, self.p)
                self.p += 2
            return Var(nm, num, ty, sid, sl, own, s(), s())
        self.globals = [var(False) for _ in range(u32(x, 0))]
        n, self.structs = u32(x, self.p), {}
        self.p += 4
        for _ in range(n):
            nm = s()
            sid, size = struct.unpack_from('<HI', x, self.p)
            self.p += 6
            self.structs[sid] = (nm, size)
        n = u32(x, self.p)
        self.p += 4
        self.members = [var(True) for _ in range(n)]

    def size(self, v):
        """一個元素佔幾個號：BOOL 1、UINT 16、DINT 32、REAL 1、字串 (長+2)//2，結構照表"""
        if v.type == STRUCT: return self.structs[v.struct][1]
        if v.type == STRING: return (v.strlen + 2) // 2
        return SIZES.get(KINDS.get(v.type), 16)

    def leaves(self):
        """[(名稱, 型別, 號)]，展開到最底層，寫法跟 KV STUDIO 匯出的 Variable.txt 一樣"""
        inside, out = {}, []
        for m in self.members:
            inside.setdefault(m.owner, []).append(m)

        def walk(group, off, pre):
            for v in group:
                index = itertools.product(*(range(int(d)) for d in v.dims.split(','))) if v.dims else [()]
                for i, k in enumerate(index):
                    name = pre + v.name + ('[%s]' % ','.join(map(str, k)) if k else '')
                    n = off + v.number + i * self.size(v)
                    if v.type == STRUCT:
                        walk(inside.get(v.struct, []), n, name + '.')
                    else:
                        out.append((name, 'STRING[%d]' % v.strlen if v.type == STRING else KINDS.get(v.type, '型別 %x' % v.type), n))
        walk(self.globals, 0, '')
        return out

    def unsorted(self):
        """沒有照名稱排的全域變數和結構。有的話，電腦上看不出來，機台會跳 COM Runtime Internal Error"""
        groups = [self.structs[k][0] for k, _ in itertools.groupby(m.owner for m in self.members)]
        return [b for L in ([v.name for v in self.globals], groups) for a, b in zip(L, L[1:]) if a.upper() > b.upper()]

    def find(self, path):
        """'馬達.站[3].速度' → (型別, 號)"""
        off, group, v = 0, self.globals, None
        for part in path.split('.'):
            m = re.match(r'(.*?)(?:\[([\d,]+)\])?$', part)
            q = [x for x in group if x.name.lower() == m[1].lower()]
            if len(q) != 1: raise KeyError(path)
            v = q[0]
            off += v.number
            if m[2]:
                k = 0
                for i, d in zip(map(int, m[2].split(',')), map(int, v.dims.split(','))):
                    if i >= d: raise IndexError(path)
                    k = k * d + i
                off += k * self.size(v)
            group = [x for x in self.members if x.owner == v.struct] if v.type == STRUCT else []
        return v.type, off


class Vfx:
    def __init__(self, raw, ref=None):
        self.raw, self.ref, self.new = raw, ref, {}
        self._pg = raw.index(b'PG\0\4', 5000)
        p = self._sc = self._pg + 8 + u32(raw, self._pg + 4) + 4
        assert raw[p:p + 4] == b'SC\0\4'
        q, self._at = p + 8, {}
        for _ in range(u32(raw, p + 4)):                         # 每頁：序號、長度、識別碼、內容、版本 2
            slot, n = struct.unpack_from('<II', raw, q)
            self._at[slot] = (q + 8, n)
            q += 12 + n
        self._table = {}
        for i in range((u32(raw, self._pg + 4) - 16) // 82):     # 頁表：每筆 82 位元組
            r = raw[self._pg + 24 + 82 * i:self._pg + 24 + 82 * (i + 1)]
            w = struct.unpack('<8H', r[66:82])
            if w[1] != 0xFFFF and w[5] not in self._table:
                self._table[w[5]] = (w[1], r[:66].decode('utf-16le', 'replace').split('\0')[0])

    @classmethod
    def open(cls, path):
        with tempfile.TemporaryDirectory() as d:
            _lzh('x', path, os.path.join(d, 'raw'))
            return cls(Path(d, 'raw').read_bytes(), os.path.abspath(path))

    def pages(self):
        return {no: nm for no, (slot, nm) in sorted(self._table.items()) if slot in self._at}

    def page(self, no):
        if no not in self.new:
            o, n = self._at[self._table[no][0]]
            return self.raw[o:o + n + 4]
        return self.new[no]

    def set_page(self, no, content):
        elements(content)                                        # 切不完就不要存
        self.new[no] = bytes(content)

    def texts(self, no):
        """只有靜態文字，不含按鍵上的字"""
        c = self.page(no)
        return [Text(e.start, *struct.unpack_from('<4h', c, e.start + 2), e.name) for e in elements(c) if e.type == 0x86]

    def retext(self, no, old, new):
        """換掉靜態文字（要剛好出現一次）。寬度照字數重算，左上角不動"""
        q = [t for t in self.texts(no) if t.text == old]
        assert len(q) == 1, '「%s」出現 %d 次' % (old, len(q))
        c, p = bytearray(self.page(no)), q[0].start
        size = u16(c, p + 14) // 4                               # 字級
        a = size * 2 // 3                                        # 半形一格寬
        assert abs(u16(c, p + 6) - (cells(old) * a + 1)) <= 1, '不是標準字寬，請在 VT STUDIO 裡改'
        c[p + 6:p + 8] = struct.pack('<H', cells(new) * a + 1)
        s = (new + '\0').encode('utf-16le')
        n = u16(c, p + 38)
        c[p + 44:p + 44 + n] = s
        c[p + 38:p + 40] = struct.pack('<H', len(s))
        self.set_page(no, c)

    def links(self):
        """畫面上每一個接到 PLC 變數的地方。直接寫元件位址（例如 DM100）的不算"""
        d = self.build() if self.new else self.raw
        va = d.index(b'VA\0\4', self._sc)
        spans = sorted((o, o + n, no) for no, (o, n) in ((no, (Vfx(d) if self.new else self)._at[slot]) for no, (slot, _) in self._table.items() if slot in self._at))
        starts, out = [s[0] for s in spans], []
        for m in LINK.finditer(d, 0, va):
            type = u16(m[2], 0)
            if BOOL <= type <= STRUCT:
                k = bisect.bisect_right(starts, m.start()) - 1
                page = spans[k][2] if k >= 0 and m.start() < spans[k][1] else None
                out.append(Link(page, m[1][0], type, u16(m[3], 0) << 16 | u16(m[3], 2)))
        return out

    def variables(self):
        """每台 PLC 一張 VarTable"""
        out, p = [], None
        for m in re.finditer(re.escape(b'VA\0\4'), self.raw):
            if self.raw[m.start() + 16:m.start() + 18] == b'\x78\x9c':
                p = m.start() + 4
        while p is not None:
            n, _, z = struct.unpack_from('<III', self.raw, p)
            if n - z not in (4, 5) or self.raw[p + 12:p + 14] != b'\x78\x9c': break      # 壓縮完是單數才補一個 0
            out.append(VarTable(zlib.decompress(self.raw[p + 12:p + 12 + z])))
            p += 8 + n
        return out

    def build(self):
        d = self.raw
        for (o, n), c in sorted(((self._at[self._table[no][0]], c) for no, c in self.new.items()), reverse=True):
            c = os.urandom(4) + c[4:]                            # 識別碼：每次改頁就換一個新的亂數
            d = d[:o - 4] + struct.pack('<I', len(c) - 4) + c + d[o + n + 4:]
        return d

    def save(self, path):
        """用原本那個檔的標頭包起來。path 不能已經存在"""
        assert not os.path.exists(path), '已經有這個檔：%s' % path
        with tempfile.TemporaryDirectory() as d:
            Path(d, 'raw').write_bytes(self.build())
            _lzh('c', os.path.join(d, 'raw'), self.ref, path)
