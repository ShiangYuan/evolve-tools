"""Tiny JS-subset tokenizer / parser / evaluator used to read Evolve cost functions
statically (text in, values out — never executes the game's code)."""
import re, math

class Unknown:
    def __init__(self, why=''): self.why = why
    def __repr__(self): return f'Unknown({self.why})'
UNK = Unknown()

class Formula:
    """round(base * mult ** count) style cost; base may be scaled."""
    def __init__(self, kind, struct, base, mult, sector, cmin=None):
        self.kind, self.struct, self.base, self.mult, self.sector, self.cmin = kind, struct, base, mult, sector, cmin
        self.scale = 1.0; self.add = 0.0; self.mm = []
    def copy(self):
        f = Formula(self.kind, self.struct, self.base, self.mult, self.sector, self.cmin); f.scale, f.add, f.mm = self.scale, self.add, list(self.mm); return f
    def scaled(self, k):
        f = self.copy(); f.scale *= k; f.add *= k; return f
    def added(self, k):
        f = self.copy(); f.add += k; return f
    def to_json(self):
        d = {'k': self.kind, 's': self.struct, 'b': self.base, 'm': self.mult, 'sec': self.sector}
        if self.cmin: d['cmin'] = self.cmin
        if self.scale != 1: d['x'] = self.scale
        if self.add: d['a'] = self.add
        if self.mm: d['mm'] = self.mm
        return d
    def __eq__(self, o):
        return isinstance(o, Formula) and self.to_json() == o.to_json()

class Obj:
    def __init__(self, d=None, default=None):
        self.d = d or {}; self.default = default
    def get(self, k):
        if k in self.d: return self.d[k]
        if k == 'hasOwnProperty': return lambda x: x in self.d
        return self.default

TOK = re.compile(r'''
 (?P<ws>\s+|//[^\n]*|/\*.*?\*/)
|(?P<num>0x[0-9a-fA-F]+|\d+\.?\d*(?:e[+-]?\d+)?|\.\d+)
|(?P<str>'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*")
|(?P<tpl>`(?:\\.|[^`\\])*`)
|(?P<id>[A-Za-z_$][\w$]*)
|(?P<op>\?\?=|\|\|=|&&=|\?\.|===|!==|\*\*=|\*\*|==|!=|<=|>=|&&|\|\||\?\?|\+\+|--|\+=|-=|\*=|/=|=>|[-+*/%<>=!?:.,;(){}\[\]&|^~])
''', re.S | re.X)

def scan_tpl(s, i):
    """s[i] == '`'; return index after the matching closing backtick (handles ${ } nesting)."""
    j = i + 1
    while j < len(s):
        c = s[j]
        if c == '\\': j += 2; continue
        if c == '`': return j + 1
        if c == '$' and j + 1 < len(s) and s[j + 1] == '{':
            depth = 1; j += 2
            while j < len(s) and depth:
                c = s[j]
                if c == '`': j = scan_tpl(s, j); continue
                if c in '\'"':
                    q = c; j += 1
                    while j < len(s) and s[j] != q:
                        j += 2 if s[j] == '\\' else 1
                    j += 1; continue
                if c == '{': depth += 1
                elif c == '}': depth -= 1
                j += 1
            continue
        j += 1
    raise SyntaxError('unterminated template')

def split_tpl(raw):
    """raw includes backticks -> list of str | token-list parts"""
    body = raw[1:-1]; parts = []; i = 0; buf = ''
    while i < len(body):
        c = body[i]
        if c == '\\' and i + 1 < len(body): buf += body[i + 1]; i += 2; continue
        if c == '$' and i + 1 < len(body) and body[i + 1] == '{':
            depth = 1; j = i + 2
            while j < len(body) and depth:
                if body[j] == '`': j = scan_tpl(body, j); continue
                if body[j] == '{': depth += 1
                elif body[j] == '}': depth -= 1
                j += 1
            if buf: parts.append(buf); buf = ''
            parts.append(tokenize(body[i + 2:j - 1]))
            i = j; continue
        buf += c; i += 1
    if buf: parts.append(buf)
    return parts

