"""rule_cluster.py - stage 1 of the two-stage rule check (owner 12.12.).

The system map holds about 8500 rules. A worker must not read them all. This script (plain Python, no model) pulls
the 20 to 50 rules that matter for a planned change. Stage 2 is the worker, who checks the change against that small
cluster before it edits code (see "Two-stage rule check" in twai_dev/docs/Einstieg_kurz.md).

Usage (from the TWAI_Rome2 folder):
  python twai_dev/tools/rule_cluster.py fn twai_fatigue.calm_groups
  python twai_dev/tools/rule_cluster.py fn twai_tactics.Tactician.general_groups --max 40
  python twai_dev/tools/rule_cluster.py words "tired run walk" --kind field --unit foot
  python twai_dev/tools/rule_cluster.py diff          (functions touched by the uncommitted git diff in twai_mod/code)
Filters (all modes): --kind, --side, --unit, --phase, --area (comma list of scope tokens). --max N (default 40).

Inputs: sysmap_overlay.json (annotations, rules, tags, scope, trig/tgt, meaning_edges, dup_verdicts) and
gen/sysmap.json (call graph, attribute edges, function files and lines). Loaders and the scope overlap test come from
p2b_scan.py (imported, never edited). Attribute writers and readers are taken from the graph edges writes_attr and
reads_attr (a cheap form of p2b_scan's writers/readers scan, no AST pass).

Seed: one function (fn), several functions (diff) or the rules whose text hits the words (words).
Score of a rule (higher is first):
  seed function ........................ 1000 (always kept, whatever the scope; ordered by rule number)
  direct caller or callee of a seed .... +30 (a hub with more than 20 calls: 30*20/calls, at least 5)
  meaning edge with a seed function .... +25 (overrides, vetoes, conflicts, requires, ...)
  dup verdict group with a seed ........ +15 (+3 when the verdict is only a trivial helper)
  same attribute as a seed (write/write, write/read) +20, read/read +8 (attributes used by over 80 functions are skipped)
  same switch as a seed ................ +10
  shared theme tags .................... +4 per tag (rule tags and function tags), at most +16
  same trigger or target token ......... +6
  words mode: +10 per word found in when/does/summary/tags (a rule with no hit is dropped)
Scope: a non-seed rule whose scope does not overlap the seed scope (union of the seed rules' scopes, or the filters
given) is dropped. Filters given on the command line apply to every non-seed rule too.
Caps: at most --max rules, at most 3 rules per non-seed function, seed rules take at most 60 percent of --max.
Output: header, one line per rule, footer (T*.md tables and OWNER_DECISIONS rows that mention a listed function).
"""
import argparse
import collections
import glob
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import p2b_scan as P  # noqa: E402

ROOT = P.ROOT
GRAPH = os.path.join(ROOT, "twai_dev", "docs", "sysmap", "gen", "sysmap.json")
NACH = os.path.join(ROOT, "twai_dev", "docs", "nachtraege")
SEED_W = 1000
HUGE_ATTR = 80
PER_FN = 3
AXES = ("kind", "side", "unit", "phase", "area")
SHORT = {"siege_att": "sgA", "siege_def": "sgD", "attacker": "att", "defender": "def"}


