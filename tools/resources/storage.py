#!/usr/bin/env python3
"""Statically extract storage-cap sources from Evolve's main.js caps block.

Output (stor.json):
  base   {res: initial cap}                     — the `var caps = {...}` table (non-evolution stage)
  src    [{uid, res, v, sr, m, wc, bh, pw, req}] — one entry per (building, resource) cap gain
           v    per-building base value (None = could not be read statically)
           sr   1 if the game wraps it in spatialReasoning() (global storage factor)
           m    multiplier kind: 'sm' storageMultipler, 'gar'/'garh' garage (normal/heavy), 'gw' gatewayStorage, '' none
           wc   extra factor applied with world_control (e.g. 1.5), bh 1 if BHStorageMulti
           pw   1 if it counts powered / supported buildings (p_on, support_on, int_on, gal_on) instead of all
           req  {tech: level} from nested `if (global.tech[...] >= n)` around the gain
  crate  {cost: {res: n}, alt: [...]}, container {cost: {...}}
Only buildings that exist in out.json (standard path) are kept. Values are approximate by design:
the page calibrates them against the save's real caps.
"""
import json, re, sys, os

EVOLVE = os.environ.get('EVOLVE_DIR') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '.cache', 'Evolve')
SRC = os.path.join(EVOLVE, 'src')
main = open(os.path.join(SRC, 'main.js'), encoding='utf8').read()
resjs = open(os.path.join(SRC, 'resources.js'), encoding='utf8').read()
out = json.load(open('out.json', encoding='utf8'))
B = out['buildings']
UID = {}
for b in B:
    UID.setdefault(b['id'], []).append(b['sec'] + ':' + b['id'])
BY = {(b['sec'], b['id']): b for b in B}

# ---------- the caps region ----------
i0 = main.index('// Resource caps')
i1 = main.index('let tempCrates', i0)
region = main[i0:i1]

# initial caps table
m = re.search(r'var caps = \{(.*?)\n\s*\};', region, re.S)
base = {}
for k, v in re.findall(r'\n\s*(\w+):\s*([^,\n]+),', m.group(1)):
    nums = re.findall(r'(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])', v)
    if nums: base[k] = float(nums[-1])   # ternaries: take the default (else) branch

def match_brace(s, i):
    """s[i] == '{' → index of the matching '}'."""
    d = 0
    for j in range(i, len(s)):
        if s[j] == '{': d += 1
        elif s[j] == '}':
            d -= 1
            if d == 0: return j
    return len(s)

def top_blocks(s, indent=8):
    """top-level `if (cond){ body }` blocks at the given indentation, with any `else if` chained."""
    res = []
    for mm in re.finditer(r'\n' + ' ' * indent + r'(?:else\s+)?if \((.*?)\)\s*\{', s):
        i = s.index('{', mm.end() - 1)
        j = match_brace(s, i)
        res.append((mm.group(1), s[i + 1:j]))
    return res

STRUCT_RE = re.compile(r"global\.(city|space|interstellar|galaxy)(?:\[['\"](\w+)['\"]\]|\.(\w+))")
PON_RE = re.compile(r"\b(p_on|support_on|int_on|gal_on)\[['\"](\w+)['\"]\]")

def uid_for(sec, sid):
    u = f'{sec}:{sid}'
    return u if any(u in v for v in UID.values()) else None

def uid_by_id(sid):
    c = UID.get(sid) or []
    return c[0] if len(c) == 1 else None

NUM = r'(\d+(?:\.\d+)?)'

def num_of(expr, env):
    """per-building number in the main gain expression: literal, ternary default, or `let id = <number>`."""
    sr = 'spatialReasoning' in expr
    m = re.search(r'spatialReasoning\(\s*\(?\s*' + NUM + r'(?![\w.])', expr)
    if m: return float(m.group(1)), True
    m = re.search(r'spatialReasoning\(\s*(\w+)\s*(?:\*[^)]*)?\)', expr)
    if m and m.group(1) in env: return env[m.group(1)], True
    m = re.search(r'\?\s*' + NUM + r'\s*:\s*' + NUM + r'(?![\w.])', expr)   # (cond ? a : b) → default b
    if m: return float(m.group(2)), sr
    for pat in (r'(?:\.count|\])\s*\*\s*\(?\s*' + NUM + r'(?![\w.])', NUM + r'\s*\*\s*\(?\s*(?:global\.|p_on|support_on|int_on|gal_on)'):
        m = re.search(pat, expr)
        if m: return float(m.group(1)), sr
    for idm in re.finditer(r'\b([a-z_]\w*)\b', expr):
        if env.get(idm.group(1)): return env[idm.group(1)], sr
    for fm in re.finditer(r'(?:\.|\b)(\w+)\((?:wiki)?\)', expr):   # helper like bank_vault() / knowVal()
        v = fn_base(fm.group(1))
        if v is not None: return v, sr or fn_base(fm.group(1), sr_check=True)
    return None, sr

