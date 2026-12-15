"""order_golden.py - golden order recorder and differ (SYSMAP cleanup proof).

Records every order the AI gives in the simulated battles (Executor.step result, Tactician.step result and the
final write_orders lines) into one JSONL file per target, without touching game code: a generated sitecustomize.py
patches twai_exec and twai_tactics when they are imported (switch env TWAI_GOLDEN_OUT, inherited by child processes).

  python twai_dev\\tools\\order_golden.py record <label> [--only name,name] [--jobs 4]
      runs the targets (SceneSim/run_sim tests, kf1 replay, spieltest3, z23, z24, tactics, vilsim new/old/mass),
      each in its own process with PYTHONHASHSEED=0, writes twai_dev\\golden\\<label>\\<target>.jsonl + .meta.json
  python twai_dev\\tools\\order_golden.py diff <labelA> <labelB>
      compares target by target, prints the first 10 differences per target, last line "GOLDEN DIFF: <n>", exit code n

Stop rule: a cleanup step is kept only if GOLDEN DIFF is 0.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TESTS = os.path.join(ROOT, "twai_dev", "tests")
GOLDEN = os.path.join(ROOT, "twai_dev", "golden")
ROUND = 3

# targets excluded from the default set: name -> reason (filled when a target cannot be made deterministic)
EXCLUDED = {}

SITECUSTOMIZE = r'''
import functools, importlib.abc, importlib.machinery, json, os, sys, time
_OUT = os.environ.get("TWAI_GOLDEN_OUT")
if _OUT:
    _FH = None
    _N = [0]
    _ADDR = None

    def _canon(v):
        if isinstance(v, bool) or v is None or isinstance(v, (int, str)):
            return v
        if isinstance(v, float):
            r = round(v, 3)
            return 0.0 if r == 0 else r
        if isinstance(v, dict):
            return {str(k): _canon(v[k]) for k in sorted(v, key=lambda k: str(k))}
        if isinstance(v, (list, tuple)):
            return [_canon(x) for x in v]
        if isinstance(v, (set, frozenset)):
            return sorted((_canon(x) for x in v), key=lambda x: json.dumps(x, sort_keys=True, default=repr))
        import re
        return re.sub(r" at 0x[0-9a-fA-F]+", "", repr(v))

    def _emit(src, tick, data):
        global _FH
        if _FH is None:
            _FH = open(_OUT + "." + str(os.getpid()) + ".part", "w", encoding="utf-8", newline="\n")
            _FH.write(json.dumps({"start_ns": time.time_ns()}) + "\n")
        _N[0] += 1
        _FH.write(json.dumps({"n": _N[0], "tick": tick, "src": src, "data": _canon(data)}, sort_keys=True,
                             ensure_ascii=True) + "\n")
        _FH.flush()

    def _tick(st):
        try:
            return st.get("tick")
        except Exception:
            return None

    def _patch(mod):
        name = mod.__name__
        if name == "twai_exec":
            C = mod.Executor
            o = C.step
            @functools.wraps(o)
            def step(self, st, *a, **k):
                r = o(self, st, *a, **k)
                _emit("executor", _tick(st), r)
                return r
            C.step = step
            ow = mod.write_orders
            @functools.wraps(ow)
            def write_orders(path, seq, lines):
                _emit("write", None, {"seq": seq, "lines": list(lines)})
                return ow(path, seq, lines)
            mod.write_orders = write_orders
        elif name == "twai_tactics":
            C = mod.Tactician
            o = C.step
            @functools.wraps(o)
            def step(self, st, *a, **k):
                r = o(self, st, *a, **k)
                _emit("tactician", _tick(st), r)
                return r
            C.step = step

    class _Loader(importlib.abc.Loader):
        def __init__(self, inner):
            self.inner = inner
        def create_module(self, spec):
            return self.inner.create_module(spec)
        def exec_module(self, module):
            self.inner.exec_module(module)
            _patch(module)

    class _Finder(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path, target=None):
            if fullname not in ("twai_exec", "twai_tactics"):
                return None
            for f in sys.meta_path:
                if f is self or not hasattr(f, "find_spec"):
                    continue
                spec = f.find_spec(fullname, path, target)
                if spec is not None and spec.loader is not None:
                    spec.loader = _Loader(spec.loader)
                    return spec
            return None

    sys.meta_path.insert(0, _Finder())
'''


# ---------------------------------------------------------------- targets

def targets():
    t = {}
    for f in sorted(glob.glob(os.path.join(TESTS, "test_twai_*.py"))):
        base = os.path.basename(f)
        name = base[len("test_twai_"):-3]
        txt = open(f, encoding="utf-8", errors="replace").read()
        keep = name in ("kf1_replay", "spieltest3", "z23", "z24", "tactics", "seaport", "scv1_rh") or "SceneSim" in txt or "run_sim" in txt
        if name == "order_golden" or not keep:
            continue
        t[name] = {"cmd": [sys.executable, os.path.join("twai_dev", "tests", base)]}
    for run in ("new", "old", "mass"):
        t["vilsim_" + run] = {"cmd": [sys.executable, os.path.join("twai_dev", "tools", "twai_vilsim_bene.py"),
                                      "--runs", run, "--out", "@OUT@"]}
    return t


def run_target(name, spec, outdir, tmp, site):
    base = os.path.join(tmp, name)
    env = dict(os.environ, PYTHONHASHSEED="0", TWAI_GOLDEN_OUT=base)
    env["PYTHONPATH"] = site + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    wd = os.path.join(outdir, name + "_out")
    cmd = [c.replace("@OUT@", wd) for c in spec["cmd"]]
    t0 = time.time()
    with open(os.path.join(tmp, name + ".log"), "w", encoding="utf-8", errors="replace") as lg:
        p = subprocess.run(cmd, cwd=ROOT, env=env, stdout=lg, stderr=subprocess.STDOUT)
    secs = time.time() - t0
    parts = []
    for pf in glob.glob(base + ".*.part"):
        with open(pf, encoding="utf-8") as f:
            lines = f.read().splitlines()
        if lines:
            parts.append((json.loads(lines[0])["start_ns"], pf, lines[1:]))
    parts.sort(key=lambda x: (x[0], x[1]))   # process start order, never the pid value
    n = 0
    with open(os.path.join(outdir, name + ".jsonl"), "w", encoding="utf-8", newline="\n") as out:
        for pi, (_, _, lines) in enumerate(parts):
            for ln in lines:
                r = json.loads(ln)
                n += 1
                rec = {"target": name, "n": n, "proc": pi, "tick": r["tick"], "src": r["src"], "data": r["data"]}
                out.write(json.dumps(rec, sort_keys=True, ensure_ascii=True) + "\n")
    meta = {"target": name, "exit_code": p.returncode, "records": n, "seconds": round(secs, 1)}
    json.dump(meta, open(os.path.join(outdir, name + ".meta.json"), "w"), indent=1)
    shutil.rmtree(wd, ignore_errors=True)
    shutil.copy(os.path.join(tmp, name + ".log"), os.path.join(outdir, name + ".log"))
    return meta


def record(label, only, jobs):
    allt = targets()
    names = [n for n in allt if n not in EXCLUDED]
    if only:
        want = [x.strip() for x in only.split(",") if x.strip()]
        bad = [w for w in want if w not in allt]
        if bad:
            print("unknown targets: %s" % ", ".join(bad))
            return 2
        names = want
    outdir = os.path.join(GOLDEN, label)
    if os.path.isdir(outdir):
        shutil.rmtree(outdir)
    os.makedirs(outdir)
    tmp = tempfile.mkdtemp(prefix="twai_golden_")
    site = os.path.join(tmp, "site")
    os.makedirs(site)
    open(os.path.join(site, "sitecustomize.py"), "w", encoding="utf-8").write(SITECUSTOMIZE)
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=max(1, min(jobs, 4))) as ex:
        metas = list(ex.map(lambda n: run_target(n, allt[n], outdir, tmp, site), names))
    shutil.rmtree(tmp, ignore_errors=True)
    for m in metas:
        print("%-28s exit %s  records %6d  %6.1fs" % (m["target"], m["exit_code"], m["records"], m["seconds"]))
    for k, why in EXCLUDED.items():
        print("EXCLUDED %s: %s" % (k, why))
    print("targets %d, records %d, total %.0fs" % (len(metas), sum(m["records"] for m in metas), time.time() - t0))
    return 0


# ---------------------------------------------------------------- diff

def load(path):
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f.read().splitlines() if x.strip()]


def _dict_diffs(a, b):
    out = []
    for k in sorted(set(a) | set(b)):
        if a.get(k, "<missing>") != b.get(k, "<missing>"):
            out.append((k, a.get(k, "<missing>"), b.get(k, "<missing>")))
    return out


def diff_records(ra, rb):
    """List of (n, tick, src, unit, A, B) differences between two record lists."""
    d = []
    for i in range(max(len(ra), len(rb))):
        a = ra[i] if i < len(ra) else None
        b = rb[i] if i < len(rb) else None
        if a is None or b is None:
            r = a or b
            d.append((r["n"], r["tick"], r["src"], "-", "<missing>" if a is None else "present",
                      "<missing>" if b is None else "present"))
            continue
        ka = (a["tick"], a["src"], a["data"])
        if ka == (b["tick"], b["src"], b["data"]):
            continue
        if (a["tick"], a["src"]) != (b["tick"], b["src"]):
            d.append((a["n"], a["tick"], a["src"], "-", "tick/src %s/%s" % (a["tick"], a["src"]),
                      "tick/src %s/%s" % (b["tick"], b["src"])))
        elif isinstance(a["data"], dict) and isinstance(b["data"], dict):
            for k, x, y in _dict_diffs(a["data"], b["data"]):
                d.append((a["n"], a["tick"], a["src"], k, x, y))
        else:
            d.append((a["n"], a["tick"], a["src"], "-", a["data"], b["data"]))
    return d


def diff(la, lb, out=print):
    da, db = os.path.join(GOLDEN, la), os.path.join(GOLDEN, lb)
    names = sorted({os.path.basename(p)[:-6] for d in (da, db) for p in glob.glob(os.path.join(d, "*.jsonl"))})
    bad = 0
    for n in names:
        ra, rb = load(os.path.join(da, n + ".jsonl")), load(os.path.join(db, n + ".jsonl"))
        if ra is None or rb is None:
            out("%s: target missing in %s" % (n, la if ra is None else lb))
            bad += 1
            continue
        d = diff_records(ra, rb)
        if len(ra) != len(rb):
            out("%s: record count %d vs %d" % (n, len(ra), len(rb)))
            if not d:
                d = [(0, None, "-", "-", len(ra), len(rb))]
        if d:
            bad += 1
            out("%s: %d differences" % (n, len(d)))
            for x in d[:10]:
                out("  call %s tick %s src %s unit %s  A=%s  B=%s" % tuple(
                    (str(v)[:160] if i >= 4 else v) for i, v in enumerate(x)))
    out("GOLDEN DIFF: %d" % bad)
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("label")
    r.add_argument("--only")
    r.add_argument("--jobs", type=int, default=4)
    d = sub.add_parser("diff")
    d.add_argument("a")
    d.add_argument("b")
    a = ap.parse_args(argv)
    if a.cmd == "record":
        return record(a.label, a.only, a.jobs)
    return diff(a.a, a.b)


if __name__ == "__main__":
    sys.exit(main())
