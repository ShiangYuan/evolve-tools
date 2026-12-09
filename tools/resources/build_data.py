#!/usr/bin/env python3
"""Assemble the final DATA object for the resource encyclopedia page."""
import json, re, sys
import os as _os
EVOLVE = _os.environ.get('EVOLVE_DIR') or _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', '..', '.cache', 'Evolve')

SRC = _os.path.join(EVOLVE, 'src') + '/'
zh = json.load(open(_os.path.join(EVOLVE, 'strings', 'strings.zh-TW.json'), encoding='utf8'))
en = json.load(open(_os.path.join(EVOLVE, 'strings', 'strings.json'), encoding='utf8'))
def L(k): return zh.get(k) or en.get(k)

out = json.load(open('out.json', encoding='utf8'))
pr = json.load(open('prod.json', encoding='utf8'))

RES = {
 'basic': ['Money', 'Knowledge', 'Food', 'Lumber', 'Chrysotile', 'Stone', 'Crystal', 'Furs', 'Copper', 'Iron', 'Aluminium', 'Cement', 'Coal', 'Oil', 'Uranium',
           'Steel', 'Titanium', 'Alloy', 'Polymer', 'Iridium', 'Helium_3', 'Mana'],
 'advanced': ['Deuterium', 'Neutronium', 'Adamantite', 'Infernite', 'Elerium', 'Nano_Tube', 'Graphene', 'Stanene', 'Bolognium', 'Vitreloy', 'Orichalcum',
              'Horseshoe', 'Genes', 'Soul_Gem'],
 'crafted': ['Plywood', 'Brick', 'Wrought_Iron', 'Sheet_Metal', 'Mythril', 'Aerogel', 'Nanoweave', 'Scarletite', 'Quantium', 'Thermite'],
}
CATN = {'basic': '基礎資源', 'advanced': '進階資源', 'crafted': '鍛造資源'}

rs = open(SRC + 'resources.js', encoding='utf8').read()
def objnums(name):
    m = re.search(r'export const ' + name + r' = \{(.*?)\n\}', rs, re.S)
    return {a: float(b) for a, b in re.findall(r'(\w+):\s*([\d.]+)', m.group(1))}
values, ratio = objnums('resource_values'), objnums('tradeRatio')
tradable = {a: b == 'true' for a, b in re.findall(r"loadResource\('(\w+)',wiki,[-\d.]+,[-\d.]+,(true|false)", rs)}
gal = re.search(r'export function galaxyOffers\(\)\{(.*?)\n\}', rs, re.S).group(1)
offers = [{'buy': b, 'bv': float(bv), 'sell': sl, 'sv': float(sv)} for b, bv, sl, sv in
          re.findall(r"buy: \{ res: '(\w+)', vol: ([\d.]+) \},\s*sell: \{ res: (?:[^']*\? \([^)]*\) : )?'(\w+)', vol: ([\d.]+) \}", gal)]
if not any(o['buy'] == 'Graphene' for o in offers):
    offers.append({'buy': 'Graphene', 'bv': 25.0, 'sell': 'Lumber', 'sv': 1000.0, 'alt': '樹木親和種族改用石頭、悶燒種族改用溫石棉'})
craft = {}
m = re.search(r'let costs = \{(.*?)\n    \};', rs, re.S)
for line in m.group(1).split('\n'):
    mm = re.match(r'\s*(\w+):\s*(.*)', line)
    if not mm: continue
    k, rest = mm.groups()
    parts = re.findall(r"\{ r: '(\w+)', a: (\d+) \}", rest)
    if 'flier' in rest:
        craft[k] = {'alt': '飛行生物特質', 'n': [{'r': r, 'a': int(a)} for r, a in parts[1:]], 'f': [{'r': r, 'a': int(a)} for r, a in parts[:1]]}
    else:
        craft[k] = {'n': [{'r': r, 'a': int(a)} for r, a in parts]}

# factory (industry.js f_rate)
ind = open(SRC + 'industry.js', encoding='utf8').read()
fr = re.search(r'export const f_rate = \{(.*?)\n\};', ind, re.S).group(1)
frate = {}
for blk in re.finditer(r'(\w+): \{(.*?)\n    \}', fr, re.S):
    frate[blk.group(1)] = {k: [float(x) for x in v.split(',')] for k, v in re.findall(r'(\w+): \[([\d.,]+)\]', blk.group(2))}

