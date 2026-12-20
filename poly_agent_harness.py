"""Source checkout launcher for python -m poly_agent_harness before installation."""
from pathlib import Path
import sys

__path__ = [str(Path(__file__).resolve().parent / "src" / "poly_agent_harness")]
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__path__[0]).parent))
    from poly_agent_harness.cli import main

    raise SystemExit(main())
