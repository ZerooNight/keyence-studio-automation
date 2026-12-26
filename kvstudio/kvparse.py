"""把 KV STUDIO 匯出的 HTML 轉成好搜尋、好比對的文字。

用法：python -X utf8 kvparse.py <匯出的資料夾> <輸出資料夾>

每條迴路變成「[行號] IF 條件 THEN 動作」。符號：/X＝b 接點，↑X ↓X＝微分接點，[A = B]＝比較接點，
↑SET X＝線圈前有微分，##註解掉##＝在 KV STUDIO 被註解、不會執行。
"""
import glob, json, os, re, sys
from pathlib import Path
from html.parser import HTMLParser

VOID = {'img', 'meta', 'link', 'br', 'hr', 'input'}

class Node:
    __slots__ = ('tag', 'attrs', 'children', 'parent', 'text')
    def __init__(self, tag, attrs, parent):
        self.tag = tag; self.attrs = dict(attrs); self.children = []; self.parent = parent; self.text = ''
    def cls(self):
        return self.attrs.get('class', '') or ''
    def find_all(self, tag=None, cls=None, recursive=True):
        out = []
        for c in self.children:
            if (tag is None or c.tag == tag) and (cls is None or cls in c.cls().split()):
                out.append(c)
            if recursive:
                out.extend(c.find_all(tag, cls, True))
        return out

