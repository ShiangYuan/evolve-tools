#!/usr/bin/env python3
"""Extract production breakdown entries (producers / modifiers / consumers) from main.js, statically."""
import json, re, sys
import os as _os
EVOLVE = _os.environ.get('EVOLVE_DIR') or _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', '..', '.cache', 'Evolve')

SRC = _os.path.join(EVOLVE, 'src') + '/'
zh = json.load(open(_os.path.join(EVOLVE, 'strings', 'strings.zh-TW.json'), encoding='utf8'))
en = json.load(open(_os.path.join(EVOLVE, 'strings', 'strings.json'), encoding='utf8'))
def L(k, vals=None):
    s = zh.get(k) or en.get(k)
    if s is None: return None
    for i, v in enumerate(vals or []): s = s.replace('%' + str(i), str(v))
    return s

lines = open(SRC + 'main.js', encoding='utf8').read().split('\n')
EXCL_PREFIX = ('tau_', 'portal_', 'eden_', 'space_titan', 'space_enceladus', 'space_triton', 'space_kuiper', 'space_eris',
               'space_syndicate', 'space_spc_', 'outer_', 'tp_', 'events_')
EXCL_JOBS = ('pit_miner', 'torturer', 'priest_warlord')

ASSIGN = re.compile(r"breakdown\.p(?:\.consume)?(?:\.(\w+)|\['(\w+)'\]|\[(\w[\w.]*)\])\[(.+?)\]\s*(=|-=|\+=)\s*(.+?);\s*$")
CONS = re.compile(r"breakdown\.p\.consume(?:\.(\w+)|\['(\w+)'\])\[(.+?)\]\s*(?:=|-=|\+=)")

def label_of(expr):
    """Return (text, sub, keys) for a label expression."""
    sub = 'ᄂ' in expr
    keys = [k for k in re.findall(r"loc\(\s*['`]([\w]+)['`]", expr) if not k.startswith(EXCL_PREFIX)]
    jobs = [j for j in re.findall(r"jobName\('(\w+)'\)", expr) if j not in EXCL_JOBS]
    allkeys = re.findall(r"loc\(\s*['`]([\w]+)['`]", expr) + ['job_' + j for j in re.findall(r"jobName\('(\w+)'\)", expr)]
    if allkeys and not keys and not jobs: return None, sub, allkeys
    parts = []
    for k in keys: parts.append((L(k) or k) + ('（挑戰模式）' if k.startswith('evo_challenge_') else ''))
    for j in jobs: parts.append(L('job_' + j) or j)
    SN = {'lumberyard': 'city_lumber_yard', 'windmill': 'city_mill_title2', 'dormitory': 'galaxy_dormitory'}
    for sn in re.findall(r"structName\('(\w+)'\)", expr):
        if not (keys or jobs) or True: parts.append(L(SN.get(sn, 'city_' + sn)) or sn); keys.append('struct_' + sn)
    if parts and len(parts) > 1 and re.search(r"structName", expr) and ('cataclysm' in expr or 'orbit_decayed' in expr):
        parts = parts[-1:]
    if 'resource.Authority.name' in expr: parts.append(L('resource_Authority_name')); keys.append('authority')
    if 'global.race.species' in expr or 'races[' in expr: parts.append('（種族）')
    if 'housingLabel(' in expr: parts.append(L('city_basic_housing_title'))
    if 'biodome.title()' in expr: parts.append(L('space_red_biodome_title'))
    if 'sign_${' in expr: parts.append('星座')
    if 'loc(name)' in expr: parts.append('儀式')
    if 'tauceti' in expr or expr.strip() in ("'isolation'", 'isolation'): return None, sub, ['tau_']
    if "flib('name')" in expr: parts.append('你的種族本身（特定特質）')
    if expr.strip() == 'stone_prod_name': parts.append(L('workers')); keys.append('job_quarry_worker')
    if not parts:
        qk = [q for q in re.findall(r"['`]([\w]+)['`]", expr) if L(q) and not q.startswith(EXCL_PREFIX)]
        if qk: parts.append(L(qk[-1]))
    if not parts:
        m = re.search(r"['`]([^'`]+)['`]", expr)
        parts.append(m.group(1) if m else expr)
    txt = ' · '.join(p for p in parts if p)
    if 'planetName().red' in expr: txt = txt.replace('%0', L('race_human_solar_red'))
    return txt, sub, keys + ['job_' + j for j in jobs]

