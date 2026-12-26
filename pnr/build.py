"""Reproduce the two UP5K SG48 layouts. No network access. Use -ISB."""
import argparse,collections,ctypes,hashlib,json,math,os,shutil,subprocess,sys,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
SRC={'original':'df4a2535a1acc34a6d22e93a38ff4f05bdf54b9f1e6a45d76da21803624a1369',
     'exact':'526295bdb7380d6e3150f9005051d118e2f34402eb8f20a4d447eab4e59e08d7'}
PUBLIC_EXACT='a72c22068c672dc055c138a0d8f6986e736911e6759e467ca5eeb8a30ffc97eb'
EXACT_BODY='333f0afab281c97b831945a7ad88848dfb84d64931d405ca7189e50a8dd3ad7e'
GATE={'original':'59a463d364933cbd688b4512a4e320e3bd21189ad2be596f48a13cd7a2575dc5',
      'exact':'d8883c1775caeff28f3fcac4e6821039e517cff28f9c1718771d063421b2c978'}
RES={'original':(338,303,100,1),'exact':(286,267,98,1)}
ARGS='--up5k --package sg48 --freq 12 --seed 1 --threads 1 --placer heap --router router1 --pcf probe.pcf --json probe.json --asc probe.asc --write routed.json --report report.json --detailed-timing-report'.split()
sha=lambda b:hashlib.sha256(b).hexdigest()
def cpu():
    if os.name=='nt':
        k=ctypes.windll.kernel32
        mask,sysmask=ctypes.c_size_t(),ctypes.c_size_t()
        h=ctypes.c_void_p(-1)
        assert k.GetProcessAffinityMask(h,ctypes.byref(mask),ctypes.byref(sysmask))
        assert k.SetProcessAffinityMask(h,ctypes.c_size_t(mask.value & -mask.value))
        mem=(ctypes.c_ulonglong*8)();mem[0]=64
        assert k.GlobalMemoryStatusEx(mem) and mem[2]>6*2**30
    else:os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
def run(d,cmd,log,limit=100):
    t=time.monotonic()
    with (d/log).open('wb') as f:
        p=subprocess.run(cmd,cwd=d,stdout=f,stderr=subprocess.STDOUT,timeout=limit)
    print(d.name,log,p.returncode,round(time.monotonic()-t,3),'s',flush=True)
    if p.returncode:raise RuntimeError((d/log).read_text(errors='replace')[-1500:])
def count(cells):
    c=collections.Counter(x['type'] for x in cells.values())
    return c['SB_LUT4'],sum(n for t,n in c.items() if t.startswith('SB_DFF')),c['SB_CARRY'],c['SB_MAC16']
def inspect(d,name):
    def read(f,mod):return json.loads((d/f).read_bytes())['modules'][mod]
    src=read('core.json','lockin_core'); shell=read('shell.json','probe'); merged=read('probe.json','probe')
    single=src['cells'];rest={n:c for n,c in shell['cells'].items() if n!='core'}
    assert count(single)==RES[name] and count(rest)==(98,114,0,0)
    assert len(single)==sum(RES[name]) and len(rest)==212
    assert len(merged['cells'])==len(single)+len(rest)
    assert set(merged['ports'])==set(shell['ports']) and len(shell['ports'])==10
    # Compare every cell, parameter, pin and net after flatten, allowing bit-number relabelling.
    maps=[]
    for before,prefix in [(single,'core.'),(rest,'')]:
        mapping={}
        for key,a in before.items():
            b=merged['cells'][prefix+key]
            for prop in ('type','parameters','port_directions'):assert a[prop]==b[prop]
            assert set(a['connections'])==set(b['connections'])
            for pin,v in a['connections'].items():
                for i,j in zip(v,b['connections'][pin],strict=True):
                    if type(i)==int:assert type(j)==int and mapping.setdefault(i,j)==j
                    else:assert i==j
        maps.append(mapping)
    assert len(set(maps[0].values()))==len(maps[0])
    for n in shell['ports']:
        for old,new in zip(shell['ports'][n]['bits'],merged['ports'][n]['bits'],strict=True):
            assert maps[1].setdefault(old,new)==new
    for port,p in src['ports'].items():
        for old,new in zip(p['bits'],shell['cells']['core']['connections'][port],strict=True):
            assert maps[0][old]==maps[1][new]
    ff=[c for c in merged['cells'].values() if c['type'].startswith('SB_DFF')]
    assert all(c['connections']['C']==merged['ports']['clk']['bits'] for c in ff)
    dsp,=[c for c in single.values() if c['type']=='SB_MAC16']
    assert all(int(x,2)==0 for k,x in dsp['parameters'].items() if 'REG' in k)
    ports=dsp['connections']
    assert set(ports)=={'A','B','O'}
    reg={c['connections']['Q'][0]:c['connections']['D'][0] for c in single.values() if c['type'].startswith('SB_DFF')}
    assert set(ports['A']+ports['B'])<=reg.keys()
    assert [reg[i] for i in src['netnames']['product']['bits']]==ports['O']
    print(name,'bare',count(single),'shell',count(rest),'merged',count(merged['cells']),'pins and nets matched')
    return dict(core=count(single),shell=count(rest),merged=count(merged['cells']),checked_cells=len(single)+len(rest),
                gate_sha256=sha((d/'gate.v').read_bytes()),fixture_sha256=sha((d/'probe.v').read_bytes()),
                pcf_sha256=sha((d/'probe.pcf').read_bytes()),dsp='comb_signed_16x16',ports=len(merged['ports']))
