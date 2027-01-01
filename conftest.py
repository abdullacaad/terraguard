import sys
from pathlib import Path

ROOT = Path(__file__).parent
for p in (ROOT, ROOT / "services" / "api", ROOT / "services" / "worker"):
    sys.path.insert(0, str(p))
