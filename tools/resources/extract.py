#!/usr/bin/env python3
"""Statically extract Evolve resource / building / tech data (standard path) to JSON."""
import json, re, sys, math
import os as _os
EVOLVE = _os.environ.get('EVOLVE_DIR') or _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', '..', '.cache', 'Evolve')

sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from jsmini import *

SRC = _os.path.join(EVOLVE, 'src') + '/'
zh = json.load(open(_os.path.join(EVOLVE, 'strings', 'strings.zh-TW.json'), encoding='utf8'))
en = json.load(open(_os.path.join(EVOLVE, 'strings', 'strings.json'), encoding='utf8'))
def L(k, vals=None):
    s = zh.get(k) or en.get(k)
    if s is None: return None
    for i, v in enumerate(vals or []):
        s = s.replace('%' + str(i), str(v))
    return s


def _span(lines, start_pat, end_pat):
    s = next(i for i, l in enumerate(lines) if re.match(start_pat, l))
    e = next(i for i in range(s + 1, len(lines)) if re.match(end_pat, lines[i]))
    return s, e

def lines_of(f): return open(SRC + f, encoding='utf8').read().split('\n')

def blocks(seg, indent):
    out, cur, key = [], None, None
    pat = re.compile(r'^' + ' ' * indent + r'([a-zA-Z_0-9]+): \{')
    end = ' ' * indent + '}'
    for ln in seg:
        m = pat.match(ln)
        if m and cur is None:
            key, cur = m.group(1), [ln]
            if re.search(r'\},?\s*$', ln) and ln.count('{') == ln.count('}'):
                out.append((key, cur)); cur = None
            continue
        if cur is not None:
            cur.append(ln)
            if ln.startswith(end) and not ln.startswith(end + ' '):
                out.append((key, cur)); cur = None
    return out

def sub_object(text, field):
    """Return inner text of `field: { ... }` (first occurrence at shallowest depth)."""
    m = re.search(r'\n\s*' + field + r':\s*\{', text)
    if not m: return None
    i, depth = m.end(), 1
    j = i
    while depth and j < len(text):
        c = text[j]
        if c == '{': depth += 1
        elif c == '}': depth -= 1
        j += 1
    return text[i:j - 1]

def simple_dict(text, field):
    m = re.search(r'\n\s*' + field + r':\s*\{([^{}]*)\}', text)
    if not m: return None
    return {a: float(b) for a, b in re.findall(r"'?(\w+)'?\s*:\s*([\d.]+)", m.group(1))}

def simple_list(text, field):
    m = re.search(r'\n\s*' + field + r':\s*\[([^\]]*)\]', text)
    return re.findall(r"'(\w+)'", m.group(1)) if m else None

# ---------- evaluation environment: a "plain" standard-universe run ----------
def make_env():
    race = Obj({'universe': 'standard', 'species': 'human'}, None)
    g = Obj({
        'race': race, 'tech': Obj({}, None), 'city': Obj({'ptrait': [], 'biome': 'grassland', 'geology': Obj()}, None),
        'space': Obj({}, None), 'interstellar': Obj({}, None), 'galaxy': Obj({}, None), 'portal': Obj({}, None),
        'tauceti': Obj({}, None), 'eden': Obj({}, None), 'stats': Obj({'achieve': Obj({}, None), 'feat': Obj({}, None)}),
        'genes': Obj({}, None), 'civic': Obj({'govern': Obj({'type': 'anarchy'})}, None), 'prestige': Obj({}, Obj({'count': 0.0})),
        'resource': Obj({}, Obj({'amount': 0.0, 'max': 0.0, 'display': False})), 'settings': Obj({}, None), 'custom': Obj({}, None),
        'starDock': Obj({}, None), 'arpa': Obj({}, None), 'blood': Obj({}, None), 'pillars': Obj({}, None),
    }, None)
    return {'global': g, 'Math': Obj({'round': lambda x: round_js(x), 'floor': lambda x: math_wrap(math.floor, x), 'ceil': lambda x: math_wrap(math.ceil, x),
                                      'min': lambda *a: min(num(x) for x in a), 'max': lambda *a: max(num(x) for x in a),
                                      'log': lambda x: math.log(num(x)), 'log2': lambda x: math.log2(num(x)), 'sqrt': lambda x: math.sqrt(num(x)), 'abs': lambda x: abs(num(x))}),
            'offset': None, 'wiki': None}