# ----------------------------------------------------------------------------------------------------- data
class Data(object):
    def __init__(self):
        self.ov = P.load_overlay()
        self.ann = self.ov["annotations"]
        with open(GRAPH, encoding="utf-8") as f:
            self.g = json.load(f)
        self.nodes = self.g["nodes"]
        self.calls = collections.defaultdict(set)        # fn -> callers and callees
        self.wr = collections.defaultdict(set)           # fn -> attrs written
        self.rd = collections.defaultdict(set)           # fn -> attrs read
        self.attr_fns = collections.defaultdict(set)
        for e in self.g["edges"]:
            k, s, d = e["kind"], e["src"], e["dst"]
            if k == "calls" and s != d and s in self.ann and d in self.ann:
                self.calls[s].add(d)
                self.calls[d].add(s)
            elif k == "writes_attr":
                self.wr[s].add(d)
                self.attr_fns[d].add(s)
            elif k == "reads_attr":
                self.rd[s].add(d)
                self.attr_fns[d].add(s)
        self.med = collections.defaultdict(set)          # fn -> fns linked by a meaning edge
        for lst in self.ov.get("meaning_edges", {}).values():
            for e in lst:
                self.med[e["src"]].add(e["dst"])
                self.med[e["dst"]].add(e["src"])
        self.dup = collections.defaultdict(dict)         # fn -> {other fn: weight}
        for d in self.ov.get("dup_verdicts", []):
            w = 3 if "trivial" in str(d.get("final")) else 15
            ids = d.get("ids") or []
            for a in ids:
                for b in ids:
                    if a != b:
                        self.dup[a][b] = max(self.dup[a].get(b, 0), w)
        self.nach = {os.path.basename(p)[len("Nachtrag_"):-3].lower(): os.path.basename(p)
                     for p in glob.glob(os.path.join(NACH, "Nachtrag_*.md"))}

    def resolve(self, name):
        """'twai_mod.func' or 'fn:twai_mod.func' -> annotation id, else None."""
        key = name if ":" in name else "fn:" + name
        return key if key in self.ann else None

    def suggest(self, name):
        tail = name.split(":")[-1].split(".")[-1]
        return sorted(k for k in self.ann if k.endswith("." + tail))[:8]


def short_id(fid):
    return fid.split(":", 1)[-1]


def scope_txt(sc):
    parts = []
    for ax, tag in (("kind", "k"), ("side", "s"), ("unit", "u"), ("phase", "ph"), ("area", "a")):
        v = (sc or {}).get(ax)
        if v:
            parts.append("%s:%s" % (tag, ",".join(SHORT.get(x, x) for x in v)))
    return " ".join(parts) or "any"


def cut(s, n):
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[:n - 1].rstrip() + "~"


def filters_from(args):
    out = {}
    for ax in AXES:
        v = getattr(args, ax, None)
        if v:
            out[ax] = [x.strip() for x in v.split(",") if x.strip()]
    return out


# --------------------------------------------------------------------------------------------------- scoring
def fn_scores(d, seeds):
    """{fn id: (score, [reasons])} for the functions near the seed functions."""
    sc = collections.defaultdict(lambda: [0, []])

    def add(f, w, why):
        if f in d.ann and f not in seeds:
            if why not in sc[f][1]:
                sc[f][1].append(why)
                sc[f][0] += w
    swr = set().union(*[d.wr[s] for s in seeds]) if seeds else set()
    srd = set().union(*[d.rd[s] for s in seeds]) if seeds else set()
    for s in seeds:
        for f in d.calls[s]:   # a hub (many calls, e.g. Tactician.step) is a weak link: weight falls with its fan-out
            add(f, 30 if len(d.calls[f]) <= 20 else max(5, int(30 * 20 / len(d.calls[f]))), "call")
        for f in d.med[s]:
            add(f, 25, "edge")
        for f, w in d.dup[s].items():
            add(f, w, "dup")
    for a in swr | srd:
        fns = d.attr_fns[a]
        if len(fns) > HUGE_ATTR:
            continue
        for f in fns:
            if f in seeds:
                continue
            w = 20 if (a in swr and (a in d.wr[f] or a in d.rd[f])) or (a in d.wr[f] and a in srd) else 8
            add(f, w, "attr:" + a.split(":", 1)[-1])
    return sc


