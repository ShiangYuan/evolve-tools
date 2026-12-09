#!/usr/bin/env python3
"""Statically parse Evolve races.js (no code execution) -> traits/races JSON with zh-TW text."""
import json, re, math, sys
import os as _os
EVOLVE = _os.environ.get('EVOLVE_DIR') or _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', '..', '.cache', 'Evolve')


SRC = _os.path.join(EVOLVE, 'src', 'races.js')
zh = json.load(open(_os.path.join(EVOLVE, 'strings', 'strings.zh-TW.json'), encoding='utf8'))
en = json.load(open(_os.path.join(EVOLVE, 'strings', 'strings.json'), encoding='utf8'))
lines = open(SRC, encoding='utf8').read().split('\n')

def rng(a, b): return lines[a-1:b]
def _sec(name):
    s = next(i for i, l in enumerate(lines) if l.startswith('export const ' + name + ' = {'))
    e = next(i for i in range(s + 1, len(lines)) if lines[i].startswith('};'))
    return lines[s + 1:e]

def loc(k, vals=None):
    s = zh.get(k) or en.get(k)
    if s is None: return None
    if vals:
        for i, v in enumerate(vals):
            if isinstance(v, float) and v.is_integer(): v = int(v)
            s = s.replace('%' + str(i), str(v))
    return s

def blocks(seg, indent=4):
    """Split a list of lines into top-level `key: {` blocks at given indent."""
    out, cur, key = {}, None, None
    pat = re.compile(r'^' + ' ' * indent + r'([a-z_0-9]+): \{')
    end = ' ' * indent + '}'
    for ln in seg:
        m = pat.match(ln)
        if m and cur is None:
            key, cur = m.group(1), [ln]
            if ln.rstrip().endswith('},'):  # one-liner
                out[key] = cur; cur = None
            continue
        if cur is not None:
            cur.append(ln)
            if ln.startswith(end) and not ln.startswith(end + ' '):
                out[key] = cur; cur = None
    return out

def parse_num_list(s):
    items = [x.strip() for x in s.split(',') if x.strip()]
    res = []
    for it in items:
        try:
            res.append(float(it) if ('.' in it) else int(it))
        except ValueError:
            m = re.match(r"Math\.round\((\w+) \* ([\d.]+)\)", it)
            if m: res.append(f'濕度×{m.group(2)}')
            elif it == 'element': res.append('element')
            else: res.append(it)
    return res

RANKS = [0.1, 0.25, 0.5, 1, 2, 3, 4]

def parse_vars(body):
    text = '\n'.join(body)
    one = re.search(r'vars\(r\)\s*\{\s*return \[(.*?)\];?\s*\}', text)
    if one: return {'*': parse_num_list(one.group(1))}
    m = re.search(r'vars\(r\)\s*\{(.*?)\n        \},?\s*\n', text, re.S)
    if not m: return None
    v = m.group(1)
    cases = re.findall(r'case ([\d.]+):\s*return \[(.*?)\];?', v)
    if cases:
        return {str(float(c) if '.' in c else int(c)): parse_num_list(a) for c, a in cases}
    one = re.search(r'return \[(.*?)\];?', v)
    if one: return {'*': parse_num_list(one.group(1))}
    return None

# ---- traits ----
traits_raw = blocks(_sec('traits'))
traits = {}
for k, body in traits_raw.items():
    t = '\n'.join(body)
    ty = re.search(r"type: '(\w+)'", t)
    val = re.search(r"\n\s+val: (-?[\d.]+)", t)
    traits[k] = {
        'type': ty.group(1) if ty else None,
        'val': float(val.group(1)) if val and '.' in val.group(1) else (int(val.group(1)) if val else None),
        'vars': parse_vars(body),
    }

# ---- races ----
races_raw = blocks(_sec('races'))
races = {}
for k, body in races_raw.items():
    t = '\n'.join(body)
    ty = re.search(r"type: '(\w+)'", t)
    hy = re.search(r"hybrid: \[([^\]]*)\]", t)
    tr = re.search(r"\n        traits: \{(.*?)\n        \}", t, re.S)
    tl = {}
    if tr:
        for a, b in re.findall(r'(\w+): ([\d.]+)', tr.group(1)):
            tl[a] = float(b) if '.' in b else int(b)
    races[k] = {'type': ty.group(1) if ty else None,
                'hybrid': re.findall(r"'(\w+)'", hy.group(1)) if hy else [],
                'traits': tl}

# ---- genus traits ----
genus_raw = blocks(_sec('genus_def'))
genus = {}
for k, body in genus_raw.items():
    t = '\n'.join(body)
    tr = re.search(r"traits: \{(.*?)\}", t, re.S)
    genus[k] = [a for a, b in re.findall(r'(\w+): ([\d.]+)', tr.group(1))] if tr else []

# ---- effect text ----
HOOVED_ITEM = {'cath': 'resource_Box_name', 'wolven': 'resource_ChewToy_name', 'dracnid': 'resource_Hoard_name',
               'sludge': 'resource_Beaker_name', 'ultra_sludge': 'resource_Beaker_name'}