def math_wrap(fn, x):
    if isinstance(x, Formula): return x
    return float(fn(num(x)))
def round_js(x):
    if isinstance(x, Formula): return x
    return float(math.floor(num(x) + 0.5))

def make_funcs(notes, numeric=None):
    MM = []
    def cnt(struct, sec):
        return numeric.get((sec, struct), 0) if numeric is not None else 0
    def cm(struct, offset, base, mult, cat=None, *rest):
        if numeric is not None: return float(math.floor(num(mult) ** cnt(struct, cat or 'city') * num(base) + 0.5))
        f = Formula('c', struct, num(base), num(mult), cat or 'city'); f.mm = list(MM); MM.clear(); return f
    def scm(action, offset, base, mult, sector=None, cmin=None, *rest):
        if numeric is not None: return float(math.floor(num(mult) ** cnt(action, sector or 'space') * num(base) + 0.5))
        f = Formula('s', action, num(base), num(mult), sector or 'space', num(cmin) if cmin is not None else None); f.mm = list(MM); MM.clear(); return f
    def mmod(tag):
        def g(v, *r): MM.append(tag); return v
        return g
    def tcm(trait, v, *r): notes.add('stubborn'); return v
    def fuel(v, *r): notes.add('fuel'); return v
    def passthru(tag):
        def f(v=None, *r): notes.add(tag); return v
        return f
    return {
        'costMultiplier': cm, 'spaceCostMultiplier': scm, 'traitCostMod': tcm, 'fuel_adjust': fuel,
        'loc': lambda k, *a: L(k) or k, 'eventActive': lambda *a: Obj({'active': False}),
        'govActive': lambda *a: False, 'checkRequirements': lambda *a: False, 'shrineBonusActive': lambda *a: False,
        'darkEffect': lambda *a: 0.0, 'piracy': lambda *a: 1.0, 'syndicate': lambda *a: 1.0, 'fathomCheck': lambda *a: 0.0,
        'isStargateOn': lambda *a: False, 'gal_on': Obj({}, 0.0), 'p_on': Obj({}, 0.0), 'support_on': Obj({}, 0.0),
        'housingLabel': lambda *a: 'housing', 'hoovedRename': lambda *a: 'Horseshoe', 'popCost': lambda p: p,
        'calcPillar': lambda *a: [1.0, 1.0], 'calc_mastery': lambda *a: 0.0, 'templeCount': lambda *a: 0.0,
        'structName': lambda k: L('city_' + k) or k, 'jobScale': lambda x: x, 'highPopAdjust': lambda x: x,
        'assemblyCostAdjust': passthru('assembly'), 'bananaPerk': mmod('banana'), 'dirt_adjust': mmod('dirt'),
        'conceal_adjust': lambda v, *r: v, 'house_adjust': passthru('house'), 'iron_adjust': passthru('iron'),
        'swarm_adjust': passthru('swarm'), 'int_fuel_adjust': passthru('ifuel'), 'pop_cost': lambda p: p, 'typeof': None,
    }

def eval_cost_fn(body_tokens, params):
    notes = set()
    env = make_env()
    ev = Evaluator(env, make_funcs(notes), notes)
    p = Parser(body_tokens)
    try:
        stmts = p.statements('eof')
        sc = {pp: None for pp in params}
        try:
            ev.run(stmts, sc); res = None
        except Ret as r:
            res = r.v
    except (Unsupported, SyntaxError, ZeroDivisionError, TypeError, ValueError, OverflowError) as e:
        res = Unknown(str(e))
    # collect formula calls present in the body regardless of control flow
    calls = []
    for name, args in find_calls(body_tokens, {'costMultiplier', 'spaceCostMultiplier'}):
        try:
            vals = [Evaluator(make_env(), make_funcs(set()), set()).ev(Parser(a).expr(), {pp: None for pp in params}) for a in args]
            f = make_funcs(set())[name](*vals)
            if f not in calls: calls.append(f)
        except Exception:
            calls.append(None)
    return res, calls, notes

