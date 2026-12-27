"""Run KiCad 10 in a fresh scratch directory. No fabrication release."""
from pathlib import Path
import sys
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import os,subprocess,shutil,json,re,argparse
from audit import BOARD,ROOT,need,index,audit,native_xml
SCH='carrier.kicad_sch'
PCB='carrier.kicad_pcb'
LAYERS='F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,F.SilkS,Edge.Cuts'
def isolate(out,exe):
    cli=shutil.which(exe)
    need(cli,'requires kicad-cli 10.x')
    cli=str(Path(cli).resolve())
    out.mkdir(parents=True)
    home=str(out/'profile')
    Path(home).mkdir()
    for folder in ('config','docs','cache'):(out/folder).mkdir()
    if sys.platform=='win32':
        import ctypes as c
        dll=c.windll.kernel32
        dll.SetErrorMode(3)
        proc=c.c_void_p(-1)
        mask=c.c_size_t()
        system=c.c_size_t()
        need(dll.GetProcessAffinityMask(proc,c.byref(mask),c.byref(system)),'CPU mask')
        need(dll.SetProcessAffinityMask(proc,c.c_size_t(mask.value & -mask.value)),'CPU affinity')
    env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',KICAD_CONFIG_HOME=str(out/'config'), KICAD_DOCUMENTS_HOME=str(out/'docs'), KICAD_CACHE_HOME=str(out/'cache'),
             HOME=home,APPDATA=home,LOCALAPPDATA=home,USERPROFILE=home,TEMP=home,TMP=home,
             XDG_CACHE_HOME=home,XDG_CONFIG_HOME=home,XDG_DATA_HOME=home,LANG='C',LC_ALL='C')
    env['PATH']=str(Path(cli).parent)+os.pathsep+env['PATH']
    if sys.platform=='win32' and 'FONTCONFIG_FILE' not in env:
        from xml.sax.saxutils import escape
        fonts=Path(os.environ['WINDIR'])/'Fonts'
        cfg=out/'fonts.conf'
        cfg.write_text('<fontconfig><dir>'+escape(fonts.as_posix())+'</dir><cachedir>'+
                       escape((out/'cache').as_posix())+'</cachedir></fontconfig>',encoding='utf-8')
        env['FONTCONFIG_FILE']=str(cfg)
    def call(label,*args):
        p=subprocess.run([cli,*args],env=env,cwd=out/'project',stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE,timeout=120)
        (out/(label+'.log')).write_bytes(p.stdout)
        (out/(label+'.stderr')).write_bytes(p.stderr)
        print(label,p.returncode,'stderr bytes',len(p.stderr),flush=True)
        return p
    return call

def collect(out,exe,src):
    call=isolate(out,exe)
    shutil.copytree(src,out/'project')
    v=call('version','version')
    need(v.returncode==0 and re.match(rb'^10\.',v.stdout.strip()),'expected KiCad 10')
    rc={}
    for key,opts,filename in [('erc',['sch','erc'],SCH),
        ('drc',['pcb','drc','--all-track-errors','--schematic-parity','--refill-zones','--save-board'],PCB)]:
        rc[key]=call(key,*opts,'--format','json','--severity-all','--exit-code-violations',
                     '--output','../'+key+'.json',filename).returncode
    # Re-open the serialized board without recalculation or saving. This checks
    # the fill that downstream consumers receive, not only the in-memory design.
    rc['reopen']=call('reopen','pcb','drc','--all-track-errors','--schematic-parity',
            '--format','json','--severity-all','--exit-code-violations','--output','../reopen.json',PCB).returncode
    rc['xml']=call('xml','sch','export','netlist','--format','kicadxml','--output','../nets.xml',SCH).returncode
    (out/'status.json').write_text(json.dumps(rc,indent=2)+'\n',encoding='ascii')
    return rc,call

def reports(out,rc,net):
    for key in ['erc','drc','reopen']:
        d=json.loads((out/(key+'.json')).read_text('utf-8-sig'),object_pairs_hook=index)
        need(Path(d['source']).name==(SCH if key=='erc' else PCB),'wrong source')
        need(str(d['kicad_version']).startswith('10.'),'report version')
        need(d['ignored_checks']==[],key+' disabled rules')
        need(set(d['included_severities'])=={'error','warning','exclusion'},'severity filter')
        if key=='erc':
            need(len(d['sheets'])==1 and not d.get('violations'),'ERC sheets')
            groups=[d['sheets'][0]['violations']]
        else:groups=[d[k] for k in ('violations','unconnected_items','schematic_parity')]
        need(rc[key]==0 and all(g==[] for g in groups),key+' violations or nonzero exit')
    need(rc['xml']==0 and native_xml(out/'nets.xml',net)==71,'XML cross-check')
    print('ERC + refilled DRC + reopened DRC + parity clean, XML 71 connected + 27 intentional NC pins')
def run(out,exe):
    need(not out.is_relative_to(ROOT.parent),'use a fresh directory outside snapshot')
    net,missing,cases=audit()
    need(missing=={'U31.8':'+3V3'},'unexpected supply model before flag')
    print('R91/R92 fitted, supply and ADC reachability',cases)
    rc,call=collect(out,exe,BOARD)
    reports(out,rc,net)
    from cam import check
    dest=out/'diagnostic_only'
    dest.mkdir()
    g=call('gerbers','pcb','export','gerbers','--layers',LAYERS,'--check-zones','--no-protel-ext','--output','../diagnostic_only/',PCB)
    h=call('drill','pcb','export','drill','--format','excellon','--excellon-units','mm','--excellon-separate-th','--output','../diagnostic_only/',PCB)
    need(g.returncode==h.returncode==0,'CAM export')
    check(out/'project'/PCB,dest)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('--cli',default='kicad-cli')
    p.add_argument('--diagnostic-only',action='store_true',required=True,
                   help='acknowledge local diagnostic exports only, never for fabrication')
    args=p.parse_args()
    try:run(args.out.resolve(),args.cli)
    finally:print('Engineering diagnostics only. Fabrication blocked.')