def truth():
    for w in range(3):
        i=q=g=c=0
        for j in range(1024):
            if w==2 or (w==1 and j%37==0):g+=1;continue
            x=int(j==16) if not w else ((j*7919+1+32768)%65536)-32768
            c|=int(w==1 and j==17)
            t=math.tau*(j%64)/64
            i+=x*round(32767*math.cos(t));q+=x*round(-32767*math.sin(t))
        data=((i%(1<<42))<<54)|((q%(1<<42))<<12)|(g<<1)|c
        yield f'window {w} {data:024x}'
def verified_source(name,raw):
    data=raw.replace(b'\r\n',b'\n')
    assert sha(data)==SRC[name] or (name=='exact' and sha(raw)==PUBLIC_EXACT),('unexpected RTL',name,sha(raw))
    if name=='exact':assert sha(data.partition(b'\n')[2])==EXACT_BODY
    return data
def prepare(d,src,name,lib):
    data=verified_source(name,(src/(name+'.v')).read_bytes())
    print(name,'input LF SHA256',sha(data))
    (d/'lockin_core.v').write_bytes(data)
    for f in ['probe.v','map.ys','probe.pcf','tb.sv']:(d/f).write_bytes((HERE/f).read_bytes().replace(b'\r\n',b'\n'))
    run(d,['yosys','-Q','-s','map.ys'],'map.log')
    checks=inspect(d,name)
    print('previous gate byte match',checks['gate_sha256']==GATE[name])
    run(d,['iverilog','-g2012','-s','tb','-DNO_ICE40_DEFAULT_ASSIGNMENTS','-o','tb.vvp',lib,'mapped.v','tb.sv'],'compile.log')
    run(d,['vvp','tb.vvp'],'sim.log')
    assert (d/'sim.log').read_text().splitlines()==list(truth())
    (d/'preserve.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='ascii')
    return checks
def stress(d,tool):
    """A separate expected failure. Never overwrite the 12 MHz output."""
    t=d/'stress60';t.mkdir()
    for f in ['probe.json','probe.pcf']:shutil.copyfile(d/f,t/f)
    args=ARGS.copy();args[args.index('--freq')+1]='60'
    with (t/'route.log').open('wb') as f:
        p=subprocess.run(tool+args,cwd=t,stdout=f,stderr=subprocess.STDOUT,timeout=300)
    lines=(t/'route.log').read_text().splitlines()
    assert 'Info: Routing complete.' in lines, 'stress run did not finish routing'
    failure,=[s for s in lines if s.startswith('ERROR: Max frequency') and 'FAIL at 60.00 MHz' in s]
    assert p.returncode!=0 and sum(s.startswith('ERROR:') for s in lines)==1
    fmax,=json.loads((t/'report.json').read_bytes())['fmax'].values()
    assert fmax['constraint']==60 and fmax['achieved']<60
    same=(t/'probe.asc').read_bytes()==(d/'probe.asc').read_bytes()
    result=f'{d.name} 60 MHz separate reroute, exit {p.returncode}, identical ASC to 12 MHz: {same} | {failure}'
    print(result)
    return result
def main():
    if not __debug__ or not sys.dont_write_bytecode:raise SystemExit('python -ISB -u build.py NEW_DIR [options]')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--src',type=Path,default=HERE.parent/'src')
    parser.add_argument('--bin',type=Path)
    parser.add_argument('--wasm',type=Path,help='YoWASP unpacked package directory; otherwise use nextpnr-ice40 on PATH')
    parser.add_argument('--map-only',action='store_true')
    parser.add_argument('--stress',action='store_true',help='also expect both reroutes to fail timing at 60 MHz')
    parser.add_argument('--require-match',action='store_true',help='require identical compact reports and ASC hashes')
    args=parser.parse_args()
    if args.map_only and (args.stress or args.require_match):parser.error('stress and archive comparison require routing')
    cpu()
    if args.bin:os.environ['PATH']=str(args.bin.resolve())+os.pathsep+os.environ['PATH']
    out=args.out.resolve()
    assert not out.is_relative_to(HERE) and not any((p/'READY').exists() for p in out.parents)
    assert shutil.disk_usage(out.parent).free>20*2**30
    out.mkdir()
    for k in ['TEMP','TMPDIR','TMP']:os.environ[k]=str(out)
    for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','RAYON_NUM_THREADS']:os.environ[k]='1'
    lib=Path(shutil.which('yosys')).resolve().parent.parent/'share/yosys/ice40/cells_sim.v'
    assert lib.is_file()
    tool=['node','--single-threaded','--no-warnings',HERE/'wasm.cjs',args.wasm.resolve()] if args.wasm else ['nextpnr-ice40']
    for name in SRC:
        cpu()
        d=out/name;d.mkdir()
        prepare(d,args.src,name,lib)
        if args.map_only:continue
        run(d,tool+ARGS,'route.log',300)
    if not args.map_only:
        from audit import compare
        compare(out)
        if args.stress:
            summary=[stress(out/name,tool) for name in SRC]
            (out/'stress.txt').write_text('\n'.join(summary)+'\n',encoding='ascii')
        if args.require_match:
            for name in SRC:
                f=name+'.json'
                assert json.loads((out/f).read_bytes())==json.loads((HERE/'evidence'/f).read_bytes()),f
            if args.stress:assert summary==(HERE/'evidence/stress.txt').read_text().splitlines()
if __name__=='__main__':main()