ALLSRC = ''.join(open(os.path.join(SRC, f), encoding='utf8').read() for f in ('actions.js', 'space.js', 'main.js', 'resources.js'))
def fn_base(name, sr_check=False):
    """first `let x = <number>` in a helper function body (its un-upgraded base value)."""
    if name in ('spatialReasoning', 'storageMultipler', 'BHStorageMulti', 'round', 'min', 'max', 'floor'): return None
    m = re.search(r'(?:function\s+' + name + r'|\n\s+' + name + r')\((?:wiki)?\)\s*\{', ALLSRC)
    if not m: return None
    i = ALLSRC.index('{', m.end() - 1)
    body = ALLSRC[i + 1:match_brace(ALLSRC, i)]
    if sr_check: return 'spatialReasoning' in body
    env = let_env(body)
    for k in ('base', 'vault', 'value', 'gain'):
        if k in env: return env[k]
    return max(env.values()) if env else None

def let_env(body):
    """`let x = 125;` or `let x = cond ? 15 : 10;` (→ default 10). Anything else is left unresolved."""
    env = {}
    for k, v in re.findall(r'\blet\s+(\w+)\s*=\s*([^;]+);', body):
        v = v.strip()
        if k in env: continue
        m = re.fullmatch(NUM, v) or re.fullmatch(r'[^;]*\?[^;:]*:\s*' + NUM, v)
        if m: env[k] = float(m.group(m.lastindex)); continue
        f = re.fullmatch(r'(?:[^;]*\?[^;:]*:\s*)?(\w+)\(\)', v)   # let vault = … : bank_vault();
        if f and f.group(1) != 'BHStorageMulti':
            fv = fn_base(f.group(1))
            if fv is not None: env[k] = fv
    return env

def enclosing_reqs(body, pos):
    """tech requirements from nested `if (global.tech[...] >= n)` blocks enclosing body[pos]."""
    req = {}
    for mm in re.finditer(r'if \(([^{]*?)\)\s*\{', body[:pos]):
        i = body.index('{', mm.end() - 1)
        if match_brace(body, i) > pos:
            for k, a, b in re.findall(r"global\.tech(?:\[['\"](\w+)['\"]\]|\.(\w+))\s*>=\s*(\d+)", mm.group(1)):
                req[k or a] = int(b)
    return req

def val_map(b):
    fn = b.get('fn', {}).get('val')
    if not fn: return {}
    vm = {}
    for r, v in re.findall(r"case '(\w+)':\s*return\s+([^;]+);", fn[1]):
        nums = re.findall(r'(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])', v)
        if nums: vm[r] = float(nums[-1])
    return vm

