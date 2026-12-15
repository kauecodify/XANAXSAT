import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]

for rel in [
    "services/xanaxsat-track",
    "services/xanaxsat-alert",
    "services/xanaxsat-catalog",
    "services/xanaxsat-fusion",
    "services/xanaxsat-audit",
]:
    path = str(BASE / rel)
    if path not in sys.path:
        sys.path.insert(0, path)
