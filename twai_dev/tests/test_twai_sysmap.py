import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
"""test_twai_sysmap.py - SYSMAP: the code-map generator twai_dev/tools/make_sysmap.py. Runs the generator twice, then
recounts the code independently with ast and checks the outputs in twai_dev/docs/sysmap/gen. Read only: the runtime
code is not touched. Start: python twai_dev\\tests\\test_twai_sysmap.py"""
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import make_sysmap as MS

ROOT = MS.ROOT
CODE = MS.CODE
GEN = MS.OUT
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def load_map():
    with open(GEN / "sysmap.json", encoding="utf-8") as fh:
        return json.load(fh)


def body_without_generated(path):
    lines = Path(path).read_text(encoding="utf-8").split("\n")
    return [l for l in lines if not l.startswith('"generated"')]


# 1 + 2: run the generator twice as a separate process, with different hash seeds (determinism)
SCRIPT = str(MS.ROOT / "twai_dev" / "tools" / "make_sysmap.py")
err = None
try:
    outs = []
    for seed in ("1", "2"):
        env = dict(os.environ, PYTHONHASHSEED=seed)
        r = subprocess.run([sys.executable, SCRIPT], cwd=str(ROOT), env=env, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(r.stderr[-400:])
        outs.append((body_without_generated(GEN / "sysmap.json"), body_without_generated(GEN / "dup_candidates.json"),
                     (GEN / "STATS.md").read_text(encoding="utf-8")))
    first_map, first_dup, first_stats = outs[0]
    second_map, second_dup, second_stats = outs[1]
except Exception as e:  # noqa: BLE001
    err = e
    first_map = second_map = first_dup = second_dup = first_stats = second_stats = []
check("A1 generator runs twice as a process without error and writes the three output files", err is None and all((GEN / n).is_file() for n in ("sysmap.json", "dup_candidates.json", "STATS.md")), err)
check("A2 two runs (hash seeds 1 and 2) give identical sysmap.json, dup_candidates.json and STATS.md (apart from generated)",
      first_map == second_map and first_dup == second_dup and first_stats == second_stats and len(first_map) > 1000)

M = load_map()
N, E = M["nodes"], M["edges"]
check("B1 map has generated, git, nodes, edges", all(k in M for k in ("generated", "git", "nodes", "edges")) and len(N) > 5000 and len(E) > 20000)

# independent recount of functions and modules
fn_sites = set()
mod_files = []
sw_expected = set()
for p in sorted(CODE.glob("*.py")):
    rel = p.resolve().relative_to(ROOT).as_posix()
    mod_files.append((p.stem, rel))
    tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            fn_sites.add((rel, node.lineno))
    for st in tree.body:
        if isinstance(st, ast.Assign):
            for t in st.targets:
                if isinstance(t, ast.Name) and re.match(r"^[A-Z0-9_]+_ON$", t.id):
                    sw_expected.add("sw:%s.%s" % (p.stem, t.id))
        elif isinstance(st, ast.AnnAssign) and isinstance(st.target, ast.Name) and re.match(r"^[A-Z0-9_]+_ON$", st.target.id):
            sw_expected.add("sw:%s.%s" % (p.stem, st.target.id))
map_fn_sites = {(n["file"], n["line"]) for n in N.values() if n["kind"] == "fn"}
missing = sorted(fn_sites - map_fn_sites)
check("C1 every FunctionDef (incl. methods, nested) has a fn node with matching file:line, same count", not missing and len([1 for n in N.values() if n["kind"] == "fn"]) == len(fn_sites), missing[:5])
check("C2 every module has a mod node with the right file", all(("mod:" + m) in N and N["mod:" + m]["file"] == r for m, r in mod_files))
miss_sw = sorted(x for x in sw_expected if x not in N)
check("C3 every module-level _ON constant has a sw node", not miss_sw and len(sw_expected) > 200, miss_sw[:5])

# areas
no_area = sorted(k for k, n in N.items() if n["kind"] != "area" and not n.get("area"))
in_area_src = {e["src"] for e in E if e["kind"] == "in_area"}
check("D1 every node has an area field and an in_area edge", not no_area and all(k in in_area_src for k, n in N.items() if n["kind"] != "area"), no_area[:5])
guess = [k for k, n in N.items() if n.get("area_guess")]
check("D2 only fixed areas used; guessed assignments are marked and fewer than half the nodes",
      all(n["area"] in MS.AREAS for n in N.values() if n.get("area")) and all(a in MS.AREAS for n in N.values() for a in n.get("areas2", []))
      and 0 <= len(guess) < len(N) / 2, len(guess))

# hooks
hooks = sorted((n for n in N.values() if n["kind"] == "hook" and n["host"] == "fn:twai_tactics.Tactician.step"),
               key=lambda n: n["order"])
lines = [h["line"] for h in hooks]
check("E1 Tactician.step hooks are in increasing line order with order 1..n",
      len(hooks) > 50 and lines == sorted(lines) and [h["order"] for h in hooks] == list(range(1, len(hooks) + 1)), len(hooks))
zones = {h["zone"] for h in hooks}
check("E2 zones all, city and field all occur in Tactician.step", {"all", "city", "field"} <= zones, zones)
hosts = {n["host"] for n in N.values() if n["kind"] == "hook"}
check("E3 all four host functions have hooks; guard switches exist as sw nodes", len(hosts) == 4 and
      any(h["guards"] for h in hooks) and all(g in N for n in N.values() if n["kind"] == "hook" for g in n["guards"]), hosts)

# paths
bad = []
needles = [str(ROOT), str(ROOT).replace("\\", "/"), "Users", "C:\\", "C:/"]
for f in ("sysmap.json", "dup_candidates.json", "STATS.md"):
    text = (GEN / f).read_text(encoding="utf-8")
    for nd in needles:
        if nd in text:
            bad.append((f, nd))
check("F1 no absolute path or Users substring in any output file", not bad, bad)

# docks
docks = [k for k in ("dock:G-CUST2", "dock:SETTLE-HINTS", "dock:PSILOI-GENRES")]
check("G1 three dock nodes: placeholder true, evidence, dock_at edges", all(k in N and N[k].get("placeholder") is True and N[k]["evidence"]
      and any(e["src"] == k and e["kind"] == "dock_at" for e in E) for k in docks))

# dups
D = json.loads((GEN / "dup_candidates.json").read_text(encoding="utf-8"))
cats = ("exact", "near", "same_name", "same_const", "multi_writer_attr", "multi_task_writer")
check("H1 dup_candidates.json has the 6 categories, each non-empty", all(c in D and len(D[c]) > 0 for c in cats), [c for c in cats if not D.get(c)])
check("H2 near pairs sorted, >= 0.55, with file:line evidence; exact groups have >= 2 members with evidence",
      all(D["near"][i]["score"] >= D["near"][i + 1]["score"] for i in range(len(D["near"]) - 1))
      and all(x["score"] >= 0.55 and x["a"].get("file") and x["a"].get("line") and x["b"].get("file") for x in D["near"])
      and all(len(x["members"]) >= 2 and all(m.get("file") and m.get("line") for m in x["members"]) for x in D["exact"]))

# edges
bad_dst = [e for e in E if not e["dst"].startswith("?") and e["dst"] not in N]
bad_src = [e for e in E if e["src"] not in N]
check("I1 every edge src exists and every dst exists (except ?unresolved)", not bad_dst and not bad_src, (bad_dst[:2], bad_src[:2]))
kinds = {e["kind"] for e in E}
need = {"defines", "calls", "imports", "guarded_by", "reads_attr", "writes_attr", "reads_st", "reads_ukey", "logs",
        "emits_task", "hook_at", "tested_by", "belongs_pkg", "fixed_by", "in_area"}
check("I2 all required edge kinds occur", need <= kinds, need - kinds)
unres = sum(1 for e in E if e["kind"] == "calls" and e["dst"].startswith("?"))
tot = sum(1 for e in E if e["kind"] == "calls")
check("I3 unresolved call share is below 25 percent", tot > 10000 and unres / tot < 0.25, (unres, tot))

# other node kinds
tests_n = len(list(MS.TESTS.glob("test_*.py")))
check("J1 lua, prompt and test nodes match the files on disk",
      sum(1 for n in N.values() if n["kind"] == "luafile") == len(list(CODE.glob("*.lua")))
      and sum(1 for n in N.values() if n["kind"] == "prompt") == len(list(CODE.glob("*.md")))
      and sum(1 for n in N.values() if n["kind"] == "test") == tests_n)
check("J2 task nodes move, attack, halt, release; st, ukey, attr, log, sw, const, pkg, fix nodes exist",
      all(("task:" + t) in N for t in ("move", "attack", "halt", "release"))
      and all(sum(1 for n in N.values() if n["kind"] == k) > 20 for k in ("st", "ukey", "attr", "log", "sw", "const", "pkg", "fix")))
check("J3 test_twai_z24 is linked to twai_artillery (imports and tested_by)",
      any(e["src"] == "test:test_twai_z24.py" and e["dst"] == "mod:twai_artillery" and e["kind"] == "imports" for e in E)
      and any(e["src"] == "mod:twai_artillery" and e["dst"] == "test:test_twai_z24.py" and e["kind"] == "tested_by" for e in E)
      and "pkg:SN3a" in N and any(e["kind"] == "belongs_pkg" and e["dst"] == "pkg:SN3a" for e in E))


# areas file and read-only rule
rules = json.loads(MS.AREAS_FILE.read_text(encoding="utf-8"))
check("K1 areas file is valid and names only fixed areas",
      set(rules["areas"]) == set(MS.AREAS) and rules["fallback"] in MS.AREAS)
try:
    out = subprocess.check_output(["git", "status", "--short", "--untracked-files=no", "twai_mod"], cwd=str(ROOT), text=True)
    changed = sorted(l[3:].strip() for l in out.splitlines())
    allowed = {"twai_mod/data/twai_ammo_dei.json", "twai_mod/data/twai_ammo_dei_naval.json", "twai_mod/data/twai_unitsets.json"}
    check("K2 nothing under twai_mod changed beyond the known data files", set(changed) <= allowed, changed)
except Exception as e:  # noqa: BLE001
    check("K2 git status available", False, e)

print("RESULT %d failed" % len(fails))
sys.exit(len(fails))
