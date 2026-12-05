"""Entry point for ``python -m naniksa``."""
from __future__ import annotations

import sys

from naniksa.app import main

if __name__ == "__main__":
    sys.exit(main())