class DOM(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node('root', [], None); self.cur = self.root
    def handle_starttag(self, tag, attrs):
        n = Node(tag, attrs, self.cur); self.cur.children.append(n)
        if tag not in VOID:
            self.cur = n
    def handle_startendtag(self, tag, attrs):
        n = Node(tag, attrs, self.cur); self.cur.children.append(n)
    def handle_endtag(self, tag):
        if tag in VOID: return
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:
            self.cur = n.parent
    def handle_data(self, d):
        self.cur.text += d

def parse_dom(path):
    p = DOM(); p.feed(Path(path).read_text('utf-8')); return p.root

# ---------- cell parsing ----------
def divs(td, clsname):
    return [d for d in td.find_all('div') if clsname in d.cls().split()]

def title_of(d):
    return d.attrs.get('title', '')

def cell_info(td):
    c = td.cls()
    if c == '' and td.find_all('table'):
        inner = td.find_all('td')
        ops = []; title = ''; img = ''
        for t in inner:
            ii = cell_info(t)
            ops += ii['ops']; title = title or ii['title']; img = img or ii['img']
            c = ii['cls']
        return dict(cls=c, img=img, vl=None, ops=ops, title=title, cmts=[], cmtout=('CMTOUT' in img), colspan=int(td.attrs.get('colspan', 1) or 1), rowspan=int(td.attrs.get('rowspan', 1) or 1))
    if c == 'SCRIPT':
        d = td.find_all('div')
        txt = d[0].attrs.get('title', '') if d else ''
        kind = 'ST' if (d and 'STLayout' in d[0].cls()) else 'SCRIPT'
        return dict(cls='SCRIPT', img='', vl=None, ops=[], title=kind, script=txt, cmts=[], cmtout=False, colspan=int(td.attrs.get('colspan', 1) or 1), rowspan=1)
    imgs = [i.attrs.get('src', '').split('/')[-1].replace('.png', '') for i in td.find_all('img', recursive=False)]
    vl = None
    for i in td.find_all('img', recursive=False):
        k = i.cls()
        if k in ('VlineUp', 'VlineDown', 'VlineUpDown'):
            vl = k
    img = imgs[0] if imgs else ''
    ops = []
    for d in td.find_all('div'):
        k = d.cls().split()
        if 'Operand' in k:
            ops.append(title_of(d))
    titles = [title_of(d) for d in td.find_all('div') if 'Title' in d.cls().split()]
    cmts = [title_of(d) for d in td.find_all('div') if ('DeviceComment' in d.cls().split() or 'ArgComment' in d.cls().split())]
    return dict(cls=c, img=img, vl=vl, ops=ops, title=titles[0] if titles else '', cmts=cmts,
                cmtout=('CMTOUT' in img), colspan=int(td.attrs.get('colspan', 1) or 1),
                rowspan=int(td.attrs.get('rowspan', 1) or 1))

def parse_fb(td):
    """td containing nested FBTable."""
    inst = ''; name = ''
    for d in td.find_all('div'):
        k = d.cls().split()
        if 'FBInstanceName' in k: inst = title_of(d)
        if 'FBTitleCallOrStart' in k and not name: name = title_of(d)
    img = ''
    for i in td.find_all('img'):
        s = i.attrs.get('src', '')
        if 'FBCALL' in s: img = s.split('/')[-1].replace('.png', '')
    ins = []; outs = []
    for fbtd in td.find_all('td', cls='FB'):
        pass
    # rows of inner tables
    for tr in td.find_all('tr'):
        tds = [x for x in tr.children if x.tag == 'td' and 'FB' in x.cls().split()]
        if len(tds) == 2:
            a = tds[0]; b = tds[1]
            ka = ' '.join(d.cls() for d in a.find_all('div'))
            if 'FBDeviceIn' in ka:
                dev = [title_of(d) for d in a.find_all('div') if 'FBDeviceName' in d.cls().split()]
                par = [title_of(d) for d in b.find_all('div') if 'FBParamName' in d.cls().split()]
                ins.append((par[0] if par else '?', dev[0] if dev else '?'))
            elif 'FBParamOut' in ka:
                par = [title_of(d) for d in a.find_all('div') if 'FBParamName' in d.cls().split()]
                dev = [title_of(d) for d in b.find_all('div') if 'FBDeviceName' in d.cls().split()]
                outs.append((par[0] if par else '?', dev[0] if dev else '?'))
    return dict(cls='FBCALL', inst=inst, name=name, ins=ins, outs=outs, cmtout=('CMTOUT' in img))

# ---------- expressions ----------
TRUE = ('T',)
CONN = {}
def AND(a, b):
    if a is None or b is None: return None
    if a == TRUE: return b
    if b == TRUE: return a
    la = list(a[1]) if a[0] == 'AND' else [a]
    lb = list(b[1]) if b[0] == 'AND' else [b]
    return ('AND', tuple(la + lb))
def OR(lst):
    lst = [x for x in lst if x is not None]
    if not lst: return None
    if TRUE in lst: return TRUE
    out = []
    for x in lst:
        for y in (x[1] if x[0] == 'OR' else [x]):
            if y not in out: out.append(y)
    if len(out) == 1: return out[0]
    return ('OR', tuple(out))
def V(s): return ('V', s)
def NOT(e):
    if e is None: return None
    return ('NOT', e)
def FN(name, e):
    return ('FN', name, e)

def render(e, top=True):
    if e is None: return 'FALSE(未連接)'
    t = e[0]
    if t == 'T': return 'TRUE'
    if t == 'V': return e[1]
    if t == 'NOT':
        return 'NOT(' + render(e[1]) + ')'
    if t == 'FN':
        return e[1] + '(' + render(e[2]) + ')'
    if t == 'AND':
        s = ' AND '.join(render(x, False) for x in e[1])
        return s
    if t == 'OR':
        s = ' OR '.join(render(x, False) for x in e[1])
        return s if top else '(' + s + ')'
    return '?'

def contact_expr(ci):
    img = ci['img'].replace('_CMTOUT', '')
    cls = ci['cls']
    op = ci['ops'][0] if ci['ops'] else '?'
    if cls == 'LOAD':
        if img == 'LOAD': return V(op)
        if img == 'LOAD_NOT': return V('/' + op)
        if img == 'LOAD_UPLS': return V('↑' + op)
        if img == 'LOAD_DPLS': return V('↓' + op)
        if img == 'LOAD_NUPLS': return V('/↑' + op)
        return V(img + ':' + op)
    if cls == 'WLOAD':
        o2 = ci['ops'][1] if len(ci['ops']) > 1 else '?'
        s = '[' + op + ' ' + ci['title'] + ' ' + o2 + ']'
        if img == 'WLOAD_NOT': s = '/' + s
        return V(s)
    return V(cls + ':' + op)

CONTACTS = {'LOAD', 'WLOAD'}
WIRES = {'LINE'}
OUTPUTS = {'OUT', 'COIL', 'CALC', 'B11', 'B21', 'B31', 'B41', 'UU31', 'TC', 'FBCALL', 'SCRIPT'}

def output_text(ci, grid=None, r=None, c=None):
    cls = ci['cls']
    if cls == 'COIL':
        return 'OUT ' + (ci['ops'][0] if ci['ops'] else '?')
    if cls == 'OUT':
        pre = '↑' if 'DIFF' in ci['img'] else ''   # OUT_DIFF: coil input differentiated (fires once on rising edge)
        return pre + ci['title'] + ' ' + (' '.join(ci['ops']) if ci['ops'] else '?')
    if cls == 'CALC':
        pre = '@' if 'DIFF' in ci['img'] else ''
        return pre + ci['title'] + ' ' + ' '.join(ci['ops'])
    if cls == 'TC':
        return ci['title'] + ' ' + ' '.join(ci['ops'])
    if cls in ('B11', 'B21', 'B31', 'B41', 'UU31'):
        # gather operands of all rows of the box in same column
        ops = list(ci['ops'])
        if grid is not None:
            cc = c + 1
            while cc < len(grid[r]):
                x = grid[r][cc]
                if x and x.get('cls') == cls and ('_SL_MT' not in x['img']) and x['img'] != 'B11' and 'SL_M' in x['img']:
                    ops += x['ops']; x['_consumed'] = True; cc += 1
                else:
                    break
        pre = '@' if 'DIFF' in ci['img'] else ''
        return pre + ci['title'] + ' ' + ' , '.join(ops)
    if cls == 'SCRIPT':
        NL = chr(10)
        body = ci['script'].replace(chr(13), '').split(NL)
        return '<' + ci['title'] + '>' + NL + NL.join('        | ' + x for x in body) + NL + '        </' + ci['title'] + '>'
    if cls == 'FBCALL':
        ins = ', '.join(f'{p}:={d}' for p, d in ci['ins'])
        outs = ', '.join(f'{p}=>{d}' for p, d in ci['outs'])
        return f"CALL {ci['inst']}<{ci['name']}>({ins}" + (f" | {outs}" if outs else '') + ')'
    return cls

def process_rung(rows, lines):
    """rows: list of list of td nodes (without header/busline). returns list of statements."""
    R = len(rows); C = 10
    grid = [[None] * C for _ in range(R)]
    for r, tds in enumerate(rows):
        c = 0
        for td in tds:
            while c < C and grid[r][c] is not None:
                c += 1
            if c >= C: break
            if td.find_all('table', cls='FBTable'):
                ci = parse_fb(td)
                ci['colspan'] = int(td.attrs.get('colspan', 1)); ci['rowspan'] = int(td.attrs.get('rowspan', 1))
                ci['vl'] = None
            else:
                ci = cell_info(td)
            cs = ci.get('colspan', 1); rs = ci.get('rowspan', 1)
            for dr in range(rs):
                for dc in range(cs):
                    if r + dr < R and c + dc < C:
                        grid[r + dr][c + dc] = ci if (dr == 0 and dc == 0) else {'cls': '_SPAN', 'of': ci, 'img': '', 'vl': None, 'ops': []}
            c += cs
    # special full-width rows
    first = grid[0][0]
    if first and first['cls'] in ('BOOKMARK', 'COMMENT'):
        return None, grid
    # vertical links at boundary b (right of col b), between row r and r+1
    def vdown(r, b):
        x = grid[r][b]; y = grid[r + 1][b] if r + 1 < R else None
        a = x and x.get('vl') in ('VlineDown', 'VlineUpDown')
        bb = y and y.get('vl') in ('VlineUp', 'VlineUpDown')
        return bool(a or bb)
    # 接續記號：LLINE 在 RLINE 左邊的欄位，逐欄算時會先讀到空值，接了幾次就要多算幾遍
    has_conn = sum(bool(x and x.get('cls') == 'RLINE') for row in grid for x in row)
    CONN.clear()
    for _pass in range(has_conn + 1):
        left = [[None] * (C + 1) for _ in range(R)]
        for r in range(R): left[r][0] = TRUE
        stmts = []
        cmtout_any = False
        for b in range(C):
            inflow = [None] * R
            for r in range(R):
                ci = grid[r][b]
                if ci is None: continue
                if ci.get('cmtout'): cmtout_any = True
                cls = ci['cls']; L = left[r][b]
                if ci.get('cmtout'):
                    # KV line comment-out: element ignored
                    if cls in OUTPUTS and not ci.get('_consumed'):
                        stmts.append(dict(row=r, col=b, cond=L, out=output_text(ci, grid, r, b), cmtout=True, kind=cls,
                                          fb=ci if cls == 'FBCALL' else None))
                    inflow[r] = None
                    continue
                if cls == 'WLOAD' and ci.get('title') in ('DIFU', 'DIFD'):
                    # DIFU/DIFD drawn in a wide cell: an output instruction, not a contact
                    inflow[r] = L
                    stmts.append(dict(row=r, col=b, cond=L, out=ci['title'] + ' ' + (ci['ops'][0] if ci['ops'] else '?'),
                                      cmtout=False, kind='DIF', fb=None))
                elif cls in CONTACTS:
                    inflow[r] = AND(L, contact_expr(ci))
                elif cls in WIRES:
                    inflow[r] = L
                elif cls == 'OPT':
                    img = ci['img']
                    if 'NOT' in img: inflow[r] = NOT(L)
                    elif 'UPLS' in img: inflow[r] = FN('↑', L)
                    elif 'DPLS' in img: inflow[r] = FN('↓', L)
                    else: inflow[r] = FN(img, L)
                elif cls in OUTPUTS:
                    inflow[r] = L  # KV: flow passes through output instructions
                    if ci.get('_consumed'): continue
                    stmts.append(dict(row=r, col=b, cond=L, out=output_text(ci, grid, r, b), cmtout=ci.get('cmtout', False), kind=cls,
                                      fb=ci if cls == 'FBCALL' else None))
                elif cls == 'RLINE':
                    CONN[ci['ops'][0] if ci['ops'] else '?'] = L
                elif cls == 'LLINE':
                    inflow[r] = CONN.get(ci['ops'][0] if ci['ops'] else '?')
                elif cls in ('BLANK', '_SPAN'):
                    pass
                else:
                    stmts.append(dict(row=r, col=b, cond=L, out='<?' + cls + '>', cmtout=False, kind='?', fb=None))
            # groups
            r = 0
            while r < R:
                g = [r]
                while r < R - 1 and vdown(r, b):
                    r += 1; g.append(r)
                e = OR([inflow[x] for x in g])
                for x in g: left[x][b + 1] = e
                r += 1
    return dict(stmts=stmts, cmtout=cmtout_any), grid

def parse_file(path):
    root = parse_dom(path)
    table = root.find_all('table')[0]
    trs = [t for t in table.children if t.tag == 'tr']
    rungs = []
    cur = None
    for tr in trs:
        tds = [t for t in tr.children if t.tag == 'td']
        if not tds: continue
        if 'COLNO' in tds[0].cls(): continue
        ln = tds[0].find_all('span')[0].text.strip() if tds[0].find_all('span') else ''
        body = [t for t in tds[1:] if 'BUSLINE' not in t.cls()]
        if 'BlockTop' in tr.cls() or cur is None:
            cur = dict(line=ln, rows=[]); rungs.append(cur)
        cur['rows'].append(body)
    out = []
    for rg in rungs:
        first = rg['rows'][0][0] if rg['rows'][0] else None
        k = first.cls() if first is not None else ''
        if k in ('BOOKMARK', 'COMMENT') or (k == 'SCRIPT' and int(first.attrs.get('colspan', 1)) >= 10):
            d = [x for x in first.find_all('div')]
            txt = d[0].attrs.get('title', '') if d else ''
            kind = 'ST' if (d and 'STLayout' in d[0].cls()) else k
            out.append(dict(line=rg['line'], type=kind, text=txt, nrows=len(rg['rows'])))
            continue
        res, grid = process_rung(rg['rows'], None)
        out.append(dict(line=rg['line'], type='LAD', stmts=res['stmts'] if res else [], cmtout=res['cmtout'] if res else False))
    return out

def to_text(name, items):
    L = [f'##### {name}']
    for it in items:
        if it['type'] == 'BOOKMARK':
            L.append(f"\n== [{it['line']}] §{it['text']}")
        elif it['type'] == 'COMMENT':
            L.append(f"[{it['line']}] // " + it['text'].replace('\r', '').replace('\n', ' / '))
        elif it['type'] in ('SCRIPT', 'ST'):
            L.append(f"[{it['line']}] <{it['type']}>\n" + '\n'.join('    | ' + x for x in it['text'].replace('\r', '').split('\n')) + '\n    </' + it['type'] + '>')
        else:
            for s in it['stmts']:
                co = ' ##註解掉##' if s['cmtout'] else ''
                if s['kind'] == 'FBCALL':
                    fb = s['fb']
                    L.append(f"[{it['line']}] IF {render(s['cond'])} THEN CALL {fb['inst']} <{fb['name']}>{co}")
                    for p, d in fb['ins']: L.append(f"        IN  {p} := {d}")
                    for p, d in fb['outs']: L.append(f"        OUT {p} => {d}")
                else:
                    L.append(f"[{it['line']}] IF {render(s['cond'])} THEN {s['out']}{co}")
            if it.get('cmtout') and not any(s['cmtout'] for s in it['stmts']):
                L.append(f"[{it['line']}]   (此迴路含註解掉的元件)")
    return '\n'.join(L)

def st_blocks(path):
    """{行號: ST／腳本全文}，從輸出的 .txt 拿；給 KvStudio.edit_st 的 current 用"""
    out, cur = {}, None
    for l in Path(path).read_text('utf-8').split('\n'):
        m = re.match(r'\[(\d+)\].*<(ST|SCRIPT)>$', l)
        if m:
            cur = out.setdefault(int(m[1]), [])
        elif l.strip() in ('</ST>', '</SCRIPT>'):
            cur = None
        elif cur is not None:
            cur.append(l.split('| ', 1)[1] if '| ' in l else '')
    return {n: '\n'.join(b) for n, b in out.items()}

def convert(src, dst):
    """把匯出的資料夾整個轉成文字。回傳 {模組: 內容}"""
    os.makedirs(dst, exist_ok=True)
    allj, bad = {}, []
    for f in sorted(glob.glob(os.path.join(glob.escape(src), '*.html'))):
        name = os.path.basename(f)[:-5]
        try:
            items = parse_file(f)
        except Exception as e:
            bad.append('%s：%r' % (name, e))
            continue
        Path(dst, name + '.txt').write_text(to_text(name, items), 'utf-8')
        for it in items:
            for s in it.get('stmts', []):
                s['cond_s'] = render(s['cond']); s.pop('cond', None)
                if s.get('fb'): s['fb'] = dict(inst=s['fb']['inst'], name=s['fb']['name'], ins=s['fb']['ins'], outs=s['fb']['outs'])
        allj[name] = items
    Path(dst, '_all.json').write_text(json.dumps(allj, ensure_ascii=False, indent=0), 'utf-8')
    if bad:
        raise RuntimeError('其他都轉好了，這幾個讀不懂：' + '；'.join(bad))
    return allj

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    for name, items in convert(*sys.argv[1:]).items():
        print(name, len(items))
