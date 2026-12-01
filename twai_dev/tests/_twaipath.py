"""_twaipath.py - makes the tests self-locating. Each test starts with `import _twaipath`: that puts twai_mod\\code
(runtime code), this tests folder and twai_dev\\tools on sys.path, so `python twai_dev\\tests\\test_twai_<id>.py`
works from any folder without PYTHONPATH.
TESTS = this folder (testdata\\ and testtools\\ are inside), MOD_CODE = twai_mod\\code, ALT = folder with the old code
versions that some tests compare against (first one that exists)."""
import os
import sys

TESTS = os.path.dirname(os.path.abspath(__file__))
DEV = os.path.dirname(TESTS)
TWAI = os.path.dirname(DEV)
MOD_CODE = os.path.join(TWAI, "twai_mod", "code")
TOOLS = os.path.join(DEV, "tools")
for _p in (TOOLS, TESTS, MOD_CODE):   # MOD_CODE ends up first
    if _p in sys.path:
        sys.path.remove(_p)
    sys.path.insert(0, _p)

_ALTS = (os.path.join(DEV, "archive", "code_alt"), os.path.join(TWAI, "TWAI_Stand_2026-11-09", "code", "alt"))
ALT = next((a for a in _ALTS if os.path.isdir(a)), _ALTS[0])
