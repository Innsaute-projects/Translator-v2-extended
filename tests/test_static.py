"""pyflakes must be clean on the package and the entry point (the original main.py was).
Catches names lost or left behind when code moves between modules."""
import io
from pathlib import Path

from pyflakes.api import checkPath
from pyflakes.reporter import Reporter

ROOT = Path(__file__).resolve().parent.parent
SKIP = {"translatebot/_legacy.py"}  # temporary kickoff module; task 4 deletes it


def test_pyflakes_clean():
    out = io.StringIO()
    reporter = Reporter(out, out)
    files = [ROOT / "main.py"] + sorted(ROOT.glob("translatebot/**/*.py"))
    for path in files:
        if path.relative_to(ROOT).as_posix() not in SKIP:
            checkPath(str(path), reporter)
    assert out.getvalue() == "", out.getvalue()