# production() snippets from prod.js
pj = open(SRC + 'prod.js', encoding='utf8').read().split('\n')
prodfn = {}
for i, ln in enumerate(pj):
    m = re.match(r"\s{8}case '(\w+)':", ln)
    if m:
        body = []
        for j in range(i + 1, min(i + 40, len(pj))):
            if re.match(r"\s{8}case '|\s{4}\}", pj[j]): break
            t = pj[j].rstrip()
            if t.strip() in ('{', '}'): continue
            body.append(t[12:] if t.startswith(' ' * 12) else t.strip())
        prodfn[m.group(1)] = '\n'.join(body[:18])

# trait vars relevant to cost calc
_rl = open(_os.path.join(EVOLVE, 'src', 'races.js'), encoding='utf8').read()
tt = _rl[_rl.index('export const traits = {'):]
TR = ['small', 'large', 'compact', 'tunneler', 'solitary', 'pack_mentality', 'wasteful', 'bloated', 'smart', 'dumb', 'kindling_kindred',
      'flier', 'hollow_bones', 'heavy', 'stubborn', 'untrustworthy', 'high_pop', 'pack_rat']
tvars = {}
for t in TR:
    m = re.search(r'\n    ' + t + r': \{(.*?)\n    \},', tt, re.S)
    if not m: continue
    v = re.search(r'vars\(r\)\s*\{(.*?)\n        \}', m.group(1), re.S)
    if not v: continue
    tvars[t] = {c: [float(x) for x in a.split(',') if x.strip()] for c, a in re.findall(r'case ([\d.]+):\s*return \[([^\]]*)\]', v.group(1))}
    tvars[t]['name'] = re.sub(r'^\[|\]\s*特質$|\]$', '', (L(f'trait_{t}_name') or t).strip())

# fix building titles with %0 and alien regions
ALIEN = {'gxy_alien1': '外星文明一號星系', 'gxy_alien2': '外星文明二號星系'}
for b in out['buildings']:
    if b['reg'] in ALIEN: b['regn'] = ALIEN[b['reg']]
    if b['t'] and '%0' in b['t']: b['t'] = b['t'].replace('%0', b['regn'] or '')
    b['uid'] = f"{b['sec']}:{b['id']}"

SCEN = {'cataclysm', 'lone_survivor', 'warlord', 'orbit_decay', 'orbit_decayed', 'truepath'}
out['buildings'] = [b for b in out['buildings'] if not set(b.get('tr') or []) & SCEN]
out['techs'] = [t for t in out['techs'] if not set(t.get('tr') or []) & SCEN]
tagn = {}
for x in out['buildings'] + out['techs']:
    for k in (x.get('nt') or []) + (x.get('tr') or []):
        nm = L(f'trait_{k}_name') or L(f'evo_challenge_{k}') or ('邪惡宇宙' if k == 'evil' else k)
        tagn[k] = re.sub(r'^\s*\[|\]\s*特質$|\]$', '', nm.strip())
SECN = {'city': '地表', 'space': '太陽系', 'interstellar': '星際', 'galaxy': '仙女座星系', 'starDock': '星際船塢'}
eras = {k[9:]: v for k, v in zh.items() if k.startswith('tech_era_')}

resources = []
for cat, ids in RES.items():
    for r in ids:
        resources.append({'id': r, 'n': L(f'resource_{r}_name') or r, 'cat': cat, 'v': values.get(r), 'tr': ratio.get(r) if tradable.get(r) else None, 'craft': craft.get(r)})

# ---------- 增產分類 ----------
CATS = [('bld', '建築'), ('tech', '研究'), ('ach', '成就'), ('trait', '種族特質'), ('gov', '政府／總督'), ('job', '職業'),
        ('env', '星球環境（生態系・星球特性・季節・星座）'), ('pres', '威望資源／宇宙'), ('event', '事件'), ('chal', '挑戰模式'), ('other', '其他機制')]
bname = {}
for b in out['buildings']: bname.setdefault(b['id'], b['t'])
grant_titles = {}
for t in out['techs']:
    if t.get('g'): grant_titles.setdefault(t['g'][0], []).append((t['g'][1], t['t']))
