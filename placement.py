"""Extract one small placement record, without exporting device files."""
from pathlib import Path
from collections import Counter
import json
import re
import sys

ROOT = Path(__file__).resolve().parent


def extract(folder):
    cells = json.loads((folder/'routed.json').read_bytes())['modules']['top']['cells']
    bel = {k:c['attributes']['NEXTPNR_BEL'] for k,c in cells.items() if c['type']=='ICESTORM_LC'}
    tiles = Counter()
    assert len(bel) == len(set(bel.values())) == 1286
    for address in bel.values():
        x,y,_ = map(int,re.fullmatch(r'X(\d+)/Y(\d+)/lc([0-7])',address).groups())
        tiles[x,y] += 1
    paths = json.loads((folder/'report.json').read_bytes())['critical_paths']
    (path,) = [p['path'] for p in paths if p['from']==p['to'] and p['from'].startswith('posedge')]
    actual = []
    for t in path:
        row = [t['type'],t['delay']]
        for end in ('from','to'):
            pin = t[end]
            address = bel[pin['cell']]
            assert address.startswith('X%d/Y%d/'%tuple(pin['loc']))
            row.extend((address,pin['port']))
        actual.append(row)
    assert actual == json.loads((ROOT/'pnr/soft/evidence/exact.json').read_bytes())['setup']
    return 'x,y,lc\n'+''.join(f'{x},{y},{n}\n' for (x,y),n in sorted(tiles.items()))


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=2:
        sys.exit('python -ISB placement.py SOFT_BUILD/exact')
    data = extract(Path(sys.argv[1]))
    assert data == (ROOT/'figures/placement.csv').read_text('ascii')
    print('1286 BELs and all 55 timing records match the shared-ROM figure inputs.')
