"""Make `import app...` work when pytest runs from the backend/ folder."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
