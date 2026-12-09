#!/usr/bin/env bash
# Regenerate resources.html (and refresh trait data in races.html) from the Evolve source code.
# usage: tools/build.sh            # uses .cache/Evolve (cloned automatically)
#        EVOLVE_DIR=/path/to/Evolve tools/build.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CACHE="$ROOT/.cache"; WORK="$CACHE/work"
export EVOLVE_DIR="${EVOLVE_DIR:-$CACHE/Evolve}"
mkdir -p "$WORK"
if [ ! -d "$EVOLVE_DIR/src" ]; then
  git clone --depth 1 https://github.com/pmotschmann/Evolve.git "$EVOLVE_DIR"
fi
T="$ROOT/tools"
# race traits (shared by both pages)
python3 -I "$T/races/parse_traits.py" "$CACHE/race_traits.json"
python3 -I "$T/races/update_races.py" "$CACHE/race_traits.json" "$ROOT/races.html"
# resource encyclopedia
cd "$WORK"
python3 -I "$T/resources/extract.py"   out.json  >/dev/null
python3 -I "$T/resources/storage.py"   stor.json >/dev/null
python3 -I "$T/resources/prod.py"      prod.json >/dev/null
python3 -I "$T/resources/effects.py"   eff.json  >/dev/null
python3 -I "$T/resources/build_data.py" data.json >/dev/null
python3 -I - "$T" "$ROOT" <<'PY'
import sys, datetime, os
T, ROOT = sys.argv[1], sys.argv[2]
t = open(os.path.join(T, 'resources', 'template.html'), encoding='utf8').read()
lz = open(os.path.join(T, 'vendor', 'lz-string.min.js'), encoding='utf8').read().strip()
d = open('data.json', encoding='utf8').read().replace('</', '<\\/')
t = t.replace('__LZ__', lz).replace('__DATA__', d).replace('__DATE__', datetime.date.today().isoformat())
for mode, name in (('resources', 'resources.html'), ('progress', 'progress.html')):
    open(os.path.join(ROOT, name), 'w', encoding='utf8').write(t.replace("'__MODE__'", repr(mode)))
print('resources.html / progress.html written')
PY
echo "audit report: $WORK/audit_report.txt"
