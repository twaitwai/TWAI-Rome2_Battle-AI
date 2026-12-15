"""SYSMAP phase 1 helper: list the nodes a worker batch owns and check its output.

Usage (from the repo root):
  python twai_dev/tools/sysmap_batch.py list <batch>     one owned node id per line with file:line-end_line
  python twai_dev/tools/sysmap_batch.py check <batch>    validates twai_dev/docs/sysmap/work/<batch>/
"""
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SYS = os.path.join(ROOT, "twai_dev", "docs", "sysmap")

CATEGORIES = {"perception", "estimate", "decision", "order_writer", "reflex", "veto",
              "arbitration", "plan_io", "memory", "setup", "util", "log_report"}
EDGE_KINDS = {"overrides", "vetoes", "requires", "feeds", "duplicates", "similar",
              "conflicts", "docks"}
VERDICTS = {"same", "similar", "trivial_helper", "different"}


def load_map():
    with open(os.path.join(SYS, "gen", "sysmap.json"), encoding="utf-8") as f:
        return json.load(f)


def owned(batch, d=None):
    d = d or load_map()
    with open(os.path.join(SYS, "batches.json"), encoding="utf-8") as f:
        bb = json.load(f)["batches"][batch]
    out = {}
    for k, v in d["nodes"].items():
        kind = v.get("kind")
        if kind == "fn" and not v.get("nested") and v.get("area") in bb["areas"] \
                and v.get("module") in bb["modules"]:
            out[k] = v
        elif batch == "infra_lua" and kind in ("luafn",):
            out[k] = v
        elif batch == "claude" and kind in ("prompt_heading",):
            out[k] = v
    return out


def read_jsonl(path, errors):
    rows = []
    if not os.path.exists(path):
        errors.append("missing file " + os.path.relpath(path, ROOT))
        return rows
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError as e:
                errors.append("%s:%d bad json: %s" % (os.path.basename(path), i, e))
    return rows


def check(batch):
    d = load_map()
    own = owned(batch, d)
    wd = os.path.join(SYS, "work", batch)
    errors = []
    fns = read_jsonl(os.path.join(wd, "functions.jsonl"), errors)
    edges = read_jsonl(os.path.join(wd, "edges.jsonl"), errors)
    dups = read_jsonl(os.path.join(wd, "dups.jsonl"), errors)
    if not os.path.exists(os.path.join(wd, "summary.md")):
        errors.append("missing summary.md")
    seen = {}
    n_rules = 0
    for r in fns:
        i = r.get("id")
        seen[i] = seen.get(i, 0) + 1
        if r.get("category") not in CATEGORIES:
            errors.append("%s bad category %r" % (i, r.get("category")))
        if not r.get("summary"):
            errors.append("%s no summary" % i)
        for ru in r.get("rules", []):
            n_rules += 1
            if not ru.get("line") or not ru.get("when") or not ru.get("does"):
                errors.append("%s rule %s lacks line/when/does" % (i, ru.get("n")))
    missing = [k for k in own if k not in seen]
    double = [k for k, n in seen.items() if n > 1]
    foreign = [k for k in seen if k not in own]
    errors += ["not covered: " + k for k in missing[:30]]
    errors += ["twice: " + k for k in double[:30]]
    errors += ["not owned by this batch: " + k for k in foreign[:30]]
    for e in edges:
        if e.get("kind") not in EDGE_KINDS:
            errors.append("edge bad kind %r" % e.get("kind"))
        if not e.get("evidence"):
            errors.append("edge without evidence %s -> %s" % (e.get("src"), e.get("dst")))
    for x in dups:
        if x.get("verdict") not in VERDICTS:
            errors.append("dup bad verdict %r" % x.get("verdict"))
    print("batch %s: owned %d, records %d, rules %d, edges %d, dup verdicts %d, missing %d"
          % (batch, len(own), len(fns), n_rules, len(edges), len(dups), len(missing)))
    for e in errors[:60]:
        print("ERR", e)
    print("OK" if not errors else "FAIL %d errors" % len(errors))
    return len(errors)


def main(argv):
    if len(argv) != 3 or argv[1] not in ("list", "check"):
        print(__doc__)
        return 2
    if argv[1] == "list":
        own = owned(argv[2])
        for k in sorted(own, key=lambda x: (own[x].get("file", ""), own[x].get("line", 0))):
            v = own[k]
            print("%s  %s:%s-%s" % (k, v.get("file"), v.get("line"), v.get("end_line")))
        print("# %d nodes" % len(own))
        return 0
    return 1 if check(argv[2]) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
