"""直接跑 kvparse.py 輸出的階梯圖文字，不用 PLC。用來在改之前重現問題、改之後確認修好。

    sim = Ladder(open('Main.txt', encoding='utf-8').read())
    sim.V['MR000'] = True
    sim.run(100)                 # 100 個掃描，預設一個掃描 10 ms
    print(sim.V['MR100'])

支援：接點、b 接點、↑ ↓、比較、AND／OR／NOT，OUT SET RES MOV DW INC DEC ZRES T ONDL SHOT，ST 框。
遇到不支援的指令會丟例外，除非 strict=False（會跳過，記在 skipped）。**先看 skipped 再相信結果。**
外部設備（感測器、到位訊號）要自己寫：在每次 scan 之前改 V。
"""
import re
from st_sim import Vars, compile_st, run as run_st

TOKEN = re.compile(r'\s*(AND\b|OR\b|NOT\b|TRUE\b|FALSE(?:\(未連接\))?|/↑|[↑↓/]|\(|\)|\[[^\[\]]*(?:\[[^\[\]]*\][^\[\]]*)*\]|[^\W\d][^\s()]*)')
COMPARE = re.compile(r'\[(.+?) (=|<>|<=|>=|<|>)(?:\.[A-Z]+)? (.+)\]$')
UNIT = {'T': 100, 'TH': 10, 'TS': 1, 'ONDL': 10, 'SHOT': 10}      # 一格幾 ms


def operand(s):
    s = s.strip().lstrip(',').strip()
    if s[:1] == '#' or re.fullmatch(r'[+-]?\d+', s):
        return repr(int(s.lstrip('#')))
    if s[:1] == '$':
        return repr(int(s[1:], 16))
    return repr(float(s)) if re.fullmatch(r'[+-]?\d+\.\d+', s) else 'V[%r]' % s