def clean(x): return re.sub(r'^\s*\[|\]\s*特質$|\]$', '', x.strip()) if x else x
OTHER_MAP = {'faith': 'other', 'authority': 'gov', 'civics_garrison_occupy': 'other', 'mastery': 'pres', 'harmonic': 'pres', 'rejuvenated': 'env',
             'hot': 'env', 'cold': 'env', 'unsuited': 'env', 'morale_winter': 'env', 'morale_weather': 'env', 'moon_phase': 'env',
             'soldiers': 'job', 'ocular_petrification': 'trait', 'morale_tax': 'gov', 'wish_dictator': 'trait'}
def label_cat(keys):
    for k in keys:
        if k.startswith(('struct_', 'city_', 'space_', 'interstellar_', 'galaxy_')): return 'bld'
        if k.startswith('tech_'): return 'tech'
        if k.startswith('achieve_'): return 'ach'
        if k.startswith('trait_'): return 'trait'
        if k.startswith(('govern_', 'gov_', 'governor_')): return 'gov'
        if k.startswith('job_'): return 'job'
        if k.startswith('evo_challenge_'): return 'chal'
        if k.startswith(('resource_', 'arpa_')): return 'pres' if k.startswith('resource_') else 'other'
        if k.startswith(('biome_', 'planet_', 'sign_')): return 'env'
        if k.startswith('event_'): return 'event'
        if k in OTHER_MAP: return OTHER_MAP[k]
    return 'other'
TGROUP = {'ai_core': 'AI 核心', 'alloy': '合金', 'compost': '堆肥', 'copper': '銅', 'explosives': '炸藥', 'factory': '工廠', 'foraging': '覓食',
          'hammer': '錘', 'mars': '火星', 'military': '軍事', 'monuments': '紀念碑', 'nexus': '魔法迴路', 'pickaxe': '鎬', 'ram_scoop': '衝壓勺',
          'science': '科學', 'smelting': '冶煉', 'stock_exchange': '證券交易所', 'syphon': '法力虹吸', 'axe': '斧', 'hoe': '鋤', 'saw': '鋸', 'banking': '銀行'}
