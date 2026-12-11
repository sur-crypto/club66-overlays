"""The portal package lives in platform/sync; make it importable whichever test module is collected first."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