def tokenize(s):
    out, i = [], 0
    while i < len(s):
        if s[i] == '`':
            j = scan_tpl(s, i)
            out.append(('tpl', s[i:j])); i = j; continue
        m = TOK.match(s, i)
        if not m: raise SyntaxError(f'tok at {s[i:i+20]!r}')
        i = m.end()
        k = m.lastgroup
        if k == 'ws': continue
        out.append((k, m.group()))
    out.append(('eof', ''))
    return out

class Unsupported(Exception): pass

class Parser:
    def __init__(self, toks): self.t, self.i = toks, 0
    def peek(self, o=0): return self.t[self.i + o]
    def next(self): tok = self.t[self.i]; self.i += 1; return tok
    def accept(self, v):
        if self.peek()[1] == v and self.peek()[0] in ('op', 'id'): self.i += 1; return True
        return False
    def expect(self, v):
        if not self.accept(v): raise SyntaxError(f'expected {v} got {self.peek()}')

    # ---- expressions (AST as tuples) ----
    BIN = [('??',), ('||',), ('&&',), ('|',), ('^',), ('&',), ('==', '!=', '===', '!=='),
           ('<', '>', '<=', '>=', 'instanceof', 'in'), ('+', '-'), ('*', '/', '%')]
    def expr(self):
        e = self.assign()
        while self.peek()[1] == ',' and False: pass
        return e
    def assign(self):
        left = self.ternary()
        v = self.peek()[1]
        if self.peek()[0] == 'op' and v in ('=', '+=', '-=', '*=', '/=', '||=', '&&=', '??=', '**='):
            self.next(); right = self.assign(); return ('assign', v, left, right)
        if self.peek()[0] == 'op' and v == '=>': raise Unsupported('arrow')
        return left
    def ternary(self):
        c = self.binary(0)
        if self.accept('?'):
            a = self.assign(); self.expect(':'); b = self.assign(); return ('?', c, a, b)
        return c
    def binary(self, lvl):
        if lvl >= len(self.BIN): return self.power()
        left = self.binary(lvl + 1)
        while self.peek()[1] in self.BIN[lvl] and self.peek()[0] in ('op', 'id'):
            op = self.next()[1]; right = self.binary(lvl + 1); left = ('bin', op, left, right)
        return left
    def power(self):
        b = self.unary()
        if self.accept('**'): return ('bin', '**', b, self.power())
        return b
    def unary(self):
        v = self.peek()[1]
        if self.peek()[0] == 'op' and v in ('!', '-', '+', '~'): self.next(); return ('un', v, self.unary())
        if v == 'typeof' and self.peek()[0] == 'id': self.next(); return ('un', 'typeof', self.unary())
        if v in ('++', '--'): raise Unsupported('incdec')
        e = self.postfix()
        if self.peek()[1] in ('++', '--'): raise Unsupported('incdec')
        return e
    def postfix(self):
        e = self.primary()
        while True:
            v = self.peek()[1]
            if v in ('.', '?.'):
                self.next()
                if self.peek()[1] == '[': self.next(); k = self.expr(); self.expect(']'); e = ('mem', e, k); continue
                if self.peek()[1] == '(':
                    continue
                e = ('mem', e, ('lit', self.next()[1]))
            elif v == '[': self.next(); k = self.expr(); self.expect(']'); e = ('mem', e, k)
            elif v == '(':
                self.next(); args = []
                while not self.accept(')'):
                    args.append(self.assign()); self.accept(',')
                e = ('call', e, args)
            else: return e
    def primary(self):
        k, v = self.next()
        if k == 'num': return ('lit', float(int(v, 16)) if v.startswith('0x') else float(v))
        if k == 'str': return ('lit', bytes(v[1:-1], 'utf8').decode('unicode_escape') if '\\' in v else v[1:-1])
        if k == 'tpl':
            pieces = []
            for part in split_tpl(v):
                pieces.append(part if isinstance(part, str) else Parser(part).expr())
            return ('tpl', pieces)
        if k == 'id':
            if v in ('true', 'false'): return ('lit', v == 'true')
            if v in ('undefined', 'null'): return ('lit', None)
            if v == 'function': raise Unsupported('function')
            if v == 'new': raise Unsupported('new')
            return ('id', v)
        if v == '(':
            e = self.expr()
            if self.peek()[1] == ',':
                while self.accept(','): e = self.expr()
            self.expect(')'); return e
        if v == '[':
            items = []
            while not self.accept(']'):
                items.append(self.assign()); self.accept(',')
            return ('arr', items)
        if v == '{': raise Unsupported('objlit')
        raise SyntaxError(f'primary {k} {v}')

    # ---- statements ----
    def statements(self, end='}'):
        out = []
        while self.peek()[1] != end and self.peek()[0] != 'eof':
            out.append(self.statement())
        return out
    def statement(self):
        k, v = self.peek()
        if v == ';': self.next(); return ('nop',)
        if v == '{': self.next(); b = self.statements('}'); self.expect('}'); return ('block', b)
        if k == 'id' and v in ('let', 'const', 'var'):
            self.next(); decls = []
            while True:
                name = self.next()[1]; init = None
                if self.accept('='): init = self.assign()
                decls.append((name, init))
                if not self.accept(','): break
            self.accept(';'); return ('decl', decls)
        if k == 'id' and v == 'if':
            self.next(); self.expect('('); c = self.expr(); self.expect(')')
            a = self.statement(); b = None
            if self.peek()[1] == 'else': self.next(); b = self.statement()
            return ('if', c, a, b)
        if k == 'id' and v == 'return':
            self.next()
            if self.peek()[1] in (';', '}'): self.accept(';'); return ('ret', None)
            e = self.expr(); self.accept(';'); return ('ret', e)
        if k == 'id' and v in ('for', 'while', 'switch', 'do', 'try', 'throw'): raise Unsupported(v)
        e = self.expr(); self.accept(';'); return ('expr', e)

