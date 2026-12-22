"""Allow ``python -m cruzdiag``."""

import sys

from cruzdiag.app import main

if __name__ == "__main__":
    sys.exit(main())