def excluded(keys):
    return any(k.startswith(EXCL_PREFIX) or k in ('job_' + j for j in EXCL_JOBS) for k in keys)

IDENT = re.compile(r'\b([a-zA-Z_]\w*)\b')
SKIP_IDS = {'loc', 'global', 'Math', 'toFixed', 'round', 'v', 'breakdown', 'p', 'true', 'false', 'race', 'tech', 'city', 'jobName', 'hunger', 'global_multiplier'}

def trace(expr, at):
    """find defining / modifying lines for identifiers used in expr (search backwards ~220 lines)."""
    ids = [i for i in dict.fromkeys(IDENT.findall(expr)) if i not in SKIP_IDS and not i[0].isupper()]
    out = []
    for name in ids[:4]:
        found = []
        for j in range(at - 1, max(0, at - 220), -1):
            ln = lines[j].strip()
            if re.match(rf'(let|var|const)\s+{name}\s*=', ln) or re.match(rf'{name}\s*(\*=|\+=|-=|/=|=)\s*', ln):
                if 'breakdown' in ln: continue
                found.append(ln if len(ln) < 160 else ln[:157] + '…')
                if ln.startswith(('let', 'var', 'const')): break
            if len(found) >= 5: break
        if not found:
            for j in range(at - 220, 0, -1):
                ln = lines[j].strip()
                if re.match(rf'(let|var|const)\s+{name}\s*=', ln):
                    found.append(ln if len(ln) < 160 else ln[:157] + '…'); break
        out.extend(reversed(found))
    return out

REFS = [
    ('tech', r"global\.tech\[['`](\w+)['`]\]|global\.tech\.(\w+)"),
    ('ach', r"global\.stats\.achieve\[['`](\w+)['`]\]|global\.stats\.achieve\.(\w+)"),
    ('trait', r"global\.race\[['`](\w+)['`]\]|traits\.(\w+)\.vars"),
    ('gene', r"global\.genes\[['`](\w+)['`]\]|global\.genes\.(\w+)"),
    ('gov', r"govern\.type\s*===\s*['`](\w+)['`]|govEffect\.(\w+)\("),
    ('govr', r"govActive\(['`](\w+)['`]"),
    ('biome', r"biome\s*===\s*['`](\w+)['`]|biomes\.(\w+)\.vars"),
    ('ptrait', r"ptrait\.includes\(['`](\w+)['`]\)|planetTraits\.(\w+)\.vars"),
    ('bld', r"(?:p_on|support_on|int_on|gal_on|spire_on)\[['`](\w+)['`]\]|global\.(?:city|space|interstellar|galaxy)\[['`](\w+)['`]\]|global\.(?:city|space|interstellar|galaxy)\.(\w+)\.(?:count|on)"),
    ('prod', r"production\(['`](\w+)['`]"),
    ('job', r"civic\[['`](\w+)['`]\]\.workers|civic\.(\w+)\.workers|workerScale\([^,]+,['`](\w+)['`]"),
    ('pres', r"global\.prestige\.(\w+)|global\.prestige\[['`](\w+)['`]\]"),
    ('season', r"global\.city\.calendar\.(season|weather|temp|moon)"),
]
def factors(expr, at, depth=2):
    seen_lines, todo, seen_ids = [expr], [(expr, 0)], set()
    while todo:
        ex, d = todo.pop()
        if d >= depth: continue
        for name in dict.fromkeys(IDENT.findall(ex)):
            if name in SKIP_IDS or name in seen_ids or name[0].isupper(): continue
            seen_ids.add(name)
            for j in range(at - 1, max(0, at - 260), -1):
                ln = lines[j].strip()
                if 'breakdown' in ln: continue
                if re.match(rf'(let|var|const)\s+{name}\s*=', ln) or re.match(rf'{name}\s*(\*=|\+=|-=|/=|=)\s*', ln):
                    seen_lines.append(ln); todo.append((ln.split('=', 1)[1], d + 1))
                    if ln.startswith(('let', 'var', 'const')): break
                    # include the enclosing if-condition line
                    k = j - 1
                    while k > j - 4 and k > 0:
                        cl = lines[k].strip()
                        if cl.startswith(('if', '} else if', 'else if')): seen_lines.append(cl); break
                        k -= 1
    out = []
    blob = '\n'.join(seen_lines)
    lv = {}
    for m in re.finditer(r"global\.tech\[['`](\w+)['`]\]\s*(>=|===|==|>)\s*(\d+)|global\.tech\.(\w+)\s*(>=|===|==|>)\s*(\d+)", blob):
        k = m.group(1) or m.group(4); op = m.group(2) or m.group(5); n = int(m.group(3) or m.group(6))
        if op == '>': n += 1
        lv.setdefault(k, set()).add(n)
    for typ, rx in REFS:
        for m in re.finditer(rx, blob):
            key = next(g for g in m.groups() if g)
            if typ == 'tech' and key in lv:
                tail = blob[m.end():m.end() + 8]
                if re.match(r"\s*(>=|===|==|>)\s*\d", tail) or re.match(r"\s*(\?|&&|\|\||\))", tail):
                    for n in sorted(lv[key]):
                        if ('techl', f'{key}:{n}') not in out: out.append(('techl', f'{key}:{n}'))
                    continue
            if (typ, key) not in out: out.append((typ, key))
    return out

