#!/usr/bin/env python3
"""Refresh the trait data embedded in races.html from race_traits.json (output of parse_traits.py).
usage: update_races.py race_traits.json races.html"""
import json, re, sys
d = json.load(open(sys.argv[1], encoding='utf8'))
path = sys.argv[2]
html = open(path, encoding='utf8').read()
m = re.search(r'const DATA = (\{.*?\});\n', html)
old = json.loads(m.group(1))
for r in old['races']:
    src = d['races'].get(r['id'])
    if not src: continue
    r['traits'] = src['traits']
    if src.get('hooved'): r['hooved'] = src['hooved']
    else: r.pop('hooved', None)
    r['desc'] = src.get('desc')
old['genusTraits'] = {g: d['genus'][g] for g in old['genusTraits'] if g in d['genus']}
old['traits'] = d['traits']
html = html.replace(m.group(0), 'const DATA = ' + json.dumps(old, ensure_ascii=False, separators=(',', ':')) + ';\n')
open(path, 'w', encoding='utf8').write(html)
print('races.html updated:', len(old['races']), 'races,', len(d['traits']), 'traits')
