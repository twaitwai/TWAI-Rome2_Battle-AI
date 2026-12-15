"""sysmap_merge.py - merge the SYSMAP area-worker outputs into one overlay, find contradictions, draw module nets.

Run: python twai_dev/tools/sysmap_merge.py
Reads  docs/sysmap/gen/sysmap.json, gen/dup_candidates.json, areas_sysmap.json, work/<batch>/{functions,edges,dups}.jsonl
(work/consts holds only dups.jsonl: the same_const verdicts; work/_* folders are scratch and ignored)
Writes docs/sysmap/sysmap_overlay.json, merge_report.json, nets/<area>.md (all paths relative, no personal data).
Overlay layout: {"annotations": {fn id: record}, "meaning_edges": {src node id: [edge,...]}, "dup_verdicts": [...]}.
"""
import collections
import glob
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SYS = os.path.normpath(os.path.join(HERE, "..", "docs", "sysmap"))
OVERLAY = os.path.join(SYS, "sysmap_overlay.json")
REPORT = os.path.join(SYS, "merge_report.json")
NETS = os.path.join(SYS, "nets")
KINDS = ["overrides", "vetoes", "conflicts", "duplicates", "similar", "requires", "feeds", "docks"]
STYLE = {"overrides": "#d62728", "vetoes": "#8c564b", "conflicts": "#ff7f0e", "duplicates": "#9467bd",
         "similar": "#7f7f7f", "requires": "#1f77b4", "feeds": "#2ca02c", "docks": "#e377c2"}
MAX_MODS = 40


def jl(path):
    out = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
    return out


def resolve(i):
    """Rule id R:<fn id>#<n> -> fn id; other ids unchanged."""
    if isinstance(i, str) and i.startswith("R:"):
        i = i[2:]
        i = re.sub(r"#\d+$", "", i)
    return i


def cand_ids(cat, e):
    if "members" in e:
        ids = [m["id"] for m in e["members"]]
    elif "a" in e:
        ids = [e["a"]["id"], e["b"]["id"]]
    else:
        ids = []
    if cat == "multi_writer_attr":
        ids = [e["attr"]] + [x["fn"] for x in e.get("evidence", []) if x.get("fn")]
    return sorted(set(ids))


def cand_key(cat, e):
    if "attr" in e:
        return cat + ":" + e["attr"]
    if "task" in e:
        return cat + ":" + "|".join(cand_ids(cat, e)) + ":" + e["task"]
    return cat + ":" + "|".join(cand_ids(cat, e))


def pick(d, by_id, cands):
    """Candidate entries a batch dup record speaks about (match by member-id overlap, per category rule)."""
    cat, ids = d["cat"], set(d.get("ids", []))
    ov = collections.Counter()
    for i in ids:
        for ci in by_id.get((cat, i), []):
            ov[ci] += 1
    if cat in ("near", "multi_task_writer"):
        return {ci for ci, n in ov.items() if n >= len(cands[ci]["ids"])}
    if cat == "same_const":   # constants sit in several groups (same value, same name): a record names exactly one group
        return {ci for ci in ov if set(cands[ci]["ids"]) == ids}
    if cat == "multi_writer_attr":
        full = {ci for ci in ov if any(i.startswith("attr:") and i in cands[ci]["ids"] for i in ids)}
        if full:
            return full
        if not ov:
            return set()
        # records usually list a subset of the writer functions: take the candidates with the best overlap, then the smallest
        best = max(ov.values())
        top = [ci for ci, n in ov.items() if n == best]
        small = min(len(cands[ci]["ids"]) for ci in top)
        return {ci for ci in top if len(cands[ci]["ids"]) == small}
    return set(ov)


def tail_of(i):
    return i.split(":", 1)[1] if ":" in i else i


def module_of(i, nodes):
    n = nodes.get(i)
    if n and n.get("module"):
        return n["module"]
    if i.startswith("dock:"):
        return None
    t = tail_of(i)
    if i.startswith(("mod:", "lua:")):
        return t
    return t.split(".")[0] if "." in t else t


