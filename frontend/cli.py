"""
Console-script entry point for `boardroom` (see pyproject.toml).

Kept separate from app.py: app.py's top-level code IS the live Streamlit
script, executed by Streamlit's own script runner. Importing app.py here to
reach a main() function would run the entire UI as a side effect of import
— before main() ever got a chance to hand control to Streamlit properly.
"""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    from streamlit.web import cli as stcli

    app_path = Path(__file__).resolve().parent / "app.py"
    # Forward whatever the caller passed to `boardroom` (e.g. --server.port)
    # instead of discarding it — sys.argv[1:] is everything after "boardroom".
    sys.argv = ["streamlit", "run", str(app_path), *sys.argv[1:]]
    sys.exit(stcli.main())


if __name__ == "__main__":
    main()
