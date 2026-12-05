"""Test runner: `python3 -m tests` (add --update-golden to regenerate goldens)."""

import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def main(argv):
    if "--update-golden" in argv:
        os.environ["WXB_UPDATE_GOLDEN"] = "1"
        argv = [a for a in argv if a != "--update-golden"]
    unknown = [a for a in argv if a.startswith("-")]
    if unknown:
        raise SystemExit("unknown flag: %s" % ", ".join(unknown))
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    suite = unittest.TestLoader().discover(str(HERE), pattern="test_*.py",
                                           top_level_dir=str(ROOT))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main(sys.argv[1:])