"""Compare native ERC alone to the independent default population constraint."""
import argparse,shutil,json
from pathlib import Path
import sys
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from native import isolate,SCH
from audit import ROOT,BOARD,audit,need
def run(out,cli):
    need(not out.is_relative_to(ROOT.parent),'use a new directory outside the snapshot')
    call=isolate(out,cli)
    dest=out/'project'
    shutil.copytree(BOARD,dest)
    p=dest/SCH
    data=p.read_bytes()
    pos=data.index(b'(symbol (lib_id "L1:D_R91"')
    end=data.index(b'(uuid ',pos)
    need(data[pos:end].count(b'(dnp no)')==1,'R91 population field')
    p.write_bytes(data[:pos]+data[pos:end].replace(b'(dnp no)',b'(dnp yes)')+data[end:])
    rc=call('erc','sch','erc','--format','json','--severity-all','--exit-code-violations','--output','../erc.json',SCH).returncode
    d=json.loads((out/'erc.json').read_text('utf-8-sig'))
    need(d['ignored_checks']==[] and len(d['sheets'])==1 and rc in (0,5),'ERC failed to run')
    errs=d['sheets'][0]['violations']
    need((rc==0)==(errs==[]),'status/report mismatch')
    print('R91 DNP. Native ERC violations',len(errs))
    try:audit(dest)
    except ValueError as exc:
        need(str(exc)=='R91 excluded or DNP','wrong reason '+str(exc))
        print('REJECT default assembly:',exc)
        return
    raise AssertionError('DNP accepted')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('--cli',default='kicad-cli')
    a=p.parse_args()
    run(a.out.resolve(),a.cli)