def vars_at(k, r):
    v = traits[k]['vars']
    if not v: return []
    if '*' in v: return list(v['*'])
    key = str(r)
    return list(v.get(key) or v.get('1') or [])

VA_FALSE = {'promiscuous','revive','fast_growth','spores','terrifying','unfathomable','darkness','living_tool'}

def effect(k, r, species=None):
    vals = vars_at(k, r)
    if k == 'elemental':
        names = {'electric': (1, 'element_electric'), 'acid': (2, 'element_acid'), 'fire': (3, 'element_fire'), 'frost': (4, 'element_frost')}
        out = []
        for el, (i, lk) in names.items():
            vv = [loc(lk), vals[i] if len(vals) > i else '?', vals[5] if len(vals) > 5 else '?', loc('city_biolab')]
            s = loc(f'wiki_trait_effect_elemental_{el}', vv)
            if s: out.append(s)
        return '（元素依星球生態系決定）' + ' ／ '.join(out)
    if k in ('catnip', 'anise'):
        rr = int(r) if r >= 1 else 1
        vv = [] if r <= 2 else ([vals[0]] if r == 3 else vals[:2])
        return loc(f'wiki_trait_effect_{k}{rr}', vv) or loc(f'wiki_trait_effect_{k}1', vv)
    if k in VA_FALSE: vals = []
    elif k == 'fibroblast': vals = [vals[0] * 5]
    elif k == 'imitation': vals = vals + ['上次 AI 覺醒時的種族']
    elif k == 'elusive': vals = [round(((1/30)/(1/(30+vals[0]))-1)*100)]
    elif k == 'chameleon': vals = [vals[0], round(((1/30)/(1/(30+vals[1]))-1)*100)]
    elif k == 'blood_thirst': vals = [math.ceil(math.log2(vals[0]))]
    elif k == 'selenophobia': vals = [14 - vals[0], vals[0]]
    elif k == 'hooved':
        item = loc(HOOVED_ITEM.get(species, 'resource_Horseshoe_name'))
        vals = [item] + vals
    elif k == 'anthropophagite': vals = [vals[0] * 10000]
    elif k == 'living_materials': vals = [loc('resource_Lumber_name'), loc('resource_Plywood_name'), loc('resource_Furs_name'), loc('resource_Amber_name')]
    elif k == 'environmentalist':
        coal, oil = 5, 6
        vals = [coal + vals[0], oil + vals[0] - 1, oil + vals[0] + 1, coal, oil, vals[1] if len(vals) > 1 else '']
    vals = [(round(v, 4) if isinstance(v, float) else v) for v in vals]
    return loc(f'wiki_trait_effect_{k}', vals)

def clean_name(s):
    if not s: return s
    s = s.strip()
    s = re.sub(r'^\[(.*)\]\s*特質$', r'\1', s)
    s = re.sub(r'\s*Trait$', '', s)
    return s.strip('[] ')

out_traits = {}
for k, t in traits.items():
    name = clean_name(loc(f'trait_{k}_name')) or k
    desc = loc(f'trait_{k}')
    ranked = t['type'] in ('genus', 'major') and t['vars'] and '*' not in t['vars']
    eff = {}
    if ranked:
        for r in RANKS:
            if str(r) in t['vars']: eff[str(r)] = effect(k, r)
    else:
        eff['*'] = effect(k, 1)
    out_traits[k] = {'n': name, 'd': desc, 'ty': t['type'], 'v': t['val'], 'e': eff}

# species-specific hooved reskins
HOOVED_SPECIES = ['cath','wolven','dracnid','seraph','cyclops','kobold','tuskin','sharkin','beholder','djinn']
HOOVED_TYPES = ['humanoid','avian','plant','fungi','reptilian','fey','synthetic']
def hooved_skin(species):
    if species in ('sludge','ultra_sludge'): key = 'trait_hooved_slime'
    elif species in HOOVED_SPECIES: key = f'trait_hooved_{species}'
    elif races[species]['type'] in HOOVED_TYPES: key = f'trait_hooved_{races[species]["type"]}'
    else: return None
    return {'n': clean_name(loc(key + '_name')), 'd': loc(key), 'e': {'*': effect('hooved', 1, species)}}

out_races = {}
for k, r in races.items():
    if k == 'protoplasm': continue
    o = {'type': r['type'], 'hybrid': r['hybrid'], 'traits': r['traits'],
         'zh': loc(f'race_{k}') or k, 'en': en.get(f'race_{k}', k), 'desc': loc(f'race_{k}_desc')}
    if 'hooved' in r['traits']:
        o['hooved'] = hooved_skin(k)
    out_races[k] = o

json.dump({'traits': out_traits, 'races': out_races, 'genus': genus,
           'labels': {'genus': loc('wiki_trait_genus'), 'major': loc('wiki_trait_major'), 'minor': loc('wiki_trait_minor')}},
          open(sys.argv[1], 'w', encoding='utf8'), ensure_ascii=False)
print(len(out_traits), 'traits;', len(out_races), 'races;', len(genus), 'genus')
missing = [k for k, t in out_traits.items() if not any(t['e'].values())]
print('no effect text:', missing)