def rule_rows(d, seeds, words, filt):
    """Scored candidate rows (score, order key, fid, rule, is_seed)."""
    stags, sswitch, strig, sscopes = set(), set(), set(), []
    for s in seeds:
        a = d.ann[s]
        stags |= set(a.get("tags") or [])
        if a.get("switch"):
            sswitch.add(a["switch"])
        for r in a.get("rules", []):
            stags |= set(r.get("tags") or [])
            strig |= set(r.get("trig") or []) | set(r.get("tgt") or [])
            sscopes.append(r.get("scope") or {})
        if not a.get("rules"):
            sscopes.append(a.get("scope") or {})
    seed_scope = dict(filt) if filt else (P.scope_union(sscopes) if sscopes else {})
    near = fn_scores(d, set(seeds)) if seeds else {}
    rows = []
    for fid, a in d.ann.items():
        is_seed = fid in seeds
        base, why = (SEED_W, ["seed"]) if is_seed else tuple(near.get(fid, (0, [])))
        if not seeds and not words:
            continue
        if not is_seed and seeds and base == 0 and not (set(a.get("tags") or []) & stags or (a.get("switch") in sswitch and a.get("switch"))):
            continue
        for r in a.get("rules", []):
            sc = r.get("scope") or {}
            if not is_seed:
                if seed_scope and not P.scopes_overlap(sc, seed_scope)[0]:
                    continue
                if filt and not P.scopes_overlap(sc, filt)[0]:
                    continue
            s = base
            tg = (set(r.get("tags") or []) | set(a.get("tags") or [])) & stags
            if not is_seed:
                s += min(16, 4 * len(tg))
                if a.get("switch") and a["switch"] in sswitch:
                    s += 10
                if strig & (set(r.get("trig") or []) | set(r.get("tgt") or [])):
                    s += 6
            if words:
                text = " ".join([r.get("when") or "", r.get("does") or "", a.get("summary") or "",
                                 " ".join(r.get("tags") or []), " ".join(a.get("tags") or [])]).lower()
                hit = sum(1 for w in words if w in text)
                if not hit and not is_seed:
                    continue
                s += 10 * hit
            if s <= 0:
                continue
            rows.append((s, (0 if is_seed else 1, -s, fid, r.get("n", 0)), fid, r, is_seed))
    return rows, seed_scope


def pick(rows, seeds, maxn):
    rows.sort(key=lambda x: x[1])
    seed_cap = max(1, int(maxn * 0.6))
    out, per, nseed = [], collections.Counter(), 0
    for s, key, fid, r, is_seed in rows:
        if len(out) >= maxn:
            break
        if is_seed:
            if nseed >= seed_cap:
                continue
            nseed += 1
        else:
            if per[fid] >= PER_FN:
                continue
            per[fid] += 1
        out.append((s, fid, r, is_seed))
    return out


# --------------------------------------------------------------------------------------------------- footer
def table_ids(fids):
    """T*.md and OWNER_DECISIONS ids of lines that name the module and the function of a listed function."""
    pairs = sorted(set((d_[0], d_[1]) for d_ in (re.match(r"^fn:(twai_\w+)\.(?:\w+\.)*(\w+)$", f).groups()
                                                  for f in fids if re.match(r"^fn:(twai_\w+)\.(?:\w+\.)*(\w+)$", f))))
    found = collections.OrderedDict()
    files = sorted(glob.glob(os.path.join(P.P2B, "T[0-9]*.md"))) + [os.path.join(P.P2B, "OWNER_DECISIONS.md")]
    for path in files:
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            for line in f:
                if len(line) < 20:
                    continue
                for mod, fn in pairs:
                    if mod in line or mod[5:] + ".py" in line:
                        if re.search(r"\b%s\b" % re.escape(fn), line):
                            for m in re.finditer(r"\b(B-T\d+-\d+|T\d+-R?\d+|Q\d+)\b", line[:60]):
                                found.setdefault(os.path.basename(path)[:3] if os.path.basename(path).startswith("T") else "OWNER",
                                                 []).append(m.group(1))
                                break
                            break
    return {k: sorted(set(v)) for k, v in found.items()}