NS = [0, 1, 2, 3, 4, 5, 6, 8, 10, 15, 25]
def eval_numeric(body, params, F, n):
    env = make_env()
    sec = env['global'].d.setdefault(F.sector, Obj({}, None))
    sec.d[F.struct] = Obj({'count': float(n), 'on': float(n), 'level': 0.0})
    ev = Evaluator(env, make_funcs(set(), {(F.sector, F.struct): n}), set())
    try:
        stmts = Parser(body).statements('eof')
        try: ev.run(stmts, {pp: None for pp in params}); return None
        except Ret as r: return r.v
    except Exception:
        return Unknown('num')
def fval(F, n):
    return math.floor(F.mult ** n * F.base + 0.5) * F.scale + F.add

def parse_cost_block(cost_text):
    """cost_text: inner of `cost: {...}` -> {Res: entry}"""
    toks = tokenize(cost_text)
    out, i = {}, 0
    while toks[i][0] != 'eof':
        k, v = toks[i]
        if k == 'id' and toks[i + 1][1] == '(':
            res = v; j = i + 2; params = []
            while toks[j][1] != ')':
                if toks[j][0] == 'id': params.append(toks[j][1])
                j += 1
            j += 1
            assert toks[j][1] == '{', (res, toks[j])
            depth, s = 0, j
            while True:
                if toks[j][1] == '{': depth += 1
                elif toks[j][1] == '}':
                    depth -= 1
                    if depth == 0: break
                j += 1
            body = toks[s + 1:j] + [('eof', '')]
            out[res] = (body, params)
            i = j + 1
        else:
            i += 1
    entries = {}
    for res, (body, params) in out.items():
        val, calls, notes = eval_cost_fn(body, params)
        e = {}
        good_calls = [c for c in calls if c is not None]
        if len(good_calls) == 1 and None not in calls and not isinstance(val, Unknown):
            F = good_calls[0]
            vs = [eval_numeric(body, params, F, n) for n in NS]
            if all(isinstance(v, float) for v in vs):
                Fv = val if isinstance(val, Formula) else F
                fv = [fval(Fv, n) for n in NS]
                Fj = Fv.to_json()
                close = lambda a, b: abs(a - b) <= max(1, abs(b) * 1e-9)
                if all(close(a, b) for a, b in zip(vs, fv)):
                    e['f'] = Fj
                elif all(v == 0 for v in vs):
                    e['v'] = 0.0; e['cf'] = Fj
                else:
                    k = next((i for i, v in enumerate(vs) if v != 0), None)
                    if k is not None and all(v == 0 for v in vs[:k]) and all(close(a, b) for a, b in zip(vs[k:], fv[k:])):
                        e['f'] = Fj; e['z'] = NS[k]
                    else:
                        e['f'] = Fj; e['cond'] = 1
                if notes: e['n'] = sorted(notes)
                entries[res] = e
                continue
        if isinstance(val, Formula):
            e['f'] = val.to_json()
            if len(good_calls) > 1 or any(t[1] == 'if' for t in body): e['cond'] = 1
        elif isinstance(val, float) and not math.isnan(val):
            if len(good_calls) == 1 and (val == 0 or True):
                e['f'] = good_calls[0].to_json(); e['cond'] = 1     # e.g. first N free
            elif val != 0:
                e['v'] = val
            else:
                e['v'] = 0.0; e['cond'] = 1
        elif val is None and not good_calls:
            e['v'] = 0.0; e['cond'] = 1
        else:
            if len(good_calls) == 1:
                e['f'] = good_calls[0].to_json(); e['cond'] = 1
            else:
                e['unk'] = 1
                e['src'] = ' '.join(v for _, v in body[:-1])[:300]
        if notes: e['n'] = sorted(notes)
        entries[res] = e
    return entries

RESOURCE_KEYS = None

FIXED_TITLES = {'basic_housing': 'city_basic_housing_title', 'cottage': 'city_cottage_title1', 'apartment': 'city_apartment_title1'}
PLANET = {'red': L('race_human_solar_red'), 'hell': L('race_human_solar_hell'), 'gas': L('race_human_solar_gas'),
          'gas_moon': L('race_human_solar_gas_moon'), 'dwarf': L('race_human_solar_dwarf'), 'home': '母星'}
STRUCTNAME = {'lumberyard': 'city_lumber_yard', 'windmill': 'city_mill_title2', 'dormitory': 'galaxy_dormitory', 'temple': 'city_temple'}

