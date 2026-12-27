"""Read the two sets of route reports, check the board, rerun the analog experiment."""
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrity import HOME, validate


def review(out):
    if not __debug__ or sys.version_info < (3,10):
        sys.exit('Use Python 3.10+ without optimization')
    print('Verified source files:', validate(all_files=True), flush=True)
    from bridge import model_check
    model_check()

    def check(script, *args):
        print('\n--', script, flush=True)
        subprocess.run([sys.executable, '-ISB', '-X', 'utf8', str(HOME/script), *args],
                       check=True, cwd=HOME)

    check('carrier/replay.py')
    check('carrier/negative.py', str(out))
    check('pnr/audit.py')
    check('pnr/soft/run.py')
    check('overload/check.py')
    check('figures.py')
    print('REVIEW PASS | New model computation. Saved layout and board reports only.')


if __name__ == '__main__':
    review(Path(sys.argv[1]).resolve())