class Ladder:
    def __init__(self, text, scan_ms=10, strict=True):
        self.V, self.now, self.scan_ms, self.strict = Vars(), 0, scan_ms, strict
        self.rungs, self.skipped = [], []
        lines, i = text.split('\n'), 0
        while i < len(lines):
            l = lines[i]
            i += 1
            m = re.match(r'\[(\d+)\] (?:IF (.*?) THEN )?(.*)$', l)
            if not m or m[2] is None and not re.fullmatch(r'<(ST|SCRIPT)>', m[3]):
                continue
            no, cond, act, body = int(m[1]), m[2] or 'TRUE', m[3], None
            if re.fullmatch(r'<(ST|SCRIPT)>', act):
                body = []
                while not lines[i].strip().startswith('</'):
                    body.append(lines[i].split('| ', 1)[1] if '| ' in lines[i] else '')
                    i += 1
                i += 1
            if '##註解掉##' in l:
                continue
            self.add(no, cond, act, body)

    def add(self, no, cond, act, body=None):
        edges = []
        test = compile(self._cond(cond, edges), 'rung %d' % no, 'eval')
        r = dict(no=no, test=test, edges=edges, was=False, start=None)
        if act == '<ST>':
            r.update(op='ST', code=compile_st('\n'.join(body)))
        else:
            r['diff'] = act[:1] in '↑@' and act[:1] != ''
            p = act.lstrip('↑@').replace(' , ', ' ').split()
            op, r['args'] = p[0].split('.')[0] if p else '', p[1:]
            r['op'] = {'DW': 'MOV'}.get(op, op)
            if r['op'] in ('END', 'ENDH'):
                return
            if r['op'] not in ('OUT', 'SET', 'RES', 'MOV', 'INC', 'DEC', 'ZRES', 'T', 'TH', 'TS', 'ONDL', 'SHOT'):
                if self.strict:
                    raise NotImplementedError('第 %d 行：%s' % (no, act))
                self.skipped.append((no, act))
                return
        self.rungs.append(r)

    def _cond(self, src, edges):
        out, p, src = [], 0, src.strip()
        while p < len(src):
            m = TOKEN.match(src, p)
            if not m:
                raise SyntaxError('看不懂的條件：' + src[p:p + 40])
            t, p = m[1], m.end()
            if t in ('AND', 'OR', 'NOT'):
                out.append(t.lower())
            elif t == 'TRUE' or t.startswith('FALSE'):
                out.append(t[:5].title().strip('('))
            elif t in '()':
                out.append(t)
            elif t == '/':
                out.append('not')
            elif t in ('↑', '↓', '/↑'):
                m = TOKEN.match(src, p)
                if m[1] == '(':
                    depth, q = 1, m.end()
                    while depth:
                        depth += {'(': 1, ')': -1}.get(src[q], 0)
                        q += 1
                    inner, p = self._cond(src[m.end():q - 1], edges), q
                else:
                    inner, p = 'V[%r]' % m[1], m.end()
                edges.append(False)
                out.append('%sE(%d, %s, %s)' % ('not ' if t == '/↑' else '', len(edges) - 1, inner, t != '↓'))
            elif t[0] == '[':
                a, o, b = COMPARE.match(t).groups()
                out.append('(%s %s %s)' % (operand(a), {'=': '==', '<>': '!='}.get(o, o), operand(b)))
            else:
                out.append('V[%r]' % t)
        s = ' '.join(out)
        return re.sub(r'\bnot ((?:V\[(?:\'[^\']*\'|"[^"]*")\]|E\([^()]*\)|\([^()]*\)))', r'(not \1)', s)

    def scan(self):
        V = self.V
        for r in self.rungs:
            edges = r['edges']
            seen = {}

            def E(i, v, up):
                seen[i] = bool(v)
                return bool(v) and not edges[i] if up else edges[i] and not v
            c = bool(eval(r['test'], {'V': V, 'E': E, '__builtins__': {}}))
            for i, v in seen.items():
                edges[i] = v
            was, r['was'] = r['was'], c
            op = r['op']
            if op == 'ST':
                if c:
                    run_st(r['code'], V)
                continue
            if r['diff']:
                c = c and not was
            a = r['args']
            val = lambda s: eval(operand(s), {'V': V})
            if op == 'OUT':
                V[a[0]] = c
            elif op in ('SET', 'RES'):
                if c:
                    V[a[0]] = op == 'SET'
            elif op == 'MOV':
                if c:
                    V[a[1]] = val(a[0])
            elif op in ('INC', 'DEC'):
                if c:
                    V[a[0]] += 1 if op == 'INC' else -1
            elif op == 'ZRES':
                if c:
                    h, x, y = re.match(r'(\D+)(\d+)$', a[0])[1], *(re.search(r'\d+$', s)[0] for s in a[:2])
                    for n in range(int(x), int(y) + 1):
                        V[h + str(n).zfill(len(x))] = 0
            elif op == 'SHOT':                 # 上升沿開始，走完才停：條件中途 OFF 不會停，ON 期間再觸發會被忽略
                d, ms = a[1], val(a[0]) * UNIT[op]
                if c and not was and r['start'] is None:
                    r['start'] = self.now
                if r['start'] is not None:
                    V[d] = self.now - r['start'] < ms
                    if not V[d]:
                        r['start'] = None
            else:                              # T、ONDL：條件要一直 ON，OFF 就歸零
                d, ms = (a[1], val(a[0])) if op == 'ONDL' else (a[0], val(a[1]))
                if not c:
                    r['start'], V[d] = None, False
                else:
                    r['start'] = self.now if r['start'] is None else r['start']
                    V[d] = self.now - r['start'] >= ms * UNIT[op]
        self.now += self.scan_ms

    def run(self, scans, before=None):
        """跑幾個掃描；before(sim) 在每個掃描前呼叫，用來假裝外部設備"""
        for _ in range(scans):
            if before:
                before(self)
            self.scan()
        return self
