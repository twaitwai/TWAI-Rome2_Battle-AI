"""test_twai_order_golden.py - order_golden.py: canonical form and diff logic on small synthetic dumps (never runs the
real targets). Start: python twai_dev\\tests\\test_twai_order_golden.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import shutil
import tempfile

import order_golden as G

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# canonical form: run the generated sitecustomize code in an isolated namespace
os.environ.pop("TWAI_GOLDEN_OUT", None)
TMP = tempfile.mkdtemp(prefix="golden_test_")
ns = {}
os.environ["TWAI_GOLDEN_OUT"] = os.path.join(TMP, "x")
try:
    exec(compile(G.SITECUSTOMIZE.replace("sys.meta_path.insert(0, _Finder())", "pass"), "sc", "exec"), ns)
finally:
    os.environ.pop("TWAI_GOLDEN_OUT", None)
canon = ns["_canon"]
check("A1 tuple equals list", canon((1, "a")) == canon([1, "a"]) == [1, "a"])
check("A2 float noise rounds away", canon(0.1 + 0.2) == canon(0.3) == 0.3)
check("A3 real change survives rounding", canon(1.2344) != canon(1.2366))
check("A4 negative zero normalised", json.dumps(canon(-0.0001)) == "0.0")
check("A5 dict keys sorted and stringified", list(canon({"b": 1, 2: 2, "a": 3})) == ["2", "a", "b"])
check("A6 set sorted", canon({3, 1, 2}) == [1, 2, 3])
check("A7 object repr without address", " at 0x" not in canon(object()))
check("A8 nested tuple in dict", canon({"u": ("move", (1.00004, 2))}) == {"u": ["move", [1.0, 2]]})


def dump(label, target, recs):
    d = os.path.join(G.GOLDEN, label)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, target + ".jsonl"), "w") as f:
        for i, data in enumerate(recs, 1):
            f.write(json.dumps({"target": target, "n": i, "proc": 0, "tick": i, "src": "executor", "data": data}) + "\n")


G.GOLDEN = os.path.join(TMP, "golden")
out = []
dump("a", "t1", [{"A1": ["move", 1.0]}, {"A1": ["move", 2.0]}])
dump("b", "t1", [{"A1": ["move", 1.0]}, {"A1": ["move", 2.0]}])
check("B1 equal dumps give 0", G.diff("a", "b", out.append) == 0 and out[-1] == "GOLDEN DIFF: 0", out)
dump("c", "t1", [{"A1": ["move", 1.0]}, {"A1": ["move", 9.0]}])
out.clear()
n = G.diff("a", "c", out.append)
check("B2 changed order gives 1", n == 1 and out[-1] == "GOLDEN DIFF: 1", out)
check("B3 diff names tick and unit", any("tick 2" in x and "unit A1" in x for x in out), out)
dump("d", "t1", [{"A1": ["move", 1.0]}])
out.clear()
check("B4 different record count gives 1", G.diff("a", "d", out.append) == 1, out)
dump("e", "t1", [{"A1": ["move", 1.0]}, {"A1": ["move", 2.0]}])
dump("e", "t2", [{"B": 1}])
out.clear()
check("B5 missing target gives 1", G.diff("a", "e", out.append) == 1 and any("t2" in x for x in out), out)
dump("f", "t1", [{"A1": ["move", 1.0]}, {"A1": ["move", 2.0], "A2": ["halt"]}])
out.clear()
G.diff("a", "f", out.append)
check("B6 new unit in a dict is reported", any("unit A2" in x for x in out), out)
big_a = [{"u%d" % i: 1 for i in range(30)}]
big_b = [{"u%d" % i: 2 for i in range(30)}]
dump("g", "t1", big_a)
dump("h", "t1", big_b)
out.clear()
check("B8 first 10 only, count line", G.diff("g", "h", out.append) == 1 and len([x for x in out if x.startswith("  call")]) == 10, out)
dump("i", "t1", [{"A1": ["move", 1.0]}, {"A1": ["move", 2.0]}])
out.clear()
check("B9 float noise does not differ after canon",
      canon({"A1": ("move", 2.00001)}) == canon({"A1": ["move", 2.0]}))
check("B10 diff_records on list data", len(G.diff_records([{"n": 1, "tick": 1, "src": "w", "data": [1]}],
                                                          [{"n": 1, "tick": 1, "src": "w", "data": [2]}])) == 1)
check("B11 target list has no test of its own", "order_golden" not in G.targets())
shutil.rmtree(TMP, ignore_errors=True)
print("FAILS: %d" % len(fails))
raise SystemExit(len(fails))
