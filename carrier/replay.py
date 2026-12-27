"""Read saved KiCad reports and independently parse the source geometry. No KiCad process."""
from pathlib import Path
import sys
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import json
from collections import Counter
from audit import ROOT,audit,need
from native import reports,PCB
from cam import compare_layout, parse, BOARD

def load(path):
    return json.loads(path.read_text('utf-8-sig'))

def main():
    evidence=ROOT/'evidence'
    print('Offline review of recorded KiCad results. No new DRC or ERC.')
    net,physical,cases=audit()
    need(physical=={'U31.8':'+3V3'},'supply assertion scope')
    need(len(net)==98 and len(cases)==4,'inventory')
    for test in ['original-erc','dnp-erc']:
        d=load(evidence/(test+'.json'))
        problems=[p['type'] for p in d['sheets'][0]['violations']]
        need(problems==(['power_pin_not_driven'] if test=='original-erc' else []),test)
        print(test,problems)
    for test,want in [('original-drc',(25,0,98)),('strict-before',(29,0,0)),('wrong-rail',(4,1,1))]:
        d=load(evidence/(test+'.json'))
        counts=tuple(len(d[k]) for k in ('violations','unconnected_items','schematic_parity'))
        need(counts==want,test+' baseline drift')
        categories=Counter(e['type'] for e in d['violations'])
        if test=='wrong-rail':
            need(categories=={'shorting_items':2,'solder_mask_bridge':2},'wrong-rail categories')
            need(d['schematic_parity'][0]['type']=='net_conflict' and 'R91' in str(d['schematic_parity']),'R91 parity witness')
        else:
            need(categories['text_height']==25 and categories['missing_courtyard']==(4 if test=='strict-before' else 0),'baseline categories')
        print(test,counts,dict(categories))
    reports(evidence,load(evidence/'status.json'),net)
    compare_layout(parse(BOARD/PCB,'kicad_pcb'))
    print('Unfilled source geometry only. CAM is local-only and requires native.py.')
    print('Offline comparison OK. Fabrication remains blocked.')

if __name__=='__main__':main()