def indent(l): return len(l) - len(l.lstrip(' '))
def enclosing_conds(i):
    """list of (condition_text, negated) for blocks enclosing line i (innermost first)."""
    out, cur = [], indent(lines[i])
    j = i - 1
    while j > 0 and cur > 4:
        l = lines[j]
        if l.strip() and indent(l) < cur:
            st = l.strip()
            cur = indent(l)
            if st.startswith('} else {') or st == 'else {':
                # find matching if at same indent above
                k = j - 1
                while k > 0:
                    lk = lines[k]
                    if indent(lk) == cur and re.match(r'\s*(\}\s*)?(else\s+)?if \(', lk):
                        out.append((lk.strip(), True))
                        if lk.strip().startswith('if'): break
                    elif indent(lk) < cur and lk.strip(): break
                    k -= 1
            elif re.match(r'(\}\s*)?(else\s+)?if \(', st):
                out.append((st, False))
            elif re.match(r'(export )?function |\w+\(.*\)\s*\{$', st) and cur <= 4:
                break
        j -= 1
    return out
SCEN = ('cataclysm', 'warlord', 'lone_survivor', 'orbit_decayed', 'truepath', 'isolation')
def cond_tags(i):
    """('skip', None) if only in non-standard scenario; else list of required race traits"""
    req = []
    for c, neg in enclosing_conds(i):
        pos_traits = re.findall(r"(?<!!)global\.race\[['`](\w+)['`]\]", c)
        neg_traits = re.findall(r"!global\.race\[['`](\w+)['`]\]", c)
        if not neg:
            if any(t in SCEN for t in pos_traits) and '||' not in c: return None
            if "tech['isolation']" in c and '||' not in c: return None
            if '||' not in c:
                req += [t for t in pos_traits if t not in SCEN and t not in ('universe',)]
            if re.search(r"universe\s*===\s*'(\w+)'", c) and '||' not in c: req.append('universe:' + re.search(r"universe\s*===\s*'(\w+)'", c).group(1))
        else:
            # else-branch of `if (global.race['x'])` -> ordinary case; but else of `!global.race[x]` -> requires x
            if '||' not in c and '&&' not in c:
                req += [t for t in neg_traits if t not in SCEN]
                if any(t in SCEN for t in neg_traits): return None
    return list(dict.fromkeys(req))

