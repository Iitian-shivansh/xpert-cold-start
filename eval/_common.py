"""Shared helpers for the eval scripts. Stdlib only, Python 3.9+.

All derived files go under data/keys/ and data/reports/ (both gitignored via data/).
Nothing is ever written inside an input folder such as data/dev/.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEYS_DIR = ROOT / "data" / "keys"
REPORTS_DIR = ROOT / "data" / "reports"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import check  # noqa: E402  -- the official checker; scoring logic is never copied


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def safe_write_json(obj, path, input_dir):
    """Write JSON, refusing any path inside the input folder (e.g. data/dev/)."""
    path = Path(path).resolve()
    inp = Path(input_dir).resolve()
    if path == inp or inp in path.parents:
        raise SystemExit("refusing to write %s: it is inside the input folder %s" % (path, inp))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def safe_write_text(text, path, input_dir):
    path = Path(path).resolve()
    inp = Path(input_dir).resolve()
    if path == inp or inp in path.parents:
        raise SystemExit("refusing to write %s: it is inside the input folder %s" % (path, inp))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path
