"""Accidental-change check. The offline manifest is not an authenticity guarantee."""
from pathlib import Path
import hashlib

HOME = Path(__file__).resolve().parent

def sources():
    patterns = ('*.py', 'src/*', 'formal/*', 'pnr/**/*', 'overload/**/*',
                'carrier/**/*', 'figures/**/*', '*.md', 'demo.html', '.gitattributes', '.gitignore')
    return {f.relative_to(HOME).as_posix() for pattern in patterns
            for f in HOME.glob(pattern) if f.is_file()
            and '__pycache__' not in f.parts and f.suffix not in ('.pyc','.pyo')}

def checksum(name):
    data = (HOME/name).read_bytes()
    if not name.endswith('.gz'):
        data = data.replace(b'\r\n',b'\n')
    return hashlib.sha256(data).hexdigest()

def validate(all_files=False):
    entries = {}
    for line in (HOME/'SOURCES.sha256').read_text('ascii').splitlines():
        digest, name = line.split(None, 1)
        if name in entries or '..' in name or ':' in name or name.startswith(('/', '\\')):
            raise ValueError('invalid manifest')
        entries[name] = digest
    names = {'guard.py','display.py','verify.py','baseline.py','integrity.py'}
    if all_files:
        found = sources()
        if found != set(entries):
            raise ValueError('source inventory mismatch: '+str(sorted(found ^ set(entries))))
        names |= found
    for name in sorted(names):
        if checksum(name) != entries.get(name):
            raise ValueError('source mismatch: '+name)
    return len(names)

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--refresh']:
        manifest=''.join(f'{checksum(n)}  {n}\n' for n in sorted(sources()))
        (HOME/'SOURCES.sha256').write_text(manifest,encoding='ascii',newline='\n')
    elif sys.argv[1:]:
        sys.exit('python integrity.py [--refresh]')
    print('Verified source files:',validate(all_files=True))
