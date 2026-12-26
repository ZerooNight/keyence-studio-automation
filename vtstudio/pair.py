"""這份人機檔，跟這份 PLC 配得起來嗎。不用上機，也不用開 VT STUDIO。

用法：python -X utf8 pair.py <人機.vfx> <Variable.txt>…

Variable.txt 是 KV STUDIO 匯出的變數表（kvstudio 的 export_vars），一台 PLC 給一份。
人機接兩台以上的時候，哪一份是哪一台會自己對。沒有給的那台會說沒查，不會當成過了。

沒過（結束代碼 1）：
  畫面上用到的變數，PLC 裡沒有、或型別不一樣
  人機的變數表是舊的：PLC 加過、刪過變數，畫面上用到的那些號移位了，要在 VT STUDIO 重新匯入變數
  接到不存在的號、變數表沒有照名稱排、一個接點都沒查到
提醒：不一樣，但是沒有影響到畫面上用到的。
看不出來的：接到了別的、但是存在的變數。要用 vtstudio.py props 看屬性視窗。
"""
import os, re, sys
from collections import namedtuple
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vfx import KINDS, SIZES, UINT, UINT_BIT0, Vfx

Report = namedtuple('Report', 'errors notes checked matched')      # checked：查了幾個接點；matched：{PLC: 第幾台}


def load_vars(path):
    """Variable.txt → {變數: 型別}，只留全域的。人機看不到區域變數"""
    with open(path, encoding='utf-16') as f:
        rows = [line.split('\t') for line in f.read().splitlines()]
    assert rows and rows[0][:3] == ['模組名', '變數名', '資料類型'], '不是 KV STUDIO 匯出的變數表：%s' % path
    return {r[1]: r[2] for r in rows[1:] if r[0] == '全域'}


def numbers(plc):
    """{變數: 號}。人機記的是號，照這個順序排：全域變數照名稱，裡面照宣告的順序，一個接一個"""
    roots, out, at = {}, {}, 0
    for name, kind in plc.items():
        roots.setdefault(re.split(r'[.\[]', name)[0].upper(), []).append((name.upper(), kind))
    for root in sorted(roots):
        for name, kind in roots[root]:
            out[name] = at
            text = re.match(r'STRING\[(\d+)\]', kind)
            at += (int(text[1]) + 2) // 2 if text else SIZES.get(kind, 16)
    return out


def _match(tables, plcs):
    """哪份 PLC 是第幾台：名稱重疊最多的先配"""
    score = lambda i, vars: len({n.upper() for n, _, _ in tables[i]} & {n.upper() for n in vars})
    pairs = sorted(((score(i, v), i, who) for i in tables for who, v in plcs.items()), key=lambda x: (-x[0], x[1]))
    out = {}
    for n, i, who in pairs:
        if n and who not in out and i not in out.values():
            out[who] = i
    return out


def compare(doc, plcs):
    """doc：Vfx。plcs：{隨便取的名字: {變數: 型別}}"""
    all_tables = doc.variables()
    tables = {i: t.leaves() for i, t in enumerate(all_tables) if t.globals}
    matched = _match(tables, plcs)
    errors = ['人機裡沒有一張變數表像「%s」' % who for who in plcs if who not in matched]
    notes, used, checked, skipped = [], {}, 0, {}
    names = {i: {(kind, n): name for name, kind, n in L} for i, L in tables.items()}
    for x in doc.links():
        if x.plc not in matched.values():
            skipped[x.plc] = skipped.get(x.plc, 0) + 1
            continue
        checked += 1
        kind = KINDS.get(UINT if x.type == UINT_BIT0 else x.type)
        name = names[x.plc].get((kind, x.number)) if kind else next((n for (k, no), n in names[x.plc].items() if no == x.number and k.startswith('STRING')), None)
        if name is None:
            errors.append('%s接到不存在的變數：[%02d] 型別 %x、第 %d 號' % (_where([x.page]), x.plc, x.type, x.number))
        else:
            used.setdefault((x.plc, name.upper()), set()).add(x.page)
    for who, i in matched.items():
        plc = {n.upper(): (n, k) for n, k in plcs[who].items()}
        hmi = {n.upper(): (n, k) for n, k, _ in tables[i]}
        now = numbers(plcs[who])
        moved = [(name, used[i, name.upper()]) for name, kind, n in tables[i] if (i, name.upper()) in used and now.get(name.upper(), n) != n]
        if moved:
            errors.append('[%02d] 的變數表是舊的：畫面上用到的有 %d 個變數，號已經移位，要重新匯入變數。例如%s的 %s' % (i, len(moved), _where(moved[0][1]), moved[0][0]))
        diff = {'PLC 沒有這個變數': [], 'PLC 裡的型別不一樣': [], '人機的變數表裡沒有': [v[0] for n, v in plc.items() if n not in hmi]}
        for n, (name, kind) in hmi.items():
            if n in plc and plc[n][1] == kind:
                continue
            why = 'PLC 裡的型別不一樣' if n in plc else 'PLC 沒有這個變數'
            if (i, n) in used:
                errors.append('%s用到 [%02d]%s（%s），%s' % (_where(used[i, n]), i, name, kind, 'PLC 裡是 ' + plc[n][1] if n in plc else why))
            else:
                diff[why].append(name)
        notes += ['%s：%s，%d 個，畫面上沒用到。例如 %s' % (who, why, len(L), '、'.join(L[:5])) for why, L in diff.items() if L]
        errors += ['[%02d] 的變數表沒有照名稱排，機台會跳 COM Runtime Internal Error：從 %s 開始' % (i, n) for n in all_tables[i].unsorted()[:1]]
    notes += ['[%02d] 那台 PLC 沒有給，%d 個接點沒查' % (i, n) for i, n in sorted(skipped.items())]
    return Report(errors, notes, checked, matched)


def _where(pages):
    L = sorted(p for p in pages if p is not None)
    return '第 %s 頁' % '、'.join(map(str, L[:8])) + ('等 %d 頁' % len(L) if len(L) > 8 else '') if L else '頁以外的地方（例如警報清單）'


def main(vfx, *files):
    r = compare(Vfx.open(vfx), {f: load_vars(f) for f in files})
    for f, i in r.matched.items():
        print('[%02d] ← %s' % (i, f))
    for s in r.errors[:40]:
        print('!!', s)
    if len(r.errors) > 40:
        print('!! 還有 %d 個' % (len(r.errors) - 40))
    for s in r.notes:
        print('提醒：', s)
    print('查了 %d 個接點，沒過 %d 個' % (r.checked, len(r.errors)))
    return 1 if r.errors or not r.checked else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
