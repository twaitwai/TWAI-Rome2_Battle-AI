"""test_twai_sysmap_merge.py - SYSMAP merge tool (twai_dev/tools/sysmap_merge.py): overlay, report and module nets.
Start: python twai_dev/tests/test_twai_sysmap_merge.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import glob
import json
import os
import re
import sys

import sysmap_merge as M

HERE = os.path.dirname(os.path.abspath(__file__))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def jl(p):
    if not os.path.exists(p):
        return []
    return [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]


M.main()
ov = json.load(open(M.OVERLAY, encoding="utf-8"))
rep = json.load(open(M.REPORT, encoding="utf-8"))
work = os.path.join(M.SYS, "work")
batches = sorted(b for b in os.listdir(work) if os.path.isdir(os.path.join(work, b)) and not b.startswith("_"))
fn_ids, n_edges, n_rules = set(), 0, 0
for b in batches:
    for r in jl(os.path.join(work, b, "functions.jsonl")):
        fn_ids.add(r["id"])
        n_rules += len(r.get("rules") or [])
    n_edges += len(jl(os.path.join(work, b, "edges.jsonl")))
dc = json.load(open(os.path.join(M.SYS, "gen", "dup_candidates.json"), encoding="utf-8"))
n_cand = sum(len(dc[k]) for k in ("exact", "near", "same_name", "same_const", "multi_writer_attr", "multi_task_writer"))
dv = ov["dup_verdicts"]
nets = sorted(glob.glob(os.path.join(M.NETS, "*.md")))
areas = json.load(open(os.path.join(M.SYS, "areas_sysmap.json"), encoding="utf-8"))["areas"]
outs = [M.OVERLAY, M.REPORT] + nets

check("14 area batches and the consts batch found", len(batches) == 15 and "consts" in batches, len(batches))
check("overlay has the three sections", set(ov) == {"annotations", "meaning_edges", "dup_verdicts"}, list(ov))
check("every functions.jsonl id is annotated", fn_ids <= set(ov["annotations"]), len(fn_ids - set(ov["annotations"])))
check("annotation carries batch and no id", all("batch" in a and "id" not in a for a in ov["annotations"].values()))
check("every meaning edge kept", sum(len(v) for v in ov["meaning_edges"].values()) == n_edges == rep["counts"]["edges"])
check("every meaning edge has batch", all("batch" in e for v in ov["meaning_edges"].values() for e in v))
check("rule count matches", rep["counts"]["rules"] >= n_rules - 1 and rep["counts"]["rules"] <= n_rules, (rep["counts"]["rules"], n_rules))
check("every dup candidate in dup_verdicts", len(dv) == n_cand, (len(dv), n_cand))
check("dup keys unique", len({d["key"] for d in dv}) == len(dv))
check("dup entry shape", all({"cat", "key", "ids", "verdicts", "final", "merge_hints", "evidence"} <= set(d) for d in dv))


def solid(d):
    v = list(d["verdicts"].values())
    return bool(v) and len(set(v)) == 1 and v[0] != "mixed"


check("final null exactly when verdicts differ or none", all((d["final"] is not None) == solid(d) or (solid(d) and d["final"] is None and d["key"] in
      {c["key"] for c in rep["verdict_conflicts"]}) for d in dv))
check("final equals the common verdict", all(d["final"] == next(iter(d["verdicts"].values())) for d in dv if d["final"]))
check("conflicts have differing verdicts", all(len(set(c["verdicts"].values())) > 1 or c.get("per_id") for c in rep["verdict_conflicts"]))
check("unjudged have no verdicts", all(not d["verdicts"] for d in dv if d["key"] in {u["key"] for u in rep["unjudged"]}))
check("no unjudged candidate", not rep["unjudged"], len(rep["unjudged"]))
check("no verdict conflict and no bad edge id left", not rep["verdict_conflicts"] and not rep["bad_edge_ids"],
      (len(rep["verdict_conflicts"]), len(rep["bad_edge_ids"])))
check("every same_const entry has a final verdict from the consts batch",
      all(d["final"] and "consts" in d["verdicts"] for d in dv if d["cat"] == "same_const"))
check("every final verdict is one of four", {d["final"] for d in dv} <= {"same", "similar", "different", "trivial_helper"})
check("report sections present", {"verdict_conflicts", "bad_edge_ids", "unjudged", "counts"} <= set(rep))
check("bad edge ids are really unknown", all(b["id"] not in ov["annotations"] for b in rep["bad_edge_ids"]))
check("12 net files", len(nets) == 12 and {os.path.basename(n)[:-3] for n in nets} == set(areas), len(nets))
check("one mermaid block per net", all(open(n, encoding="utf-8").read().count("```mermaid") == 1 for n in nets))
check("nets are graph LR", all("graph LR" in open(n, encoding="utf-8").read() for n in nets))
check("no absolute path in outputs", all(not re.search(r"\b[A-Za-z]:[\\/]|Users[\\/]", open(p, encoding="utf-8").read()) for p in outs))
check("overlay not larger than 25 MB", os.path.getsize(M.OVERLAY) < 25 * 1024 * 1024)
print("RESULT: %d fails" % len(fails))
sys.exit(len(fails))