class Ret(Exception):
    def __init__(self, v): self.v = v

def truthy(v):
    if isinstance(v, (Unknown, Formula)): raise Unsupported('truthy-unknown')
    if isinstance(v, Obj): return True
    return bool(v) and not (isinstance(v, float) and math.isnan(v))

def num(v):
    if v is None: return float('nan')
    if isinstance(v, bool): return 1.0 if v else 0.0
    if isinstance(v, (int, float)): return float(v)
    raise Unsupported(f'num {v!r}')

class Evaluator:
    lenient = False
    def __init__(self, env, funcs, notes, lenient=False):
        self.env, self.funcs, self.notes = env, funcs, notes
        self.lenient = lenient
    def tostr(self, v):
        if isinstance(v, Unknown) or isinstance(v, Formula): return '?'
        if v is None: return ''
        if isinstance(v, bool): return 'true' if v else 'false'
        if isinstance(v, float):
            if math.isnan(v): return '?'
            return str(int(v)) if v.is_integer() else str(round(v, 4))
        if isinstance(v, list): return ','.join(self.tostr(x) for x in v)
        return str(v)
    def ev(self, n, sc):
        t = n[0]
        if t == 'lit': return n[1]
        if t == 'tpl':
            if isinstance(n[1], str): return n[1]
            out = ''
            for pc in n[1]:
                if isinstance(pc, str): out += pc
                else: out += self.tostr(self.ev(pc, sc))
            return out
        if t == 'arr': return [self.ev(x, sc) for x in n[1]]
        if t == 'id':
            name = n[1]
            if name in sc: return sc[name]
            if name in self.env: return self.env[name]
            if name in self.funcs: return self.funcs[name]
            return Unknown(name)
        if t == 'mem':
            o = self.ev(n[1], sc); k = self.ev(n[2], sc)
            if isinstance(o, Obj): return o.get(k)
            if o is None: return None
            if isinstance(o, list):
                if k == 'includes': return lambda x: x in o
                if k == 'length': return float(len(o))
                if isinstance(k, float): return o[int(k)] if int(k) < len(o) else None
            if isinstance(o, float) and k == 'toFixed': return lambda d=0.0: float(round(o, int(d)))
            if isinstance(o, Formula) and k == 'toFixed': return lambda d=0.0: o
            if isinstance(o, dict): return o.get(k)
            if isinstance(o, Unknown): return o
            if isinstance(o, str) and k == 'includes': return lambda x: x in o
            return Unknown(f'mem {k}')
        if t == 'call':
            f = self.ev(n[1], sc)
            args = [self.ev(a, sc) for a in n[2]]
            if callable(f): return f(*args)
            raise Unsupported(f'call {n[1]}')
        if t == 'un':
            v = self.ev(n[2], sc)
            if n[1] == '!': return not truthy(v)
            if n[1] == '-':
                if isinstance(v, Formula): return v.scaled(-1)
                return -num(v)
            if n[1] == '+': return num(v)
            if n[1] == 'typeof': return 'number' if isinstance(v, float) else 'undefined' if v is None else 'object'
            raise Unsupported(n[1])
        if t == '?':
            return self.ev(n[2], sc) if truthy(self.ev(n[1], sc)) else self.ev(n[3], sc)
        if t == 'bin':
            op = n[1]
            if op == '&&':
                a = self.ev(n[2], sc); return self.ev(n[3], sc) if truthy(a) else a
            if op == '||':
                a = self.ev(n[2], sc); return a if truthy(a) else self.ev(n[3], sc)
            if op == '??':
                a = self.ev(n[2], sc); return a if a is not None else self.ev(n[3], sc)
            a, b = self.ev(n[2], sc), self.ev(n[3], sc)
            if op in ('===', '=='): return a == b
            if op in ('!==', '!='): return a != b
            if isinstance(a, Formula) or isinstance(b, Formula):
                f, o = (a, b) if isinstance(a, Formula) else (b, a)
                if isinstance(o, Formula): raise Unsupported('formula-formula')
                o = num(o)
                if op == '*': return f.scaled(o)
                if op == '/' and isinstance(a, Formula): return f.scaled(1 / o)
                if op == '+': return f.added(o)
                if op == '-' and isinstance(a, Formula): return f.added(-o)
                raise Unsupported('formula-op')
            if op == '+' and (isinstance(a, str) or isinstance(b, str)): return f'{a}{b}'
            if isinstance(a, Unknown) or isinstance(b, Unknown): raise Unsupported('unknown operand')
            x, y = num(a), num(b)
            if op == '+': return x + y
            if op == '-': return x - y
            if op == '*': return x * y
            if op == '/': return x / y if y else float('inf')
            if op == '%': return math.fmod(x, y)
            if op == '**': return x ** y
            if op == '<': return x < y
            if op == '>': return x > y
            if op == '<=': return x <= y
            if op == '>=': return x >= y
            raise Unsupported(op)
        if t == 'assign':
            op, tgt, val = n[1], n[2], n[3]
            if tgt[0] != 'id': raise Unsupported('member-assign')
            nm = tgt[1]
            if op == '=': v = self.ev(val, sc)
            elif op == '||=': v = sc.get(nm) if truthy(sc.get(nm)) else self.ev(val, sc)
            else:
                v = self.ev(('bin', op[:-1], ('id', nm), val), sc)
            sc[nm] = v; return v
        raise Unsupported(t)
    def run(self, stmts, sc):
        for s in stmts:
            t = s[0]
            if t == 'nop': continue
            if t == 'block': self.run(s[1], sc)
            elif t == 'decl':
                for nm, init in s[1]: sc[nm] = self.ev(init, sc) if init else None
            elif t == 'if':
                if truthy(self.ev(s[1], sc)): self.run([s[2]], sc)
                elif s[3]: self.run([s[3]], sc)
            elif t == 'ret': raise Ret(self.ev(s[1], sc) if s[1] else None)
            elif t == 'expr': self.ev(s[1], sc)

