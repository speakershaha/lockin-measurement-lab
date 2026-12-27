"""One offline experiment. No prior capture, expected bus, or external checkout is read."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path
import contextlib, ctypes, gzip, hashlib, os, shutil, subprocess
sys.path.insert(0,str(Path(__file__).resolve().parent))
from integrity import HOME, validate

MODES = (13, 14)
SESSIONS = {'exact': b'EXACT001', 'probe': b'PROBE001', 'extra': b'EXTRA001'}
FLAGS = ['gcc','-std=c11','-O2','-Wall','-Wextra','-Werror']
TOOLS = {}

def setup():
    if not __debug__ or len(sys.argv) != 2 or sys.version_info < (3,10):
        sys.exit('Use Python 3.10+ without -O: python run.py "NEW DIRECTORY"')
    target = Path(sys.argv[1]).resolve()
    if target.is_relative_to(HOME) or target.exists() or any((p/'READY').is_file() for p in target.parents):
        sys.exit('Choose a NEW directory outside the source package and any sealed snapshot.')
    count = validate(all_files=True)
    for tool in ('gcc','iverilog','vvp'):
        path = shutil.which(tool)
        if not path:
            sys.exit('Missing on PATH: '+tool+' (no replay fallback)')
        TOOLS[tool] = str(Path(path).absolute())
    if os.name == 'nt':
        k = ctypes.windll.kernel32
        h = ctypes.c_void_p(-1)
        m = ctypes.c_size_t()
        assert k.GetProcessAffinityMask(h,ctypes.byref(m),ctypes.byref(ctypes.c_size_t()))
        assert k.SetProcessAffinityMask(h,ctypes.c_size_t(m.value & -m.value))
    elif hasattr(os,'sched_getaffinity'):
        os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    target.mkdir()
    os.chdir(target)
    for key in ('TMP','TMPDIR','TEMP'):
        os.environ[key] = str(target)
    for source in (HOME/'src').iterdir():
        if source.suffix != '.gz':
            shutil.copyfile(source,source.name)
    print('Verified source files:',count,'| Python',sys.version.split()[0])
    for cmd,path in TOOLS.items():
        result = subprocess.run([path,'--version' if cmd=='gcc' else '-V'],check=True,
                                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=10)
        print(result.stdout.decode(errors='replace').splitlines()[0])
    return target

def execute(args,log,data=None,status=0):
    p = subprocess.run([TOOLS.get(args[0],args[0]),*args[1:]],input=data,
                       stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=45)
    Path(log).write_bytes(p.stdout)
    if p.returncode != status:
        raise RuntimeError(f'{log}: rc={p.returncode}, expected {status}\n'+
                           p.stdout[-900:].decode(errors='replace'))
    return p.stdout

def inputs():
    from regression import probe
    base = gzip.decompress((HOME/'src/stim.txt.gz').read_bytes())
    assert hashlib.sha256(base).hexdigest()=='cea466c99d759c4e993ad809bb72c7366cfab81d8e0da8aa1b086e4d6be21dad'
    assert len(base.splitlines())==12288 and base.endswith(b'\n')
    edge = [{15:-10473,16:20845,17:-10473},{},{0:32767,16:-32768},{0:-32768}]
    base += b''.join(b'%d %d 0\n'%(m.get(n,0),j==1) for j,m in enumerate(edge) for n in range(1024))
    extra = base.splitlines(keepends=True)
    for j,x in enumerate((511,512,513,512,512,512)):
        block = [b'0 0 0\n']*1024
        block[0] = b'%d 0 0\n'%x
        if j==3: block[1] = b'-32768 1 1\n'
        if j==4: block[1] = b'0 0 1\n'
        extra[j*1024:(j+1)*1024] = block
    return {'original':base,'exact':base,'probe':probe(base),'extra':b''.join(extra)}

def acquire(samples):
    from guard import seal
    rtl = 'tt_um_l1_byte.v source_guard.v handoff.v l1_mmio.v capture.sv'.split()
    captures, proofs = {}, {}
    for core in ('original','exact'):
        execute(['iverilog','-g2012','-s','capture','-o',core+'.vvp',core+'.v',*rtl],core+'.compile')
    for name,data in samples.items():
        Path('slots.txt').write_bytes(data)
        core = 'original' if name=='original' else 'exact'
        lines = execute(['vvp',core+'.vvp'],name+'.log').decode('ascii').splitlines()
        Path('slots.txt').rename(name+'.slots')
        events = [t for t in lines if t.startswith(('BYTE ','COMMIT ','END '))]
        assert len(events)==201 and events[-1]=='END cycles=82158 bytes=192 commits=8 stalled=80'
        print('RTL',name,events[-1])
        if name in SESSIONS:
            digest = seal(events,SESSIONS[name])
            proofs[name] = Path(name+'.proof')
            with proofs[name].open('xb') as f:
                f.write(digest)
            print('SOURCE',name,SESSIONS[name].decode(),digest.hex())
            for bad in [events[1:],events[:-1],events[:24]+events[25:],events[:1]+events]:
                try: seal(bad,SESSIONS[name])
                except ValueError: continue
                raise AssertionError('incomplete/duplicated event accepted')
        bus = [t for t in lines if t.startswith(('R ','W '))]
        assert len(bus)==88
        captures[name] = bus,[t for t in events if t.startswith('BYTE ')]
    assert captures['original']==captures['exact']
    print('12/12 malformed sources rejected. All source proofs fixed before injection.')
    return captures,proofs

def receive(captures):
    from regression import mutations
    for mode in MODES:
        execute(FLAGS+[f'-DMODE={mode}','rx.c','replay.c','-o',f'rx{mode}.exe'],f'rx{mode}.compile')
    cases = {}
    def send(label,name,bus):
        payload = ('\n'.join(bus)+'\n').encode('ascii')
        Path(name+'.bus').write_bytes(payload)
        for mode in MODES:
            rc = 9 if name in ('short','missing_transfer') else 0
            blob = execute([str(Path(f'rx{mode}.exe').resolve())],f'{name}_{mode}.rx',payload,rc)
            if name=='short':
                assert b'bridge mismatch at transaction 87 expected W 4' in blob
            cases[name,mode] = label,blob,rc
    for label,(bus,_) in captures.items():
        send(label,label,bus)
        if label=='exact':
            for name,changed in mutations(bus):
                send(label,name,changed)
        if label=='extra':
            assert bus[20]=='R 16 00100000'
            changed = bus.copy()
            changed[20] = 'R 16 00000000'
            send(label,'erase_gap',changed)
    return cases

def reference(samples,captures,cases):
    from verify import integer_reference,verify,trace,pack,frame,quality,check_angle
    execute(FLAGS+['scalar.c','compare.c','-o','scalar.exe'],'scalar.compile')
    refs,results,decoded = {},{},{}
    for label,data in samples.items():
        refs[label] = execute([str(Path('scalar.exe').resolve())],label+'.reference',data).decode().splitlines()
        rows = list(integer_reference(data))
        assert rows==[tuple(map(int,l.split())) for l in refs[label]]
        wanted = [(n//2+1,pack(r)) for n,r in enumerate(rows)]
        assert trace(*captures[label])==wanted
        decoded[label] = rows
        for mode in MODES:
            lines = cases[label,mode][1].decode().splitlines()
            for n,(tag,raw) in enumerate(wanted):
                symbol,t,*words = lines[n].split()
                assert (symbol,int(t),frame(words))==('F',tag,raw)
                check_angle(rows[n],quality(raw))
            used = sum(13 if mode==13 and (i|q)&15==0 else 14 for i,q,g,c in rows)
            assert len(lines)==17 and lines[-1]==f'Q 0 0 0 {used} {used}'
            print('CLEAN',label,mode,'16/16 frames, bytes written',used)
            if label!='extra':results[label,'clean',mode] = lines
    assert decoded['extra'][3]==(16776704,0,1,0)
    assert [quality(pack(r))[1] for r in decoded['extra'][:6]]==[
        'UNTRUSTED_WEAK','UNCALIBRATED','UNCALIBRATED','WITHHELD','WITHHELD','UNCALIBRATED']
    for name in ('endian','swap','gapbit'):
        for mode in MODES:results['exact',name,mode] = cases[name,mode][1].decode().splitlines()
    # Keep the complete original checks, including the stale-trace challenge.
    verify({k:v for k,v in captures.items() if k!='extra'},results,refs['exact'],samples['exact'],
           refs['probe'],samples['probe'])
    return decoded

def gates(cases,proofs):
    from regression import old_display
    from tests_gate import verify_all
    from verify import quality
    from guard import release
    test = {k:v for k,v in cases.items() if k[0]!='original'}
    old = old_display(test)
    verify_all(test,old,SESSIONS,proofs,quality)
    report = {}
    for mode in MODES:
        for name,side,want in [('exact','exact','VERIFIED'),('probe','probe','VERIFIED'),
                               ('extra','extra','VERIFIED'),('endian','exact','MISMATCH'),
                               ('swap','exact','MISMATCH'),('swap7','exact','MISMATCH'),
                               ('clear_clip','exact','MISMATCH'),('erase_gap','extra','MISMATCH'),
                               ('gapbit','exact','RX_FAULT'),('short','exact','BRIDGE_ERROR'),
                               ('exact','absent','NO_PROOF')]:
            label,blob,rc = cases[name,mode]
            token = SESSIONS[label]
            calls = []
            def observe(raw):
                calls.append(raw)
                return quality(raw)
            status,rows = release(blob,rc,mode,token,side+'.proof',observe)
            ok = want=='VERIFIED'
            assert status==want and len(calls)==(16 if ok else 0)
            assert rows==(old[name,mode] if ok else (('','SUPPRESSED'),)*16)
            cmd = [sys.executable,'-ISB','-X','utf8',str(HOME/'display.py'),token.decode(),
                   str(mode),side+'.proof',f'{name}_{mode}.rx',str(rc)]
            output = execute(cmd,f'display_{name}_{mode}_{side}.txt',status=0 if ok else 2).decode().splitlines()
            assert output==(['VERIFIED']+[f'{j},{a},{q}' for j,(a,q) in enumerate(rows)]
                           if ok else ['SUPPRESSED '+want])
            print('CLI',name,side,mode,status,'phase calls (API)',len(calls))
            if side!='absent':
                if mode==14:assert report[name]==(status,rows)
                report[name] = status,rows
        assert old['extra',mode][5]==(0.,'UNCALIBRATED')
    return report,old

def upstream_control(extra):
    """An unreported substitution before the first observation leaves no trace."""
    from guard import seal
    from verify import trace, integer_reference, pack
    slots = extra.splitlines(keepends=True)
    assert slots[3073].split()==[b'-32768', b'1', b'1']
    slots[3073] = b'0 0 0\n'
    data = b''.join(slots)
    Path('slots.txt').write_bytes(data)
    lines = execute(['vvp','exact.vvp'],'upstream.log').decode('ascii').splitlines()
    Path('slots.txt').rename('upstream.slots')
    events = [x for x in lines if x.startswith(('BYTE ','COMMIT ','END '))]
    assert len(events)==201 and events[-1]=='END cycles=82158 bytes=192 commits=8 stalled=80'
    # Both branches use the same test identity. Only source evidence changes.
    session = SESSIONS['extra']
    digest = seal(events,session)
    assert digest!=Path('extra.proof').read_bytes()
    Path('upstream.proof').write_bytes(digest)
    bus = [x for x in lines if x.startswith(('R ','W '))]
    traffic = ('\n'.join(bus)+'\n').encode('ascii')
    Path('upstream.bus').write_bytes(traffic)
    assert traffic==Path('erase_gap.bus').read_bytes()
    rows = list(integer_reference(data))
    assert rows[3]==rows[5]==(16776704,0,0,0)
    assert trace(bus,[x for x in events if x.startswith('BYTE ')])==[
        (j//2+1,pack(row)) for j,row in enumerate(rows)]
    for mode in MODES:
        rx = f'upstream_{mode}.rx'
        result = execute([str(Path(f'rx{mode}.exe').resolve())],rx,traffic)
        assert result==Path(f'erase_gap_{mode}.rx').read_bytes()
        cmd = [sys.executable,'-ISB','-X','utf8',str(HOME/'display.py'),
               session.decode(),str(mode),'upstream.proof',rx,'0']
        shown = execute(cmd,f'display_upstream_{mode}.txt').decode().splitlines()
        assert len(shown)==17 and shown[0]=='VERIFIED'
        for j in (3,5):
            assert shown[j+1]==f'{j},0.0,UNCALIBRATED'
        print('UPSTREAM',mode,'same bus and receiver bytes, different source proof,',shown[4])

def experiment():
    from page import render
    samples = inputs()
    captures,proofs = acquire(samples)
    cases = receive(captures)
    with Path('regression.log').open('w',encoding='utf8') as log,contextlib.redirect_stdout(log):
        rows = reference(samples,captures,cases)
        report,old = gates(cases,proofs)
    # Only after checking every display, compare new proof bytes to the prior run.
    previous = ('17a32f4943138fb0ffbdc331dada9dc4c9dd39eba45cb146d6d6954c3f0e178a',
                'ff699d0e2faa55ce407bebddf560e6bc1ac01f61944b48a03745d7b98f647266',
                'ba590ec0fb3382ea44ff0a1760888ed707b1fa8b0ffc32101fab35abe8d00d58')
    assert tuple(proofs[k].read_bytes().hex() for k in SESSIONS)==previous
    upstream_control(samples['extra'])
    print('MATCH | 4 RTL runs x 16 frames x 2 C codecs = 128 clean comparisons; C and Python agree')
    print('GATE  | 22 CLI checks + 2 upstream controls; 3072 post-queue bit flips + 64 count faults suppressed')
    print('CLEAN | exact #2 %.6f deg | extra #5 %.1f deg (uncalibrated)'%
          (report['exact'][1][2][0],report['extra'][1][5][0]))
    for name,n in [('erase_gap',3),('swap',4),('endian',2),('clear_clip',4)]:
        print(f'FAULT | {name:10} #{n} | unprotected control {old[name,13][n][0]:.6f} deg'
              f' | protected: SUPPRESSED {report[name][0]}')
    print('LIMIT | Equal payload swaps, trusted bundle replay and unflagged overload can pass.')
    Path('demo.html').write_text(render(report,old,rows,captures),encoding='utf8',newline='\n')
    print('PASS  | Offline RTL + file bridge. Open demo.html in the output directory.')

if __name__=='__main__':
    if sys.argv[1:2] == ['--review']:
        if len(sys.argv) != 3:
            sys.exit('Use python run.py --review NEW_DIRECTORY')
        from review import review
        review(Path(sys.argv[2]).resolve())
    else:
        extended = sys.argv[1:2] == ['--extended']
        if len(sys.argv) > 1 and sys.argv[1].startswith('--') and not extended:
            sys.exit('Use python run.py [--review | --extended] NEW_DIRECTORY')
        if extended:
            sys.argv.pop(1)
        setup()
        experiment()
        if extended:
            from bridge import synthetic_batch
            from review import review
            synthetic_batch(execute, MODES)
            review(Path.cwd()/'board-control')
            print('EXTENDED PASS | synthetic slot bridge and independent checks')
