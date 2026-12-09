#!/usr/bin/env python3
"""Evaluate building / tech / achievement / government / biome effect texts statically (lenient),
in a 'everything researched' state, like the in-game wiki shows them."""
import json, re, sys, math
import os as _os
EVOLVE = _os.environ.get('EVOLVE_DIR') or _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', '..', '.cache', 'Evolve')

sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from jsmini import *

SRC = _os.path.join(EVOLVE, 'src') + '/'
zh = json.load(open(_os.path.join(EVOLVE, 'strings', 'strings.zh-TW.json'), encoding='utf8'))
en = json.load(open(_os.path.join(EVOLVE, 'strings', 'strings.json'), encoding='utf8'))
def L(k):
    return zh.get(k) or en.get(k)

out = json.load(open('out.json', encoding='utf8'))
RES_NAMES = {k[9:-5]: v for k, v in zh.items() if k.startswith('resource_') and k.endswith('_name')}

# max tech level per key (everything researched, standard path)
maxlv = {}
for t in out['techs']:
    if t.get('g'): maxlv[t['g'][0]] = max(maxlv.get(t['g'][0], 0), t['g'][1])

def fmt_num(x):
    if isinstance(x, float):
        if math.isnan(x): return '?'
        return str(int(x)) if x.is_integer() else str(round(x, 3))
    return str(x)

# prod.js production() cases
pj = open(SRC + 'prod.js', encoding='utf8').read()
PROD = {}
for m in re.finditer(r"\n        case '(\w+)':\s*\{", pj):
    i = m.end(); depth = 1; j = i
    while depth and j < len(pj):
        if pj[j] == '{': depth += 1
        elif pj[j] == '}': depth -= 1
        j += 1
    PROD[m.group(1)] = pj[i:j - 1]

def make_env():
    resource = Obj({r: Obj({'name': n, 'display': True, 'amount': 0.0, 'max': 0.0}) for r, n in RES_NAMES.items()}, Obj({'name': '?', 'display': False}))
    race = Obj({'universe': 'standard', 'species': 'human'}, None)
    home = Obj({'home': '母星', 'name': '你的種族', 'solar': Obj({'red': L('race_human_solar_red'), 'hell': L('race_human_solar_hell'), 'gas': L('race_human_solar_gas'),
                                                                 'gas_moon': L('race_human_solar_gas_moon'), 'dwarf': L('race_human_solar_dwarf')})})
    g = Obj({
        'race': race, 'tech': Obj({k: float(v) for k, v in maxlv.items()}, None),
        'city': Obj({'ptrait': [], 'biome': 'grassland', 'powered': True, 'geology': Obj(), 'calendar': Obj({}, None)}, None),
        'space': Obj({}, None), 'interstellar': Obj({}, None), 'galaxy': Obj({}, None), 'portal': Obj({}, None), 'tauceti': Obj({}, None),
        'stats': Obj({'achieve': Obj({}, None), 'feat': Obj({}, None)}), 'genes': Obj({}, None),
        'civic': Obj({'govern': Obj({'type': 'anarchy'})}, Obj({'workers': 0.0, 'max': 0.0, 'display': True})),
        'prestige': Obj({}, Obj({'count': 0.0})), 'resource': resource, 'settings': Obj({}, None), 'custom': Obj({}, None),
        'blood': Obj({}, None), 'eden': Obj({}, None), 'arpa': Obj({}, None), 'starDock': Obj({}, None),
    }, None)
    return {'global': g, 'races': Obj({}, home), 'traits': Obj({}, Obj({'vars': lambda *a: Unknown('tv')})),
            'Math': Obj({'round': lambda x: float(math.floor(num(x) + .5)) if not isinstance(x, Unknown) else x,
                         'floor': lambda x: float(math.floor(num(x))) if not isinstance(x, Unknown) else x,
                         'ceil': lambda x: float(math.ceil(num(x))) if not isinstance(x, Unknown) else x,
                         'min': lambda *a: min(num(x) for x in a), 'max': lambda *a: max(num(x) for x in a), 'abs': lambda x: abs(num(x)),
                         'log': lambda x: math.log(num(x)), 'log2': lambda x: math.log2(num(x)), 'sqrt': lambda x: math.sqrt(num(x))}),
            'this': None, 'wiki': None, 'p_on': Obj({}, 0.0), 'support_on': Obj({}, 0.0), 'int_on': Obj({}, 0.0), 'gal_on': Obj({}, 0.0)}

def loc_fn(k, args=None, *r):
    s = L(k) if isinstance(k, str) else None
    if s is None: return Unknown('loc')
    if isinstance(args, list):
        for i, v in enumerate(args):
            s = s.replace('%' + str(i), fmt_num(v) if not isinstance(v, Unknown) else '?')
    return s