EFF = json.load(open('eff.json', encoding='utf8'))
TRD = json.load(open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', '..', '.cache', 'race_traits.json'), encoding='utf8'))['traits']
for t in out['techs']:
    if EFF['t'].get(t['id']): t['eff'] = EFF['t'][t['id']]
    t.pop('fn', None)
uid_by_id = {}
for b in out['buildings']:
    if EFF['b'].get(f"{b['sec']}:{b['id']}"): b['eff'] = EFF['b'][f"{b['sec']}:{b['id']}"]
    uid_by_id.setdefault(b['id'], f"{b['sec']}:{b['id']}")
    b.pop('fn', None)
def trait_eff(k):
    t = TRD.get(k)
    if not t: return None
    e = t['e'].get('1') or t['e'].get('*') or next(iter(t['e'].values()), None)
    return e or t.get('d')
def bld_eff(k):
    u = uid_by_id.get(k)
    return EFF['b'].get(u) if u else None
OTHER_DESC = {'power': '建築有供電時才有的產量加成；停電或電力不足的建築拿不到這部分。',
              'hunger': '食物不足（飢荒）時，產量會依缺糧程度下降。',
              'morale': '士氣高於 100% 會提高產量，低於 100% 會降低產量。'}
def desc_for_keys(keys):
    for k in keys:
        if k.startswith('struct_'): d = bld_eff(k[7:])
        elif k.startswith(('city_', 'space_', 'interstellar_', 'galaxy_')):
            base = re.sub(r'^(city|space_\w+?|interstellar|galaxy)_', '', k); base = re.sub(r'_(title|bd|name)$', '', base)
            cands = [re.sub(r'_(title|bd|name)$', '', k[len(p):]) for p in ('city_', 'space_', 'interstellar_', 'galaxy_') if k.startswith(p)]
            d = None
            for c in cands + [base, c.split('_', 1)[-1] if (c := cands[0] if cands else '') else '']:
                if c and bld_eff(c): d = bld_eff(c); break
        elif k.startswith('tech_'): d = next((t['eff'] for t in out['techs'] if t['id'] == k[5:]), None)
        elif k.startswith('achieve_'): d = EFF['ach'].get(re.sub(r'^achieve_|_name$', '', k))
        elif k.startswith('trait_'): d = trait_eff(re.sub(r'^trait_|_name$|_bd$', '', k))
        elif k.startswith('govern_'): d = EFF['gov'].get(k[7:])
        elif k.startswith('job_'): d = L(k + '_desc')
        elif k.startswith('evo_challenge_'): d = L(k + '_effect') or L(k + '_desc')
        elif k.startswith('biome_'): d = EFF['biome'].get(re.sub(r'^biome_|_name$', '', k))
        elif k.startswith('planet_'): d = EFF['ptrait'].get(k[7:])
        else: d = OTHER_DESC.get(k)
        if d: return re.sub(r'<[^>]+>', '', d)
    return None

WIKI_SEC = {'city': 'planetary', 'space': 'space', 'interstellar': 'interstellar', 'galaxy': 'intergalactic', 'starDock': 'space'}
tech_by_key = {t['id']: t for t in out['techs']}
def u_bld(bid):
    u = uid_by_id.get(bid)
    if not u: return None
    sec, i = u.split(':')
    return '#space-structures-star_dock' if sec == 'starDock' else f'#{WIKI_SEC[sec]}-structures-{i}'
def u_tech(tid):
    t = tech_by_key.get(tid)
    return f"#{t['era']}-tech-{tid}" if t and t.get('era') else None
def u_trait(k):
    t = TRD.get(k); return f"#traits-species-{t['ty']}_{k}" if t and t.get('ty') else '#traits-species'
def u_ach(k): return f'#perks-prestige-{k}' if k in EFF['ach'] else '#list-achievements'
def link_for_keys(keys):
    for k in keys:
        if k.startswith('struct_'): return u_bld(k[7:])
        if k.startswith(('city_', 'space_', 'interstellar_', 'galaxy_')):
            for p in ('city_', 'space_', 'interstellar_', 'galaxy_'):
                if k.startswith(p):
                    c = re.sub(r'_(title|bd|name|effect_bd)$', '', k[len(p):])
                    for cand in (c, c.split('_', 1)[-1]):
                        if u_bld(cand): return u_bld(cand)
            if k.startswith('city_'): return '#planetary-structures-' + re.sub(r'_(title|bd|name)$', '', k[5:])
        if k.startswith('tech_'): return u_tech(k[5:])
        if k.startswith('achieve_'): return u_ach(re.sub(r'^achieve_|_name$', '', k))
        if k.startswith('trait_'): return u_trait(re.sub(r'^trait_|_name$|_bd$', '', k))
        if k.startswith('govern_'): return '#government-gameplay'
        if k.startswith('evo_challenge_'): return '#challenges-gameplay'
        if k.startswith('biome_'): return '#planets-gameplay-' + re.sub(r'^biome_|_name$', '', k)
        if k.startswith('planet_'): return '#planets-gameplay-' + k[7:]
    return None

NON_STD = re.compile(r'^(tau_|womling|titan|colony$|ai_colonist|mining_pit|pit_miner|isolation$|warlord$|orbit_decay|cataclysm$|lone_survivor$|infectious_disease_lab|twisted_lab|wishStats$|discharge$|gravity_well$|truepath$|enceladus|triton|kuiper|eris|syndicate|overseer|repository|outpost$|rival)')
ARPA = {'monuments': 'arpa_project_monument_title', 'stock_exchange': 'arpa_projects_stock_exchange_title', 'nexus': 'arpa_projects_nexus_title', 'syphon': 'arpa_syphon_title'}
CHAL = {'banana', 'fasting', 'joyless', 'steelen'}
def bld_fallback(key):
    for p_ in ('city_', 'interstellar_', 'galaxy_'):
        for suf in ('', '_title'):
            if L(p_ + key + suf): return L(p_ + key + suf)
    k = next((k for k in zh if re.match(r'space_\w+?_' + re.escape(key) + r'_title$', k)), None)
    return zh[k] if k else None
def factor_name(typ, key):
    if NON_STD.match(key.split(':')[0]): return None
    r = _factor_name(typ, key)
    if r: return r
    k0 = key.split(':')[0]
    if typ in ('tech', 'techl') and k0 in ARPA: return ('ARPA 計畫', L(ARPA[k0]), 'other', '#projects-arpa')
    if typ == 'trait' and key in CHAL: return ('模式', L('evo_challenge_' + key), 'chal', '#challenges-gameplay')
    if typ == 'trait' and key == 'inspired': return ('事件', L('event_inspiration_bd'), 'event', '#minor-events')
    if typ == 'trait' and key in ('ascended', 'corrupted'): return ('威望', L(f'achieve_{key}_name'), 'pres', u_ach(key))
    if typ == 'trait' and key == 'rejuvenated': return ('環境', L('rejuvenated'), 'env', None)
    if typ == 'job' and key == 'garrison': return ('職業', '駐軍（士兵）', 'job', None)
    if typ == 'prod' and key == 'psychic_cash': return ('種族特質', clean(L('trait_psychic_name')), 'trait', u_trait('psychic'))
    if typ == 'bld' and key in ('hot', 'cold'): return ('環境', L(key), 'env', None)
    if typ == 'bld' and key == 'sun': return ('環境', '紫外線（臭氧層星球特性）', 'env', '#planets-gameplay-ozone')
    if typ == 'trait' and key == 'servants': return ('種族特質', '僕從（願望）', 'trait', u_trait('wish'))
    if typ in ('bld', 'prod'):
        n = bld_fallback(key)
        if n: return ('建築', n, 'bld', None)
    return None
def _factor_name(typ, key):
    if typ == 'techl':
        k, n = key.split(':')
        t = next((t for lvl, t in grant_titles.get(k, []) if int(lvl) == int(n)), None)
        eff = next((x['eff'] for x in out['techs'] if x.get('g') and x['g'][0] == k and int(x['g'][1]) == int(n)), None)
        tid = next((x['id'] for x in out['techs'] if x.get('g') and x['g'][0] == k and int(x['g'][1]) == int(n)), None)
        return ('研究', t, 'tech', u_tech(tid)) if t else None
    if typ == 'tech':
        ts = sorted((x for x in out['techs'] if x.get('g') and x['g'][0] == key), key=lambda x: x['g'][1])
        if not ts: return None
        if len(ts) == 1: return ('研究', ts[0]['t'], 'tech', u_tech(ts[0]['id']))
        gname = TGROUP.get(key, ts[0]['t'])
        return ('研究', f'{gname}系列研究', 'tech', None, [[x['t'], u_tech(x['id']), x['g'][0], x['g'][1]] for x in ts])
    if typ == 'ach': n = L(f'achieve_{key}_name'); return ('成就', n, 'ach', u_ach(key)) if n else None
    if typ == 'trait':
        if key == 'psychic_boost': key = 'psychic'
        n = clean(L(f'trait_{key}_name')); return ('種族特質', n, 'trait', u_trait(key)) if n else None
    if typ == 'gov': n = L(f'govern_{key}'); return ('政府', n, 'gov', '#government-gameplay') if n else None
    if typ == 'govr': n = L(f'gov_trait_{key}'); return ('總督', n, 'gov', '#governor-gameplay') if n else None
    if typ == 'biome': n = L(f'biome_{key}_name'); return ('生態系', n, 'env', '#planets-gameplay-' + key) if n else None
    if typ == 'ptrait': n = L(f'planet_{key}'); return ('星球特性', n, 'env', '#planets-gameplay-' + key) if n else None
    if typ in ('bld', 'prod'):
        if key == 'psychic_boost': return ('種族特質', clean(L('trait_psychic_name')), 'trait', u_trait('psychic'))
        n = bname.get(key) or L(f'city_{key}')
        return ('建築', n, 'bld', u_bld(key)) if n else None
    if typ == 'job': n = L(f'job_{key}'); return ('職業', n, 'job', None) if n else None
    if typ == 'pres': n = L(f'resource_{key}_name'); return ('威望資源', n, 'pres') if n else None
    if typ == 'season': return ('季節／天氣', {'moon': '月相', 'weather': '天氣', 'season': '季節', 'temp': '氣溫'}.get(key, key), 'env')
    return None
for res, lst in pr['prod'].items():
    for e in lst:
        e['cat'] = label_cat(e.get('keys', []))
        e['u'] = link_for_keys(e.get('keys', []))
        rn = []
        for q in e.pop('req', []) or []:
            if q.startswith('universe:'): rn.append([L('universe_' + q[9:]) or q[9:], '#universes-gameplay']); continue
            n = clean(L(f'trait_{q}_name')) if L(f'trait_{q}_name') else None
            if n: rn.append([n, u_trait(q)]); continue
            n = L(f'evo_challenge_{q}')
            if n: rn.append([n, '#challenges-gameplay'])
        if rn: e['rq'] = rn
        fx = []
        for typ, key in e.get('fx', []):
            fn = factor_name(typ, key)
            if fn and fn[1] and fn[1] != e['l'] and fn not in fx: fx.append(fn)
        e['fx'] = fx
        e.pop('keys', None)

# ---------- crafting bonuses (resources.js craftingRatio) ----------
cr = rs[rs.index('export const craftingRatio'):]
cr = cr[cr.index('if (recalc){'):cr.index('\n        else {')]
crl = cr.split('\n')
craftmods = []
def tech_req_names(cond):
    out_ = []
    for m in re.finditer(r"global\.tech\[['`](\w+)['`]\]\s*(>=|>)\s*(\d+)", cond):
        k, op, n = m.group(1), m.group(2), int(m.group(3)) + (1 if m.group(2) == '>' else 0)
        t = next((x for x in out['techs'] if x.get('g') and x['g'][0] == k and int(x['g'][1]) == n), None)
        if t: out_.append([t['t'], u_tech(t['id'])])
    for m in re.finditer(r"global\.tech\[['`](\w+)['`]\]\)", cond):
        t = next((x for x in out['techs'] if x.get('g') and x['g'][0] == m.group(1) and int(x['g'][1]) == 1), None)
        if t: out_.append([t['t'], u_tech(t['id'])])
    return out_
for i, ln in enumerate(crl):
    m = re.search(r"crafting(?:\.(\w+)|\[resource\])\.(add|multi)\.push\(\{", ln)
    if not m: continue
    target = m.group(1) or 'each'
    nm = re.search(r"name:\s*(.+?),?\s*$", crl[i + 1])
    nexpr = nm.group(1) if nm else ''
    keys = re.findall(r"loc\(\s*['`](\w+)['`]", nexpr)
    cond = ''
    for j in range(i - 1, 0, -1):
        if re.match(r'\s{12}if \(', crl[j]): cond = crl[j]; break
    if any(k.startswith(('portal_', 'tau_', 'space_syndicate')) for k in keys) or 'infectious' in nexpr or 'tauceti' in cond or 'portal' in cond or 'isolation' in cond: continue
    name = ' '.join(L(k) or k for k in keys) or nexpr
    if 'city_factory' in nexpr and 'tab_space' in nexpr: name = L('city_factory') + '（太空／火星）'
    elif 'city_factory' in nexpr: name = L('city_factory') + '（地表）'
    k0 = keys[0] if keys else ''
    if k0.startswith(('city_', 'interstellar_', 'space_')):
        cat = 'bld'; bid = {'city_factory': 'factory', 'interstellar_int_factory_title': 'int_factory', 'space_red_fabrication_title': 'fabrication',
                            'interstellar_stellar_forge_title': 'stellar_forge'}.get(k0, re.sub(r'^city_|_title$', '', k0))
        if 'tab_space' in nexpr: bid = 'red_factory'
        u = u_bld(bid)
    elif k0.startswith('tech_'):
        cat = 'tech'; tid = {'tech_apprentices': 'apprentices', 'tech_vocational_training': 'vocational_training'}.get(k0, k0[5:]); u = u_tech(tid)
    elif k0.startswith('trait_'): cat = 'trait'; u = u_trait(re.sub(r'^trait_|_name$', '', k0))
    elif k0.startswith('govern_'): cat = 'gov'; u = '#government-gameplay'
    elif k0 == 'evo_challenge_orbit_decay': cat = 'ach'; name = L('achieve_lamentis_name'); u = u_ach('lamentis')
    elif 'crispr' in nexpr: cat = 'pres'; u = '#crispr-prestige'
    elif 'blood' in nexpr: cat = 'pres'; u = '#blood-prestige'
    elif k0 in ('resource_Plasmid_plural_name', 'mastery', 'universe_magic'): cat = 'pres'; u = None
    elif k0 == 'evo_challenge_gravity_well': cat = 'chal'; u = '#challenges-gameplay'
    else: cat = 'other'; u = None
    name = clean(name) if name else name
    craftmods.append({'t': target, 'n': name, 'cat': cat, 'u': u, 'k': m.group(2), 'req': [r for r in tech_req_names(cond) if r[0] != name]})

for b in out['buildings']:
    b['u'] = '#space-structures-star_dock' if b['sec'] == 'starDock' else f"#{WIKI_SEC[b['sec']]}-structures-{b['id']}"
    b.pop('eff', None)
for t in out['techs']:
    t['u'] = u_tech(t['id'])

_rep = {}
for res, fx in pr.get('audit_all', {}).items(): pass
AUD = json.load(open('prod.json', encoding='utf8')).get('audit_missing', {})
with open('audit_report.txt', 'w', encoding='utf8') as fh:
    total = 0
    for res, lst in pr['prod'].items():
        names = {f[1] for e in lst for f in e['fx']} | {e['l'] for e in lst}
        allfx = AUD.get(res, [])
        miss = []
        for typ, key in allfx:
            fn = factor_name(typ, key)
            if fn and fn[1] and fn[1] not in names: miss.append(f'{fn[0]}:{fn[1]}')
        total += len(miss)
        if miss: fh.write(f'{res}: {miss}\n')
    fh.write(f'TOTAL {total}\n')
    unres = {}
    for res, lst in json.load(open('prod.json', encoding='utf8'))['prod'].items():
        for e in lst:
            for typ, key in e['fx']:
                if NON_STD.match(key.split(':')[0]): continue
                if factor_name(typ, key) is None: unres.setdefault(f'{typ}:{key}', set()).add(res)
    for k, v in sorted(unres.items()): fh.write(f'UNRESOLVED {k}  <- {sorted(v)}\n')

# resource -> buildings / techs that produce or boost it (for the advice page)
SEC_BY_WIKI = {v: k for k, v in WIKI_SEC.items() if k != 'starDock'}
def uid_from_u(u):
    m = re.match(r'#(planetary|space|interstellar|intergalactic)-structures-(\w+)$', u or '')
    return f"{SEC_BY_WIKI[m.group(1)]}:{m.group(2)}" if m else None
def tid_from_u(u):
    m = re.match(r'#\w+-tech-(\w+)$', u or '')
    return m.group(1) if m else None
helps = {}
for res, lst in pr['prod'].items():
    hb, ht = [], []
    for e in lst:
        if e.get('rq'): continue
        u = uid_from_u(e.get('u'))
        if u and u not in hb: hb.append(u)
        for f in e.get('fx', []):
            if len(f) > 4 and f[4]:
                for g in f[4]:
                    t = tid_from_u(g[1])
                    if t and t not in ht: ht.append(t)
            elif len(f) > 3:
                u2, t2 = uid_from_u(f[3]), tid_from_u(f[3])
                if u2 and u2 not in hb: hb.append(u2)
                if t2 and t2 not in ht: ht.append(t2)
    helps[res] = {'b': hb, 't': ht}

DATA = {
    'res': resources, 'catn': CATN, 'secn': SECN, 'eras': eras,
    'b': out['buildings'], 't': out['techs'], 'prod': pr['prod'], 'cons': pr['cons'],
    'frate': frate, 'prodfn': prodfn, 'tv': tvars, 'craftJob': L('job_craftsman'),
    'helps': helps,
    'stor': json.load(open('stor.json', encoding='utf8')), 'tagn': tagn, 'tagu': {k: (u_trait(k) if L(f'trait_{k}_name') else ('#challenges-gameplay' if L(f'evo_challenge_{k}') else ('#universes-gameplay' if k == 'evil' else None))) for k in tagn}, 'cats': CATS, 'tgroup': TGROUP, 'craftmods': craftmods, 'gal': offers,
    'names': {k: L(f'resource_{k}_name') for k in sorted(set(values) | set(sum(RES.values(), [])) | {'Structs'})},
}
json.dump(DATA, open(sys.argv[1], 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
print('ok', len(json.dumps(DATA, ensure_ascii=False)) // 1024, 'KB; traits', list(tvars), '; craft', list(craft), '; frate', list(frate))
