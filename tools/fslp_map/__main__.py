"""Run with `python tools/fslp_map` from a checkout, or `python -m fslp_map` once installed."""
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fslp_map import main  # noqa: E402

sys.exit(main())