def run_body(body, params, args, funcs, extra=None):
    env = make_env()
    if extra: env.update(extra)
    ev = Lenient(env, funcs)
    try:
        stmts = Parser(tokenize(body) if isinstance(body, str) else body).statements('eof')
    except Exception:
        return Unknown('parse')
    sc = {p: (args[i] if i < len(args) else None) for i, p in enumerate(params)}
    try:
        ev.run(stmts, sc)
        return None
    except Ret as r:
        return r.v
    except Exception as e:
        return Unknown(str(e)[:30])

def production(idv=None, val=None, *r):
    body = PROD.get(idv)
    if body is None: return Unknown('prod')
    return run_body(body, ['val', 'wiki'], [val, None], FUNCS)

ident = lambda x=None, *r: x
FUNCS = {
    'loc': loc_fn, 'jobScale': ident, 'spatialReasoning': ident, 'BHStorageMulti': ident, 'powerCostMod': ident, 'powerModifier': ident,
    'highPopAdjust': ident, 'traitCostMod': lambda t, v, *r: v, 'fuel_adjust': ident, 'int_fuel_adjust': ident, 'popCost': ident,
    'sizeApproximation': lambda x, *r: fmt_num(x) if not isinstance(x, Unknown) else '?', 'production': production,
    'structName': lambda k: L('city_' + k) or k, 'housingLabel': lambda t, *r: {'small': L('city_basic_housing_title'), 'medium': L('city_cottage_title1'), 'large': L('city_apartment_title1')}.get(t, t),
    'planetName': lambda: Obj({'red': L('race_human_solar_red'), 'hell': L('race_human_solar_hell'), 'gas': L('race_human_solar_gas'),
                              'gas_moon': L('race_human_solar_gas_moon'), 'dwarf': L('race_human_solar_dwarf')}),
    'eventActive': lambda *a: Obj({'active': False}), 'govActive': lambda *a: False, 'shrineBonusActive': lambda *a: False,
    'darkEffect': lambda *a: 0.0, 'piracy': lambda *a: 1.0, 'syndicate': lambda *a: 1.0, 'fathomCheck': lambda *a: 0.0,
    'templeCount': lambda *a: 0.0, 'calc_mastery': lambda *a: 0.0, 'getHalloween': lambda *a: Obj({'active': False}),
    'jobName': lambda k: L('job_' + k) or k, 'wardenLabel': lambda *a: '監獄', 'checkRequirements': lambda *a: False,
    'hoovedRename': lambda *a: L('resource_Horseshoe_name'), 'templeEffect': lambda *a: Unknown('temple'),
    'format': ident,
}

def to_text(v):
    if not isinstance(v, str) or not v: return None
    t = re.sub(r'</div>\s*<div[^>]*>', '\n', v)
    t = re.sub(r'<br\s*/?>', '\n', t)
    t = re.sub(r'<[^>]+>', '', t)
    t = re.sub(r'\n+', '\n', t).strip()
    if not t or set(t) <= set('?'): return None
    return t

def eval_obj_fn(obj, name):
    fns = obj.get('fn', {})
    if name not in fns: return None
    params, body = fns[name]
    def method(mname):
        return lambda *a: run_body(fns[mname][1], fns[mname][0], list(a), FUNCS, extra) if mname in fns else Unknown('m')
    selfobj = Obj({k: method(k) for k in fns}, Unknown('self'))
    extra = {'$': lambda *a: [selfobj]}
    return run_body(body, params, [None] * len(params), FUNCS, extra)

beff = {}
for b in out['buildings']:
    t = to_text(eval_obj_fn(b, 'effect'))
    if t: beff[f"{b['sec']}:{b['id']}"] = t
teff = {}
for t in out['techs']:
    x = to_text(eval_obj_fn(t, 'effect'))
    if x: teff[t['id']] = x

# achievements perks: desc(wiki) with wiki = true
ach = open(SRC + 'achieve.js', encoding='utf8').read()
aeff = {}
pm = re.search(r'export const perkList = \{(.*?)\n\};', ach, re.S)
if pm:
    body = pm.group(1)
    starts = [(m.group(1), m.start(), m.end()) for m in re.finditer(r'\n    (\w+): \{', body)]
    for idx, (key, st, en_) in enumerate(starts):
        blk = body[en_: starts[idx + 1][1] if idx + 1 < len(starts) else len(body)]
        texts = []
        for dm in re.finditer(r'\n\s+desc\((\w*)\)\s*\{', blk):
            i = dm.end(); depth = 1; j = i
            while depth and j < len(blk):
                if blk[j] == '{': depth += 1
                elif blk[j] == '}': depth -= 1
                j += 1
            v = to_text(run_body(blk[i:j - 1], [dm.group(1)] if dm.group(1) else [], [True], FUNCS))
            if v and v not in texts: texts.append(v)
        if texts: aeff[key] = '\n'.join(texts)

