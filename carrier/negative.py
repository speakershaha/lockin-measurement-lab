"""Mutate disposable inputs and require specific rejections. No hardware."""
from pathlib import Path
import sys
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import argparse,shutil,re
from audit import ROOT,BOARD,audit,need
from cam import check
from native import PCB,SCH
def reject(tag,why,fn):
    try:fn()
    except ValueError as e:
        need(why in str(e),tag+' unexpected rejection '+str(e))
        print('REJECT',tag,str(e)[:120])
    else:raise RuntimeError('accepted corrupt input: '+tag)
def mutate(p,old,new):
    data=p.read_bytes()
    need(old.encode() in data and new!=old,'mutation site '+p.name)
    p.write_bytes(data.replace(old.encode(),new.encode(),1))
    return data
def faults(work,run=None):
    need(not work.is_relative_to(ROOT.parent),'use new outside directory')
    work.mkdir(parents=True)
    b=work/'mutant'
    shutil.copytree(BOARD,b)
    def case(name,path,old,new,reason):
        saved=mutate(b/path,old,new)
        reject(name,reason,lambda:audit(b))
        (b/path).write_bytes(saved)
    net,missing,cases=audit(b)
    need(missing=={'U31.8':'+3V3'} and cases==[(1,1,True,True),(1,0,True,False),(0,1,False,True),(0,0,False,False)],'default supply/link matrix')
    print('PASS',len(net),'pins; supply/ADC link matrix',cases)
    case('R91 missing BOM','bom.csv','R91,0R,,R_0805_S,1,','R91,0R,,R_0805_S,0,','R91 BOM population')
    text=(b/SCH).read_text('utf-8-sig')
    marker=text[text.index('(symbol (lib_id "L1:D_R91"'):].split('(uuid')[0]
    case('R91 DNP',SCH,marker,marker.replace('(dnp no)','(dnp yes)'),'R91 excluded or DNP')
    case('assertion detached',SCH,'(xy 118.11 175.26)','(xy 116.84 175.26)','#FLG01.1 ambiguous')
    case('incorrect flag role',SCH,'(pin power_out line (at 0 0 90)','(pin passive line (at 0 0 90)','symbol cache/library')
    case('R91 wrong pin','connections.csv','R91,2,2,+3V3','R91,2,2,GND','connections vs schematic')
    if run is None:
        print('CAM mutation tests not run (supply existing output directory)')
        return
    pcb=run/'project'/PCB
    cam=work/'cam'
    shutil.copytree(run/'diagnostic_only',cam)
    check(pcb,cam)
    path=next(cam.glob('*-PTH.drl'))
    entry=re.search(r'^X[+-]?\d+\.\d*Y[+-]?\d+\.\d*',path.read_text(),re.M).group()
    saved=mutate(path,entry,'X49.111Y-50.123')
    reject('moved hole, count unchanged','position/diameter mismatch',lambda:check(pcb,cam))
    path.write_bytes(saved)
    path=next(p for p in cam.glob('*.gbr') if 'TF.FileFunction,Paste,Top' in p.read_text())
    saved=mutate(path,'TF.FileFunction,Paste,Top','TF.FileFunction,Paste,Bot')
    reject('wrong paste side','layer set',lambda:check(pcb,cam))
    path.write_bytes(saved)
    hole=next(cam.glob('*-NPTH.drl'))
    sz=re.search(r'^T\d+C3\.2[0-9]*',hole.read_text(),re.M).group()
    saved=mutate(hole,sz,sz.replace('3.2','3.0'))
    reject('wrong NPTH tool','position/diameter mismatch',lambda:check(pcb,cam))
    hole.write_bytes(saved)
    path=next(cam.glob('*-PTH.drl'))
    saved=mutate(path,'TF.FileFunction,Plated,1,2,PTH','TF.FileFunction,NonPlated,1,2,NPTH')
    reject('wrong plating declaration','PTH plating mismatch',lambda:check(pcb,cam))
    path.write_bytes(saved)
    path=next(cam.glob('*-F_Cu.gbr'))
    saved=mutate(path,'C,0.500000*%','C,0.510000*%')
    reject('trace widened 10 um','trace geometry/net mismatch',lambda:check(pcb,cam))
    path.write_bytes(saved)
    path=next(cam.glob('*-B_Cu.gbr'))
    region=re.search(r'G36\*\s*X(-?\d+)Y(-?\d+)D02',path.read_text())
    old=region[0].split('X',1)[1]
    saved=mutate(path,'X'+old,'X'+str(int(region[1])+10000)+'Y'+region[2]+'D02')
    reject('GND contour shifted vertex','filled contour mismatch',lambda:check(pcb,cam))
    path.write_bytes(saved)
    reject('unfilled board','missing B.Cu fill',lambda:check(BOARD/PCB,cam))
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('--run',type=Path)
    args=parser.parse_args()
    faults(args.out.resolve(),args.run)
