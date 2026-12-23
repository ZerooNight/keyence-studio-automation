"""小型 ST 直譯器：把 ST 編成 Python 執行，不用 PLC 就能試一段程式。

支援 IF／ELSIF／ELSE、CASE（1, 2..5:）、FOR（BY）、WHILE、指派、陣列（索引可以是算式）、字串、AND OR XOR NOT MOD。
不支援功能塊呼叫；其他函數（例如 LEN）要自己放進 funcs。

    v = Vars({'i': 0})
    run("FOR i := 1 TO 3 DO 計數[i] := i * 2; END_FOR;", v)
"""
import re

TOKEN = re.compile(r"\s*('[^']*'|:=|\.\.|<>|<=|>=|\d+(?:\.\d+)?|[^\W\d]\w*|[()\[\]=<>+\-*/;:,.&])")
WORD = re.compile(r'[^\W\d]\w*$')
OPS = {'AND': 'and', '&': 'and', 'OR': 'or', 'NOT': 'not', 'XOR': '!=', 'MOD': '%', 'TRUE': 'True', 'FALSE': 'False', '=': '==', '<>': '!='}
KEYWORDS = set(OPS) | {'IF', 'THEN', 'ELSIF', 'ELSE', 'END_IF', 'CASE', 'OF', 'END_CASE', 'FOR', 'TO', 'BY', 'DO', 'END_FOR', 'WHILE', 'END_WHILE'}


class Vars(dict):
    """變數表。KV 的變數名稱不分大小寫；沒給過值的當 0"""

    def __init__(self, init=()):
        super().__init__()
        for k, x in dict(init).items():
            self[k] = x

    def __getitem__(self, k):
        return super().get(k.lower(), 0)

    def __setitem__(self, k, x):
        super().__setitem__(k.lower(), x)


def tokens(src):
    src = re.sub(r'\(\*.*?\*\)|//[^\n]*', ' ', src, flags=re.S).rstrip()
    out, p = [], 0
    while p < len(src):
        m = TOKEN.match(src, p)
        if not m:
            raise SyntaxError('看不懂：' + src[p:p + 40])
        t = m[1]
        out.append(t.upper() if t.upper() in KEYWORDS else t)
        p = m.end()
    return out


class Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def next(self, want=None):
        t = self.peek()
        if t is None or want and t != want:
            raise SyntaxError('要 %s，讀到 %s（前面是 %s）' % (want or '更多內容', t, ' '.join(self.t[max(0, self.i - 6):self.i])))
        self.i += 1
        return t

    def name(self):
        """變數路徑 → 算出路徑字串的 Python 算式，例如 '表[%d].值' % (i,)"""
        path, idx = self.next(), []
        while self.peek() in ('.', '['):
            if self.next() == '.':
                path += '.' + self.next()
            else:
                parts = [self.expr(',', ']')]
                while self.peek() == ',':
                    self.next()
                    parts.append(self.expr(',', ']'))
                self.next(']')
                path += '[' + ','.join(['%d'] * len(parts)) + ']'
                idx += parts
        return '%r %% (%s,)' % (path, ', '.join(idx)) if idx else repr(path)

    def expr(self, *end):
        out, depth = [], 0
        while depth or self.peek() not in end:
            t = self.peek()
            if t is None:
                raise SyntaxError('算式沒有結尾：' + ' '.join(out))
            if t not in KEYWORDS and WORD.match(t):
                if self.i + 1 < len(self.t) and self.t[self.i + 1] == '(':
                    out.append('f[%r]' % self.next().upper())
                else:
                    out.append('v[%s]' % self.name())
                continue
            self.next()
            depth += {'(': 1, ')': -1}.get(t, 0)
            out.append(OPS.get(t, t))
        return ' '.join(out)

    def block(self, ind, *end):
        out = []
        while self.peek() is not None and self.peek() not in end:
            out += self.stmt(ind)
        return out or ['    ' * ind + 'pass']

    def stmt(self, ind):
        pad, t = '    ' * ind, self.peek()
        if t == ';':
            self.next()
            return []
        if t == 'IF':
            self.next()
            out, word = [], 'if '
            while True:
                out.append(pad + word + self.expr('THEN') + ':')
                self.next('THEN')
                out += self.block(ind + 1, 'ELSIF', 'ELSE', 'END_IF')
                k = self.next()
                if k == 'ELSIF':
                    word = 'elif '
                    continue
                if k == 'ELSE':
                    out += [pad + 'else:'] + self.block(ind + 1, 'END_IF')
                    self.next('END_IF')
                self.next(';')
                return out
        if t == 'CASE':
            self.next()
            sel = self.expr('OF')
            self.next('OF')
            out, word = [pad + '_c%d = %s' % (ind, sel)], 'if '
            while self.peek() not in ('ELSE', 'END_CASE'):
                tests = []
                while True:
                    a = self.expr('..', ',', ':')
                    if self.peek() == '..':
                        self.next()
                        tests.append('%s <= _c%d <= %s' % (a, ind, self.expr(',', ':')))
                    else:
                        tests.append('_c%d == %s' % (ind, a))
                    if self.next() == ':':
                        break
                out.append(pad + word + ' or '.join(tests) + ':')
                word, body = 'elif ', []
                while self.peek() not in ('ELSE', 'END_CASE') and not self.at_label():
                    body += self.stmt(ind + 1)
                out += body or [pad + '    pass']
            if self.peek() == 'ELSE':
                self.next()
                out += [pad + ('else:' if word == 'elif ' else 'if True:')] + self.block(ind + 1, 'END_CASE')
            self.next('END_CASE')
            self.next(';')
            return out
        if t == 'FOR':
            self.next()
            var = self.name()
            self.next(':=')
            a = self.expr('TO')
            self.next()
            b, step = self.expr('BY', 'DO'), '1'
            if self.next() == 'BY':
                step = self.expr('DO')
                self.next()
            out = [pad + 'for v[%s] in loop(%s, %s, %s):' % (var, a, b, step)] + self.block(ind + 1, 'END_FOR')
            self.next('END_FOR')
            self.next(';')
            return out
        if t == 'WHILE':
            self.next()
            out = [pad + 'while %s:' % self.expr('DO')]
            self.next()
            out += self.block(ind + 1, 'END_WHILE')
            self.next('END_WHILE')
            self.next(';')
            return out
        n = self.name()
        self.next(':=')
        e = self.expr(';')
        self.next()
        return [pad + 'v[%s] = %s' % (n, e)]

    def at_label(self):
        """CASE 裡下一個是不是「1, 2..5:」這種標籤"""
        k = self.i
        while k < len(self.t) and re.fullmatch(r"\d+|\.\.|,|-", self.t[k]):
            k += 1
        return k > self.i and k < len(self.t) and self.t[k] == ':'


def compile_st(src):
    return compile('\n'.join(Parser(tokens(src)).block(0)), '<ST>', 'exec')


def run(code, v, funcs=None):
    """code：ST 文字，或 compile_st 的結果（同一段要跑很多次時用這個）"""
    loop = lambda a, b, s: range(a, b + (1 if s > 0 else -1), s)
    exec(compile_st(code) if isinstance(code, str) else code, {'v': v, 'f': funcs or {}, 'loop': loop, '__builtins__': {}})
    return v