def merge():
    sm = json.load(open(os.path.join(SYS, "gen", "sysmap.json"), encoding="utf-8"))
    nodes = sm["nodes"]
    dc = json.load(open(os.path.join(SYS, "gen", "dup_candidates.json"), encoding="utf-8"))
    areas = json.load(open(os.path.join(SYS, "areas_sysmap.json"), encoding="utf-8"))["areas"]
    batches = sorted(os.path.basename(p) for p in glob.glob(os.path.join(SYS, "work", "*"))
                     if os.path.isdir(p) and not os.path.basename(p).startswith("_"))   # "_" folders are scratch

    annotations, edges_by_src, all_edges, dups = {}, collections.defaultdict(list), [], []
    rules = 0
    for b in batches:
        for r in jl(os.path.join(SYS, "work", b, "functions.jsonl")):
            rec = dict(r)
            i = rec.pop("id")
            rec["batch"] = b
            if i in annotations:
                annotations[i].setdefault("also_batches", []).append(b)
                continue
            annotations[i] = rec
            rules += len(rec.get("rules") or [])
        for e in jl(os.path.join(SYS, "work", b, "edges.jsonl")):
            e = dict(e)
            e["batch"] = b
            all_edges.append(e)
            edges_by_src[resolve(e["src"])].append(e)
        for d in jl(os.path.join(SYS, "work", b, "dups.jsonl")):
            d = dict(d)
            d["batch"] = b
            dups.append(d)

    # dup candidates and per member verdicts
    cands = []
    for cat in ("exact", "near", "same_name", "same_const", "multi_writer_attr", "multi_task_writer"):
        for e in dc.get(cat, []):
            key = cand_key(cat, e)
            n = sum(1 for c in cands if c["key"].split("#")[0] == key)
            cands.append({"cat": cat, "key": key + ("#%d" % (n + 1) if n else ""), "ids": cand_ids(cat, e)})
    by_id = collections.defaultdict(list)
    for ci, c in enumerate(cands):
        for i in c["ids"]:
            by_id[(c["cat"], i)].append(ci)
    per = [collections.defaultdict(dict) for _ in cands]   # cand -> id -> batch -> verdict
    hints = [[] for _ in cands]
    evid = [[] for _ in cands]
    seen_h = [set() for _ in cands]
    for d in dups:
        hit = pick(d, by_id, cands)
        for ci in hit:
            cid = set(cands[ci]["ids"])
            for i in d.get("ids", []):
                if i in cid:
                    per[ci][i][d["batch"]] = d["verdict"]
            h = d.get("merge_hint")
            if h and (d["batch"], h) not in seen_h[ci]:
                seen_h[ci].add((d["batch"], h))
                hints[ci].append({"batch": d["batch"], "hint": h})
            ev = d.get("evidence")
            if ev:
                evid[ci].append({"batch": d["batch"], "evidence": ev})
    verdicts_out, conflicts, unjudged = [], [], []
    fin = collections.Counter()
    for ci, c in enumerate(cands):
        vb = collections.defaultdict(set)
        for i, m in per[ci].items():
            for b, v in m.items():
                vb[b].add(v)
        verdicts = {b: (next(iter(s)) if len(s) == 1 else "mixed") for b, s in sorted(vb.items())}
        id_conf = {i: m for i, m in per[ci].items() if len(set(m.values())) > 1}
        final = None
        if verdicts and len(set(verdicts.values())) == 1 and "mixed" not in verdicts.values() and not id_conf:
            final = next(iter(verdicts.values()))
        rec = {"cat": c["cat"], "key": c["key"], "ids": c["ids"], "verdicts": verdicts, "final": final,
               "merge_hints": hints[ci], "evidence": evid[ci]}
        verdicts_out.append(rec)
        if not verdicts:
            unjudged.append({"cat": c["cat"], "key": c["key"], "ids": c["ids"]})
        elif id_conf:
            conflicts.append({"key": c["key"], "ids": c["ids"], "verdicts": verdicts,
                              "per_id": {i: m for i, m in sorted(id_conf.items())}})
        elif len(set(verdicts.values())) > 1:
            conflicts.append({"key": c["key"], "ids": c["ids"], "verdicts": verdicts})
        fin[final or ("unjudged" if not verdicts else "conflict_or_mixed")] += 1

    # bad edge ids
    known = set(nodes) | set(annotations)
    tails = collections.defaultdict(list)
    for k in nodes:
        if k.split(":", 1)[0] in ("const", "sw", "fn", "cls"):
            tails[tail_of(k)].append(k)
    bad = []
    for e in all_edges:
        for side in ("src", "dst"):
            raw = e[side]
            i = resolve(raw)
            if i.startswith("dock:") or i in known:
                continue
            fix = [k for k in tails.get(tail_of(i), []) if k != i]
            bad.append({"batch": e["batch"], "side": side, "id": raw, "edge_kind": e["kind"],
                        "suggested_fix": fix[0] if len(fix) == 1 else (fix or None)})
    kinds = collections.Counter(e["kind"] for e in all_edges)
    report = {"verdict_conflicts": conflicts, "bad_edge_ids": bad, "unjudged": unjudged,
              "counts": {"batches": len(batches), "records": len(annotations), "rules": rules,
                         "edges": len(all_edges), "edges_by_kind": dict(sorted(kinds.items())),
                         "dup_candidates": len(cands), "verdicts_by_final": dict(sorted(fin.items()))}}
    overlay = {"annotations": annotations, "meaning_edges": dict(edges_by_src), "dup_verdicts": verdicts_out}
    return nodes, areas, all_edges, overlay, report