# governments
civ = open(SRC + 'civics.js', encoding='utf8').read()
gm = re.search(r'export const govEffect = \{(.*?)\n\}', civ, re.S).group(1)
GOVF = {}
for m in re.finditer(r'\n    (\w+)\(\)\{', gm):
    i = m.end(); depth = 1; j = i
    while depth and j < len(gm):
        if gm[j] == '{': depth += 1
        elif gm[j] == '}': depth -= 1
        j += 1
    GOVF[m.group(1)] = gm[i:j - 1]
geff = {}
for k, body in GOVF.items():
    vals = run_body(body, [], [], FUNCS)
    s = L(f'govern_{k}_effect')
    if s and isinstance(vals, list):
        for i, v in enumerate(vals): s = s.replace('%' + str(i), fmt_num(v) if not isinstance(v, Unknown) else '?')
    if s: geff[k] = re.sub(r'<[^>]+>', '', s)

# governor traits
gov = open(SRC + 'governor.js', encoding='utf8').read()
greff = {}
for m in re.finditer(r'\n    (\w+): \{\n        name: loc\(`gov_trait_\w+`\),', gov):
    key = m.group(1); blk = gov[m.end():m.end() + 1500]
    vm = re.search(r'vars\(b\)\{(.*?)\n        \}', blk, re.S)
    vals = run_body(vm.group(1), ['b'], [None], FUNCS) if vm else []
    s = L(f'gov_trait_{key}_effect')
    if s:
        if isinstance(vals, list):
            for i, v in enumerate(vals): s = s.replace('%' + str(i), fmt_num(v) if not isinstance(v, Unknown) else '?')
        greff[key] = re.sub(r'<[^>]+>', '', s)

# biomes & planet traits: same lines the wiki planets page shows
rj = open(SRC + 'races.js', encoding='utf8').read()
def fbn(v, style):
    if style in ('percent', 'inverted'): v = v - 1
    if style in ('inverted', 'inverted-decimal'):
        v = -v; style = 'percent' if style == 'inverted' else 'decimal'
    if style == 'percent': v = round(v * 100, 2)
    v = int(v) if float(v).is_integer() else v
    return f"{'+' if v > 0 else ''}{v}{'%' if style == 'percent' else ''}"
def planet_feats(objname):
    m = re.search(r'export const ' + objname + r' = \{(.*?)\n\};', rj, re.S)
    res = {}
    for bm in re.finditer(r'\n    (\w+): \{(.*?)\n    \}', m.group(1), re.S):
        key, blk = bm.group(1), bm.group(2)
        lines = []
        dm = re.search(r"desc: loc\('(\w+)'", blk)
        vm = re.search(r'vars\(\)\s*\{(.*?)\n        \}', blk, re.S)
        wm = re.search(r"wiki: \[([^\]]*)\]", blk)
        if vm and wm:
            vals = run_body(vm.group(1), [], [], FUNCS)
            styles = re.findall(r"'([^']*)'", wm.group(1))
            if isinstance(vals, list):
                for i, (v, st) in enumerate(zip(vals, styles)):
                    if isinstance(v, (int, float)):
                        style = 'percent' if st == '%' else ('inverted' if st == '-%' else ('inverted-decimal' if st == '-A' else 'decimal'))
                        t = L(f'wiki_planet_{key}{i}')
                        if t: lines.append(t.replace('%0', fbn(float(v), style)))
        if not lines and dm and L(dm.group(1)): lines.append(re.sub(r'<[^>]+>', '', L(dm.group(1))))
        if lines: res[key] = '\n'.join(lines)
    return res
bio, pt = planet_feats('biomes'), planet_feats('planetTraits')

json.dump({'b': beff, 't': teff, 'ach': aeff, 'gov': geff, 'govr': greff, 'biome': bio, 'ptrait': pt},
          open(sys.argv[1], 'w', encoding='utf8'), ensure_ascii=False)
print('buildings', len(beff), '/', len(out['buildings']), 'techs', len(teff), '/', len(out['techs']), 'ach', len(aeff), 'gov', len(geff), 'govr', len(greff), 'biome', len(bio), 'ptrait', len(pt))
for k in ['city:smelter', 'city:mine', 'city:sawmill', 'space:ziggurat', 'city:shrine', 'space:iron_ship']: print(k, '=>', beff.get(k))
for k in ['iron_saw', 'bessemer_process', 'steel_pickaxe', 'jackhammer', 'hedge_funds']: print(k, '=>', teff.get(k))
print(aeff.get('steelen'), '|', aeff.get('lamentis'), '|', geff.get('technocracy'), '|', greff.get('dirty_jobs'), '|', bio.get('volcanic'))