prod = {}   # res -> list of entries
last_v = {}  # res -> label of last producer seen in source order
cons = {}   # label text -> set(res)
for i, ln in enumerate(lines):
    if 'breakdown.p' not in ln or "breakdown.p['consume']" in ln: continue
    m = ASSIGN.search(ln)
    if not m: continue
    res = m.group(1) or m.group(2) or m.group(3)
    label_expr, op, val = m.group(4), m.group(5), m.group(6)
    text, sub, keys = label_of(label_expr)
    if text is None: continue
    if '.consume' in ln[:ln.index('breakdown.p') + 20]:
        cm = CONS.search(ln)
        if cm and text:
            r = cm.group(1) or cm.group(2)
            cons.setdefault(text, set()).add(r)
        continue
    if res in ('consume',) or '.' in res or res in ('r', 'res', 'craft', 'imprt_res', 'exprt_res'): continue
    kind = 'v' if re.search(r"'v'|v`", val) else ('%' if '%' in val else '?')
    ct = cond_tags(i)
    if ct is None: continue
    if 'zigValStone' in ' '.join(lines[max(0, i - 2):i + 1]): continue   # only >1 in cataclysm / orbit-decay runs
    e = {'l': text, 'sub': sub, 'k': kind, 'line': i + 1}
    if ct: e['req'] = ct
    if kind == 'v' and not sub: last_v[res] = text
    if sub: e['par'] = last_v.get(res)
    expr = re.sub(r"\s*\+\s*'[v%]'\s*$|\.toFixed\(\d\)", '', val)
    e['expr'] = expr.strip()
    e['trace'] = trace(expr, i)
    e['keys'] = keys
    e['fx'] = factors(expr, i)
    lst = prod.setdefault(res, [])
    ex = next((x for x in lst if x['l'] == e['l'] and x['sub'] == e['sub'] and x.get('par') == e.get('par')), None)
    if ex is None: lst.append(e)
    elif ex.get('req') and not e.get('req'): ex.pop('req')
    elif ex.get('req') and e.get('req') and ex['req'] != e['req']:
        ex['req'] = [r for r in ex['req'] if r in e['req']] or ex['req'] + [r for r in e['req'] if r not in ex['req']]
        ex['alt'] = 1

# ---------- audit: what actually feeds modRes('R', ...) ----------
audit = {}
MODRES = re.compile(r"modRes\('(\w+)',\s*(.+?)\);")
for i, ln in enumerate(lines):
    for m in MODRES.finditer(ln):
        res, expr = m.group(1), m.group(2).strip()
        if expr.startswith('-'): continue
        # skip truepath / portal-only branches by looking at the nearest enclosing if
        ctx = ' '.join(lines[max(0, i - 6):i])
        if re.search(r"tauceti|truepath'\]\s*\)|global\.portal\[|isolation'\]", ctx) and 'Iron' != res: pass
        fx = factors(expr, i, depth=3)
        a = audit.setdefault(res, [])
        for f in fx:
            if f not in a: a.append(f)
        # attach to the nearest producer entry of this resource above the modRes line
        cands = [e for e in prod.get(res, []) if e['k'] == 'v' and not e['sub'] and e['line'] <= i + 1 and i + 1 - e['line'] < 300]
        tgt = max(cands, key=lambda e: e['line']) if cands else None
        if tgt is None and prod.get(res):
            tgt = next((e for e in prod[res] if e['k'] == 'v' and not e['sub']), None)
        if tgt is not None:
            for f in fx:
                if f not in tgt['fx'] and tuple(f) not in {tuple(x) for x in tgt['fx']}: tgt['fx'].append(f)
missing = {}
for res, fx in audit.items():
    have = set()
    for e in prod.get(res, []):
        have.update(tuple(x) for x in e['fx'])
    miss = [f for f in fx if tuple(f) not in have]
    if miss: missing[res] = miss

json.dump({'prod': prod, 'audit_missing': missing, 'cons': {k: sorted(v) for k, v in cons.items()}}, open(sys.argv[1], 'w', encoding='utf8'), ensure_ascii=False)
for r in ['Iron', 'Steel', 'Global', 'Alloy', 'Graphene']:
    print(r, [(e['l'], e['k'], e['sub']) for e in prod.get(r, [])])
print(len(prod), 'resources;', sum(len(v) for v in prod.values()), 'entries;', len(cons), 'consumer labels')
print(prod['Iron'][-3])