def find_calls(toks, names):
    """Return list of (name, arg-token-lists) for calls to given function names."""
    out = []
    for i, (k, v) in enumerate(toks):
        if k == 'id' and v in names and toks[i + 1][1] == '(':
            depth, j, args, cur = 0, i + 1, [], []
            while True:
                kk, vv = toks[j]
                if vv in ('(', '[', '{'): depth += 1
                if vv in (')', ']', '}'): depth -= 1
                if depth == 0 and vv == ')': args.append(cur); break
                if depth == 1 and vv == ',': args.append(cur); cur = []
                elif not (depth == 1 and vv == '(' and j == i + 1): cur.append((kk, vv))
                j += 1
            out.append((v, [a + [('eof', '')] for a in args]))
    return out

def ltruthy(v):
    if isinstance(v, (Unknown, Formula)): return False
    if isinstance(v, Obj): return True
    if isinstance(v, (list, dict)) or callable(v): return True
    return bool(v) and not (isinstance(v, float) and math.isnan(v))

class Lenient(Evaluator):
    """Never fails: unknown things become Unknown, unknown conditions are false."""
    def __init__(self, env, funcs):
        super().__init__(env, funcs, set(), True)
    def ev(self, n, sc):
        t = n[0]
        try:
            if t == '?':
                return self.ev(n[2], sc) if ltruthy(self.ev(n[1], sc)) else self.ev(n[3], sc)
            if t == 'un' and n[1] == '!':
                return not ltruthy(self.ev(n[2], sc))
            if t == 'bin' and n[1] in ('&&', '||', '??'):
                a = self.ev(n[2], sc)
                if n[1] == '&&': return self.ev(n[3], sc) if ltruthy(a) else a
                if n[1] == '||': return a if ltruthy(a) else self.ev(n[3], sc)
                return a if a is not None and not isinstance(a, Unknown) else self.ev(n[3], sc)
            if t == 'bin' and n[1] == '+':
                a, b = self.ev(n[2], sc), self.ev(n[3], sc)
                if isinstance(a, str) or isinstance(b, str): return self.tostr(a) + self.tostr(b)
                if isinstance(a, Unknown) or isinstance(b, Unknown): return Unknown('+')
                return num(a) + num(b)
            if t == 'bin' and n[1] in ('===', '==', '!==', '!='):
                a, b = self.ev(n[2], sc), self.ev(n[3], sc)
                if isinstance(a, Unknown) or isinstance(b, Unknown): return Unknown('cmp')
            if t == 'bin' and n[1] in ('<', '>', '<=', '>=', '-', '*', '/', '%', '**'):
                a, b = self.ev(n[2], sc), self.ev(n[3], sc)
                if isinstance(a, Unknown) or isinstance(b, Unknown): return Unknown('arith')
                if a is None or b is None:
                    if n[1] in ('<', '>', '<=', '>='): return False
                    return Unknown('nan')
            return super().ev(n, sc)
        except Ret:
            raise
        except Exception as e:
            return Unknown(str(e)[:40])
    def run(self, stmts, sc):
        for s in stmts:
            t = s[0]
            if t == 'nop': continue
            if t == 'block': self.run(s[1], sc)
            elif t == 'decl':
                for nm, init in s[1]: sc[nm] = self.ev(init, sc) if init else None
            elif t == 'if':
                if ltruthy(self.ev(s[1], sc)): self.run([s[2]], sc)
                elif s[3]: self.run([s[3]], sc)
            elif t == 'ret': raise Ret(self.ev(s[1], sc) if s[1] else None)
            elif t == 'expr': self.ev(s[1], sc)
