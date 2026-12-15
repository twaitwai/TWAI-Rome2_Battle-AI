"""twai_w1_check.py - checks Welle 1 + UNK1 + KU1 shadow (13.12.2026) against a v0.1.7 checkout: every test that touches a changed module
runs (1) as it is (all new switches on), (2) with every 13.12. switch off, (3) in the v0.1.7 checkout (--base).
Rule: (2) must equal (3) line for line (switches off = v0.1.7). (1) may differ; every difference is listed.

  python twai_dev\\tools\\twai_w1_check.py --base C:\\path\\to\\v017_checkout [--out twai_dev\\docs\\w1_check.txt]
  (without --base only (1) and (2) run)

A v0.1.7 checkout: git worktree add ..\\twai_v017 v0.1.7  (in the repository folder)."""
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
MODULES = ("twai_giveup", "twai_verdict", "twai_underfire", "twai_defwait", "twai_engineposture", "twai_genfire",
           "twai_vilattr", "twai_cmdbig", "hopeless", "twai_forecast", "twai_cavhold", "twai_judge", "twai_diag",
           "twai_general2", "role_of", "UnitDB")
OFF = {"twai_giveup": {"GU2_LOSS_ON": False, "GU2_CONTACT_ON": False},
       "twai_vilattr": {"VIL4D_PR_ON": False, "VIL4D_WD_ON": True},
       "twai_underfire": {"UF1_LOSS_ON": False, "ATR1_ON": False},
       "twai_engineposture": {"PS3_ON": False},
       "twai_genfire": {"GE1_FIRE_V2_ON": False},
       "twai_tactics": {"UNK1_ON": False},
       "twai_cavhold": {"CH1_ATR1_ON": False},
       "twai_judge": {"KU1_MODE": "off"},
       # W0.1 to W2.3 (14.12.): the later switches of the same handover
       "twai_diag": {"DIAG_SUMMARY_ON": False},
       "twai_village": {"VIL4D_PREP_ON": False},
       "twai_caution": {"CAU1_ON": False}}
OFF["twai_tactics"]["UNK1_SPEAR_ON"] = False
MODULES = MODULES + ("twai_village", "twai_pikes", "twai_spearguard", "twai_pikewall", "twai_genrescue2", "twai_citywall2",
                     "twai_mcover", "twai_cavsweep", "twai_cmdcav", "twai_cmdbait", "twai_gangup", "twai_sally",
                     "twai_alone", "twai_seek", "twai_spearsongen", "twai_propose", "twai_arb5b", "twai_arbiter",
                     "twai_commit", "twai_caution", "is_spear")
RUNNER = r"""
import os, runpy, sys, importlib
test = os.path.abspath(sys.argv[1]); d = os.path.dirname(test)
sys.path.insert(0, d); os.chdir(d)
import _twaipath  # noqa
for mod, vals in %r.items():
    m = importlib.import_module(mod)
    for k, v in vals.items():
        setattr(m, k, v)
sys.argv = [test]
runpy.run_path(test, run_name="__main__")
"""


def tests(root):
    d = os.path.join(root, "twai_dev", "tests")
    out = []
    for f in sorted(os.listdir(d)):
        if f.startswith("test_") and f.endswith(".py") and f != "test_twai_w1_1312.py":
            try:
                s = open(os.path.join(d, f), encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            if any(m in s for m in MODULES):
                out.append(f)
    return out


def _norm(text, roots):
    """Path differences between the checkouts are no difference."""
    for r in roots:
        if r:
            text = text.replace(os.path.abspath(r), "<root>").replace(os.path.abspath(r).replace("\\", "/"), "<root>")
    return text


def last(cmd, cwd):
    env = dict(os.environ, PYTHONHASHSEED="0")
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=300, env=env)
        lines = [x for x in (p.stdout + p.stderr).splitlines() if x.strip()]
        return re.sub(r"\s+", " ", lines[-1])[:120] if lines else "(no output)"
    except subprocess.TimeoutExpired:
        return "(timeout)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", help="v0.1.7 checkout (repository root)")
    ap.add_argument("--out", default=os.path.join(ROOT, "twai_dev", "docs", "w1_check.txt"))
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1), help="parallel test runs")
    a = ap.parse_args()
    if a.base:
        a.base = os.path.abspath(a.base)   # the base tests run with their own folder as cwd: a relative path breaks
    tdir = os.path.join(ROOT, "twai_dev", "tests")
    runner = RUNNER % (OFF,)
    rows, bad, changed = [], [], []
    names = tests(ROOT)

    roots = (ROOT, a.base)

    def one(t):
        on = _norm(last([sys.executable, os.path.join(tdir, t)], tdir), roots)
        off = _norm(last([sys.executable, "-c", runner, os.path.join(tdir, t)], tdir), roots)
        base = None
        if a.base:
            bdir = os.path.join(a.base, "twai_dev", "tests")
            base = _norm(last([sys.executable, os.path.join(bdir, t)], bdir), roots) \
                if os.path.isfile(os.path.join(bdir, t)) else "(not in base)"
        return t, base, off, on

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        for i, (t, base, off, on) in enumerate(ex.map(one, names), 1):
            if a.base and base != off:
                bad.append(t)
            if a.base and base != on:
                changed.append(t)
            rows.append((t, base, off, on))
            print("%3d/%d %s" % (i, len(names), t), flush=True)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write("test | v0.1.7 | switches off | switches on\n")
        for t, b, off, on in rows:
            f.write("%s | %s | %s | %s\n" % (t, b if b is not None else "-", off, on))
    print("written: %s" % a.out)
    if a.base:
        print("switches off == v0.1.7: %s" % ("YES" if not bad else "NO: " + ", ".join(bad)))
        print("changed with switches on: %s" % (", ".join(changed) or "none"))
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