def block_after(text, head_re):
    m = re.search(head_re, text)
    if not m: return None
    i = m.end(); depth = 1; j = i
    while depth and j < len(text):
        if text[j] == '{': depth += 1
        elif text[j] == '}': depth -= 1
        j += 1
    return text[i:j - 1]

def resolve_loc_expr(seg):
    """last non-event loc key in a code segment, with planetName / resource args filled."""
    cands = []
    for m in re.finditer(r"loc\(\s*['`]([\w]+)['`]\s*(?:,\s*\[([^\]]*)\])?\)", seg):
        k, args = m.group(1), m.group(2)
        if k.startswith(('events_', 'portal_')): continue
        vals = []
        if args:
            for a in args.split(','):
                pm = re.search(r'planetName\(\)\.(\w+)', a)
                rm = re.search(r"resource\.(\w+)\.name", a)
                vals.append(PLANET.get(pm.group(1), pm.group(1)) if pm else (L(f'resource_{rm.group(1)}_name') if rm else a.strip()))
        cands.append(L(k, vals))
    for m in re.finditer(r"structName\('(\w+)'\)", seg):
        cands.append(L(STRUCTNAME.get(m.group(1), 'city_' + m.group(1))))
    cands = [c for c in cands if c]
    return cands[-1] if cands else None

def title_of(text, cands, key=None):
    if key in FIXED_TITLES: return L(FIXED_TITLES[key])
    m = re.search(r"\n\s+title:\s*loc\(['`]([\w]+)['`]", text)
    if m and L(m.group(1)): return L(m.group(1))
    blk = block_after(text, r'\n\s+title\(\)\s*\{')
    if blk:
        r = resolve_loc_expr(blk)
        if r: return r
    m = re.search(r"\n\s+title:\s*([^\n]+)", text)
    if m:
        r = resolve_loc_expr(m.group(1))
        if r: return r
    for c in cands:
        if c and L(c): return L(c)
    return None

def effect_text(text):
    m = re.search(r"\n\s+effect:\s*loc\('([\w]+)'\)", text)
    if m: return L(m.group(1))
    return None

def fn_bodies(text, indent):
    """top-level methods / single-line effect property of an object block."""
    fns = {}
    for m in re.finditer(r'\n' + ' ' * indent + r'(\w+)\(([^)]*)\)\s*\{', text):
        name, params = m.group(1), m.group(2)
        if name in ('action', 'post', 'queue_complete', 'flair', 'special', 'switchable', 'condition'): continue
        i = m.end(); depth = 1; j = i
        while depth and j < len(text):
            if text[j] == '{': depth += 1
            elif text[j] == '}': depth -= 1
            j += 1
        fns[name] = [[p.strip() for p in params.split(',') if p.strip()], text[i:j - 1]]
    m = re.search(r'\n' + ' ' * indent + r'effect:\s*(.+?),?\s*\n', text)
    if m and 'effect' not in fns: fns['effect'] = [[], 'return ' + m.group(1).rstrip(',') + ';']
    return fns

def struct_entry(key, lines, sector, region=None, region_name=None):
    text = '\n'.join(lines)
    cost = sub_object(text, 'cost')
    if cost is None: return None
    path = simple_list(text, 'path')
    if path and 'standard' not in path: return None
    entry = {
        'id': key, 'sec': sector, 'reg': region, 'regn': region_name,
        't': title_of(text, key=key, cands=[f'{sector}_{key}', f'{sector}_{key}_title', f'space_{region}_{key}_title' if region else '', f'{region}_{key}_title' if region else '',
                             f'interstellar_{key}_title', f'galaxy_{key}', f'galaxy_{key}_title']) or key,
        'reqs': simple_dict(text, 'reqs') or {},
        'cat': (re.search(r"\n\s+category: '(\w+)'", text) or [None, None])[1],
        'nt': simple_list(text, 'not_trait'), 'tr': simple_list(text, 'trait'),
        'c': parse_cost_block(cost),
    }
    if re.search(r'\n\s+wiki: false', text): entry['nowiki'] = 1
    eff = effect_text(text)
    if eff: entry['eff'] = eff
    entry['fn'] = fn_bodies(text, 12)
    g = re.search(r"\n\s+grant:\s*\['(\w+)',\s*([\d.]+)\]", text)
    if g: entry['g'] = [g.group(1), float(g.group(2))]
    sets = []
    for m in re.finditer(r"global\.tech(?:\[['`](\w+)['`]\]|\.(\w+))\s*=\s*(\d+)\s*;", text):
        kv = [m.group(1) or m.group(2), float(m.group(3))]
        if kv not in sets: sets.append(kv)
    if sets: entry['sets'] = sets
    return entry