# --------------------------------------------------------------------------------------------------- diff
def changed_functions(d, diff_text):
    """Function ids whose line range holds a changed line of the diff (innermost function wins)."""
    spans = collections.defaultdict(list)
    for fid, n in d.nodes.items():
        if n.get("kind") == "fn" and n.get("file") and n.get("line") and fid in d.ann:
            spans[n["file"]].append((n["line"], n.get("end_line") or n["line"], fid))
    out, cur = [], None
    for line in diff_text.splitlines():
        m = re.match(r"^\+\+\+ b/(.+)$", line)
        if m:
            cur = m.group(1)
            continue
        m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", line)
        if m and cur and cur in spans:
            a = int(m.group(1))
            b = a + max(int(m.group(2) if m.group(2) is not None else 1), 1) - 1
            for ln in range(a, b + 1):
                best = None
                for lo, hi, fid in spans[cur]:
                    if lo <= ln <= hi and (best is None or hi - lo < best[0]):
                        best = (hi - lo, fid)
                if best and best[1] not in out:
                    out.append(best[1])
    return out


def git_diff():
    r = subprocess.run(["git", "diff", "-U0", "HEAD", "--", "twai_mod/code"], cwd=ROOT, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return r.stdout if r.returncode == 0 else ""


# ----------------------------------------------------------------------------------------------------- main
def render(d, seeds, words, filt, maxn, label):
    rows, seed_scope = rule_rows(d, seeds, words, filt)
    out = pick(rows, seeds, maxn)
    lines = ["# rule cluster: %s | seed scope: %s%s | %d rules (cap %d, %d candidates)" % (
        label, scope_txt(seed_scope), " (filters)" if filt else "", len(out), maxn, len(rows))]
    for s, fid, r, is_seed in out:
        a = d.ann[fid]
        pkg = a.get("pkg") or ""
        nf = d.nach.get(pkg.lower()) if pkg else None
        extra = ""
        if r.get("trig") or r.get("tgt"):
            extra = " t:" + ",".join(list(r.get("trig") or []) + list(r.get("tgt") or []))
        lines.append("%s#%s%s | when %s -> %s | %s%s | %s | %s" % (
            short_id(fid), r.get("n"), "*" if is_seed else "", cut(r.get("when"), 70), cut(r.get("does"), 62),
            scope_txt(r.get("scope")), extra, (a.get("switch") or "-").replace("sw:", ""), nf or "-"))
    tids = table_ids(sorted(set(f for _, f, _, _ in out)))
    lines.append("# tables: " + ("; ".join("%s %s" % (k, " ".join(v[:12])) for k, v in tids.items()) or "none"))
    return "\n".join(lines) + "\n", out


def main(argv=None):
    ap = argparse.ArgumentParser(description="two-stage rule check, stage 1 (prefilter)")
    ap.add_argument("mode", choices=["fn", "words", "diff"])
    ap.add_argument("arg", nargs="*")
    ap.add_argument("--max", type=int, default=40)
    for ax in AXES:
        ap.add_argument("--" + ax, default=None)
    a = ap.parse_args(argv)
    d = Data()
    filt = filters_from(a)
    words = []
    if a.mode == "fn":
        seeds, label = [], ""
        for name in a.arg:
            f = d.resolve(name)
            if not f:
                sys.stderr.write("unknown function %s; similar: %s\n" % (name, ", ".join(short_id(x) for x in d.suggest(name))))
                return 2
            seeds.append(f)
        if not seeds:
            sys.stderr.write("fn needs a function name\n")
            return 2
        label = "fn " + ", ".join(short_id(s) for s in seeds)
    elif a.mode == "words":
        words = [w.lower() for w in " ".join(a.arg).split() if w]
        if not words:
            sys.stderr.write("words needs at least one word\n")
            return 2
        seeds, label = [], "words " + " ".join(words)
    else:
        seeds = changed_functions(d, git_diff())
        label = "diff %d changed functions" % len(seeds)
        if not seeds:
            sys.stdout.write("# rule cluster: diff | no changed functions in twai_mod/code | 0 rules\n")
            return 0
    text, _ = render(d, seeds, words, filt, a.max, label)
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
