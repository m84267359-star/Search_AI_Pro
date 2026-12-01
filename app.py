"""Search AI Pro application entry point."""
import sys
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

if __name__ == "__main__":
    runpy.run_module("backend.app", run_name="__main__")
else:
    from backend import app as application
    sys.modules[__name__] = application
