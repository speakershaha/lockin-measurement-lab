"""Guarded receiver only. No oracle, raw capture, test selector, or unprotected display."""

from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))

def main():
    if len(sys.argv)!=6:
        sys.exit('display.py SESSION MODE TRUSTED_PROOF RX_LOG RX_RETURN_CODE')
    _,token,codec,proof,rx,status=sys.argv
    from integrity import validate
    validate()
    from guard import release
    from verify import quality
    reason,rows=release(Path(rx).read_bytes(),int(status),int(codec),token.encode('ascii'),proof,quality)
    if reason!='VERIFIED':
        print('SUPPRESSED',reason)
        return 2
    print('VERIFIED')
    for index,(angle,q) in enumerate(rows):
        print(f'{index},{angle},{q}')
    return 0

if __name__=='__main__':
    try:
        result=main()
    except (ValueError,OSError,ImportError):
        print('SUPPRESSED INPUT_ERROR')
        result=2
    sys.exit(result)
