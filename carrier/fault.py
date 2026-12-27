"""A disposable R91 copper fault must be caught by native DRC and parity."""
from pathlib import Path
import sys
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import argparse,json,shutil
from native import isolate,PCB,ROOT,BOARD,need
def test(out,cli):
    need(not out.is_relative_to(ROOT.parent),'fresh directory outside snapshot required')
    call=isolate(out,cli)
    project=out/'project'
    shutil.copytree(BOARD,project)
    path=project/PCB
    data=path.read_bytes()
    ref=data.index(b'(fp_text reference "R91"')
    pos=data.index(b'(pad "2"',ref)
    end=data.index(b'\n',pos)
    line=data[pos:end]
    old=b'(net 1 "/+3V3")'
    need(line.count(old)==1 and b'(footprint' not in data[ref:end],'R91 pad 2 missing')
    path.write_bytes(data[:pos]+line.replace(old,b'(net 14 "/PICO_3V3")')+data[end:])
    result=call('drc','pcb','drc','--all-track-errors','--schematic-parity','--refill-zones',
                '--format','json','--severity-all','--exit-code-violations','--output','../drc.json',PCB)
    doc=json.loads((out/'drc.json').read_text('utf-8-sig'))
    need(result.returncode==5 and doc['ignored_checks']==[],'expected native violation exit and full checks')
    need(doc['violations'] and doc['schematic_parity'],'expected both copper and parity violations')
    for key in ('violations','unconnected_items','schematic_parity'):
        print(key,len(doc[key]),sorted({item['type'] for item in doc[key]}))
    need('R91' in str(doc['schematic_parity']),'wrong parity witness')
    print('REJECT R91 pad 2 on Pico supply instead of downstream rail')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('--cli',default='kicad-cli')
    args=parser.parse_args()
    test(args.out.resolve(),args.cli)