PATH_RE = re.compile(r"[A-Za-z]:[\\/][^\s\"',;)]*")


def scrub(o):
    """Replace absolute path text in worker prose by <path> (no machine paths in tracked output)."""
    if isinstance(o, str):
        return PATH_RE.sub("<path>", o)
    if isinstance(o, list):
        return [scrub(x) for x in o]
    if isinstance(o, dict):
        return {k: scrub(v) for k, v in o.items()}
    return o


def mid(s):
    return "n_" + re.sub(r"[^A-Za-z0-9]", "_", s)


def draw_nets(nodes, areas, all_edges):
    os.makedirs(NETS, exist_ok=True)
    mods_by_area = collections.defaultdict(set)
    for k, n in nodes.items():
        if n.get("kind") == "mod":
            mods_by_area[n.get("area")].add(k[4:])
    # aggregate edges module to module
    agg = []   # (smod, dmod, kind) per edge
    for e in all_edges:
        s, d = resolve(e["src"]), resolve(e["dst"])
        agg.append((module_of(s, nodes) if not s.startswith("dock:") else s,
                    module_of(d, nodes) if not d.startswith("dock:") else d, e["kind"]))
    out = {}
    for a in sorted(areas):
        own = mods_by_area.get(a, set())
        rel = [(s, d, k) for s, d, k in agg if s and d and s != d and (s in own or d in own)]
        touched = {x for s, d, k in rel for x in (s, d)}
        outside = {x for x in touched if x not in own and not x.startswith("dock:")}
        docks = {x for x in touched if x.startswith("dock:")}
        shown = set(own)
        plain = []
        if len(own) > MAX_MODS:
            shown = {m for m in own if m in touched}
            plain = sorted(own - shown)
        cnt = collections.Counter(rel)
        lines = ["# Module net: " + a, "", areas[a], "", "```mermaid", "graph LR"]
        for m in sorted(shown):
            lines.append('  %s["%s"]' % (mid(m), m))
        for m in sorted(outside):
            lines.append('  %s["%s"]:::outside' % (mid(m), m))
        for m in sorted(docks):
            lines.append('  %s{{"%s"}}:::dock' % (mid(m), m))
        order = {k: i for i, k in enumerate(KINDS)}
        idx, styled = 0, collections.defaultdict(list)
        for (s, d, k), n in sorted(cnt.items(), key=lambda x: (order.get(x[0][2], 99), x[0][0], x[0][1])):
            lines.append('  %s -->|"%s%s"| %s' % (mid(s), k, " x%d" % n if n > 1 else "", mid(d)))
            styled[k].append(idx)
            idx += 1
        for k, ids in styled.items():
            for i in ids:
                lines.append("  linkStyle %d stroke:%s,stroke-width:2px" % (i, STYLE.get(k, "#000000")))
        lines.append("  classDef outside fill:#eeeeee,stroke:#999999,stroke-dasharray:4")
        lines.append("  classDef dock fill:#fde2f3,stroke:#e377c2")
        lines += ["```", "",
                  "Legend: box = module of this area, grey dashed = module of another area, hexagon = dock; "
                  "edge label = kind and count (" + ", ".join(KINDS) + "). Self edges are left out.", ""]
        if plain:
            lines += ["Modules of this area without a meaning edge (%d): %s" % (len(plain), ", ".join(plain)), ""]
        out[a] = "\n".join(lines)
        with open(os.path.join(NETS, a + ".md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(out[a])
    return out


def main():
    nodes, areas, all_edges, overlay, report = merge()
    with open(OVERLAY, "w", encoding="utf-8", newline="\n") as f:
        json.dump(scrub(overlay), f, ensure_ascii=False, separators=(",", ":"))
    with open(REPORT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(scrub(report), f, ensure_ascii=False, indent=1)
    draw_nets(nodes, areas, all_edges)
    try:   # the overlay is rebuilt without scope: put the scope tags back (p2b_scan scope --write, about 7 s)
        import p2b_scan
        p2b_scan.scope_apply(p2b_scan.ScopeEngine(), write=True)
    except Exception as e:  # noqa
        print("scope tags not written: %s (run: python twai_dev/tools/p2b_scan.py scope --write)" % e)
    c = report["counts"]
    print("batches %d, records %d, rules %d, edges %d" % (c["batches"], c["records"], c["rules"], c["edges"]))
    print("edges by kind: " + json.dumps(c["edges_by_kind"]))
    print("dup candidates %d, final: %s" % (c["dup_candidates"], json.dumps(c["verdicts_by_final"])))
    print("verdict conflicts %d, bad edge ids %d, unjudged %d" % (
        len(report["verdict_conflicts"]), len(report["bad_edge_ids"]), len(report["unjudged"])))
    print("overlay %.1f MB, nets %d" % (os.path.getsize(OVERLAY) / 1e6, len(areas)))


if __name__ == "__main__":
    main()