def strip(s):
    return re.sub(r'<[^>]+>', '', s) if s else s

# ---------------- buildings ----------------
buildings = []
act = lines_of('actions.js')
_cs, _ce = _span(act, r'^    city: \{', r'^    tech: techList')
for key, lns in blocks(act[_cs:_ce], 8):
    e = struct_entry(key, lns, 'city')
    if e: buildings.append(e)
_ds, _de = _span(act, r'^    starDock: \{', r'^    \w+: ')
for key, lns in blocks(act[_ds:_de], 8):
    e = struct_entry(key, lns, 'starDock', 'star_dock', '星際船塢')
    if e: buildings.append(e)

sp = lines_of('space.js')
_r = {n: _span(sp, r'^const ' + n + r' = \{', r'^\};') for n in ('spaceProjects', 'interstellarProjects', 'galaxyProjects')}
for rng, sector, pre in [(_r['spaceProjects'], 'space', 'space'), (_r['interstellarProjects'], 'interstellar', 'interstellar'), (_r['galaxyProjects'], 'galaxy', 'galaxy')]:
    seg = sp[rng[0]:rng[1] + 1]
    for reg, rl in blocks(seg, 4):
        rtext = '\n'.join(rl)
        info = sub_object(rtext, 'info') or ''
        nb = block_after(info, r'name\(\)\s*\{') or ''
        pm = re.search(r'planetName\(\)\.(\w+)', nb)
        rname = PLANET.get(pm.group(1)) if pm else (resolve_loc_expr(nb) or resolve_loc_expr((re.search(r"name:\s*([^\n]+)", info) or [None, ''])[1]) or reg)
        if reg == 'spc_home': rname = '母星'
        rpath = re.search(r"\n\s+path:\s*\[([^\]]*)\]", info or '')
        for key, lns in blocks(rl, 8):
            if key == 'info': continue
            e = struct_entry(key, lns, sector, reg, rname)
            if e: buildings.append(e)

# ---------------- techs ----------------
tl = lines_of('tech.js')
end = next(i for i, l in enumerate(tl) if l.startswith('export function techList'))
techs = []
_ts = next(i for i, l in enumerate(tl) if l.startswith('const techs = {'))
for key, lns in blocks(tl[_ts + 1:end], 4):
    text = '\n'.join(lns)
    path = simple_list(text, 'path')
    if path and 'standard' not in path: continue
    cost = sub_object(text, 'cost')
    grant = re.search(r"\n\s+grant:\s*\['(\w+)',\s*([\d.]+)\]", text)
    m = re.search(r"\n\s+effect(?:\(\))?\s*[:{][^\n]*?loc\(['`]([\w]+)['`]", text)
    techs.append({
        'id': key, 't': title_of(text, ['tech_' + key], key) or key,
        'era': (re.search(r"\n\s+era: '(\w+)'", text) or [None, None])[1],
        'cat': (re.search(r"\n\s+category: '(\w+)'", text) or [None, None])[1],
        'reqs': simple_dict(text, 'reqs') or {}, 'g': [grant.group(1), float(grant.group(2))] if grant else None,
        'nt': simple_list(text, 'not_trait'), 'tr': simple_list(text, 'trait'),
        'c': parse_cost_block(cost) if cost else {},
        'eff': strip(L(m.group(1))) if m else None,
        'fn': {k: v for k, v in fn_bodies(text, 8).items() if k == 'effect'},
    })

json.dump({'buildings': buildings, 'techs': techs}, open(sys.argv[1], 'w', encoding='utf8'), ensure_ascii=False)
nb = sum(len(b['c']) for b in buildings); unk = [(b['id'], r, c.get('src', '')[:120]) for b in buildings for r, c in b['c'].items() if c.get('unk')]
print(len(buildings), 'buildings', nb, 'cost entries,', len(unk), 'unknown')
for u in unk: print('  ', u)
tu = [(t['id'], r, c.get('src', '')[:100]) for t in techs for r, c in t['c'].items() if c.get('unk')]
print(len(techs), 'techs,', len(tu), 'unknown tech costs')
for u in tu[:20]: print('  ', u)