src, skipped = [], []
for cond, body in top_blocks(region):
    env = let_env(body)
    sm = STRUCT_RE.search(cond) or STRUCT_RE.search(body)
    pm = PON_RE.search(cond)
    # ---- generic storage loop: actions.<path>.val(res) ----
    gm = re.search(r'actions\.([\w.]+)\.val\(res\)', body)
    if gm and 'caps[res]' in body:
        path = gm.group(1).split('.')
        sec = 'space' if path[0] == 'space' else path[0]
        b = BY.get((sec, path[-1]))
        if not b: skipped.append(('loop', gm.group(1))); continue
        kind = 'sm' if 'storageMultipler(' in body and 'global.race[\'warlord\']' not in body.split('storageMultipler(')[0][-60:] else ''
        if '.multiplier(' in body: kind = 'gar'
        if 'tpStorageMultiplier' in body: kind = 'tp'
        heavy = set()
        hf = b.get('fn', {}).get('heavy')
        if hf: heavy = set(re.findall(r"'(\w+)'", hf[1]))
        for r, v in val_map(b).items():
            src.append({'uid': b['sec'] + ':' + b['id'], 'res': r, 'v': v, 'sr': 1, 'm': (kind + 'h') if kind == 'gar' and r in heavy else kind, 'wc': 1, 'bh': 0, 'pw': 0, 'req': {}})
        continue
    # ---- explicit caps['X'] += expr ----
    for cm in re.finditer(r"caps(?:\[['\"](\w+)['\"]\]|\.(\w+))\s*\+=\s*([^;]+);", body):
        res = cm.group(1) or cm.group(2)
        expr = cm.group(3).strip()
        pos = cm.start()
        full, muls = expr, ''
        vm = re.fullmatch(r'\(?\s*(\w+)\s*\)?', expr)
        if vm and vm.group(1) not in ('base',):
            var = vm.group(1)
            # last plain assignment before this statement + following `var *= …` (modifiers only)
            asg = [a for a in re.finditer(r'(?:let\s+)?(?<![\w.])' + var + r'\s*=\s*([^;]+);', body[:pos])]
            if asg:
                full = asg[-1].group(1)
                tail = body[asg[-1].end():pos]
                muls = ' '.join(re.findall(r'\b' + var + r'\s*\*=\s*([^;]+);', tail))
        pon = PON_RE.search(full)
        st = STRUCT_RE.search(full)
        st_ok = st and '.count' in full[st.start():st.start() + 60]
        if st_ok and (not pon or st.start() < pon.start()):
            uid = uid_for(st.group(1), st.group(2) or st.group(3))
        elif pon:
            uid = uid_by_id(pon.group(2))
        elif sm:
            uid = uid_for(sm.group(1), sm.group(2) or sm.group(3))
        elif pm:
            uid = uid_by_id(pm.group(2))
        else:
            uid = None
        if not uid: skipped.append((res, cond[:50])); continue
        v, sr = num_of(full, env)
        if v is not None and v < 1: v = None   # a ratio / multiplier picked up by mistake
        src.append({
            'uid': uid, 'res': res, 'v': v, 'sr': 1 if sr else 0,
            'm': 'gw' if 'gatewayStorage' in body and '* multiplier' in full else '',
            'wc': 1.5 if re.search(r"world_control'\]\s*\?\s*1\.5", full + muls) else 1,
            'bh': 1 if 'BHStorageMulti' in full else 0,
            'pw': 1 if pon and not st_ok else 0,
            'req': enclosing_reqs(body, pos),
        })

# de-duplicate (same building + resource can appear via if/else branches: keep the first)
seen, uniq = set(), []
for s in src:
    k = (s['uid'], s['res'])
    if k in seen: continue
    seen.add(k); uniq.append(s)
src = uniq

# ---------- crates / containers: build cost ----------
def build_cost(fn_name):
    body = re.search(r'function ' + fn_name + r'\(num\)\s*\{(.*?)\n\}', resjs, re.S).group(1)
    return body

cb = build_cost('buildCrate')
ct = build_cost('buildContainer')
crate = {'cost': {'Plywood': 10}, 'alt': [{'tr': 'kindling_kindred', 'cost': {'Stone': 200}}, {'tr': 'smoldering', 'cost': {'Chrysotile': 200}}, {'tr': 'iron_wood', 'cost': {'Lumber': 200}}]}
# sanity-check the hand-written crate cost against the source
assert "'Plywood'" in cb and '200 : 10' in cb, 'crate cost changed in resources.js — update storage.py'
cm = re.search(r"global\.resource\['(\w+)'\]\.amount\s*<\s*(\d+)\s*\*", ct)
container = {'cost': {cm.group(1): float(cm.group(2))}}

json.dump({'base': base, 'src': src, 'crate': crate, 'container': container},
          open(sys.argv[1], 'w', encoding='utf8'), ensure_ascii=False)
print(len(src), 'storage sources;', len(skipped), 'skipped (out of scope)')
for s in src: print('  ', s['uid'], s['res'], s['v'], 'sr' if s['sr'] else '', s['m'], s['wc'] if s['wc'] != 1 else '', 'bh' if s['bh'] else '', 'pw' if s['pw'] else '', s['req'] or '')
for s in skipped: print('  skip', s)
