#!/usr/bin/env python
"""p2b_scan: helper for cleanup step P2b (covered rules). Read-only: prints to stdout, writes a file only with --out.

Usage (from the TWAI_Rome2 folder):
  python twai_dev/tools/p2b_scan.py <theme>            candidate code lines and overlay rules of a theme (keywords from THEMES)
  python twai_dev/tools/p2b_scan.py --themes            list the themes and their keywords
  python twai_dev/tools/p2b_scan.py --groups [--out f]  GROUPS.md text: every overlay rule sorted into themes
  python twai_dev/tools/p2b_scan.py rout --trace [--out f]   one row per routing check with the traced origin and an
                                                    automatic bucket (hop-1 source, call chain, proposed verdict)
  python twai_dev/tools/p2b_scan.py rout --t01 [--out f]     the T01 table (trace + hand verdicts in p2b/T01_verdicts.json)
  python twai_dev/tools/p2b_scan.py writers hopeless[,withdrawn,...] [--out f]   every WRITE of a state attribute with the
                                                    receiver type and the conditions it runs under (T02, T03)
  python twai_dev/tools/p2b_scan.py writers --emit withdraw [--out f]   every place that makes a withdraw / rout group or order
  python twai_dev/tools/p2b_scan.py readers <attr>[,...]    every READ of a state attribute (the skip guards of other modules)
  python twai_dev/tools/p2b_scan.py hooks [<function>]   hook tables (string tables naming modules); with a function: where it is listed   hook tables (string tables naming modules) that list a function
  python twai_dev/tools/p2b_scan.py scope [--write] [--conflicts] [--decisions]   scope per function and rule (kind, side, unit, phase, area; any / unknown; trigger and target tags); see sysmap/SCOPE.md

Method (see twai_dev/docs/sysmap/p2b/TOP_RULES.md and T01_rout.md):
 * a "check" is a code line that reads a unit key of the theme (rout: ["routing"] or .get("routing"));
 * the tracer follows the checked variable back to its source: loop variable -> iterable, assignment -> value,
   function parameter -> every call site (module aliases, methods, no dynamic dispatch allowed);
 * sources: CLEAN = a top rule already dropped routing units (tac.own, tac.foes, tac.with_role, exec visible_foes),
   FILT = an earlier alive-style guard on the same variable in the same function, RAW = st["units"], st["by_id"],
   enemy-view memory, STORED = attribute / stored id / group target, UNKNOWN = not resolved;
 * the script only PROPOSES a verdict; a traced-covered row is shown as covered only when its file:line is in "read_covered"
   of the hand verdict file (p2b/T01_verdicts.json: the chain was read by a person); otherwise it shows as unsure.
"""
import argparse
import ast
import collections
import copy
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
CODE = os.path.join(ROOT, "twai_mod", "code")
TESTS = os.path.join(ROOT, "twai_dev", "tests")
OVERLAY = os.path.join(ROOT, "twai_dev", "docs", "sysmap", "sysmap_overlay.json")
P2B = os.path.join(ROOT, "twai_dev", "docs", "sysmap", "p2b")
VERDICTS = os.path.join(P2B, "T01_verdicts.json")

# ----------------------------------------------------------------------------------------------- themes
# keyword regexes over the overlay rule text (when / does / tags) and over code lines. Order matters for GROUPS:
# a rule goes to the FIRST theme that matches its tags, then its text (tags are the most exact source).
THEMES = collections.OrderedDict([
    ("rout", dict(tags=["rout", "routing", "rally"], rx=r"\brout(s|ed|ing)?\b|\bflee(s|ing)?\b|\bfled\b|\brally|\bbroke(n)? (unit|line|men)")),
    ("withdraw_hopeless", dict(tags=["withdraw", "hopeless", "retreat", "fallback", "cap"],
                               rx=r"withdraw|hopeless|retreat|fall back|fallback|pull(s|ed)? back|absolute flight")),
    ("general", dict(tags=["general", "general_strike", "general_escape", "general_hunt", "general_slot"],
                     rx=r"\bgeneral\b|bodyguard|commander's unit")),
    ("ammo", dict(tags=["ammo", "skirmish"], rx=r"\bammo\b|ammunition|\bpila\b|javelin|missile|shoot|volley|\bfire\b")),
    ("tired", dict(tags=["fatigue", "tired"], rx=r"fatigue|tired|exhaust|stamina|\bresting\b")),
    ("morale_waver", dict(tags=["morale", "waver"], rx=r"morale|waver|shaken|panic|nerve")),
    ("contact_melee", dict(tags=["melee", "contact", "charge_cycle", "charge", "break_off", "brace"],
                           rx=r"\bcontact\b|\bmelee\b|in combat|engaged|\bcharge[sd]?\b|break(s)? off|brace")),
    ("facing", dict(tags=["face", "flank", "rear_attack", "spear_avoid"], rx=r"\bfac(e|es|ing)\b|\bflank|\brear\b|bearing|\bturn")),
    ("distance_range", dict(tags=["gap", "sweep"], rx=r"\bwithin \d+|\bdistance\b|\brange\b|\bm away\b|\bclose(r)? than|\bnearer")),
    ("building_gate", dict(tags=["gate", "wall", "street", "tower", "ladder", "gallery", "square", "ram", "sally", "choke"],
                           rx=r"\bgate|\bwall\b|\bwalls\b|\bstreet|\btower|\bladder|\bsquare\b|\bbuilding|\bram\b|\bsally")),
    ("ship", dict(tags=["ship", "landing", "naval", "boat"], rx=r"\bship|\blanding|\bnaval|\bboat|\bbeach|\bshore")),
    ("role_line", dict(tags=["line_hold", "reserve", "relief", "hold", "line", "role", "mass", "phalanx", "claim", "posture"],
                       rx=r"\bline[12]?\b|\breserve|\brole\b|\bhammer\b|\banvil\b|\bphalanx|\bformation")),
    ("phase", dict(tags=["phase", "hysteresis"], rx=r"\bphase\b|\bendgame\b|\bopening\b|\bpursuit\b|\bapproach\b")),
    ("switch_gate", dict(tags=["veto", "arbitration", "priority", "directive", "decision_order"],
                         rx=r"\bswitch\b|_ON\b|is off\b|is on\b|when .* is on|veto|\bgate\b|arbitrat")),
    ("terrain_vis", dict(tags=["terrain", "cover", "ambush"], rx=r"terrain|height|slope|hill|forest|visible|\bhidden\b|\bsees?\b|\bsight")),
    ("elephant_special", dict(tags=["elephant", "ability"], rx=r"elephant|ability|abilit")),
    ("log_plan_io", dict(tags=[], rx=r"\blog(s|ged|ging)?\b|\breport\b|\bparse|\bwrites? (the )?(line|file)|\bprompt\b|\bClaude\b")),
    ("power_ratio", dict(tags=["power"], rx=r"\bratio\b|\bpower\b|outnumber|\bstrength\b|\bscore\b|\bweigh|\bcount(s|ed)?\b")),
    ("target_pick", dict(tags=[], rx=r"\btargets?\b|\bpick|\bnearest\b|\bcandidate|\bchaser|\bthreat")),
    ("move_hold", dict(tags=[], rx=r"\bmove[sd]?\b|\bwalk|\bhalt|\bspeed\b|\bhold|\bkeep|\bwait|\bstays?\b|\bspot\b|\bpoint\b")),
    ("helper_plumbing", dict(tags=[], rx=r"^$a")),
])
UNSORTED = "unsorted"


def load_overlay():
    with open(OVERLAY, encoding="utf-8") as f:
        return json.load(f)


PLUMBING = {"util": "helper_plumbing", "memory": "helper_plumbing", "setup": "helper_plumbing", "plan_io": "log_plan_io",
            "log_report": "log_plan_io"}


def theme_of_rule(ann, rule):
    tags = set(rule.get("tags") or []) | set(ann.get("tags") or [])
    text = ((rule.get("when") or "") + " " + (rule.get("does") or "")).lower()
    hit = []
    for name, spec in THEMES.items():
        if tags & set(spec["tags"]) or re.search(spec["rx"], text, re.I):
            hit.append(name)
    if not hit:
        # no situation word: the function's own category decides (plumbing, logging, memory), else unsorted
        fb = PLUMBING.get(ann.get("category") or "")
        if fb:
            hit.append(fb)
    return hit


def module_of(fnid):
    m = re.match(r"^(?:fn|cls|mod|const|sw|attr):(twai_[A-Za-z0-9_]+)", fnid)
    return m.group(1) if m else fnid.split(":", 1)[-1].split(".")[0]


def groups_md():
    ov = load_overlay()
    ann = ov["annotations"]
    primary = collections.OrderedDict((t, dict(rules=0, fns=set(), mods=set(), kw=collections.Counter(), also=0)) for t in THEMES)
    primary[UNSORTED] = dict(rules=0, fns=set(), mods=set(), kw=collections.Counter(), also=0)
    total = 0
    multi = collections.Counter()
    ex = collections.defaultdict(list)
    for fid, a in ann.items():
        for r in a.get("rules") or []:
            total += 1
            hit = theme_of_rule(a, r)
            multi[len(hit)] += 1
            t = hit[0] if hit else UNSORTED
            p = primary[t]
            p["rules"] += 1
            p["fns"].add(fid)
            p["mods"].add(module_of(fid))
            for h in hit[1:]:
                primary[h]["also"] += 1
            spec = THEMES.get(t)
            text = ((r.get("when") or "") + " " + (r.get("does") or ""))
            if spec:
                for m in re.finditer(spec["rx"], text, re.I):
                    p["kw"][m.group(0).lower().strip()] += 1
                for tg in (r.get("tags") or []) + (a.get("tags") or []):
                    if tg in spec["tags"]:
                        p["kw"]["tag:" + tg] += 1
            elif len(ex[UNSORTED]) < 12:
                ex[UNSORTED].append("%s #%s: %s" % (fid, r.get("n"), (r.get("does") or "")[:110]))
    out = ["# GROUPS: situation themes of the 8489 rules (P2b step b)", "",
           "Generated by `python twai_dev/tools/p2b_scan.py --groups --out twai_dev/docs/sysmap/p2b/GROUPS.md` from",
           "`sysmap_overlay.json` (rule `when`, `does`, `tags`, function tags). Method: a rule goes to the FIRST theme (table order) whose",
           "tag list or keyword regex matches; the column `also` counts rules of this theme that were claimed by an earlier theme",
           "as well (a rule can belong to several situations; the per-rule list is `p2b_scan.py <theme>`). Counts are of rules, functions and modules",
           "(a function can carry rules of several themes).", "",
           "Total rules: %d. Rules matching more than one theme: %d. Rules in no theme: %d (see unsorted)." % (
               total, sum(v for k, v in multi.items() if k > 1), multi.get(0, 0)), "",
           "| # | theme | rules (first match) | also match | functions | modules | keywords seen (top 10) |", "|---|---|---|---|---|---|---|"]
    for i, (t, p) in enumerate(primary.items(), 1):
        spec = THEMES.get(t)
        kws = ", ".join("%s (%d)" % kv for kv in p["kw"].most_common(10)) if spec else "none"
        out.append("| %d | %s | %d | %d | %d | %d | %s |" % (i, t, p["rules"], p["also"], len(p["fns"]), len(p["mods"]), kws))
    out += ["", "## Theme definitions", ""]
    for t, spec in THEMES.items():
        out.append("- **%s**: tags `%s`; regex `%s`" % (t, ", ".join(spec["tags"]) or "-", spec["rx"]))
    out += ["", "## Unsorted examples (first 12 of %d)" % primary[UNSORTED]["rules"], ""]
    out += ["- " + e for e in ex[UNSORTED]]
    out += ["", "## Notes for the next rounds", "",
            "- Round order suggestion: rout (T01, done as pilot), withdraw_hopeless, ammo, tired, general, contact_melee, switch_gate, then the rest.",
            "- `power_ratio`, `target_pick`, `move_hold` and `helper_plumbing` catch the generic vocabulary (ratio, target, move, hold); they overlap the situation themes, so treat them as the last round.",
            "- The regexes are deliberately wide (they list candidates, not verdicts). A rule that sits in two themes is checked in the first round that reaches it; the later round skips it.",
            "- `log_plan_io` rules (logging, report builders, prompt text) change no order; they need no covered check, only a look for dead code.",
            "- `building_gate`, `ship` and `phase` are mostly area-specific (siege, naval); their top rules are in TOP_RULES.md sections 6 to 8.",
            ""]
    return "\n".join(out)


def theme_scan(theme, limit=60):
    spec = THEMES.get(theme)
    if spec is None:
        return "unknown theme %s; known: %s" % (theme, ", ".join(THEMES))
    ov = load_overlay()
    ann = ov["annotations"]
    out = ["# theme %s: keywords %s" % (theme, spec["rx"]), ""]
    rules = []
    for fid, a in ann.items():
        for r in a.get("rules") or []:
            if theme in theme_of_rule(a, r):
                rules.append((fid, r))
    mods = collections.Counter(module_of(f) for f, _ in rules)
    out.append("## overlay rules: %d rules in %d functions, %d modules" % (len(rules), len({f for f, _ in rules}), len(mods)))
    out.append("modules by rule count: " + ", ".join("%s %d" % kv for kv in mods.most_common(15)))
    out.append("")
    for fid, r in rules[:limit]:
        out.append("- %s #%s L%s: when %s | does %s" % (fid, r.get("n"), r.get("line"), (r.get("when") or "")[:90], (r.get("does") or "")[:90]))
    if len(rules) > limit:
        out.append("- ... %d more (use --limit N, or --limit 99999 --out file)" % (len(rules) - limit))
    out += ["", "## code lines (twai_mod/code/*.py)", ""]
    kw = THEME_CODE_RX.get(theme)
    if kw is None:
        kw = re.compile(spec["rx"], re.I)
    n = 0
    per = collections.Counter()
    lines_out = []
    for f in sorted(glob.glob(os.path.join(CODE, "*.py"))):
        with open(f, encoding="utf-8", errors="replace") as fh:
            for i, line in enumerate(fh, 1):
                s = line.strip()
                if s.startswith("#"):
                    continue
                if kw.search(s):
                    per[os.path.basename(f)] += 1
                    n += 1
                    if len(lines_out) < limit * 3:
                        lines_out.append("%s:%d: %s" % (os.path.basename(f), i, s[:140]))
    out.append("%d lines in %d files; top files: %s" % (n, len(per), ", ".join("%s %d" % kv for kv in per.most_common(12))))
    out += lines_out
    if theme == "rout":
        out += ["", "For the traced table of every routing check run: p2b_scan.py rout --trace  (or --t01)."]
    return "\n".join(out)


THEME_CODE_RX = {
    "rout": re.compile(r"""["']routing["']|\brouting_|\balive\(|\b_alive\(|\blive\("""),
    "ammo": re.compile(r"""\[["']ammo["']\]|\.get\(["']ammo["']|\bhas_ammo\(|\bammo\("""),
    "tired": re.compile(r"""fatigue|tired|\bstamina"""),
    "withdraw_hopeless": re.compile(r"""hopeless|withdraw|hands_off|wd_pass"""),
    "general": re.compile(r"""is_general\(|\bgeneral\b.*\b(men|routing)\b"""),
    "morale_waver": re.compile(r"""morale|waver|shaken"""),
}

# ----------------------------------------------------------------------------------------------- code index for the tracer
ALIVE_RX = re.compile(r"(^|_)(alive|live)($|_)", re.I)
CLEAN_ATTRS = {"own", "foes", "with_role"}          # Tactician.own / foes / with_role (top rules, twai_tactics.py)
CLEAN_FUNCS = {"visible_foes"}                      # twai_exec.visible_foes (alive_strict filter)
RAW_ATTR_CALLS = {"units", "known", "by_id", "vis_units", "ghosts", "get_unit", "unit_by_id"}
BUILTIN_PASS = {"sorted", "list", "tuple", "set", "min", "max", "next", "reversed", "iter", "enumerate", "zip", "sum", "dict",
                "frozenset", "filter", "any", "all", "len", "round"}
METH_PASS = {"get", "items", "values", "keys", "copy", "pop", "setdefault", "append", "extend", "index", "__getitem__"}


class Mod(object):
    def __init__(self, path):
        self.path = path
        self.name = os.path.splitext(os.path.basename(path))[0]
        with open(path, encoding="utf-8", errors="replace") as f:
            self.src = f.read()
        self.lines = self.src.split("\n")
        self.tree = ast.parse(self.src)
        self.par = {}
        for n in ast.walk(self.tree):
            for c in ast.iter_child_nodes(n):
                self.par[c] = n
        self.alias = {}     # alias -> ("mod", modname) or ("name", modname, name)
        self.docs = set()
        for n in ast.walk(self.tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    self.alias[a.asname or a.name.split(".")[0]] = ("mod", a.name.split(".")[0])
            elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
                for a in n.names:
                    self.alias[a.asname or a.name] = ("name", n.module, a.name)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)) and n.body \
                    and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant) \
                    and isinstance(n.body[0].value.value, str):
                e = n.body[0]
                self.docs.update(range(e.lineno, e.end_lineno + 1))

    def enclosing_fn(self, node):
        n = node
        while n in self.par:
            n = self.par[n]
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return n
        return None

    def qual(self, fn):
        names = []
        n = fn
        while n is not None:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.append(n.name)
            n = self.par.get(n)
        return ".".join(reversed(names)) or "<module>"

    def cls_of(self, fn):
        n = self.par.get(fn)
        while n is not None:
            if isinstance(n, ast.ClassDef):
                return n
            n = self.par.get(n)
        return None

    def seg(self, node, n=120):
        try:
            s = ast.get_source_segment(self.src, node) or ""
        except Exception:  # noqa: BLE001
            s = ""
        s = " ".join(s.split())
        return s if len(s) <= n else s[: n - 3] + "..."


class Index(object):
    def __init__(self):
        self.mods = {}
        for p in sorted(glob.glob(os.path.join(CODE, "*.py"))):
            try:
                m = Mod(p)
            except SyntaxError:
                continue
            self.mods[m.name] = m
        self.defs = collections.defaultdict(list)     # simple name -> [(mod, fn node)]
        self.calls = collections.defaultdict(list)    # simple callee name -> [(mod, call node)]
        self.refs = collections.defaultdict(list)     # simple name -> [(mod, node)] used other than as callee
        self.strs = collections.defaultdict(list)     # name -> [(mod, line, module alias)] getattr(module, "name") sites
        self.tabs = collections.defaultdict(list)     # name -> [(mod, line, module name)] hook tables ("twai_x", "name", ...)
        self.mods_names = set(self.mods)
        self.dyn_mods = set()                         # module names that appear as strings in list / tuple literals (EXTENSIONS, hook tables)
        for m in self.mods.values():
            for n in ast.walk(m.tree):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    self.defs[n.name].append((m, n))
                elif isinstance(n, ast.Call):
                    f = n.func
                    if isinstance(f, ast.Name):
                        self.calls[f.id].append((m, n))
                    elif isinstance(f, ast.Attribute):
                        self.calls[f.attr].append((m, n))
                elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                    p = m.par.get(n)
                    if not (isinstance(p, ast.Call) and p.func is n):
                        self.refs[n.id].append((m, n))
                elif isinstance(n, ast.Attribute):
                    p = m.par.get(n)
                    if not (isinstance(p, ast.Call) and p.func is n):
                        self.refs[n.attr].append((m, n))
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("getattr", "hasattr", "setattr") \
                        and len(n.args) >= 2 and isinstance(n.args[1], ast.Constant) and isinstance(n.args[1].value, str):
                    b = n.args[0]
                    al = m.alias.get(b.id) if isinstance(b, ast.Name) else None
                    # dynamic dispatch only when the base can be a module: a module alias, a call (importlib, _mod,
                    # sys.modules.get) or a variable such as mod / module; getattr(tac, "groups", None) reads an attribute
                    # of an object, not a function. al is the module name when known, else None (any listed module).
                    if al and al[0] == "mod":
                        self.strs[n.args[1].value].append((m, n.lineno, al[1]))
                    elif isinstance(b, ast.Call):
                        self.strs[n.args[1].value].append((m, n.lineno, ("call", b)))
                    elif isinstance(b, (ast.Subscript,)) or (isinstance(b, ast.Name) and b.id.lower() in ("mod", "module", "m", "mm", "obj")):
                        self.strs[n.args[1].value].append((m, n.lineno, None))
                elif isinstance(n, (ast.Tuple, ast.List)):
                    sv = [e.value for e in n.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
                    for v in sv:
                        if v in self.mods_names:
                            self.dyn_mods.add(v)
                    if len(sv) >= 2:
                        for v in sv:
                            if v in self.mods_names:
                                for w in sv:
                                    if w != v:
                                        self.tabs[w].append((m, n.lineno, v))
        self.memo = {}

    # ------------------------------------------------------------- call sites of a function
    LOADERS = ("_mod", "__import__", "import_module", "_m", "_load", "_lazy", "_ext")

    def loader_bound(self, cm, base, fn):
        """base is (or is a local name assigned from) a loader call whose module name is not a constant."""
        def is_loader_call(n):
            if isinstance(n, ast.Call):
                f = n.func
                nm = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
                if nm in self.LOADERS and not (n.args and isinstance(n.args[0], ast.Constant)):
                    return True
            return False
        if any(is_loader_call(x) for x in ast.walk(base)):
            return True
        if isinstance(base, ast.Name):
            for sc in ([fn] if fn is not None else []) + [cm.tree]:
                for n in ast.walk(sc):
                    if isinstance(n, ast.Assign) and any(base.id in _target_names(t) for t in n.targets):
                        if any(is_loader_call(x) for x in ast.walk(n.value)):
                            return True
        return False

    def is_local(self, rm, rn):
        """Name node rn is a local variable or parameter of its enclosing function (not the module-level function)."""
        efn = rm.enclosing_fn(rn)
        while efn is not None:
            a = efn.args
            if rn.id in [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs] or (a.vararg and a.vararg.arg == rn.id) \
                    or (a.kwarg and a.kwarg.arg == rn.id):
                return True
            for x in ast.walk(efn):
                if isinstance(x, ast.Name) and x.id == rn.id and isinstance(x.ctx, (ast.Store, ast.Del)):
                    return True
            efn = rm.enclosing_fn(efn)
        return False

    def modrefs(self, cm, node, fn, depth=0):
        """Names of the modules an expression can be: alias, _mod("x") style call, sys.modules, T.GNP (module attribute),
        or a local name assigned from one of these. Empty set when unknown."""
        out = set()
        if depth > 4 or node is None:
            return out
        if isinstance(node, ast.Name):
            al = cm.alias.get(node.id)
            if al and al[0] == "mod":
                out.add(al[1])
            scopes = [fn] if fn is not None else []
            scopes.append(cm.tree)
            for sc in scopes:
                for n in ast.walk(sc):
                    if isinstance(n, ast.Assign):
                        for t in n.targets:
                            if isinstance(t, ast.Name) and t.id == node.id:
                                out |= self.modrefs(cm, n.value, fn, depth + 1)
                            elif isinstance(t, (ast.Tuple, ast.List)) and isinstance(n.value, (ast.Tuple, ast.List)) \
                                    and len(t.elts) == len(n.value.elts):
                                for te, ve in zip(t.elts, n.value.elts):
                                    if isinstance(te, ast.Name) and te.id == node.id:
                                        out |= self.modrefs(cm, ve, fn, depth + 1)
                            elif isinstance(t, (ast.Tuple, ast.List)) and isinstance(n.value, (ast.GeneratorExp, ast.ListComp)) \
                                    and len(n.value.generators) == 1 and isinstance(n.value.generators[0].iter, (ast.Tuple, ast.List)) \
                                    and len(t.elts) == len(n.value.generators[0].iter.elts) and isinstance(n.value.elt, ast.Call):
                                # A, B = (_mod(n) for n in ("twai_a", "twai_b")): positional
                                for te, ce in zip(t.elts, n.value.generators[0].iter.elts):
                                    if isinstance(te, ast.Name) and te.id == node.id and isinstance(ce, ast.Constant) \
                                            and isinstance(ce.value, str):
                                        out.add(ce.value)
                if out:
                    break
            return out
        if isinstance(node, ast.Call):
            f = node.func
            nm = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
            if nm in ("_mod", "__import__", "import_module", "_m", "_load", "_lazy") and node.args \
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                out.add(node.args[0].value)
            elif isinstance(f, ast.Attribute) and f.attr == "get" and isinstance(f.value, ast.Attribute) and f.value.attr == "modules" \
                    and node.args and isinstance(node.args[0], ast.Constant):
                out.add(node.args[0].value)
            return out
        if isinstance(node, ast.BoolOp):
            for v in node.values:
                out |= self.modrefs(cm, v, fn, depth + 1)
            return out
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == "modules" \
                and isinstance(node.slice, ast.Constant):
            out.add(node.slice.value)
            return out
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            al = cm.alias.get(node.value.id)
            if al and al[0] == "mod":
                m2 = self.mods.get(al[1])
                if m2 is not None:
                    a2 = m2.alias.get(node.attr)
                    if a2 and a2[0] == "mod":
                        out.add(a2[1])
        return out

    def sites(self, mod, fn):
        k = (mod.name, fn.lineno)
        if k not in self.memo:
            self.memo[k] = self._sites(mod, fn)
        return self.memo[k]

    def _sites(self, mod, fn):
        """(sites, problems): call sites that reach fn (mod, fn node) and reasons why the list may be incomplete."""
        name = fn.name
        cls = mod.cls_of(fn)
        problems = []
        sites = []
        is_method = cls is not None
        same_name_defs = [d for d in self.defs[name]]
        for cm, call in self.calls.get(name, []):
            f = call.func
            ok = False
            if isinstance(f, ast.Name):
                al = cm.alias.get(f.id)
                if cm is mod and not is_method:
                    ok = True
                elif al and al[0] == "name" and al[1] == mod.name and al[2] == name:
                    ok = True
                elif cm is mod and is_method:
                    ok = False   # bare name inside a class body is another function
                if not ok and cm is mod and not is_method and f.id == name:
                    ok = True
            elif isinstance(f, ast.Attribute):
                base = f.value
                if isinstance(base, ast.Name):
                    al = cm.alias.get(base.id)
                    if al and al[0] == "mod":
                        ok = (al[1] == mod.name and not is_method)
                        if not ok:
                            continue
                    elif al and al[0] == "name" and al[1] == mod.name and al[2] == (cls.name if cls else None):
                        ok = True     # Class.method(...) via import
                    elif not is_method and mod.name in self.modrefs(cm, base, cm.enclosing_fn(call)):
                        ok = True     # X = _mod("twai_x") / __import__("twai_x") / sys.modules.get("twai_x") earlier in the function
                    elif not is_method and mod.name in self.dyn_mods and not (al and al[0] in ("mod", "name")) \
                            and self.loader_bound(cm, base, cm.enclosing_fn(call)):
                        problems.append("call through a loader with a non-constant module name at %s:%d" % (cm.name, call.lineno))
                        continue
                    elif is_method:
                        # obj.method(...): this class if self.method inside same class or the method name is unique
                        if base.id == "self" and cm is mod and cm.cls_of(cm.enclosing_fn(call) or fn) is cls:
                            ok = True
                        elif len([d for d in same_name_defs if d[0].cls_of(d[1]) is not None]) == 1:
                            ok = True
                        else:
                            problems.append("ambiguous method call %s.%s at %s:%d (%d defs named %s)" % (
                                base.id, name, cm.name, call.lineno, len(same_name_defs), name))
                            continue
                    else:
                        continue
                elif not is_method and mod.name in self.modrefs(cm, base, cm.enclosing_fn(call)):
                    ok = True         # _mod("twai_x").f(...), T.GNP.f(...), (sys.modules.get(..) or __import__(..)).f(...)
                elif not is_method and mod.name in self.dyn_mods and self.loader_bound(cm, base, cm.enclosing_fn(call)):
                    problems.append("call through a loader with a non-constant module name at %s:%d" % (cm.name, call.lineno))
                    continue
                else:
                    if is_method and len([d for d in same_name_defs if d[0].cls_of(d[1]) is not None]) == 1:
                        ok = True
                    elif is_method:
                        problems.append("ambiguous method call .%s at %s:%d" % (name, cm.name, call.lineno))
                        continue
            if ok:
                sites.append((cm, call))
        # references that are not calls (callbacks, dict dispatch) and string dispatch
        for rm, rn in self.refs.get(name, []):
            if isinstance(rn, ast.Name):
                if self.is_local(rm, rn):
                    continue    # a local variable or parameter that happens to carry the function's name
                al = rm.alias.get(rn.id)
                if (rm is mod and not is_method) or (al and al[0] == "name" and al[1] == mod.name and al[2] == name):
                    problems.append("function used as a value at %s:%d" % (rm.name, rn.lineno))
            else:
                if is_method or True:
                    base = rn.value
                    if isinstance(base, ast.Name) and rm.alias.get(base.id, ("",))[0] == "mod" and rm.alias[base.id][1] != mod.name:
                        continue
                    if rn.attr == name and (is_method or (isinstance(base, ast.Name) and rm.alias.get(base.id, ("", ""))[1] == mod.name)):
                        problems.append("attribute %s used as a value at %s:%d" % (name, rm.name, rn.lineno))
        for sm, ln, al in self.strs.get(name, []):
            if isinstance(al, tuple):      # getattr(<call>, "name"): which module does the call give?
                refs = self.modrefs(sm, al[1], None)
                al = None if not refs else (mod.name if mod.name in refs else "other")
                if al is None and mod.name not in self.dyn_mods:
                    continue
            elif al is None and mod.name not in self.dyn_mods:
                continue
            if al is None or al == mod.name:
                problems.append("name used in getattr/hasattr at %s:%d" % (sm.name, ln))
        for sm, ln, mn in self.tabs.get(name, []):
            if mn == mod.name and not is_method:
                problems.append("hook table names this function at %s:%d" % (sm.name, ln))
        return sites, problems


# ----------------------------------------------------------------------------------------------- resolver
CLEAN, FILT, RAW, STORED, UNKNOWN, NEUTRAL = "CLEAN", "FILT", "RAW", "STORED", "UNKNOWN", "NEUTRAL"


def chain(cls, prefix, txt):
    """Hop text: kept only for the origins that matter (RAW, STORED, UNKNOWN); clean origins stay short so they merge."""
    if cls in (CLEAN, FILT, NEUTRAL):
        return txt
    out = prefix + " | " + txt
    return out if len(out) <= 360 else out[:357] + "..."


class Res(object):
    """A set of origins: list of (cls, text)."""
    def __init__(self, items=None):
        self.items = list(items or [])

    def add(self, cls, text):
        if (cls, text) not in self.items:
            self.items.append((cls, text))
        return self

    def merge(self, other):
        for it in other.items:
            if it not in self.items:
                self.items.append(it)
        return self

    def classes(self):
        return {c for c, _ in self.items if c != NEUTRAL}

    def bad(self):
        return [(c, t) for c, t in self.items if c in (RAW, STORED)]

    def unknown(self):
        return [(c, t) for c, t in self.items if c == UNKNOWN]


def _target_names(t):
    if isinstance(t, ast.Name):
        return [t.id]
    if isinstance(t, (ast.Tuple, ast.List)):
        r = []
        for e in t.elts:
            r += _target_names(e)
        return r
    if isinstance(t, ast.Starred):
        return _target_names(t.value)
    return []


def _not_depth(node, mod, stop):
    """number of `not` between node and stop (ancestor)."""
    d = 0
    n = node
    while n is not stop and n in mod.par:
        n = mod.par[n]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            d += 1
    return d


_IDX = [None]
_ACTIVE = set()     # names of the functions under trace: a guard that calls them is circular (the check is that guard)


def alive_ok(mod, call):
    """True when the callee of `call` really tests routing: tac.alive / Tactician.alive, a twai_unitq alive_* helper,
    or a local alive-style def whose body reads "routing" or calls such a helper (a men-only `_alive` does not count)."""
    f = call.func
    if isinstance(f, ast.Attribute):
        return f.attr == "alive" or (f.attr in ("alive_e", "alive_strict", "alive_plain", "alive_visible", "alive_get0", "alive_tac"))
    if not isinstance(f, ast.Name):
        return False
    al = mod.alias.get(f.id)
    name, tm = f.id, mod
    if al and al[0] == "name":
        name, tm = al[2], (_IDX[0].mods.get(al[1]) if _IDX[0] else None)
        if tm is None:
            return False
    for m2, fn in (_IDX[0].defs.get(name, []) if _IDX[0] else []):
        if m2 is tm and m2.cls_of(fn) is None:
            body = "\n".join(m2.lines[fn.lineno - 1:fn.end_lineno])
            return "routing" in body or bool(re.search(r"\balive(_\w+)?\(", body))
    return False


def _is_alive_test(node, var, mod):
    """node is a call alive-style(var) or a routing read of var."""
    if isinstance(node, ast.Call):
        f = node.func
        nm = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
        if ALIVE_RX.search(nm) and nm not in _ACTIVE and any(isinstance(a, ast.Name) and a.id == var for a in node.args) \
                and alive_ok(mod, node):
            return True
        if isinstance(f, ast.Attribute) and f.attr == "get" and node.args and isinstance(node.args[0], ast.Constant) \
                and node.args[0].value == "routing" and isinstance(f.value, ast.Name) and f.value.id == var:
            return True
    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and node.slice.value == "routing" \
            and isinstance(node.value, ast.Name) and node.value.id == var:
        return True
    return False


def _tests_in(expr, var, mod):
    return [n for n in ast.walk(expr) if _is_alive_test(n, var, mod)]


def _exits(body):
    if not body:
        return False
    last = body[-1]
    return isinstance(last, (ast.Continue, ast.Return, ast.Break, ast.Raise))


class Tracer(object):
    MAXDEPTH = 10

    def __init__(self, idx):
        self.idx = idx
        self.memo = {}
        self.cuts = 0

    # ---- guard on a variable at a use node
    def guarded(self, mod, use, var, skip_node=None):
        """Line of an earlier alive-style guard of var that dominates `use`, else None. skip_node: the check itself."""
        n = use
        while n in mod.par:
            p = mod.par[n]
            # comprehension filters (only the ifs of the generator that binds var, and not the check itself)
            if isinstance(p, ast.comprehension):
                pass
            if isinstance(p, (ast.ListComp, ast.GeneratorExp, ast.SetComp, ast.DictComp)):
                for g in p.generators:
                    if var in _target_names(g.target):
                        for c in g.ifs:
                            if skip_node is not None and any(x is skip_node for x in ast.walk(c)):
                                continue
                            for t in _tests_in(c, var, mod):
                                if _not_depth(t, mod, c) % 2 == 0:
                                    return t.lineno
            if isinstance(p, ast.If) and n in p.body:
                for t in _tests_in(p.test, var, mod):
                    if skip_node is not None and t is skip_node:
                        continue
                    if self._and_conjunct(t, p.test, mod) and _not_depth(t, mod, p.test) % 2 == 0:
                        return t.lineno
            if isinstance(p, ast.IfExp) and n is p.body:
                for t in _tests_in(p.test, var, mod):
                    if t is not skip_node and self._and_conjunct(t, p.test, mod) and _not_depth(t, mod, p.test) % 2 == 0:
                        return t.lineno
            if isinstance(p, ast.BoolOp) and isinstance(p.op, ast.And):
                i = p.values.index(n) if n in p.values else -1
                for v in p.values[:max(i, 0)]:
                    for t in _tests_in(v, var, mod):
                        if t is not skip_node and self._and_conjunct(t, v, mod) and _not_depth(t, mod, v) % 2 == 0:
                            return t.lineno
            # earlier sibling statements: if not alive(var): continue/return
            blk = None
            for fld in ("body", "orelse", "finalbody"):
                b = getattr(p, fld, None)
                if isinstance(b, list) and n in b:
                    blk = b
                    break
            if blk is not None and isinstance(n, ast.stmt):
                i = blk.index(n)
                for s in blk[:i]:
                    if isinstance(s, ast.If) and _exits(s.body):
                        for t in _tests_in(s.test, var, mod):
                            if t is skip_node:
                                continue
                            # skip when the test is true: guard if test is "routing-ish true" (odd nots -> alive is false)
                            if self._skip_conjunct(t, s.test, mod):
                                return t.lineno
            if isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                break
            n = p
        return None

    def _and_conjunct(self, t, top, mod):
        """t is evaluated as a necessary conjunct of top (only And / Not-free path)."""
        n = t
        while n is not top and n in mod.par:
            p = mod.par[n]
            if isinstance(p, ast.BoolOp) and not isinstance(p.op, ast.And):
                return False
            n = p
        return True

    def _skip_conjunct(self, t, top, mod):
        """top is `A or B or ... or (not alive(v))`: the exit happens when t says dead. Accept Or chains and a not-odd t."""
        n = t
        while n is not top and n in mod.par:
            p = mod.par[n]
            if isinstance(p, ast.BoolOp) and not isinstance(p.op, ast.Or):
                return False
            n = p
        is_routing_read = not (isinstance(t, ast.Call) and ALIVE_RX.search(getattr(t.func, "id", "") or getattr(t.func, "attr", "")))
        d = _not_depth(t, mod, top)
        # alive(v) under an odd number of `not` -> skip when dead; routing read under an even number -> skip when routing
        return (d % 2 == 1) if not is_routing_read else (d % 2 == 0)

    # ---- definitions of a name
    def defs_of(self, mod, fn, var, line):
        out = []
        scope_nodes = [fn] if fn is not None else [mod.tree]
        for sn in scope_nodes:
            for n in ast.walk(sn):
                if isinstance(n, (ast.For, ast.AsyncFor)) and var in _target_names(n.target):
                    out.append(("for", n.target.lineno, n.iter, n))
                elif isinstance(n, ast.comprehension) and var in _target_names(n.target):
                    out.append(("comp", n.target.lineno, n.iter, n))
                elif isinstance(n, ast.Assign):
                    for t in n.targets:
                        if var in _target_names(t):
                            out.append(("assign", n.lineno, n.value, n))
                elif isinstance(n, ast.AnnAssign) and n.value is not None and var in _target_names(n.target):
                    out.append(("assign", n.lineno, n.value, n))
                elif isinstance(n, ast.AugAssign) and var in _target_names(n.target):
                    out.append(("aug", n.lineno, n.value, n))
                elif isinstance(n, ast.NamedExpr) and var in _target_names(n.target):
                    out.append(("assign", n.lineno, n.value, n))
        return out

    def param_index(self, fn, var):
        a = fn.args
        names = [x.arg for x in a.posonlyargs + a.args]
        if var in names:
            return names.index(var)
        if var in [x.arg for x in a.kwonlyargs]:
            return var
        if a.vararg and a.vararg.arg == var or a.kwarg and a.kwarg.arg == var:
            return "var"
        return None

    # ---- main resolver
    def resolve(self, mod, fn, expr, depth=0, skip_node=None, seen=None):
        seen = seen if seen is not None else set()
        r = Res()
        if depth > self.MAXDEPTH:
            return r.add(UNKNOWN, "depth limit at %s:%d" % (mod.name, getattr(expr, "lineno", 0)))
        loc = "%s:%d" % (mod.name, getattr(expr, "lineno", 0))
        if isinstance(expr, ast.Constant):
            return r.add(NEUTRAL, "const")
        if isinstance(expr, ast.Name):
            return self.resolve_name(mod, fn, expr, depth, skip_node, seen)
        if isinstance(expr, ast.Subscript):
            v = expr.value
            if isinstance(v, ast.Name) and v.id in ("st", "state") and isinstance(expr.slice, ast.Constant) \
                    and expr.slice.value in ("units", "by_id", "vis1"):
                return r.add(RAW, 'st["%s"] at %s' % (expr.slice.value, loc))
            if isinstance(expr.slice, ast.Constant) and expr.slice.value in ("units",) and isinstance(v, ast.Name):
                return r.add(RAW, '%s["units"] at %s' % (v.id, loc))
            if isinstance(v, ast.Attribute) and v.attr in ("by_id",):
                return r.add(RAW, "%s at %s" % (mod.seg(v, 40), loc))
            if isinstance(expr.slice, ast.Constant) and isinstance(expr.slice.value, str) and isinstance(v, ast.Name) \
                    and expr.slice.value in ("target", "attack", "tid", "foe", "rear", "targets", "target_id"):
                return r.add(STORED, "%s at %s" % (mod.seg(expr, 40), loc))
            return self.by_id_lookup(mod, fn, self.resolve(mod, fn, v, depth + 1, skip_node, seen), expr.slice, depth, skip_node, seen)
        if isinstance(expr, ast.Attribute):
            if expr.attr in ("units", "by_id"):
                return r.add(RAW, "%s at %s" % (mod.seg(expr, 40), loc))
            return r.add(STORED, "attribute %s at %s" % (mod.seg(expr, 40), loc))
        if isinstance(expr, (ast.ListComp, ast.GeneratorExp, ast.SetComp)):
            return self.resolve(mod, fn, expr.elt, depth + 1, skip_node, seen)
        if isinstance(expr, ast.DictComp):
            return self.resolve(mod, fn, expr.value, depth + 1, skip_node, seen)
        if isinstance(expr, (ast.Tuple, ast.List, ast.Set)):
            for e in expr.elts:
                r.merge(self.resolve(mod, fn, e, depth + 1, skip_node, seen))
            return r
        if isinstance(expr, ast.Dict):
            for e in expr.values:
                if e is not None:
                    r.merge(self.resolve(mod, fn, e, depth + 1, skip_node, seen))
            return r
        if isinstance(expr, ast.IfExp):
            r.merge(self.resolve(mod, fn, expr.body, depth + 1, skip_node, seen))
            return r.merge(self.resolve(mod, fn, expr.orelse, depth + 1, skip_node, seen))
        if isinstance(expr, ast.BoolOp):
            for v in expr.values:
                r.merge(self.resolve(mod, fn, v, depth + 1, skip_node, seen))
            return r
        if isinstance(expr, ast.BinOp):
            r.merge(self.resolve(mod, fn, expr.left, depth + 1, skip_node, seen))
            return r.merge(self.resolve(mod, fn, expr.right, depth + 1, skip_node, seen))
        if isinstance(expr, ast.Starred):
            return self.resolve(mod, fn, expr.value, depth + 1, skip_node, seen)
        if isinstance(expr, (ast.Compare, ast.JoinedStr, ast.UnaryOp)):
            return r.add(NEUTRAL, "value")
        if isinstance(expr, ast.Call):
            return self.resolve_call(mod, fn, expr, depth, skip_node, seen)
        return r.add(UNKNOWN, "%s at %s" % (type(expr).__name__, loc))

    def by_id_lookup(self, mod, fn, base, key, depth, skip_node, seen):
        """by_id[key]: the unit is the one the key names. When the key comes only from a clean or filtered unit of this
        tick (u["id"] with u from own()), the looked-up unit is that same dict: its origin is the key's origin."""
        if not base.items or any(c != RAW or "by_id" not in t for c, t in base.items if c != NEUTRAL):
            return base
        kr = self.resolve(mod, fn, key, depth + 1, skip_node, seen)
        kc = kr.classes()
        if kc and kc <= {CLEAN, FILT}:
            r = Res()
            for c, t in kr.items:
                if c != NEUTRAL:
                    r.add(c, "by_id lookup of an id taken from a clean unit | " + t)
            return r
        return base

    def resolve_call(self, mod, fn, c, depth, skip_node, seen):
        r = Res()
        f = c.func
        loc = "%s:%d" % (mod.name, c.lineno)
        nm = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else None)
        base = f.value if isinstance(f, ast.Attribute) else None
        if nm in CLEAN_ATTRS and isinstance(f, ast.Attribute):
            return r.add(CLEAN, "%s (Tactician.%s, top rule) at %s" % (mod.seg(c, 40), nm, loc))
        if nm in CLEAN_FUNCS:
            return r.add(CLEAN, "%s (exec alive filter) at %s" % (mod.seg(c, 40), loc))
        if isinstance(f, ast.Name) and nm in BUILTIN_PASS or (isinstance(f, ast.Name) and nm in ("filter",)):
            args = [a for a in c.args if not isinstance(a, ast.Lambda)]
            if nm == "filter" and c.args and isinstance(c.args[0], ast.Name) and ALIVE_RX.search(c.args[0].id):
                return r.add(FILT, "filter(%s, ...) at %s" % (c.args[0].id, loc))
            if nm in ("len", "sum", "any", "all", "round"):
                return r.add(NEUTRAL, "count")
            for a in args:
                r.merge(self.resolve(mod, fn, a, depth + 1, skip_node, seen))
            return r
        if isinstance(f, ast.Attribute) and nm in METH_PASS and base is not None:
            br = self.resolve(mod, fn, base, depth + 1, skip_node, seen)
            if nm == "get" and c.args:
                return self.by_id_lookup(mod, fn, br, c.args[0], depth, skip_node, seen)
            return br
        if isinstance(f, ast.Attribute) and nm in RAW_ATTR_CALLS and base is not None:
            refs = self.idx.modrefs(mod, base, fn)
            if "twai_enemyview" in refs or (isinstance(base, ast.Name) and mod.alias.get(base.id, ("", ""))[0] == "mod"
                                           and mod.alias[base.id][1] == "twai_enemyview"):
                return r.add(RAW, "%s at %s (enemy view memory or raw state)" % (mod.seg(c, 50), loc))
        # call of a function we can read: resolve its return expressions
        tgt = self.find_def(mod, c)
        if tgt is not None and depth < self.MAXDEPTH - 1:
            tm, tf = tgt
            key = (tm.name, tf.lineno, "ret")
            if key in seen:
                self.cuts += 1
                return r.add(NEUTRAL, "recursion")
            if key in self.memo:
                return Res(self.memo[key])
            seen2 = set(seen)
            seen2.add(key)
            rets = [n for n in ast.walk(tf) if isinstance(n, ast.Return) and n.value is not None and tm.enclosing_fn(n) is tf]
            if not rets:
                return r.add(NEUTRAL, "returns nothing")
            c0 = self.cuts
            for rn in rets:
                sub = self.resolve(tm, tf, rn.value, depth + 1, None, seen2)
                for cls, txt in sub.items:
                    r.add(cls, chain(cls, "%s() returns" % tf.name, txt))
            if self.cuts == c0 and not any(c == UNKNOWN and "depth limit" in t for c, t in r.items):
                self.memo[key] = list(r.items)
            return r
        return r.add(UNKNOWN, "call %s at %s" % (mod.seg(c, 50), loc))

    def find_def(self, mod, c):
        f = c.func
        if isinstance(f, ast.Name):
            al = mod.alias.get(f.id)
            if al and al[0] == "name":
                m2 = self.idx.mods.get(al[1])
                if m2:
                    for d in self.idx.defs.get(al[2], []):
                        if d[0] is m2 and d[0].cls_of(d[1]) is None:
                            return d
                return None
            for d in self.idx.defs.get(f.id, []):
                if d[0] is mod and d[0].cls_of(d[1]) is None:
                    return d
            return None
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
            al = mod.alias.get(f.value.id)
            if al and al[0] == "mod":
                m2 = self.idx.mods.get(al[1])
                if m2:
                    for d in self.idx.defs.get(f.attr, []):
                        if d[0] is m2 and d[0].cls_of(d[1]) is None:
                            return d
                return None
            ds = [d for d in self.idx.defs.get(f.attr, []) if d[0].cls_of(d[1]) is not None]
            if f.value.id == "self":
                own = [d for d in ds if d[0] is mod]
                if len(own) == 1:
                    return own[0]
            if len(ds) == 1:
                return ds[0]
        return None

    def resolve_name(self, mod, fn, name, depth, skip_node, seen):
        r = Res()
        var = name.id
        loc = "%s:%d" % (mod.name, name.lineno)
        g = self.guarded(mod, name, var, skip_node)
        if g is not None:
            return r.add(FILT, "%s filtered by an alive-style test at %s:%d" % (var, mod.name, g))
        if var in ("st", "state"):
            return r.add(RAW, "state dict %s at %s" % (var, loc))
        ds = [d for d in self.defs_of(mod, fn, var, name.lineno) if d[1] <= name.lineno] if fn is not None else []
        if fn is not None:
            pi = self.param_index(fn, var)
            if pi is not None and not ds:
                return self.resolve_param(mod, fn, var, pi, depth, seen, loc)
            if pi is not None and ds:
                # parameter re-assigned later: also follow the parameter
                r.merge(self.resolve_param(mod, fn, var, pi, depth, seen, loc))
        if not ds and fn is not None:
            ds = self.defs_of(mod, fn, var, name.lineno)   # loop-carried
        if not ds:
            # enclosing function (closure) or module level
            if fn is not None:
                outer = mod.enclosing_fn(fn)
                if outer is not None:
                    return r.merge(self.resolve_name_outer(mod, outer, var, name, depth, skip_node, seen))
            return r.add(UNKNOWN, "%s has no definition in scope at %s" % (var, loc))
        for kind, ln, val, node in ds:
            key = (mod.name, var, ln)
            if key in seen:
                continue
            seen2 = set(seen)
            seen2.add(key)
            if kind == "for" or kind == "comp":
                # guards of the loop / comprehension that bind var: a guard before the use counts, else the iterable
                sub = self.resolve(mod, fn, val, depth + 1, skip_node, seen2)
                if kind == "for":
                    gl = self._loop_guard(mod, node, var, name, skip_node)
                    if gl is not None:
                        r.add(FILT, "%s: loop guard at %s:%d" % (var, mod.name, gl))
                        continue
                for cls, txt in sub.items:
                    r.add(cls, chain(cls, "%s <- for %s in %s" % (var, var, mod.seg(val, 40)), txt))
            else:
                sub = self.resolve(mod, fn, val, depth + 1, skip_node, seen2)
                for cls, txt in sub.items:
                    r.add(cls, chain(cls, "%s = %s" % (var, mod.seg(val, 40)), txt))
        return r

    def _loop_guard(self, mod, fornode, var, use, skip_node):
        # guard statements inside the loop body before the use (handled by self.guarded on the way up); here: none
        return None

    def resolve_name_outer(self, mod, outer, var, name, depth, skip_node, seen):
        r = Res()
        ds = self.defs_of(mod, outer, var, 10 ** 9)
        pi = self.param_index(outer, var)
        if pi is not None and not ds:
            return self.resolve_param(mod, outer, var, pi, depth, seen, "%s:%d" % (mod.name, name.lineno))
        for kind, ln, val, node in ds:
            sub = self.resolve(mod, outer, val, depth + 1, skip_node, seen)
            for cls, txt in sub.items:
                r.add(cls, chain(cls, "%s (closure)" % var, txt))
        if not ds:
            r.add(UNKNOWN, "%s not found in closure at %s:%d" % (var, mod.name, name.lineno))
        return r

    def resolve_param(self, mod, fn, var, pi, depth, seen, loc):
        r = Res()
        if pi == "var":
            return r.add(UNKNOWN, "*args/**kwargs parameter %s" % var)
        key = (mod.name, fn.lineno, var, "param")
        if key in seen:
            self.cuts += 1
            return r.add(NEUTRAL, "recursion")
        if key in self.memo:
            return Res(self.memo[key])
        seen2 = set(seen)
        seen2.add(key)
        added = fn.name not in _ACTIVE
        _ACTIVE.add(fn.name)
        c0 = self.cuts
        try:
            res = self._resolve_param2(mod, fn, var, pi, depth, seen2, r)
        finally:
            if added:
                _ACTIVE.discard(fn.name)
        if self.cuts == c0 and not any(c == UNKNOWN and "depth limit" in t for c, t in res.items) and added:
            self.memo[key] = list(res.items)
        return res

    def _resolve_param2(self, mod, fn, var, pi, depth, seen2, r):
        sites, problems = self.idx.sites(mod, fn)
        if problems:
            for p in problems[:3]:
                r.add(UNKNOWN, "param %s of %s(): %s" % (var, fn.name, p))
            return r
        if not sites:
            return r.add(UNKNOWN, "param %s of %s(): no call site found (hook table, test only or dead)" % (var, fn.name))
        is_method = mod.cls_of(fn) is not None
        offset = 1 if is_method else 0
        for cm, call in sites:
            arg = self.arg_for(call, fn, var, pi, offset, cm)
            if arg == "MISSING":
                r.add(UNKNOWN, "param %s of %s(): omitted (default) at %s:%d" % (var, fn.name, cm.name, call.lineno))
                continue
            if arg is None:
                r.add(UNKNOWN, "param %s of %s(): *args at %s:%d" % (var, fn.name, cm.name, call.lineno))
                continue
            cfn = cm.enclosing_fn(call)
            sub = self.resolve(cm, cfn, arg, depth + 1, None, seen2)
            for cls, txt in sub.items:
                r.add(cls, chain(cls, "%s(%s) at %s:%d" % (fn.name, var, cm.name, call.lineno), txt))
        return r

    def arg_for(self, call, fn, var, pi, offset, cm):
        if any(isinstance(a, ast.Starred) for a in call.args) or any(k.arg is None for k in call.keywords):
            return None
        for k in call.keywords:
            if k.arg == var:
                return k.value
        if isinstance(pi, int):
            idx = pi - offset
            # `obj.method(...)` passes self implicitly; `Class.method(self, ...)` is not handled (rare)
            if offset == 0 and isinstance(call.func, ast.Attribute):
                idx = pi
            if 0 <= idx < len(call.args):
                return call.args[idx]
        return "MISSING"


# ----------------------------------------------------------------------------------------------- the rout theme
def classify_check(mod, node):
    """node: the Constant 'routing'. Returns dict(kind, recv, polarity)."""
    p = mod.par[node]
    d = dict(kind="other", recv=None, check=None)
    if isinstance(p, ast.Subscript) and p.slice is node:
        d["kind"] = "sub_load" if isinstance(p.ctx, ast.Load) else "sub_store"
        d["recv"] = p.value
        d["check"] = p
    elif isinstance(p, ast.Call) and isinstance(p.func, ast.Attribute) and p.func.attr == "get" and p.args and p.args[0] is node:
        d["kind"] = "get"
        d["recv"] = p.func.value
        d["check"] = p
    elif isinstance(p, ast.Dict):
        d["kind"] = "dictkey" if node in p.keys else "dictval"
    elif isinstance(p, ast.Compare):
        d["kind"] = "compare"
    elif isinstance(p, ast.IfExp):
        d["kind"] = "status_text"
    elif isinstance(p, (ast.Tuple, ast.List, ast.Set)):
        d["kind"] = "tuple_const"
    return d


def polarity(mod, check):
    """GUARD (drops or skips routing units), WANT (selects routing units), OTHER (value use). Counts the `not` flips
    above the check and looks at what the boolean expression decides (comprehension filter, early exit, branch)."""
    n = check
    flips = 0
    while n in mod.par:
        p = mod.par[n]
        if isinstance(p, ast.UnaryOp) and isinstance(p.op, ast.Not):
            flips += 1
            n = p
            continue
        if isinstance(p, ast.BoolOp):
            n = p
            continue
        break
    anc = n
    while anc in mod.par:
        pp = mod.par[anc]
        if isinstance(pp, ast.comprehension) and anc in pp.ifs:
            return ("GUARD" if flips % 2 == 1 else "WANT"), "comprehension filter"
        if isinstance(pp, ast.If) and anc is pp.test:
            if _exits(pp.body):
                return ("GUARD" if flips % 2 == 0 else "WANT"), "early exit when true"
            return ("GUARD" if flips % 2 == 1 else "WANT"), "branch taken when true"
        if isinstance(pp, (ast.IfExp, ast.While, ast.Assert)) and anc is pp.test:
            return ("GUARD" if flips % 2 == 1 else "WANT"), "condition"
        if isinstance(pp, ast.Call) and isinstance(pp.func, ast.Name) and pp.func.id in ("any", "all", "sum", "len", "sorted", "min", "max"):
            return ("GUARD" if flips % 2 == 1 else "WANT"), "inside " + pp.func.id
        if isinstance(pp, (ast.GeneratorExp, ast.ListComp, ast.SetComp)) and anc is pp.elt:
            return ("GUARD" if flips % 2 == 1 else "WANT"), "element test"
        if isinstance(pp, (ast.Return, ast.Assign, ast.Expr, ast.AugAssign, ast.AnnAssign)):
            return ("GUARD" if flips % 2 == 1 else "WANT"), "value"
        if isinstance(pp, ast.stmt):
            break
        anc = pp
    return "OTHER", "value"


def hop1(mod, node, recv):
    """The source expression of the checked variable one hop back (text)."""
    if recv is None:
        return ""
    if isinstance(recv, ast.Name):
        fn = mod.enclosing_fn(node)
        tr = None
        return recv.id
    return mod.seg(recv, 50)


class RoutScan(object):
    def __init__(self):
        self.idx = Index()
        _IDX[0] = self.idx
        self.tr = Tracer(self.idx)
        self.ov = None

    def rows(self):
        rows = []
        for m in self.idx.mods.values():
            for n in ast.walk(m.tree):
                if isinstance(n, ast.Constant) and n.value == "routing" and n.lineno not in m.docs:
                    info = classify_check(m, n)
                    fn = m.enclosing_fn(n)
                    row = dict(file=m.name + ".py", line=n.lineno, func=m.qual(fn) if fn else "<module>", kind=info["kind"],
                               text=" ".join(m.lines[n.lineno - 1].split())[:150])
                    if info["kind"] in ("get", "sub_load"):
                        chk = info["check"]
                        pol, why = polarity(m, chk)
                        row["polarity"] = pol
                        row["pol_why"] = why
                        _ACTIVE.clear()
                        if fn is not None:
                            _ACTIVE.add(fn.name)
                        res = self.tr.resolve(m, fn, info["recv"], 0, skip_node=chk) if fn is not None else Res().add(UNKNOWN, "module level")
                        row["recv"] = m.seg(info["recv"], 60)
                        row["res"] = res
                        row["bucket"], row["origin"] = self.bucket(res, pol)
                    rows.append(row)
        rows.sort(key=lambda r: (r["file"], r["line"]))
        return rows

    @staticmethod
    def bucket(res, pol):
        bad = res.bad()
        unk = res.unknown()
        cls = res.classes()
        if not cls:
            return "unsure", "no origin found"
        if bad:
            return ("behaviour?" if pol == "WANT" else "different input"), "; ".join(sorted({t for _, t in bad}))[:300]
        if unk:
            return "unsure", "; ".join(sorted({t for _, t in unk}))[:300]
        return "covered?", "; ".join(sorted({t for c, t in res.items if c != NEUTRAL}))[:300]


def helper_defs(idx):
    """alive-style helper definitions (one row per definition) for T01."""
    out = []
    for name, lst in idx.defs.items():
        if not ALIVE_RX.search(name):
            continue
        for m, fn in lst:
            body = "\n".join(m.lines[fn.lineno - 1:fn.end_lineno])
            if "routing" in body or "alive" in body:
                out.append((m.name, fn.lineno, m.qual(fn), " ".join(m.lines[fn.end_lineno - 2:fn.end_lineno]).strip()[:140], body.count("routing")))
    return sorted(out)


def test_impact(mod_name):
    """tests that import the module and set routing True (file names)."""
    res = []
    for p in glob.glob(os.path.join(TESTS, "test_*.py")):
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                s = f.read()
        except OSError:
            continue
        if mod_name in s and re.search(r"""["']routing["']\s*:\s*True|routing\s*=\s*True""", s):
            res.append(os.path.basename(p))
    return res


def load_verdicts():
    if os.path.exists(VERDICTS):
        with open(VERDICTS, encoding="utf-8") as f:
            return json.load(f)
    return {}


def trace_text(rows):
    out = []
    for r in rows:
        if r["kind"] in ("get", "sub_load"):
            out.append("%s:%d [%s] %s | %s %s | recv %s | %s -> %s" % (r["file"], r["line"], r["func"], r["text"][:80], r["polarity"],
                                                                      r["pol_why"], r["recv"], r["bucket"], r["origin"][:200]))
    return "\n".join(out)



# ----------------------------------------------------------------------------------------------- T01 builder
TOP_TERMS = ("tac.own", "self.own", "tac.foes", "self.foes", "with_role", "visible_foes")


def short_origin(res, limit=170):
    """One short text for the origin column: the distinct terminal sources (clean ones short, bad ones with their hop)."""
    seen = []
    for c, t in res.items:
        if c == NEUTRAL:
            continue
        t = re.sub(r"\((Tactician\.(own|foes|with_role)), top rule\)", r"[\1]", t)
        t = t.replace("at twai_", "@")
        if t not in seen:
            seen.append(t)
    txt = " ;; ".join(seen)
    return txt if len(txt) <= limit else txt[: limit - 3] + "..."


def classify_row(r, verd):
    """Final verdict, proof text. Hand overrides in T01_verdicts.json win."""
    key = "%s:%d" % (r["file"], r["line"])
    ov = (verd.get("overrides") or {}).get(key)
    if ov:
        return ov["verdict"], ov.get("proof", "hand verdict")
    if r["kind"] not in ("get", "sub_load"):
        return "n/a", "not a check (%s)" % r["kind"]
    b = r["bucket"]
    res = r["res"]
    cls = res.classes()
    if b == "covered?" and key not in set(verd.get("read_covered") or ()):
        return "unsure", "traced as covered, but the chain was not read by hand yet (add the key to read_covered in T01_verdicts.json after reading)"
    if b == "covered?":
        n_f = sum(1 for c, _ in res.items if c == FILT)
        kind = "local earlier alive test on the same variable" if n_f and not (cls & {CLEAN}) else "top rule list"
        extra = " (positive test on a clean list: always false)" if r["polarity"] == "WANT" else ""
        return "covered", "every call path brings %s units only: %s%s" % (kind, short_origin(res, 120), extra)
    if b == "different input":
        bad = res.bad()
        return "different input", "raw source on a path: %s" % (bad[0][1][:150] if bad else "")
    if b == "behaviour?":
        return "behaviour", "the check selects routing units (positive test) on a raw list: the rule needs them; %s" % (
            short_origin(res, 110))
    un = res.unknown()
    return "unsure", "not proven: %s" % (un[0][1].split(" | ")[-1][:150] if un else "no origin found")


def guard_text(sc, r):
    ov = sc.overlay_ann
    mod = r["file"][:-3]
    for key in ("fn:%s.%s" % (mod, r["func"]), "fn:%s.%s" % (mod, r["func"].split(".")[-1])):
        a = ov.get(key)
        if a:
            return (a.get("summary") or "")[:110]
    return r["func"]


def line_saving(r, src_line):
    """Rough estimate of source lines that go with the check: 2 for a stand-alone `if ...routing...: continue`, 1 when the
    line is only the check, else 0 (a conjunct gets shorter)."""
    t = src_line.strip()
    if re.match(r"^if (not )?[\w\[\]\"'\.]+\.get\(\"routing\"\):$", t) or re.match(r"^if [\w\[\]\"'\.]+\[\"routing\"\]:$", t):
        return 2
    if re.match(r"^(and|or)?\s*\(?(not )?[\w\[\]\"'\.]+(\.get\(\"routing\"\)|\[\"routing\"\])\)?[\]\):,]*$", t):
        return 1
    return 0



def alive_call_stats(sc):
    """Calls of an alive-style helper that really tests routing, with the origin of its first argument traced the same way
    as a routing check (skip_node = the call itself). Returns (total, covered, per-module covered Counter, unsure)."""
    tot = cov = uns = 0
    per = collections.Counter()
    for nm, lst in sc.idx.calls.items():
        if not ALIVE_RX.search(nm):
            continue
        for cm, call in lst:
            if not alive_ok(cm, call) or not call.args:
                continue
            arg = call.args[0]
            if isinstance(arg, ast.Name) and arg.id in ("tac", "self") and len(call.args) > 1:
                arg = call.args[1]
            fn = cm.enclosing_fn(call)
            if fn is None:
                continue
            tot += 1
            _ACTIVE.clear()
            _ACTIVE.add(fn.name)
            res = sc.tr.resolve(cm, fn, arg, 0, skip_node=call)
            b, _ = RoutScan.bucket(res, "GUARD")
            if b == "covered?":
                cov += 1
                per[cm.name] += 1
            elif b == "unsure":
                uns += 1
    return tot, cov, per, uns


def build_t01(sc, rows):
    verd = load_verdicts()
    sc.overlay_ann = load_overlay()["annotations"]
    out = []
    table = []
    counts = collections.Counter()
    by_mod = collections.defaultdict(list)
    saving = 0
    n = 0
    for r in rows:
        v, proof = classify_row(r, verd)
        r["verdict"], r["proof"] = v, proof
        if v == "n/a":
            continue
        n += 1
        r["id"] = "T01-%03d" % n
        counts[v] += 1
        mname = r["file"][:-3]
        if v == "covered":
            by_mod[mname].append(r)
            m = sc.idx.mods[mname]
            saving += line_saving(r, m.lines[r["line"] - 1])
        chk = r["text"].replace("|", "/")
        table.append((r, chk))
    # test impact for covered modules
    impact = {}
    for mname in by_mod:
        t = test_impact(mname)
        if t:
            impact[mname] = t
    helpers = helper_defs(sc.idx)
    ncalls = collections.Counter()
    for nm, lst in sc.idx.calls.items():
        if ALIVE_RX.search(nm):
            for cm, call in lst:
                if alive_ok(cm, call):
                    ncalls[cm.name] += 1
    total = sum(counts.values())
    out.append("# T01 rout: every code line that checks a unit's routing state")
    out.append("")
    out.append("Generated by `python twai_dev/tools/p2b_scan.py rout --t01 --out twai_dev/docs/sysmap/p2b/T01_rout.md` (about 3 to 4 min: run it in the background). "
               "Source: the AST of every `twai_mod/code/*.py` (%d modules): each `u[\"routing\"]` and `u.get(\"routing\")` read is one row; "
               "the checked variable is traced back hop by hop (loop variable to iterable, assignment to value, parameter to every call site "
               "found by module alias, `_mod(\"x\")`, `sys.modules` and class-method names) until a top rule (TOP_RULES.md) or a raw source. " % len(sc.idx.mods))
    out.append("Hand verdicts and corrections: `T01_verdicts.json` (same folder). Nothing under `twai_mod/` was changed.")
    out.append("")
    out.append("## 1. Verdicts")
    out.append("")
    out.append("- **covered**: the unit comes only from `tac.own()` / `tac.foes()` / `tac.with_role()` / the executor's `visible_foes` / a list "
               "already filtered by an alive-style test in the same function, on EVERY call path found. Removing the check cannot change a result "
               "(a positive test on such a list is always false). Tests that put `routing: True` into a module's input are listed per module in section 3.")
    nread = len(verd.get("read_covered") or ())
    out.append("  A row is shown as covered only when its traced chain was READ by a person (%d keys in `read_covered` of `T01_verdicts.json`); "
               "a traced-covered row not in that list shows as unsure." % nread)
    out.append("- **different input**: at least one path brings raw units (`st[\"units\"]`, `st[\"by_id\"]`, enemy-view memory `VI.*` incl. ghosts that keep the last seen routing flag, "
               "an attribute or stored id, `ctx` dicts). The check stays.")
    out.append("- **behaviour**: the check is the point of the rule (it selects or counts routing units, e.g. pursuit, rally, report) or it is not a unit check.")
    out.append("- **unsure**: not proven; the proof column says what is missing (mostly: a caller reached only through a hook table, an ambiguous method name or a `getattr`).")
    out.append("")
    out.append("| verdict | rows | share |")
    out.append("|---|---|---|")
    for k in ("covered", "different input", "behaviour", "unsure"):
        out.append("| %s | %d | %d%% |" % (k, counts.get(k, 0), round(100.0 * counts.get(k, 0) / max(total, 1))))
    out.append("| total checks | %d | |" % total)
    out.append("")
    nn = sum(1 for r in rows if r["kind"] not in ("get", "sub_load"))
    acs = alive_call_stats(sc)
    out.append("Alive-style helper CALLS (not rowed, same tracer, first argument): %d call sites, %d of them on a clean origin (same rule as `covered`, traced only, chains NOT read by hand), %d unsure; top modules with such calls: %s." % (
        acs[0], acs[1], acs[3], ", ".join("%s %d" % kv for kv in acs[2].most_common(8))))
    out.append("")
    out.append("Not checks (listed in section 6): %d code lines mention the key as dict key, status text or table entry. "
               "Alive-style helper definitions: %d (section 4). Calls of a helper that really tests routing (counted, not rowed): %d in %d modules." % (
                   nn, len(helpers), sum(ncalls.values()), len(ncalls)))
    out.append("")
    out.append("Residual risk of every `covered` row: the call-site search follows module aliases, `_mod(\"constant\")`, `sys.modules.get(\"constant\")`, positional "
               "`A, B = (_mod(n) for n in (...))` and class-method names that are unique. A call through a loader with a variable module name "
               "(`_mod(name).f(...)`, `getattr(_mod(mod), fn)`, the `twai_ladder` POST table, `twai_command` EXTENSIONS) is detected only when the target module is named in a list or tuple "
               "literal somewhere; such a caller turns the row into unsure. A caller reached any other way (e.g. a method of an object stored in a dict) would be missed.")
    out.append("")
    out.append("## 2. Covered checks per module, and what could go")
    out.append("")
    out.append("Estimated source lines that disappear if every covered check is removed: **about %d lines** (stand-alone `if ...: continue` counts 2, "
               "a line that only holds the check 1). The other %d covered checks are conjuncts inside a longer condition: the condition gets shorter, no line goes. "
               "So the pilot's gain is mostly clearer code, not many lines; the real value is the proof that the top rules decide rout once." % (
                   saving, counts.get("covered", 0)))
    out.append("")
    out.append("| module | covered | lines (file:line) |")
    out.append("|---|---|---|")
    for mname, rs in sorted(by_mod.items(), key=lambda kv: -len(kv[1])):
        out.append("| %s | %d | %s |" % (mname, len(rs), ", ".join(str(x["line"]) for x in rs)))
    out.append("")
    out.append("## 3. Test impact of the covered modules")
    out.append("")
    out.append("Tests under `twai_dev/tests` that import the module name and write `\"routing\": True` or `routing=True` somewhere "
               "(the P2b gate: such a test may feed the module a raw routing unit that the top rule would have dropped). Modules not listed: no such test found by grep.")
    out.append("")
    for mname, t in sorted(impact.items()):
        out.append("- %s: %s" % (mname, ", ".join(t[:6]) + (" ..." if len(t) > 6 else "")))
    if not impact:
        out.append("- none found")
    out.append("")
    out.append("## 4. Alive-style helper definitions (one row each, calls are not rowed)")
    out.append("")
    out.append("| file:line | function | body ends | routing reads |")
    out.append("|---|---|---|---|")
    for m, ln, q, tail, nr in helpers:
        out.append("| %s.py:%d | %s | %s | %d |" % (m, ln, q, tail.replace("|", "/")[:120], nr))
    out.append("")
    out.append("Helpers without a routing read (men only, e.g. `twai_armycensus._alive`, `twai_fatigue._alive`, `twai_strikelane._alive`) are NOT guards: "
               "the tracer does not count them. Calls of the helpers that do test routing: " + ", ".join(
                   "%s %d" % kv for kv in ncalls.most_common(12)) + " (top 12 modules).")
    out.append("")
    out.append("## 5. The table")
    out.append("")
    out.append("Columns: id, file:line, the check (source line), what it guards (overlay summary of the function), origin of the unit (traced), verdict, proof.")
    out.append("")
    out.append("| id | file:line | check | guards | origin | verdict | proof |")
    out.append("|---|---|---|---|---|---|---|")
    for r, chk in table:
        out.append("| %s | %s:%d | `%s` | %s | %s | %s | %s |" % (
            r["id"], r["file"], r["line"], chk[:100].replace("`", "'"), guard_text(sc, r).replace("|", "/"),
            short_origin(r["res"]).replace("|", "/") if "res" in r else "", r["verdict"], r["proof"].replace("|", "/")[:200]))
    out.append("")
    out.append("## 6. Not checks (key used as dict key, status text, table entry)")
    out.append("")
    for r in rows:
        if r["kind"] not in ("get", "sub_load"):
            out.append("- %s:%d [%s] %s: `%s`" % (r["file"], r["line"], r["func"], r["kind"], r["text"][:110].replace("`", "'")))
    return "\n".join(out)


# ----------------------------------------------------------------------------------------------- writer mode (T02, T03)
# `writers <attr>[,<attr>...]` lists every code line that WRITES a state attribute (assignment, augmented assignment,
# item store, set / dict mutation, setattr, __dict__ store) with the receiver type, the enclosing function and the
# CONDITIONS under which the line runs: the enclosing if / while tests (in the body: the test, in the else branch: not
# the test) and every earlier `if <test>: return / continue / break / raise` of the same blocks (needs: not <test>).
# `writers --emit withdraw` lists the places that make a withdraw or rout order: groups with "task": "withdraw", calls of
# wd_group / wd_edge_group, order tuples ("withdraw",) / ("rout",), order text ",withdraw".
# `hooks [<name>]` lists the hook tables (string tuples that name modules, the Index.tabs registry) that name a function.
# Additive: nothing here changes the rout tracer.
RECV_NAMES = {"tac": "Tactician", "tactician": "Tactician", "self.tac": "Tactician", "ex": "Executor", "executor": "Executor",
              "T": "module:twai_tactics"}
MUT_METHODS = {"add", "discard", "remove", "update", "pop", "clear", "append", "extend", "setdefault", "popitem",
               "difference_update", "intersection_update", "__setitem__"}


class TypeMap(object):
    """Receiver type map: tac -> Tactician, ex -> Executor, self -> its class, self.<attr> -> the class assigned to the
    attribute in the class body (self.x = Cls(...) or self.x = mod.Cls(...)), module alias -> module:<name>."""

    def __init__(self, idx):
        self.idx = idx
        self.cls_names = set()
        for m in idx.mods.values():
            for n in ast.walk(m.tree):
                if isinstance(n, ast.ClassDef):
                    self.cls_names.add(n.name)
        self.attr_type = {}        # (module, class, attr) -> class name
        for m in idx.mods.values():
            for n in ast.walk(m.tree):
                if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call):
                    f = n.value.func
                    cn = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else None)
                    if cn in self.cls_names:
                        for t in n.targets:
                            if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self":
                                fn = m.enclosing_fn(n)
                                c = m.cls_of(fn) if fn is not None else None
                                if c is not None:
                                    self.attr_type[(m.name, c.name, t.attr)] = cn

    def of(self, m, node):
        """Type label of the receiver expression `node` seen from module m."""
        if isinstance(node, ast.Name):
            if node.id == "self":
                fn = m.enclosing_fn(node)
                c = m.cls_of(fn) if fn is not None else None
                if c is not None:
                    return c.name
            if node.id in RECV_NAMES:
                return RECV_NAMES[node.id]
            al = m.alias.get(node.id)
            if al and al[0] == "mod":
                return "module:" + al[1]
            if al and al[0] == "name":
                return "import:%s.%s" % (al[1], al[2])
            return "?" + node.id
        if isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name) and node.value.id == "self":
                fn = m.enclosing_fn(node)
                c = m.cls_of(fn) if fn is not None else None
                if c is not None:
                    t = self.attr_type.get((m.name, c.name, node.attr))
                    if t:
                        return t
                    if c.name == "Tactician" and node.attr == "tac":
                        return "Tactician"
            if node.attr in ("tac", "tactician") and not isinstance(node.value, ast.Call):
                return "Tactician"          # sa.tac, self.tac, cmd.tac: the tactician by name
            if node.attr in ("ex", "executor") and not isinstance(node.value, ast.Call):
                return "Executor"
            base = self.of(m, node.value)
            return "%s.%s" % (base, node.attr)
        if isinstance(node, ast.Call):
            return "call"
        return "?"


def _attr_of_target(t, attrs):
    """(attribute name, receiver node, how) when the store target t writes one of attrs, else None."""
    if isinstance(t, ast.Attribute) and t.attr in attrs:
        return t.attr, t.value, "assign"
    if isinstance(t, ast.Subscript):
        v = t.value
        if isinstance(v, ast.Attribute) and v.attr in attrs:
            return v.attr, v.value, "item store"
        if isinstance(v, ast.Attribute) and v.attr == "__dict__":
            k = t.slice
            if isinstance(k, ast.Constant) and k.value in attrs:
                return k.value, v.value, "__dict__ store"
    if isinstance(t, (ast.Tuple, ast.List)):
        for e in t.elts:
            r = _attr_of_target(e, attrs)
            if r:
                return r
    return None


def conditions(m, node):
    """List of condition strings that must hold for `node` to run (in source order, outermost first)."""
    out = []
    cur = node
    while cur in m.par:
        p = m.par[cur]
        if isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef)):
            blocks = [("body", p.body)]
        else:
            blocks = []
        if isinstance(p, ast.If):
            if cur in p.body:
                out.append(("if", m.seg(p.test, 150), p.lineno))
            elif cur in p.orelse:
                out.append(("else of", m.seg(p.test, 150), p.lineno))
        elif isinstance(p, (ast.While, ast.For)):
            if isinstance(p, ast.While) and cur in p.body:
                out.append(("while", m.seg(p.test, 150), p.lineno))
            elif isinstance(p, ast.For) and cur in p.body:
                out.append(("for", m.seg(p.target, 40) + " in " + m.seg(p.iter, 80), p.lineno))
        elif isinstance(p, ast.IfExp):
            out.append(("ifexp", m.seg(p.test, 150), p.lineno))
        elif isinstance(p, ast.BoolOp):
            pass
        # earlier guard statements in the same block: if <test>: return / continue / break / raise
        for fld in ("body", "orelse", "finalbody"):
            blk = getattr(p, fld, None)
            if isinstance(blk, list) and cur in blk:
                for s in blk[: blk.index(cur)]:
                    if isinstance(s, ast.If) and not s.orelse and s.body and _exits(s.body):
                        if isinstance(s.test, ast.UnaryOp) and isinstance(s.test.op, ast.Not):
                            out.append(("unless_not", m.seg(s.test.operand, 150), s.lineno))
                        else:
                            out.append(("unless", m.seg(s.test, 150), s.lineno))
        if isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef)):
            break
        cur = p
    out.reverse()
    return out


def cond_text(conds):
    parts = []
    for k, t, _l in conds:
        if k in ("if", "while", "for", "ifexp"):
            parts.append(("%s " % k if k != "if" else "") + t)
        else:
            parts.append("not (%s)%s" % (t, "" if k == "unless" else " [else branch]") if k != "unless_not" else t)
    return " AND ".join(parts)


def _alias_attr(value, attrs):
    """attr name when `value` is X.attr, getattr(X, "attr"[, d]) or one of those `or`-ed with a default, else None."""
    if isinstance(value, ast.BoolOp) and isinstance(value.op, ast.Or) and value.values:
        value = value.values[0]
    if isinstance(value, ast.Attribute) and value.attr in attrs:
        return value.attr, value.value
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "getattr" and len(value.args) >= 2 \
            and isinstance(value.args[1], ast.Constant) and value.args[1].value in attrs:
        return value.args[1].value, value.args[0]
    return None


def write_rows(idx, tm, attrs):
    """Every write of one of `attrs`: dict rows sorted by module and line. A local name bound to the attribute inside the
    same function (ho = tac.hands_off; ho.add(x)) is followed too (row how: ".add() via alias ho")."""
    rows = []
    attrs = set(attrs)
    for m in idx.mods.values():
        aliases = {}                    # (function node, local name) -> (attr, receiver node)
        for n in ast.walk(m.tree):
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                r = _alias_attr(n.value, attrs)
                if r:
                    aliases[(m.enclosing_fn(n), n.targets[0].id)] = r
        for n in ast.walk(m.tree):
            hit = None
            if aliases and isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in MUT_METHODS \
                    and isinstance(n.func.value, ast.Name):
                r = aliases.get((m.enclosing_fn(n), n.func.value.id))
                if r:
                    hit = (r[0], r[1], ".%s() via alias %s" % (n.func.attr, n.func.value.id))
            elif aliases and isinstance(n, (ast.Assign, ast.AugAssign)):
                tg = n.targets[0] if isinstance(n, ast.Assign) else n.target
                if isinstance(tg, ast.Subscript) and isinstance(tg.value, ast.Name):
                    r = aliases.get((m.enclosing_fn(n), tg.value.id))
                    if r:
                        hit = (r[0], r[1], "item store via alias %s" % tg.value.id)
            if hit:
                fn = m.enclosing_fn(n)
                rows.append({"mod": m.name, "line": n.lineno, "fn": m.qual(fn) if fn is not None else "<module>",
                             "attr": hit[0], "recv": tm.of(m, hit[1]), "how": hit[2], "stmt": m.seg(n, 130),
                             "conds": conditions(m, n), "fnnode": fn, "m": m})
                continue
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    hit = _attr_of_target(t, attrs)
                    if hit:
                        break
            elif isinstance(n, (ast.AugAssign, ast.AnnAssign)):
                hit = _attr_of_target(n.target, attrs)
            elif isinstance(n, ast.Call):
                f = n.func
                if isinstance(f, ast.Attribute) and f.attr in MUT_METHODS:
                    v = f.value
                    if isinstance(v, ast.Attribute) and v.attr in attrs:
                        hit = (v.attr, v.value, "." + f.attr + "()")
                    elif isinstance(v, ast.Attribute) and v.attr == "__dict__" and n.args and isinstance(n.args[0], ast.Constant) \
                            and n.args[0].value in attrs:
                        hit = (n.args[0].value, v.value, "__dict__." + f.attr + "()")
                elif isinstance(f, ast.Name) and f.id == "setattr" and len(n.args) >= 2 and isinstance(n.args[1], ast.Constant) \
                        and n.args[1].value in attrs:
                    hit = (n.args[1].value, n.args[0], "setattr")
            if not hit:
                continue
            fn = m.enclosing_fn(n)
            rows.append({"mod": m.name, "line": n.lineno, "fn": m.qual(fn) if fn is not None else "<module>",
                         "attr": hit[0], "recv": tm.of(m, hit[1]), "how": hit[2], "stmt": m.seg(n, 130),
                         "conds": conditions(m, n), "fnnode": fn, "m": m})
    rows.sort(key=lambda r: (r["mod"], r["line"]))
    return rows


def read_rows(idx, tm, attrs):
    """Every READ of one of `attrs` (attribute load, getattr(x, "attr", ...), hasattr): the skip guards of other modules."""
    rows = []
    attrs = set(attrs)
    for m in idx.mods.values():
        for n in ast.walk(m.tree):
            hit = None
            if isinstance(n, ast.Attribute) and n.attr in attrs and isinstance(n.ctx, ast.Load):
                p = m.par.get(n)
                if isinstance(p, ast.Call) and p.func is n:
                    continue
                if isinstance(p, ast.Attribute) and p.value is n and p.attr in MUT_METHODS:
                    continue
                hit = (n.attr, n.value, "read")
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("getattr", "hasattr") and len(n.args) >= 2 \
                    and isinstance(n.args[1], ast.Constant) and n.args[1].value in attrs:
                hit = (n.args[1].value, n.args[0], n.func.id)
            if not hit or n.lineno in m.docs:
                continue
            fn = m.enclosing_fn(n)
            rows.append({"mod": m.name, "line": n.lineno, "fn": m.qual(fn) if fn is not None else "<module>", "attr": hit[0],
                         "recv": tm.of(m, hit[1]), "how": hit[2], "stmt": m.seg(m.par.get(n, n), 130), "conds": [],
                         "fnnode": fn, "m": m})
    rows.sort(key=lambda r: (r["mod"], r["line"]))
    return rows


EMIT_KINDS = {"withdraw": ("withdraw", "rout")}


def emit_rows(idx, tm, kind):
    """Places that make a withdraw / rout order or group (see the header comment)."""
    words = EMIT_KINDS[kind]
    rows = []
    for m in idx.mods.values():
        for n in ast.walk(m.tree):
            how = None
            if isinstance(n, ast.Dict):
                for k, v in zip(n.keys, n.values):
                    if isinstance(k, ast.Constant) and k.value == "task" and isinstance(v, ast.Constant) and v.value in words:
                        how = 'group "task": "%s"' % v.value
            elif isinstance(n, ast.Call):
                f = n.func
                nm = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else None)
                if nm in ("wd_group", "wd_edge_group"):
                    how = "call %s" % nm
            elif isinstance(n, ast.Tuple) and n.elts and isinstance(n.elts[0], ast.Constant) and n.elts[0].value in words \
                    and isinstance(m.par.get(n), ast.Return):
                how = 'order tuple ("%s", ...)' % n.elts[0].value
            elif isinstance(n, ast.Constant) and isinstance(n.value, str) and re.search(r",\s*(withdraw|rout)\s*(,|$)", n.value) \
                    and len(n.value) < 40 and n.lineno not in m.docs:
                how = 'order text %r' % n.value
            if not how:
                continue
            fn = m.enclosing_fn(n)
            rows.append({"mod": m.name, "line": n.lineno, "fn": m.qual(fn) if fn is not None else "<module>", "attr": kind,
                         "recv": "-", "how": how, "stmt": m.seg(m.par.get(n, n) if isinstance(n, ast.Constant) else n, 130),
                         "conds": conditions(m, n), "fnnode": fn, "m": m})
    rows.sort(key=lambda r: (r["mod"], r["line"]))
    return rows


def hook_rows(idx, name):
    """Hook-table registry: where is `name` (a function name) listed in a string table that also names modules."""
    out = []
    for (m, line, modname) in idx.tabs.get(name, []):
        out.append("%s:%d table names module %s" % (m.name, line, modname))
    for (m, line, al) in idx.strs.get(name, []):
        out.append("%s:%d getattr(module, %r)" % (m.name, line, name))
    return out


def writers_text(attrs=None, emit=None, readers=False):
    idx = Index()
    tm = TypeMap(idx)
    rows = emit_rows(idx, tm, emit) if emit else (read_rows(idx, tm, attrs) if readers else write_rows(idx, tm, attrs))
    head = "# %s of %s: %d rows (working tree)\n" % ("readers" if readers else "writers", ",".join(attrs) if attrs else "emit " + emit,
                                                   len(rows))
    lines = [head]
    for r in rows:
        hk = hook_rows(idx, r["fn"].split(".")[-1]) if r["fnnode"] is not None else []
        lines.append("- %s:%d [%s] fn %s | recv %s | %s `%s`" % (r["mod"], r["line"], r["attr"], r["fn"], r["recv"], r["how"],
                                                              r["stmt"]))
        if not readers:
            lines.append("    when: %s" % (cond_text(r["conds"]) or "(always, no guard in this function)"))
        if hk:
            lines.append("    hook table: " + "; ".join(hk[:3]))
    return "\n".join(lines)


def hook_tables(idx):
    """Hook table definitions: (module, line, variable, [module names it lists, with the function names beside them])."""
    out = []
    for m in idx.mods.values():
        for n in ast.walk(m.tree):
            if not (isinstance(n, ast.Assign) and isinstance(n.value, (ast.Tuple, ast.List, ast.Dict))):
                continue
            tg = n.targets[0]
            nm = tg.id if isinstance(tg, ast.Name) else (tg.attr if isinstance(tg, ast.Attribute) else None)
            if nm is None:
                continue
            found = []
            for e in ast.walk(n.value):
                if isinstance(e, (ast.Tuple, ast.List)):
                    sv = [x.value for x in e.elts if isinstance(x, ast.Constant) and isinstance(x.value, str)]
                    mods = [v for v in sv if v in idx.mods_names]
                    if mods and len(sv) >= 2:
                        found.append("%s(%s)" % (mods[0], ",".join(v for v in sv if v != mods[0])[:50]))
            if len(found) >= 2:
                out.append((m.name, n.lineno, nm, found))
    return sorted(out)


def hooks_text(name=None):
    idx = Index()
    if not name:
        rows = hook_tables(idx)
        return "# hook tables (string tables that name modules): %d\n" % len(rows) + "\n".join(
            "- %s:%d %s: %d entries: %s" % (a, b, c, len(d), ", ".join(d)[:230]) for a, b, c, d in rows)
    rows = hook_rows(idx, name)
    return "# hook table registry for %s\n" % name + ("\n".join("- " + x for x in rows) if rows else "(none)")


# ===================================================================================================== scope mode
# SCOPE: where and when a rule counts (twai_dev/docs/sysmap/SCOPE.md). Five axes; a missing axis means "any".
# Over-wide is the safe error (it only makes two scopes overlap); every guess that is not sure stays wide.
KARTE_AREAS = os.path.join(ROOT, "twai_dev", "docs", "karte", "areas.json")
SYSMAP_AREAS = os.path.join(ROOT, "twai_dev", "docs", "sysmap", "areas_sysmap.json")
SCOPE_REPORT = os.path.join(P2B, "SCOPE_REPORT.md")
DECISIONS = os.path.join(P2B, "OWNER_DECISIONS.md")

AX_KIND = ("field", "village", "city", "siege_att", "siege_def", "sally", "naval", "landing", "fort")
AX_SIDE = ("attacker", "defender")
AX_PHASE = ("deploy", "approach", "contact", "endgame")
AX_AREA = ("street", "wall", "gate", "open", "outside")
MOBILITY = ("foot", "rider", "elephant", "ship")
UROLE = ("melee", "missile", "general")
CELLS = frozenset((m_, r_) for m_ in MOBILITY for r_ in UROLE)
# unit token -> the (mobility, role) cells it covers; "missile cavalry" is the one cell (rider, missile)
UNIT_TOK = {t: frozenset(c for c in CELLS if c[0] == t) for t in MOBILITY}
UNIT_TOK["missile"] = frozenset(c for c in CELLS if c[1] == "missile")
UNIT_TOK["general"] = frozenset(c for c in CELLS if c[1] == "general")
VOCAB = {"kind": frozenset(AX_KIND), "side": frozenset(AX_SIDE), "phase": frozenset(AX_PHASE), "area": frozenset(AX_AREA),
         "unit": CELLS}
AXES = ("kind", "side", "unit", "phase", "area")
# defs that start a process (module main of the runnable scripts): they run in every battle, so their own callers do not matter
ROOTS = [("twai_general2", "main"), ("twai_exec", "main"), ("twai_general", "main")]
LEAVES = (ast.Return, ast.Raise, ast.Continue, ast.Break)
# the conventional name of a variable or attribute -> the class it holds (self.tac is a Tactician, ex an Executor ...)
BASE_TYPES = {"tac": "Tactician", "tactician": "Tactician", "ex": "Executor", "executor": "Executor", "cmd": "Commander",
              "deployer": "Deployer"}
SIEGE_KINDS = frozenset(("village", "city", "siege_att", "siege_def", "sally"))
WALLED = frozenset(("city", "siege_att", "siege_def", "sally"))
BATTLE_LIT = {"field": {"field"}, "ambush": {"field"}, "naval": {"naval", "landing"}, "siege": SIEGE_KINDS,
              "settlement": {"village", "city", "fort"}}
# karte areas.json page -> restriction (the hand-kept map page of the module)
KARTE_RESTR = {
    "battle_city": {"kind": WALLED}, "battle_settlement": {"kind": {"village", "fort"}},
    "battle_field": {"kind": {"field"}}, "battle_ambush": {"kind": {"field"}}, "battle_river": {"kind": {"field"}},
    "battle_naval": {"kind": {"naval", "landing"}},
    "area_cavalry": {"unit": UNIT_TOK["rider"]}, "area_missile": {"unit": UNIT_TOK["missile"]},
    "area_general": {"unit": UNIT_TOK["general"]}, "area_foot": {"unit": UNIT_TOK["foot"]},
    "area_spears_pikes": {"unit": UNIT_TOK["foot"]}, "area_endgame": {"phase": {"endgame"}},
}
# areas_sysmap.json primary area -> restriction (only the battle kind areas)
SYSMAP_RESTR = {"city": {"kind": WALLED}, "village": {"kind": {"village"}}, "fort": {"kind": {"fort"}},
                "naval": {"kind": {"naval", "landing"}}}
# strong words in a module name (the stem after twai_) -> restriction
NAME_HINTS = [(r"siege", {"kind": SIEGE_KINDS - {"village"}}), (r"sally", {"kind": {"sally"}, "side": {"defender"}}),
              (r"village|^vil", {"kind": {"village"}}), (r"naval|^nav|fleet", {"kind": {"naval", "landing"}}),
              (r"landing|^lnd", {"kind": {"landing"}}), (r"ship", {"unit": UNIT_TOK["ship"]}),
              (r"elephant|^ele", {"unit": UNIT_TOK["elephant"]}), (r"street", {"area": {"street"}, "kind": SIEGE_KINDS}),
              (r"gate", {"area": {"gate"}}), (r"endgame", {"phase": {"endgame"}}), (r"deploy", {"phase": {"deploy"}}),
              (r"^gen(?!eral|claude)", {"unit": UNIT_TOK["general"]}), (r"^cav|rider|^ride", {"unit": UNIT_TOK["rider"]}),
              (r"^missile|^skirm|shooter|artillery", {"unit": UNIT_TOK["missile"]}), (r"^pike|spear|phalanx", {"unit": UNIT_TOK["foot"]})]
PROMPT_RESTR = {"strategy_ambush": {"kind": {"field"}}, "strategy_field": {"kind": {"field"}},
                "strategy_field_groups": {"kind": {"field"}}, "strategy_fort": {"kind": {"fort"}},
                "strategy_naval": {"kind": {"naval", "landing"}}, "strategy_settlement": {"kind": {"village", "city"}},
                "strategy_siege_att": {"kind": {"siege_att"}, "side": {"attacker"}},
                "strategy_siege_def": {"kind": {"siege_def", "sally"}, "side": {"defender"}}}
# predicates known by name: a call that is true only in the given situation (valid in both directions)
PRED_RESTR = {"is_field": {"kind": {"field"}}, "siege_known_def": {"kind": {"siege_def"}}, "siege_att": {"kind": {"siege_att"}},
              "siege_def": {"kind": {"siege_def"}},
              "siege_known_att": {"kind": {"siege_att"}}, "settle_battle": {"kind": SIEGE_KINDS}}
PRED_MOD = {("twai_vilcmd", "on"): {"kind": {"village"}}, ("twai_vilcmd", "field"): {"kind": {"field", "village"}}}
# atom regexes over the source text of a test (positive direction only: a test that is true restricts, a false one says nothing)
ATOM_SRC = [
    (r"\bsiege_def\b|siege_defen|defend_city", {"kind": {"siege_def"}, "side": {"defender"}}),
    (r"\bsiege_att\b|siege_attack|\bSiegeAttack\b", {"kind": {"siege_att"}, "side": {"attacker"}}),
    (r"\.sally\b|\bsally_|\bis_sally\b|sortie", {"kind": {"sally"}, "side": {"defender"}}),
    (r"\bis_naval|sea_battle|\bnaval\b", {"kind": {"naval", "landing"}}),
    (r"\blanding\b|landing_point|\bbeach\b", {"kind": {"landing"}}),
    (r"\bis_village\b|\bvillage\(|\bvil_on\(", {"kind": {"village"}}),
    (r"\bis_fort\b|\bfort_|palisade", {"kind": {"fort"}}),
    (r"\bis_attacker\b", {"side": {"attacker"}}), (r"\bis_defender\b", {"side": {"defender"}}),
    (r"missile_cav|javelin_cav|\bjav_rider", {"unit": frozenset({("rider", "missile")})}),
    (r"\bis_general\(|\bgen_unit\b|\bis_gen\(", {"unit": UNIT_TOK["general"]}),
    (r"\belephant|\bis_ele\b", {"unit": UNIT_TOK["elephant"]}),
    (r"\bis_ship\b|\bship\b|\bships\b|\bboats?\b", {"unit": UNIT_TOK["ship"]}),
    (r"\brider|\bis_cav|\bcav_|_cav\b|\bcavalry|\bchariot|\bis_rider", {"unit": UNIT_TOK["rider"]}),
    (r"\bmissile|\bis_missile|\bhas_ammo|\bammo\b|\bshooter|\bskirm", {"unit": UNIT_TOK["missile"]}),
    (r"\bis_pike|\bis_spear|\bis_hoplite|\bis_foot", {"unit": UNIT_TOK["foot"]}),
    (r"\bpa1_field\b", {"kind": {"field"}}),
    (r"\bendgame\b", {"phase": {"endgame"}}), (r"\bforming\b|\bis_form\b|\bis_deploy", {"phase": {"deploy"}}),
    (r"\bin_contact\b|\bis_engaged\b|\bin_melee\b", {"phase": {"contact"}}),
    (r"\bon_street\b|\bin_street\b|\bstreet", {"area": {"street"}}), (r"\bon_wall\b|\bwall_|\bon the wall", {"area": {"wall"}}),
    (r"\bat_gate\b|\bnear_gate\b|\bgate_point\b|\bgate_route\b|\bon_gate\b", {"area": {"gate"}}),
]
ATOM_SRC = [(re.compile(p, re.I), r) for p, r in ATOM_SRC]
PHASE_UNIV = frozenset(("form", "advance", "hold", "engage", "pursuit", "endgame"))     # the words tac.phase takes in a field battle
PHASE_LIT = {"hold": {"approach"}, "form": {"deploy"}, "deploy": {"deploy"}, "advance": {"approach"}, "approach": {"approach"},
             "engage": {"contact"}, "melee": {"contact"}, "pursuit": {"contact", "endgame"}, "endgame": {"endgame"}}
# overlay rule text: a strong, un-negated situation phrase near the start of "when"
WHEN_RX = [(r"siege attack|attacking (a |the )?(city|settlement)|attacker (in|of) (a |the )?(siege|city)", {"kind": {"siege_att"}, "side": {"attacker"}}),
           (r"siege defen[cs]e|defending (a |the )?(city|settlement)|defender (in|of) (a |the )?(siege|city)", {"kind": {"siege_def", "sally"}, "side": {"defender"}}),
           (r"\bsally\b|\bsortie\b", {"kind": {"sally"}}), (r"\bvillage\b", {"kind": {"village"}}),
           (r"\bsea battle|\bnaval\b", {"kind": {"naval", "landing"}}), (r"\blanding\b", {"kind": {"landing"}}),
           (r"\bfort battle|\bin a fort\b", {"kind": {"fort"}}),
           (r"settlement battle|\bin a settlement\b|\bin (the )?streets?\b|street net", {"kind": SIEGE_KINDS}),
           (r"\bfield battle|\bopen field\b|\bin the field\b", {"kind": {"field"}})]
WHEN_RX += [(r"outside (the )?(city )?walls?|beyond (the )?(city )?walls?|stands? outside|outside the ring", {"area": {"outside"}}),
            (r"\bon the walls?\b|\bwall units?\b|\bwall grid\b|atop the wall", {"area": {"wall"}}),
            (r"\bbreach(es)?\b", {"area": {"wall", "gate"}}),
            (r"\bat (the |a )?gate\b|\bgate (point|route|fight)\b", {"area": {"gate"}}),
            (r"\bin (the |a )?streets?\b|\bstreet (net|way|fight)", {"area": {"street"}})]
WHEN_RX = [(re.compile(p, re.I), r) for p, r in WHEN_RX]
# TRIGGER axis: a difference that is a condition, not a place. Fixed list (documented in SCOPE.md), drawn from the `when` text.
TRIG_RX = [("trig:hold_s", r"\b\d+(\.\d+)? ?s\b|\bseconds?\b|\b\w+_S\b|\btimer\b|hysteresis|cool-?down|\bsticky\b|\bheld\b|younger than|older than|\bfor (at least |more than |less than )?\d+|since (the )?last"),
           ("trig:power_known", r"power ratio|\bratio\b|enemy power|power (is )?(known|unknown)|no power|outnumber|stronger|weaker|strength"),
           ("trig:prio", r"priorit|\bclass \d+|\blevel [A-Z0-9]\b|\bowner(s)?\b|\bclaim|wins over|outrank|\barbiter|\bveto"),
           ("trig:enemy_charge", r"\bcharg(e|es|ed|ing)\b|under fire|shot at|\bshoot|being (hit|shot)|taking fire|enemy (comes|advances|approaches|runs|flees|attacks|moves|turns)|attacked by|comes? into contact"),
           ("trig:leash", r"\bleash|\bwithin \w*\s?\d+ ?m\b|\b\d+ ?m (from|away|behind|ahead|beyond)|\bfarther\b|\bfurther than|closer than|at (most|least) \d+ ?m|\b\w+_M\b|\bdistance\b|\brange\b|\bradius"),
           ("trig:no_target", r"no (target|foe|foes|enemy|enemies|candidate|way|point|unit|path)|none found|nothing (to|found)|not found|cannot (find|catch|reach)|can't (find|catch)|\bsearch|empty"),
           ("trig:fallback", r"switch off|_ON (is )?off|\b\w+_ON off|\boff\b.*switch|\berror\b|\bexception\b|\bfails?\b|fallback|falls? back|unavailable|any exception"),
           ("trig:handled", r"already (judged|handled|decided|covered|done)|judged this tick|\bfolded\b|taken over by|another (rule|gate) (has|already)"),
           ("trig:tired", r"\btired\b|fatigue|exhaust|\bwinded\b"),
           ("trig:morale", r"\bmorale|wavering|\bshaken\b|\brout(s|ed|ing)?\b|\bbroken\b|\bbreaking\b"),
           ("trig:ammo", r"\bammo\b|ammunition|out of (shots|missiles)|\bshots? left"),
           ("trig:losing", r"\blosing\b|\blosses\b|casualt|\bheavy loss|percent of (its )?men|men left|\bdying\b"),
           ("trig:take", r"take order|already (taken|claimed|used|owned)|first come|\btaken\b|\bfree riders?\b")]
TRIG_RX = [(t, re.compile(rx, re.I)) for t, rx in TRIG_RX]
# TARGET axis: the class of what the rule acts AGAINST (not of the actor). Needs a word like enemy / target / against near it.
TGT_CLASSES = [("foot", r"foot|infantry|phalanx|pikes?|spearm[ae]n|hoplites?|swordsm[ae]n"),
               ("rider", r"riders?|cavalry|horsem[ae]n|chariots?|horses?"),
               ("missile", r"archers?|missiles?|skirmishers?|slingers?|javelin\w*|shooters?"),
               ("general", r"generals?|commanders?"), ("elephant", r"elephants?"), ("ship", r"ships?|boats?|galleys?"),
               ("building", r"walls?|gates?|towers?|buildings?|barricades?|palisades?|breach(es)?")]
TGT_LEAD = r"(?:enemy|enem(?:ies)|target(?:s|ed)?|foes?|hostile|against|attack(?:s|ing)?|strikes?|hits?|chas(?:es|ed|ing)|pursues?|burn(?:s|ing)?)"
TGT_RX = [(c, re.compile(r"\b%s\W+(?:\w+\W+){0,3}?(?:%s)\b|\b(?:%s)\W+(?:\w+\W+){0,1}?targets?\b" % (TGT_LEAD, w, w), re.I))
          for c, w in TGT_CLASSES]
NEG_RX = re.compile(r"\b(not|no|never|except|unless|outside|without|off|instead)\b", re.I)


def merge_restr(r1, r2, widen=False):
    """Both restrictions hold: per axis the intersection (an empty intersection keeps the first: never invent a narrower scope;
    with widen the two descriptions of one module are joined instead)."""
    out = {k: set(v) for k, v in r1.items()}
    for k, v in r2.items():
        if k in out:
            x = out[k] & set(v)
            out[k] = x if x else (out[k] | set(v) if widen else out[k])
        else:
            out[k] = set(v)
    return out


def union_restr(rs):
    """Any of the restrictions holds: only the axes that every operand restricts, with the union of the sets."""
    if not rs:
        return {}
    keys = set(rs[0])
    for r in rs[1:]:
        keys &= set(r)
    return {k: set().union(*[set(r[k]) for r in rs]) for k in keys}


def complement(r):
    """Not (all of r): only one axis can be complemented exactly; several axes say nothing."""
    if len(r) != 1:
        return {}
    out = {}
    for k, v in r.items():
        c = set(VOCAB[k]) - set(v)
        if c:
            out[k] = c
    return out


def norm_restr(r):
    """Drop empty axes and axes that cover the whole vocabulary."""
    return {k: set(v) for k, v in r.items() if set(v) and set(v) != set(VOCAB[k])}


def _lits(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return [e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
    return []


def unit_tokens(cells):
    """Stored form of a unit scope: a short list of the 6 tokens (a superset when no exact token cover exists)."""
    cells = set(cells)
    if not cells or cells == CELLS:
        return []
    exact = [t for t in UNIT_TOK if UNIT_TOK[t] <= cells]
    cov = set()
    for t in exact:
        cov |= UNIT_TOK[t]
    if cov == cells:
        return sorted(t for t in exact if not any(UNIT_TOK[t] < UNIT_TOK[o] and o in exact for o in exact))
    best = None
    for t in ("foot", "rider", "elephant", "ship", "general", "missile"):
        if UNIT_TOK[t] & cells:
            extra = len(UNIT_TOK[t] - cells)
            if best is None or extra < best[0]:
                best = (extra, t)
    # remaining cells outside the best token get their own tokens
    out = {best[1]}
    rest = cells - UNIT_TOK[best[1]]
    while rest:
        t = min((t for t in UNIT_TOK if UNIT_TOK[t] & rest), key=lambda t: len(UNIT_TOK[t] - cells))
        out.add(t)
        rest -= UNIT_TOK[t]
    return sorted(out)


def to_stored(scope):
    """{axis: set} -> {axis: sorted list} with the unit axis as tokens; axes that cover everything are left out."""
    out = {}
    for ax in AXES:
        v = scope.get(ax)
        if not v:
            continue
        v = set(v)
        if v == set(VOCAB[ax]):
            continue
        toks = unit_tokens(v) if ax == "unit" else sorted(v)
        if toks:
            out[ax] = toks
    return out


def from_stored(st):
    """Stored scope -> {axis: set} (cells for the unit axis); a missing axis is any."""
    out = {}
    for ax, toks in (st or {}).items():
        if ax == "unit":
            cs = set()
            for t in toks:
                cs |= UNIT_TOK.get(t, set())
            if cs:
                out[ax] = cs
        else:
            out[ax] = set(toks)
    return out


def scopes_overlap(a, b):
    """Stored scopes overlap when every axis overlaps; a missing axis (any) overlaps everything. Returns (bool, [disjoint axes])."""
    sa, sb = from_stored(a), from_stored(b)
    dis = [ax for ax in AXES if ax in sa and ax in sb and not (sa[ax] & sb[ax])]
    return (not dis), dis


def scope_union(scopes):
    """Union of stored scopes: an axis stays restricted only when every scope restricts it."""
    sets = [from_stored(s) for s in scopes]
    if not sets:
        return {}
    u = union_restr(sets)
    return to_stored(u)


class ScopeEngine(object):
    def __init__(self, idx=None):
        self.idx = idx or Index()
        self.ov = load_overlay()
        self.ann = self.ov["annotations"]
        with open(KARTE_AREAS, encoding="utf-8") as f:
            kj = json.load(f)
        self.karte = {k: v for k, v in kj.items() if isinstance(v, str) and not k.startswith("_")}
        self.unsure = set(kj.get("_unsure", []))
        with open(SYSMAP_AREAS, encoding="utf-8") as f:
            self.sysmap_mod = json.load(f).get("modules", {})
        self.fns = {}            # (module, qualname) -> (Mod, node)
        self.by_simple = collections.defaultdict(list)    # (module, simple name) -> [(Mod, node)]
        for m in self.idx.mods.values():
            for n in ast.walk(m.tree):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    self.fns[(m.name, m.qual(n))] = (m, n)
                    self.by_simple[(m.name, n.name)].append((m, n))
        self.area_cache, self.entry_cache, self.pred_cache, self.site_cache, self.cm_cache = {}, {}, {}, {}, {}
        self.alias_cache, self.lmaps, self.branch_cache = {}, {}, {}
        self.unk_caller = {}
        self.unk = {}
        self.pred_keys = {}
        self.attr_cls = self.infer_attr_types()
        self.cls_count = collections.Counter(x.name for cm_ in self.idx.mods.values() for x in ast.walk(cm_.tree)
                                             if isinstance(x, ast.ClassDef))

    # ------------------------------------------------------------------ source (a): module area and docstring
    def module_area(self, mod):
        if mod in self.area_cache:
            return self.area_cache[mod]
        r = {}
        page = self.karte.get(mod)
        if page in KARTE_RESTR and mod not in self.unsure:
            r = merge_restr(r, KARTE_RESTR[page], True)
        sm = self.sysmap_mod.get(mod)
        prim = sm.split("|")[0] if isinstance(sm, str) else ""
        if prim in SYSMAP_RESTR:
            r = merge_restr(r, SYSMAP_RESTR[prim], True)
        stem = mod[5:] if mod.startswith("twai_") else mod
        for rx, restr in NAME_HINTS:
            if re.search(rx, stem):
                r = merge_restr(r, restr, True)
        m = self.idx.mods.get(mod)
        if m is not None:
            r = merge_restr(r, self.doc_only(ast.get_docstring(m.tree) or ""), True)
        r = norm_restr(r)
        self.area_cache[mod] = r
        return r

    def doc_only(self, doc):
        """'(X only)' phrases and a siege tag in the title line of a module docstring."""
        r = {}
        head = doc.split("\n", 1)[0]
        for mt in re.finditer(r"\(([^()]{3,60}?) only\)|\b(siege attack|siege defen[cs]e|sieges|settlements|villages|sea battles|field battles?) only\b", doc, re.I):
            phrase = (mt.group(1) or mt.group(2) or "").lower()
            for rx, restr in WHEN_RX:
                if rx.search(phrase):
                    r = merge_restr(r, restr)
            if phrase.strip() == "sieges":
                r = merge_restr(r, {"kind": WALLED})
            if phrase.strip() in ("settlements", "villages"):
                r = merge_restr(r, {"kind": {"village", "city"}})
        for rx, restr in WHEN_RX[:2]:
            mt = rx.search(head)
            if mt and not NEG_RX.search(head[max(0, mt.start() - 28):mt.start()]):
                r = merge_restr(r, restr)
        return r

    # ------------------------------------------------------------------ source (b): guards
    def atom(self, node, m, depth):
        """(restriction when the atom is true, exact) or None. exact: the false case is the complement (a literal compare, a known predicate)."""
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            left = ast.unparse(node.left)
            isne = isinstance(node.ops[0], (ast.NotEq, ast.NotIn))
            lits = _lits(node.comparators[0])
            res = None
            exact = True
            if lits and re.search(r"get\(['\"]kind['\"]\)|\bbattle\w*\(|\.kind\b|^kind$", left):
                ks = set()
                for lt in lits:
                    ks |= BATTLE_LIT.get(lt, set())
                if ks:
                    res = {"kind": ks}
                else:
                    us = {x for x in lits if x in ("cav", "inf")}
                    if us:
                        res, exact = {"unit": UNIT_TOK["rider"] if "cav" in us else CELLS - UNIT_TOK["rider"]}, False
            elif lits and re.search(r"get\(['\"]ai['\"]\)|ai_role|\bside\b|get\(['\"]side['\"]\)", left):
                sd = {x for x in lits if x in AX_SIDE}
                if sd:
                    res = {"side": sd}
            elif lits and re.search(r"phase", left):
                ph = set()
                for lt in lits:
                    ph |= PHASE_LIT.get(lt, set())
                if ph:
                    res = {"phase": ph}
                    exact = all(lt in ("form", "deploy", "endgame", "advance", "approach") for lt in lits)
                    if not exact and re.search(r"\bphase$", left) and all(lt in PHASE_UNIV for lt in lits):
                        # tac.phase takes one of a known list of words: the false case is the union of the other words
                        exact = {"phase": set().union(*[PHASE_LIT[w] for w in PHASE_UNIV - set(lits)])}
            elif lits and re.search(r"eff_role|role_of|\broles?\b|get\(['\"]role['\"]\)", left):
                rs = set()
                for lt in lits:
                    lt = lt.lower()
                    if lt in ("missile_cav", "javelin_cav"):
                        rs |= {("rider", "missile")}
                    elif "cav" in lt or lt == "chariot":
                        rs |= UNIT_TOK["rider"]
                    elif "missile" in lt or lt in ("artillery", "javelin_inf"):
                        rs |= UNIT_TOK["missile"]
                    elif lt == "general":
                        rs |= UNIT_TOK["general"]
                    elif lt == "elephant":
                        rs |= UNIT_TOK["elephant"]
                if rs:
                    res, exact = {"unit": rs}, False
            if res:
                if isne:
                    if isinstance(exact, dict):
                        return (exact, {k: set(v) for k, v in res.items()})
                    return (complement(res), True) if exact else None
                return (res, exact)
        if isinstance(node, ast.Call):
            f = node.func
            nm = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
            if nm in PRED_RESTR:
                return (PRED_RESTR[nm], True)
            if nm in ("on", "_on", "field") and depth < 2:
                r = self.pred_scope(node, m, depth + 1)
                key = self.pred_keys.get(id(node))
                if r:
                    # only a hand-checked predicate says "false means the complement"; X.on() mixes a switch into the test
                    return (r, key in PRED_MOD)
                return None
        txt = ast.unparse(node)
        hits = {}
        for rx, restr in ATOM_SRC:
            if rx.search(txt):
                hits = merge_restr(hits, restr)
        if not isinstance(node, (ast.Call, ast.Compare, ast.BoolOp)):
            hits.pop("unit", None)          # a bare name such as `riders` only says "not empty", not a class test
        return (hits, False) if hits else None

    def pred_scope(self, call, m, depth):
        """One hop: the scope that holds when a helper like X.on(tac) is true (its own entry guards)."""
        f = call.func
        target = None
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
            al = m.alias.get(f.value.id)
            if al and al[0] == "mod":
                target = al[1]
        elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Call) and isinstance(f.value.func, ast.Name) \
                and f.value.func.id == "__import__" and f.value.args and isinstance(f.value.args[0], ast.Constant):
            target = f.value.args[0].value
        elif isinstance(f, ast.Name):
            al = m.alias.get(f.id)
            target = al[1] if al and al[0] == "name" else m.name
        if not target:
            return None
        nm = f.attr if isinstance(f, ast.Attribute) else f.id
        key = (target, nm)
        self.pred_keys[id(call)] = key
        if key in PRED_MOD:
            return PRED_MOD[key]
        if key in self.pred_cache:
            return self.pred_cache[key]
        self.pred_cache[key] = None
        fl = self.by_simple.get(key) or []
        r = None
        if len(fl) == 1 and (fl[0][1].end_lineno - fl[0][1].lineno) <= 45:
            mm, nn = fl[0]
            r = norm_restr(self.entry_guards(mm, nn, depth, falsy_only=True)) or None
        self.pred_cache[key] = r
        return r

    def restr(self, node, m, pos=True, depth=0):
        """The restriction that holds when `node` evaluates to `pos`."""
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return self.restr(node.operand, m, not pos, depth)
        if isinstance(node, ast.BoolOp):
            parts = [self.restr(v, m, pos, depth) for v in node.values]
            if isinstance(node.op, ast.And) == pos:      # and-true or or-false: every operand holds
                out = {}
                for p in parts:
                    out = merge_restr(out, p)
                return out
            if any(not p for p in parts):
                return {}
            return union_restr(parts)
        a = self.atom(node, m, depth)
        if a is None:
            return {}
        r, exact = a
        if pos:
            return {k: set(v) for k, v in r.items()}
        if isinstance(exact, dict):
            return {k: set(v) for k, v in exact.items()}
        return complement(r) if exact else {}

    def _pure_exit(self, body, falsy_only=False):
        """Block that only logs / assigns and then leaves (return, continue, break, raise)."""
        if not body:
            return False
        for s in body[:-1]:
            if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Call)) and not isinstance(s, ast.Assign):
                return False
        last = body[-1]
        if isinstance(last, (ast.Raise, ast.Continue, ast.Break)):
            return not falsy_only

        def falsy(v):
            if v is None:
                return True
            if isinstance(v, ast.Constant):
                return not v.value
            if isinstance(v, (ast.List, ast.Tuple)):
                return all(falsy(e) for e in v.elts)
            if isinstance(v, ast.Dict):
                return not v.keys
            if isinstance(v, ast.UnaryOp) and isinstance(v.operand, ast.Constant):
                return not v.operand.value
            return False
        if isinstance(last, ast.Return):
            v = last.value
            if falsy(v):
                return True
            return (not falsy_only) and isinstance(v, ast.Name)
        return False

    def entry_guards(self, m, fn, depth=0, falsy_only=False):
        """Restriction implied by early exits at the start of a function (and of its first loop) and by a whole-body wrapper `if`."""
        r = {}
        body = list(fn.body)
        if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant):
            body = body[1:]
        flat = []
        for s in body:
            flat.extend(s.body if isinstance(s, ast.Try) else [s])
        work = [s for s in flat if not isinstance(s, (ast.Assign, ast.AnnAssign, ast.Import, ast.ImportFrom, ast.Pass))
                and not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
        wrapper = work[0] if len(work) == 1 and isinstance(work[0], ast.If) and not work[0].orelse else None
        for s in flat[:14]:
            if isinstance(s, ast.If) and not s.orelse and self._pure_exit(s.body, falsy_only):
                r = merge_restr(r, self.restr(s.test, m, False, depth))
            elif isinstance(s, ast.For) and not falsy_only:
                for x in s.body[:4]:
                    if isinstance(x, ast.If) and not x.orelse and self._pure_exit(x.body, False):
                        r = merge_restr(r, self.restr(x.test, m, False, depth))
            elif s is wrapper and not falsy_only:
                r = merge_restr(r, self.restr(s.test, m, True, depth))
        if falsy_only and flat and isinstance(flat[-1], ast.Return) and flat[-1].value is not None:
            r = merge_restr(r, self.restr(flat[-1].value, m, True, depth))
        return r

    def guard_of(self, mod, qual):
        key = (mod, qual)
        if key not in self.entry_cache:
            e = self.fns.get(key)
            try:
                self.entry_cache[key] = norm_restr(self.entry_guards(e[0], e[1])) if e else {}
            except Exception:  # noqa: BLE001
                self.entry_cache[key] = {}
        return self.entry_cache[key]

    def resolve(self, fid):
        """overlay id fn:module.qual -> (module, qual) of a def, with a fallback by simple name when it is unique in the module."""
        mod, _, q = fid[3:].partition(".")
        if (mod, q) in self.fns:
            return mod, q
        cand = self.by_simple.get((mod, q.split(".")[-1])) or []
        if len(cand) == 1:
            return mod, self.idx.mods[mod].qual(cand[0][1])
        return mod, None

    # ------------------------------------------------------------------ source (c): the hook sites that call a function
    # words that make a test "about" an axis even when the tool cannot turn it into a value (kept narrow: a dict key `kind` of
    # some rule or a loop variable called `phase` is not the battle kind or phase)
    AXIS_WORDS = [("kind", re.compile(r"battle_kind|\bsiege\w*\(|settle_battle|\bis_field|\bnaval\b|\bvillage\(", re.I)),
                  ("phase", re.compile(r"\.phase\b|\bphase ?(==|!=|in\b)", re.I)),
                  ("side", re.compile(r"\bai_role\b|get\(['\"]ai['\"]\)|\.side\b", re.I)),
                  ("unit", re.compile(r"\beff_role\b|\brole_of\b|\.role\b|get\(['\"]role['\"]\)", re.I)),
                  ("area", re.compile(r"\bstreet|\bon_wall\b|\bat_gate\b|\bnear_gate\b", re.I))]

    def axes_in(self, node):
        """Axes that a test expression talks about (by its source words), whether or not the tool could turn it into a value."""
        txt = ast.unparse(node)
        out = set()
        for ax, rx in self.AXIS_WORDS:
            if rx.search(txt):
                out.add(ax)
        for rx, restr in ATOM_SRC:
            if rx.search(txt):
                out |= set(restr) - {"unit"}         # words like ammo or rider in a test are no class test of the battle
        return out

    def site_info(self, cm, call, fn, deep=False):
        """(restriction, axes it is unsure about) at one call site: the tests around the call inside its function
        (positive in the body, complement in the else part, earlier operands of and/or) and the early exits before it."""
        restr, unk = {}, set()
        node = call
        while node is not fn and node in cm.par:
            p = cm.par[node]
            tests = []
            if isinstance(p, ast.If) and node is not p.test:
                tests.append((p.test, node in p.body))
            elif isinstance(p, ast.IfExp) and node is not p.test:
                tests.append((p.test, node is p.body))
            elif isinstance(p, ast.While) and node is not p.test:
                tests.append((p.test, True))
            elif isinstance(p, ast.BoolOp) and node in p.values:
                for v in p.values[:p.values.index(node)]:
                    tests.append((v, isinstance(p.op, ast.And)))
            for fld in ("body", "orelse", "finalbody"):
                lst = getattr(p, fld, None)
                if isinstance(lst, list) and node in lst:
                    for s in lst[:lst.index(node)]:
                        if isinstance(s, ast.If) and not s.orelse and s.body and isinstance(s.body[-1], LEAVES):
                            tests.append((s.test, False))      # the body always leaves, so the call needs the test to be false
            for t, truth in tests:
                t0 = t
                t = self.expand(t, fn)
                try:
                    r = self.restr(t, cm, truth, 0)
                except Exception:  # noqa: BLE001
                    r = {}
                restr = merge_restr(restr, r)
                for ax in self.axes_in(t if deep else t0):
                    if ax not in r:
                        unk.add(ax)
            node = p
        restr = norm_restr(restr)
        if restr.get("kind"):
            restr = self.derive_side(restr, {"kind": "site", "side": "site"})
        return restr, unk - set(restr) - ({"side"} if "kind" in restr else set())     # side follows from kind

    # ------------------------------------------------------------------ round 3: branch scope of one rule, local aliases
    def aliases_of(self, fn):
        """Local names assigned exactly once in a function to a test-like expression (`engaged = self.phase in (...)`)."""
        key = id(fn)
        if key in self.alias_cache:
            return self.alias_cache[key]
        cnt, val = collections.Counter(), {}
        for n in ast.walk(fn):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                cnt[n.id] += 1
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                val[n.targets[0].id] = n.value
            elif isinstance(n, ast.arg):
                cnt[n.arg] += 2
        out = {k: v for k, v in val.items() if cnt[k] == 1 and isinstance(v, (ast.Compare, ast.BoolOp, ast.Call, ast.UnaryOp))}
        self.alias_cache[key] = out
        return out

    def expand(self, test, fn, depth=0):
        """The test with its local alias names replaced by the expressions they stand for (two hops at most)."""
        al = self.aliases_of(fn)
        if not al or depth > 1 or not any(isinstance(x, ast.Name) and x.id in al for x in ast.walk(test)):
            return test
        eng = self

        class Sub(ast.NodeTransformer):
            def visit_Name(self, node):
                if isinstance(node.ctx, ast.Load) and node.id in al:
                    return eng.expand(copy.deepcopy(al[node.id]), fn, depth + 1)
                return node
        return Sub().visit(copy.deepcopy(test))

    def line_map(self, mod):
        """Maps a line of the file at the commit the overlay rule lines were written against to the file now (None: line changed)."""
        if mod in self.lmaps:
            return self.lmaps[mod]
        base = OVERLAY_LINES_AT.get(mod)
        hunks = None
        if base:
            try:
                out = subprocess.check_output(["git", "-C", ROOT, "diff", "-U0", "--no-color", "--no-ext-diff", base, "--",
                                               "twai_mod/code/%s.py" % mod], text=True, encoding="utf-8", errors="replace",
                                              stderr=subprocess.DEVNULL)
                hunks = [(int(a), int(b or 1) if b != "0" else 0, int(c), int(d or 1) if d != "0" else 0)
                         for a, b, c, d in re.findall(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", out, re.M)]
            except Exception:  # noqa: BLE001
                hunks = None
        self.lmaps[mod] = hunks
        return hunks

    def new_line(self, mod, ln):
        hunks = self.line_map(mod)
        if hunks is None:
            return ln
        delta = 0
        for a, b, c, d in hunks:
            end = a + b - 1 if b else a
            if b and a <= ln <= end:
                return None
            if ln > end:
                delta += d - b
            else:
                break
        return ln + delta

    @staticmethod
    def kid_stmts(node):
        kids = []
        for fld in ("body", "orelse", "finalbody"):
            lst = getattr(node, fld, None)
            if isinstance(lst, list):
                kids += [x for x in lst if isinstance(x, ast.stmt)]
        for h in getattr(node, "handlers", []) or []:
            kids += [x for x in h.body if isinstance(x, ast.stmt)]
        return sorted(kids, key=lambda x: x.lineno)

    def stmt_at(self, fn, line):
        """The statement a source line belongs to: the innermost statement that covers it; a line of an if header, an else line or a
        comment inside a block belongs to the next statement of that block, so the chain of tests includes the block's own test."""
        cur = fn
        while True:
            kids = self.kid_stmts(cur)
            hit = [k for k in kids if k.lineno <= line <= k.end_lineno]
            if hit:
                cur = hit[0]
                continue
            if cur is fn and not kids:
                return None
            nxt = [k for k in kids if k.lineno > line]
            if nxt:
                return nxt[0]
            return kids[-1] if kids else (cur if cur is not fn else None)

    def chain_of(self, cm, node, fn):
        """Tests of the if/while statements above a statement, up to the function top, as source text."""
        out = []
        n = node
        while n is not fn and n in cm.par:
            p = cm.par[n]
            if isinstance(p, (ast.If, ast.While)) and n is not p.test:
                out.append(ast.unparse(p.test))
            n = p
        return " | ".join(out) + " | " + ast.unparse(node)[:300]

    TOKEN_RX = re.compile(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]*[A-Z0-9]\b|\bsiege_(?:def|att)\b|\bvillage\w*\b|\bnaval\b")

    def rule_stmt(self, k, r):
        """(Mod, function node, statement) for an overlay rule, or None. The rule line is moved to the file now; when the `when` text
        names switch constants the statement (or a neighbour within 4 lines) must show one of them, else the unique `if` on the token."""
        d = self.resolve(k)
        e = self.fns.get(d)
        ln = r.get("line")
        if not e or not isinstance(ln, int):
            return None
        cm, fn = e
        toks = set(self.TOKEN_RX.findall(r.get("when") or ""))
        nl = self.new_line(d[0], ln)
        if nl is not None and fn.lineno <= nl <= fn.end_lineno:
            st = self.stmt_at(fn, nl)
            if st is not None and (not toks or any(re.search(r"\b%s\b" % re.escape(t), self.chain_of(cm, st, fn)) for t in toks)):
                return cm, fn, st, bool(toks)
            if toks:
                for off in (1, -1, 2, -2, 3, -3, 4, -4):
                    st = self.stmt_at(fn, nl + off) if fn.lineno <= nl + off <= fn.end_lineno else None
                    if st is not None and any(re.search(r"\b%s\b" % re.escape(t), self.chain_of(cm, st, fn)) for t in toks):
                        return cm, fn, st, True
        if toks:
            caps = [t for t in toks if t.isupper()]
            hits = []
            for n in ast.walk(fn):
                if isinstance(n, ast.If) and n.body and any(re.search(r"\b%s\b" % re.escape(t), ast.unparse(n.test)) for t in caps):
                    hits.append(n)
            if caps and len(hits) == 1:
                return cm, fn, hits[0].body[0], True
        return None

    def rule_branch(self, k, r):
        """(restriction, axes whose tests stay unresolved) of the branch a rule's statement sits in, or None. Without a validating token
        in the `when` text the line must give the same answer on the lines next to it (a line is only known to a few lines)."""
        key = (k, r.get("line"), r.get("n"))
        if key in self.branch_cache:
            return self.branch_cache[key]
        self.branch_cache[key] = None
        try:
            hit = self.rule_stmt(k, r)
            if hit is None:
                return None
            cm, fn, st, validated = hit
            res = self.site_info(cm, st, fn, True)
            if not validated:
                d = self.resolve(k)
                nl = self.new_line(d[0], r["line"])
                for off in (-1, 1):
                    if not (fn.lineno <= nl + off <= fn.end_lineno):
                        continue
                    s2 = self.stmt_at(fn, nl + off)
                    if s2 is not None and s2 is not st and self.site_info(cm, s2, fn, True) != res:
                        return None
            self.branch_cache[key] = res
            return res
        except Exception:  # noqa: BLE001
            return None

    def infer_attr_types(self):
        """attribute name -> class name, from `self.x = Class(...)` / `self.x = alias.Class(...)` (only when one class is ever assigned)."""
        classes = {x.name for cm_ in self.idx.mods.values() for x in ast.walk(cm_.tree) if isinstance(x, ast.ClassDef)}
        seen = collections.defaultdict(set)
        for cm_ in self.idx.mods.values():
            for x in ast.walk(cm_.tree):
                if isinstance(x, ast.Assign) and isinstance(x.value, ast.Call) and len(x.targets) == 1:
                    t, f = x.targets[0], x.value.func
                    c = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
                    if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self" and c in classes:
                        seen[t.attr].add(c)
        return {a: next(iter(v)) for a, v in seen.items() if len(v) == 1}

    def base_class(self, b):
        """Class name that the base of an attribute call holds (by convention name or by the assignments of self.x), or None."""
        nm = self.base_id(b)
        return BASE_TYPES.get(nm) or (self.attr_cls.get(nm) if isinstance(b, ast.Attribute) else None)

    def local_class(self, cm, ef, name):
        """Class that a local name holds when the function assigns it from a constructor call (also inside get(..) or setdefault(..))."""
        k = ("lclass", cm.name, ef.lineno, name)
        if k not in self.cm_cache:
            found = set()
            for x in ast.walk(ef):
                if isinstance(x, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name or
                                                     (isinstance(t, (ast.Tuple, ast.List)) and any(isinstance(e, ast.Name) and e.id == name for e in t.elts))
                                                     for t in x.targets):
                    val = x.value
                    for t in x.targets:       # `a, b = A(), None`: only the part that is assigned to this name
                        if isinstance(t, (ast.Tuple, ast.List)) and isinstance(val, (ast.Tuple, ast.List)) and len(t.elts) == len(val.elts):
                            val = next((v for e, v in zip(t.elts, val.elts) if isinstance(e, ast.Name) and e.id == name), val)
                    for y in ast.walk(val):
                        if isinstance(y, ast.Call):
                            f = y.func
                            c = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
                            if self.cls_count.get(c):
                                found.add(c)
                            elif c:
                                fc = self.factory_class(c)
                                if fc:
                                    found.add(fc)
            self.cm_cache[k] = next(iter(found)) if len(found) == 1 else None
        return self.cm_cache[k]

    def factory_class(self, name):
        """The one class that a factory def (`def new_general(): ... return General(...)`) returns, when every return builds the same class."""
        defs = self.idx.defs.get(name) or []
        if len(defs) != 1:
            return None
        cls = set()
        for r in ast.walk(defs[0][1]):
            if isinstance(r, ast.Return) and r.value is not None:
                v = r.value
                if isinstance(v, ast.Call):
                    f = v.func
                    c = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
                    cls.add(c if self.cls_count.get(c) else None)
                else:
                    cls.add(None)
        return next(iter(cls)) if len(cls) == 1 and None not in cls else None

    def local_name(self, rm, node):
        """The Name node is a local variable or parameter of its function (not the module level def of the same name); cached."""
        ef = rm.enclosing_fn(node)
        if ef is None:
            return False
        k = (rm.name, ef.lineno, node.id)
        if k not in self.cm_cache:
            self.cm_cache[k] = self.idx.is_local(rm, node)
        return self.cm_cache[k]

    def value_refs(self, mod, m, n, defs, cls):
        """True when this def is used as a value (callback, table entry, getattr string) so its callers cannot be known.
        Only references that can name THIS def count: a bare name in its own module or imported from it, an attribute of a module
        alias, self.x inside the same class, and any other x.name only when the name has no second def anywhere."""
        name = n.name
        for rm, node in self.idx.refs.get(name, []):
            if isinstance(node, ast.Name):
                if cls is None:
                    al = rm.alias.get(name)
                    if (rm.name == mod and len(self.by_simple.get((mod, name), [])) == 1) or \
                            (al and al[0] == "name" and al[1] == mod and al[2] == name):
                        if not self.local_name(rm, node):
                            return True
            else:
                b = node.value
                if isinstance(b, ast.Name) and rm.alias.get(b.id, (None, None))[:2] == ("mod", mod):
                    return True
                if isinstance(b, ast.Name) and b.id in ("self", "cls"):
                    ef = rm.enclosing_fn(node)
                    if cls is not None and rm.name == mod and ef is not None and rm.cls_of(ef) is cls:
                        return True
                    continue
                if isinstance(b, ast.Name) and rm.alias.get(b.id, (None, None))[0] == "mod":
                    continue                      # an attribute of some other module
                if cls is not None and (len(defs) == 1 or cls.name == self.base_class(b)):
                    return True            # a bound method used as a value; an x.name on a module level def cannot be this def
        return False

    @staticmethod
    def base_id(b):
        """Last name of a call base: tac, self.tac and x.tac all give tac."""
        return b.id if isinstance(b, ast.Name) else (b.attr if isinstance(b, ast.Attribute) else "")

    def getattr_node(self, cm, line):
        k = (cm.name, line)
        if k not in self.cm_cache:
            self.cm_cache[k] = None
            for x in ast.walk(cm.tree):
                if isinstance(x, ast.Call) and getattr(x, "lineno", 0) == line and isinstance(x.func, ast.Name) \
                        and x.func.id in ("getattr", "hasattr", "setattr"):
                    self.cm_cache[k] = x
                    break
        return self.cm_cache[k]

    def assign_calls(self, cm):
        """name -> [Call nodes assigned to that plain name anywhere in the module]; built once per module."""
        k = ("assign", cm.name)
        if k not in self.cm_cache:
            d = collections.defaultdict(list)
            for x in ast.walk(cm.tree):
                if isinstance(x, ast.Assign) and isinstance(x.value, ast.Call):
                    for t in x.targets:
                        if isinstance(t, ast.Name):
                            d[t.id].append(x.value)
            self.cm_cache[k] = d
        return self.cm_cache[k]

    def getter_mods(self, cm, call, depth=0):
        """Modules that a call to a one-line loader helper gives: def _vs(): return sys.modules.get("x") or __import__("x")."""
        f = call.func
        nm = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
        out = set()
        if not nm or depth > 1:
            return out
        if ("getter", nm, depth) in self.cm_cache:
            return self.cm_cache[("getter", nm, depth)]
        self.cm_cache[("getter", nm, depth)] = out
        for gm, gn in self.idx.defs.get(nm, []):
            if gn.end_lineno - gn.lineno > 12:
                continue
            for r in ast.walk(gn):
                if isinstance(r, ast.Return) and r.value is not None:
                    out |= self.idx.modrefs(gm, r.value, gn)
                    if isinstance(r.value, ast.Call) and depth < 1:
                        out |= self.getter_mods(gm, r.value, depth + 1)
        return out

    def call_mods(self, cm, call, ef):
        """Modules that the base of an attribute call can be (alias, _mod("x") loader, module attribute); cached per call."""
        b = call.func.value
        if isinstance(b, ast.Name):
            if cm.alias.get(b.id, (None,))[0] == "mod" or ef is None:
                return {cm.alias[b.id][1]} if b.id in cm.alias and cm.alias[b.id][0] == "mod" else set()
            if not (b.id.isupper() or b.id.lstrip("_").lower() in ("m", "mm", "mod", "module")):
                return set()            # a module alias kept in a local name is written in capitals or called mod
            k = (cm.name, ef.lineno, b.id)
        else:
            k = (cm.name, call.lineno, call.col_offset)
        if k not in self.cm_cache:
            try:
                r = self.idx.modrefs(cm, b, ef)
                if isinstance(b, ast.Call):
                    r = r | self.getter_mods(cm, b)
                elif isinstance(b, ast.Name):                 # X = _vs() somewhere in the module
                    for cl in self.assign_calls(cm).get(b.id, []):
                        r = r | self.getter_mods(cm, cl)
                self.cm_cache[k] = r
            except Exception:  # noqa: BLE001
                self.cm_cache[k] = set()
        return self.cm_cache[k]

    def call_sites(self, mod, qual):
        """[(caller module, caller qualname, site restriction, site unknown axes)] or None when the callers cannot be known."""
        key = (mod, qual)
        if key in self.site_cache:
            return self.site_cache[key]
        self.site_cache[key] = None
        e = self.fns.get(key)
        if not e:
            return None
        m, n = e
        name = n.name
        defs = self.idx.defs.get(name, [])
        cls = m.cls_of(n)
        if (name.startswith("__") and not (name == "__init__" and cls is not None)) or self.value_refs(mod, m, n, defs, cls):
            return None
        out = []
        calls = list(self.idx.calls.get(name, []))
        if name == "__init__":                  # a constructor is called as ClassName(...)
            calls = [(cm, c) for cm, c in self.idx.calls.get(cls.name, []) if len(self.idx.defs.get("__init__", [])) >= 1]
            name = cls.name
            defs = [(m, n)] if self.cls_count[name] == 1 else [(m, n), (m, n)]
        for sm, line, al in self.idx.strs.get(n.name, []):          # getattr(module, "name") dispatch: the caller is the dispatcher
            if al is None or isinstance(al, tuple) or al == mod:
                nd = self.getattr_node(sm, line)
                ef2 = sm.enclosing_fn(nd) if nd is not None else None
                if nd is None or ef2 is None:
                    return None
                r2, u2 = self.site_info(sm, nd, ef2)
                out.append((sm.name, sm.qual(ef2), r2, u2))
        for cm, call in calls:
            f = call.func
            ok = False
            ef = cm.enclosing_fn(call)
            if isinstance(f, ast.Name):
                al = cm.alias.get(name)
                ok = (cm.name == mod and len(self.by_simple.get((mod, name), [])) == 1) or \
                     (al and al[0] == "name" and al[1] == mod and al[2] == name)
            elif isinstance(f, ast.Attribute):
                if isinstance(f.value, ast.Name) and cm.alias.get(f.value.id, (None, None))[:2] == ("mod", mod):
                    ok = True
                elif isinstance(f.value, ast.Name) and f.value.id in ("self", "cls") and cls is not None and ef is not None \
                        and cm.name == mod and cm.cls_of(ef) is cls:
                    ok = True
                elif len(defs) == 1:
                    ok = True
                elif cls is not None and (cls.name == self.base_class(f.value) or
                                          (isinstance(f.value, ast.Name) and ef is not None and cls.name == self.local_class(cm, ef, f.value.id))):
                    ok = True
                elif mod in self.call_mods(cm, call, ef):
                    ok = True
            if not ok:
                continue
            if ef is None:
                return None
            r, u = self.site_info(cm, call, ef)
            out.append((cm.name, cm.qual(ef), r, u))
        out = [s for s in out if (s[0], s[1]) != key]
        self.site_cache[key] = out or None
        return out or None

    def hook_state(self, sites, E, ax):
        """Axis state implied by the callers: a set (restricted), "A" (every caller runs in every case) or "U" (a caller is unsure)."""
        if not sites:
            return "U"
        acc = set()
        for cmod, cq, r, u in sites:
            ce = E.get((cmod, cq))
            if ce is None or ax in u:
                return "U"
            st = ce.get(ax, "U")
            if st == "U":
                if ax not in r:
                    return "U"
                cur = set(r[ax])            # the caller is unsure, but the test around the call site is not
            else:
                cur = set(VOCAB[ax]) if st == "A" else set(st)
                if ax in r:
                    x = cur & set(r[ax])
                    cur = x if x else cur
            acc |= cur
        return "A" if acc == set(VOCAB[ax]) else acc

    # ------------------------------------------------------------------ everything
    def body_axes(self, fn):
        """Axes that tests anywhere in the body of a function talk about (the function branches on them itself)."""
        out = set()
        for n in ast.walk(fn):
            t = None
            if isinstance(n, (ast.If, ast.IfExp, ast.While)):
                t = n.test
            elif isinstance(n, ast.Assert):
                t = n.test
            elif isinstance(n, ast.comprehension):
                for c in n.ifs:
                    out |= self.axes_in(c)
            if t is not None:
                out |= self.axes_in(t)
        return out

    def compute(self):
        """scope, scope_src for every overlay annotation: {id: (scope sets, src)}; self.unk[id] = axes that stay unknown."""
        keys = [k for k in self.ann if k.startswith("fn:")]
        defs_of = {k: self.resolve(k) for k in keys}
        alld = list(self.fns)
        area = {d: self.module_area(d[0]) for d in alld}
        guard = {d: self.guard_of(*d) for d in alld}
        sites = {d: self.call_sites(*d) for d in alld}
        roots = {d for d in alld if self.is_root(d)}
        E = {}
        for d in alld:
            sc, _ = combine(area[d], guard[d], {})
            E[d] = {ax: (set(sc[ax]) if ax in sc else ("A" if sites[d] or d in roots else "U")) for ax in AXES}
        hooks = {}
        for _pass in range(10):
            changed = False
            for d in alld:
                hk, hs = {}, {}
                for ax in AXES:
                    if d in roots and not sites[d]:
                        hs[ax] = "A"
                        continue
                    st = self.hook_state(sites[d], E, ax)
                    if isinstance(st, set):
                        if st != set(VOCAB[ax]):
                            hk[ax] = st
                        hs[ax] = "R"
                    else:
                        hs[ax] = st
                sc, _ = combine(area[d], guard[d], hk)
                new = {ax: (set(sc[ax]) if ax in sc else ("A" if hs[ax] in ("A", "R") else "U")) for ax in AXES}
                hooks[d] = hk
                if new != E[d]:
                    E[d], changed = new, True
            if not changed:
                break
        self.E, self.sites_of, self.roots = E, sites, roots
        res, self.unk = {}, {}
        for k in keys:
            d = defs_of[k]
            if d[1] is None or d not in E:
                sc, src = combine(self.module_area(d[0]), {}, {})
                res[k] = (sc, src)
                self.unk[k] = set(AXES) - set(sc)
                continue
            sc, src = combine(area[d], guard[d], hooks[d])
            sc = self.derive_side(sc, src)
            node = self.fns[d][1]
            if "area" not in sc and sc.get("kind") and sc["kind"] <= SIEGE_KINDS | {"fort"}:
                da = self.doc_area(node)
                if da:
                    sc["area"], src["area"] = da, "doc"
            res[k] = (sc, src)
            ba = self.body_axes(node)
            unk = set()
            for ax in AXES:
                if ax in sc:
                    continue
                if E[d][ax] == "U" or ax in ba:
                    unk.add(ax)
            self.unk[k] = unk
            self.unk_caller[k] = {ax for ax in unk if E[d][ax] == "U"}
        return res

    def doc_area(self, node):
        """One area named, un-negated, in the first 450 characters of a function docstring (only used inside settlement kinds)."""
        doc = (ast.get_docstring(node) or "")[:450]
        found, hits = set(), 0
        for rx, restr in WHEN_RX:
            if "area" not in restr:
                continue
            mt = rx.search(doc)
            if mt and not NEG_RX.search(doc[max(0, mt.start() - 28):mt.start()]):
                found |= restr["area"]
                hits += 1
        # one phrase only: a docstring that names several places describes places, it does not act in one
        return found if hits == 1 and found != set(VOCAB["area"]) else None

    def is_root(self, d):
        """A def that the battle loop itself starts every tick (ROOTS); its callers do not matter."""
        return any(d[0] == m and d[1] == q for m, q in ROOTS)

    @staticmethod
    def derive_side(sc, src):
        k = sc.get("kind")
        if k and "side" not in sc:
            if k <= {"siege_att"}:
                sc["side"], src["side"] = {"attacker"}, src["kind"]
            elif k <= {"siege_def", "sally"}:
                sc["side"], src["side"] = {"defender"}, src["kind"]
        if k and sc.get("side") == {"attacker"} and (k - {"siege_def", "sally"}):
            sc["kind"] = k - {"siege_def", "sally"}
        elif k and sc.get("side") == {"defender"} and (k - {"siege_att"}):
            sc["kind"] = k - {"siege_att"}
        return sc


def combine(area, guard, hook):
    """Per axis: a base (the hook sites narrow the area), narrowed by the guard. Returns (scope sets, per axis source)."""
    scope, src = {}, {}
    for ax in AXES:
        a, g, h = area.get(ax), guard.get(ax), hook.get(ax)
        base, bsrc = a, "area"
        if h is not None:
            x = (h & a) if a is not None else set(h)
            if a is not None and x and x == a:
                base, bsrc = a, "area"          # the callers say no more than the module area
            else:
                base, bsrc = (x or set(h)), "hook"
        if g is not None:
            if base is None:
                scope[ax], src[ax] = set(g), "guard"
            else:
                x = set(g) & set(base)
                if x and x != set(base):
                    scope[ax], src[ax] = x, "guard"
                elif x:
                    scope[ax], src[ax] = set(base), bsrc
                else:
                    scope[ax], src[ax] = set(g), "guard"
        elif base is not None:
            scope[ax], src[ax] = set(base), bsrc
    return scope, src


def when_restr(text):
    """Strong situation phrase near the start of an overlay rule's `when` text (un-negated)."""
    t = (text or "")[:140]
    r = {}
    for rx, restr in WHEN_RX:
        mt = rx.search(t)
        if mt and not NEG_RX.search(t[max(0, mt.start() - 28):mt.start()]):
            r = merge_restr(r, restr)
    return norm_restr(r)


def trig_tags(text):
    """Trigger tags (fixed list TRIG_RX) found in a rule's `when` text."""
    t = text or ""
    return [tag for tag, rx in TRIG_RX if rx.search(t)]


# The commit each module had when the overlay rule lines were written (rule lines of later edits drift: a rule line is moved from
# that commit to the file now with `git diff -U0`; a module that is not listed is taken as it is now). Found by the share of rule lines
# that fall inside their function.
OVERLAY_LINES_AT = {
    "twai_tactics": "1a47972", "twai_siege": "9e9d235", "twai_village": "c5a1659", "twai_river": "edbb63e",
    "twai_exec": "9223563", "twai_seek": "95a845b", "twai_javgeneral": "ec4cbaa", "twai_patharound": "c5a1659",
    "twai_cmdhelp": "538ee68", "twai_citywall2": "6f81378", "twai_cmdlead": "6e54c25", "twai_streets": "92c91a0",
    "twai_propose": "21ba2bf", "twai_general2": "716bafe", "twai_skirmintent": "21ba2bf",
    "twai_forestdet": "5177802", "twai_skirmbind": "c3b3474", "twai_route": "251bdd5", "twai_phaltruth": "0bac8ef",
    "twai_skirmevade": "40cf75b", "twai_front2": "99734e7", "twai_cmdassign": "77a533e",
    "twai_terraintac": "68cedd5", "twai_sally": "490f77b", "twai_onefront": "0243a09", "twai_genguard": "470eb9c",
    "twai_cavhold": "538ee68", "twai_fort": "9e9d235", "twai_cmdbig": "99734e7", "twai_plantask": "538ee68",
    "twai_position": "891a8ef", "twai_linekeep": "e6e754d", "twai_lure": "9446162", "twai_genrear": "99734e7",
    "twai_gangup": "05d735b", "twai_pairfront": "a88709f", "twai_battlemap": "84b8f56", "twai_commit": "5fa98c4",
    "twai_pikes": "54b73be", "twai_landing": "f851bc9", "twai_citycounter": "acb4954", "twai_cmdline": "f851bc9",
    "twai_cmdmiss": "864ee7f", "twai_vilattr": "5c20dd1", "twai_cavcycle": "fbaa30b", "twai_cmdcav": "9446162",
    "twai_cmdskirm": "08416a3", "twai_cavsweep": "5fa98c4", "twai_stadt": "03b3008", "twai_pikefront": "148eb55",
    "twai_streetexit": "f553016", "twai_lineintact": "1ee2aab", "twai_genstay": "612f0a9",
    "twai_genfight": "921af4d", "twai_idlerider": "6b7b32a", "twai_faceflank": "b7b5e1c",
    "twai_genescape": "921af4d", "twai_farshooter": "9446319", "twai_skirmfoot": "a40c5ff",
    "twai_command": "5c20dd1", "twai_gather": "6098b62", "twai_oneside": "acc9fa7", "twai_gen4": "470eb9c",
    "twai_fort2": "47034a8", "twai_detailstrike": "985a551"
}

BOUND_RX = re.compile(r"\bbound (enemy )?foot|\bfoot\w*\b[^.;]{0,30}\bbound\b|\bbound by an own|\bpinned foot|\bfoot\w* (that is |which is )?pinned", re.I)


def target_tags(text):
    """Target classes (TGT_CLASSES, plus bound_foot: foot held in melee by an own unit) that the `when` text acts against."""
    t = text or ""
    out = [c for c, rx in TGT_RX if rx.search(t)]
    if BOUND_RX.search(t):
        out.append("bound_foot")
    return out


# prompt files that every battle loads (the common system prompt), and the lua bridge that runs in every battle: kind and side are
# verified any there; the other axes stay unknown (a text rule can be about one unit class or phase)
COMMON_PROMPTS = {"rules", "rules_common", "rules_groups", "strategy"}
BRIDGE_LUA = {"twai_battle4f"}


def other_ids(eng):
    """Scope of the prompt and lua entries (by file name): (scope sets, source, unknown axes)."""
    out = {}
    for k in eng.ann:
        if k.startswith("prompt:"):
            f = k[7:].split("#")[0]
            if f in PROMPT_RESTR:
                r = PROMPT_RESTR[f]
                out[k] = ({a: set(v) for a, v in r.items()}, {a: "area" for a in r}, set(AXES) - set(r) - {"kind", "side"})
            elif f in COMMON_PROMPTS:
                out[k] = ({}, {}, {"unit", "phase", "area"})
            else:
                out[k] = ({}, {}, set(AXES))
        elif k.startswith("lua:"):
            f = k[4:].split(":")[0].split(".")[0]
            out[k] = ({}, {}, {"unit", "phase", "area"} if f in BRIDGE_LUA else set(AXES))
    return out


def stored_pair(sc, src):
    st = to_stored(sc)
    return st, {ax: src.get(ax, "area") for ax in st}


def put(d, key, val):
    """Store a list under key, or remove the key when the list is empty (a re-run must not leave stale tags)."""
    if val:
        d[key] = val
    else:
        d.pop(key, None)


def scope_apply(eng, write=False):
    """Compute the scope of every annotation and rule; with write=True store it in the overlay file.
    Per axis a function or rule is restricted (scope), verified any (nothing stored) or unknown (scope_unk)."""
    fnres = {k: v + (eng.unk.get(k, set()),) for k, v in eng.compute().items()}
    fnres.update(other_ids(eng))
    C = collections.Counter
    stats = {"fn": 0, "fn_restr": 0, "fn_any": 0, "fn_unk": 0, "rules": 0, "rules_restr": 0, "rules_any": 0, "rules_unk": 0,
             "ax_fn": {t: C() for t in "RAU"}, "ax_rule": {t: C() for t in "RAU"}, "src_rule": C(), "when_narrowed": 0,
             "trig": C(), "tgt": C(), "unk_mod": C(), "unresolved": 0, "branch_mapped": 0, "branch_narrowed": 0, "branch_cleared": 0}
    for k, (sc, src, unk) in fnres.items():
        a = eng.ann[k]
        st, ss = stored_pair(sc, src)
        unk = {ax for ax in unk if ax not in st}
        a["scope"], a["scope_src"] = st, ss
        put(a, "scope_unk", sorted(unk))
        put(a, "tgt", target_tags(a.get("summary")))          # what the function as a whole acts against (its summary line)
        if k.startswith("fn:"):
            stats["fn"] += 1
            stats["fn_restr"] += bool(st)
            stats["fn_unk"] += bool(unk)
            stats["fn_any"] += (not st and not unk)
            for ax in AXES:
                stats["ax_fn"]["R" if ax in st else ("U" if ax in unk else "A")][ax] += 1
        for r in a.get("rules") or []:
            rs, rsrc = {ax: set(v) for ax, v in sc.items()}, dict(src)
            runk0 = set(unk)
            if k.startswith("fn:") and (unk or sc):
                rb = eng.rule_branch(k, r)
                if rb is not None:
                    stats["branch_mapped"] += 1
                    br, bu = rb
                    for ax, v in br.items():
                        cur = rs.get(ax)
                        if cur is None:
                            rs[ax], rsrc[ax] = set(v), "branch"
                        else:
                            x = cur & v
                            if x and x != cur:
                                rs[ax], rsrc[ax] = x, "branch"
                    caller = eng.unk_caller.get(k, set(AXES))
                    runk0 = {ax for ax in unk if ax in caller or ax in bu or ax in rs}
                    stats["branch_cleared"] += len(unk - runk0 - set(rs)) > 0
                    stats["branch_narrowed"] += any(rsrc.get(ax) == "branch" for ax in rs)
            wr = when_restr(r.get("when"))
            for ax, v in wr.items():
                cur = rs.get(ax)
                if cur is None:
                    rs[ax], rsrc[ax] = set(v), "when"
                else:
                    x = cur & v
                    if x and x != cur:
                        rs[ax], rsrc[ax] = x, "when"
            rs = eng.derive_side(rs, rsrc)
            rst, rss = stored_pair(rs, rsrc)
            runk = {ax for ax in runk0 if ax not in rst}
            r["scope"], r["scope_src"] = rst, rss
            put(r, "scope_unk", sorted(runk))
            tg, tt = trig_tags(r.get("when")), target_tags(r.get("when"))
            put(r, "trig", tg)
            put(r, "tgt", tt)
            for t in tg:
                stats["trig"][t] += 1
            for t in tt:
                stats["tgt"][t] += 1
            stats["rules"] += 1
            stats["rules_restr"] += bool(rst)
            stats["rules_unk"] += bool(runk)
            stats["rules_any"] += (not rst and not runk)
            if runk and k.startswith("fn:"):
                stats["unk_mod"][k[3:].partition(".")[0]] += 1
            for ax in AXES:
                stats["ax_rule"]["R" if ax in rst else ("U" if ax in runk else "A")][ax] += 1
            for ax in rst:
                stats["src_rule"][rss[ax]] += 1
            if rst != st:
                stats["when_narrowed"] += 1
    for k, a in eng.ann.items():
        if k.startswith("fn:") and k not in fnres:
            stats["unresolved"] += 1
    if write:
        with open(OVERLAY, "w", encoding="utf-8", newline="\n") as f:
            json.dump(eng.ov, f, ensure_ascii=False, separators=(",", ":"))
    return stats


def pct(n, d):
    return 100.0 * n / max(1, d)


def scope_text(stats):
    L = ["# scope coverage (restricted / verified any / unknown)"]
    for lab, n, pre in (("functions", stats["fn"], "fn"), ("rules", stats["rules"], "rules")):
        L.append("%s %d: restricted on at least one axis %d (%.1f%%), unknown on at least one axis %d (%.1f%%), "
                 "verified any on every axis %d (%.1f%%)" % (lab, n, stats[pre + "_restr"], pct(stats[pre + "_restr"], n),
                                                           stats[pre + "_unk"], pct(stats[pre + "_unk"], n),
                                                           stats[pre + "_any"], pct(stats[pre + "_any"], n)))
    L.append("narrowed beyond their function by the rule text: %d" % stats["when_narrowed"])
    L.append("rules placed in their branch: %d, narrowed by the branch: %d, unknown axes cleared by the branch: %d" % (
        stats["branch_mapped"], stats["branch_narrowed"], stats["branch_cleared"]))
    for lab, key in (("functions", "ax_fn"), ("rules", "ax_rule")):
        L.append("per axis (%s), restricted / any / unknown:" % lab)
        for ax in AXES:
            L.append("    %-6s %5d / %5d / %5d" % (ax, stats[key]["R"][ax], stats[key]["A"][ax], stats[key]["U"][ax]))
    L.append("rule values by source: " + ", ".join("%s %d" % kv for kv in sorted(stats["src_rule"].items())))
    L.append("rules with a trigger tag: " + ", ".join("%s %d" % kv for kv in sorted(stats["trig"].items())))
    L.append("rules with a target class: " + ", ".join("%s %d" % kv for kv in sorted(stats["tgt"].items())))
    L.append("modules by unknown rules: " + ", ".join("%s %d" % kv for kv in stats["unk_mod"].most_common(25)))
    return "\n".join(L)


# ---------------------------------------------------------------------------- conflicts: table A of OWNER_DECISIONS.md
# conflict id -> variants: (label, [site, ...]); a site is "module" (the module's dominant scope) or "module.Qual.name" (one function).
# Built by hand from the T*.md rows and the reason check text; ids without a situation difference in their own words are in NO_AXIS.
CONFLICT_SITES = {
    "B-T04-1": [("GE4 slot", ["twai_genpos"]), ("tactician slot", ["twai_tactics.Tactician.general_groups"])],
    "B1": [("CMD5c", ["twai_cmdbig"]), ("VIL4d", ["twai_vilattr"]), ("GUA1", ["twai_giveupall"])],
    "B2": [("verdict", ["twai_verdict.Verdict._update"]), ("LOST1", ["twai_lostcheck.check", "twai_lostcheck.signs"]), ("CMD5c", ["twai_cmdbig._lost"])],
    "B3": [("verdict", ["twai_verdict"]), ("hopeless flag", ["twai_tactics.Tactician.hopeless_groups"]), ("siege give-up", ["twai_cityatt"])],
    "B4": [("RW1", ["twai_retreat"]), ("hopeless army", ["twai_tactics.Tactician.hopeless_groups"]),
           ("general alone", ["twai_tactics.Tactician.general_withdraw"]), ("VIL4d", ["twai_vilattr"]), ("SG1 city.11", ["twai_cityatt"])],
    "B5": [("flight", ["twai_noretreat"]), ("gallery crew", ["twai_galwithdraw"]), ("ship hand-over", ["twai_landing"])],
    "B6": [("SP2", ["twai_cavspear"]), ("sticky emitter", ["twai_retreat"])],
    "B-T07-3": [("NR1", ["twai_noretreat"]), ("tactician contact", ["twai_tactics.Tactician.contacts"]), ("elephant", ["twai_elephant"])],
    "B-T07-1": [("NR1", ["twai_noretreat"]), ("cavbreak", ["twai_cavbreak"]), ("elephant", ["twai_elephant"])],
    "B-T07-2": [("NR1 foot", ["twai_noretreat"]), ("BK1 rider", ["twai_cavbreak"]), ("ESC1", ["twai_escape"]), ("CX1", ["twai_cavexit"])],
    "B-T07-4": [("NR1", ["twai_noretreat"]), ("cavbreak", ["twai_cavbreak"])],
    "B-T07-5": [("ARB7a field", ["twai_mayleave.decide", "twai_mayleave._decide"]), ("old MK1 gate", ["twai_meleekeep.gate", "twai_meleekeep._gate"])],
    "B-T16-1": [("posture", ["twai_engineposture"]), ("village hold", ["twai_village"]), ("city attack", ["twai_cityatt"]), ("more mass", ["twai_widenline"])],
    "B-T16-2": [("cavhold", ["twai_cavhold"]), ("meleekeep", ["twai_meleekeep"]), ("detailstrike", ["twai_detailstrike"])],
    "B-T16-3": [("DD2", ["twai_detailstrike"]), ("CH1", ["twai_cavhold"]), ("FACE1", ["twai_faceguard"])],
    "B-T16-4": [("PS1", ["twai_engineposture.posture"]), ("DW1", ["twai_defwait.recheck"])],
    "B-T05-1": [("unitq", ["twai_unitq"]), ("rearguard", ["twai_rearguard"]), ("strength", ["twai_strength"])],
    "B-T05-2": [("seek", ["twai_seek"]), ("defwait", ["twai_defwait"]), ("farfoes", ["twai_farfoes"]), ("unitq", ["twai_unitq"])],
    "B-T11-1": [("seek", ["twai_seek"]), ("defwait", ["twai_defwait"]), ("farfoes", ["twai_farfoes"]), ("unitq", ["twai_unitq"])],
    "B-T05-3": [("skirmish_step", ["twai_tactics.Tactician.skirmish_step"]), ("outside_step", ["twai_tactics.Tactician.outside_step"])],
    "B-T06-1": [("calm_groups", ["twai_fatigue.calm_groups"]), ("RN1", ["twai_formrun"])],
    "B-T06-2": [("sally", ["twai_sally"]), ("STR1", ["twai_strength"])],
    "B-T06-3": [("genabil", ["twai_genabil.GenAbil.wavering"]), ("relief2", ["twai_relief2.score", "twai_relief2.losing"])],
    "B-T04-3": [("H5", ["twai_genstrike.target", "twai_genstrike.candidates"]), ("GEN3", ["twai_genrear._worth", "twai_genrear._cand_why", "twai_genrear._target"])],
    "B-T04-2": [("GH5", ["twai_huntchain"]), ("JG1", ["twai_javgeneral"]), ("GH6", ["twai_huntleash"]), ("DD2", ["twai_detailstrike"])],
    "B-T09-1": [("claims SIT1", ["twai_situation"]), ("hold MX2", ["twai_arbhold"]), ("commit ARB7b", ["twai_commit"])],
    "B-T09-2": [("OWNERS", ["twai_arbiter"]), ("IR1", ["twai_idlerider"]), ("GH6", ["twai_huntleash"])],
    "B-T09-3": [("ARB7b", ["twai_commit"]), ("MX2", ["twai_arbhold"])],
    "B-T09-4": [("LF2", ["twai_onefront._cover", "twai_onefront._taken"]), ("FLD7", ["twai_widenline._apply"])],
    "B-T09-5": [("GE3 EXIT", ["twai_genguard"]), ("OWNERS", ["twai_arbiter"])],
    "B-T09-6": [("LAD1 field", ["twai_ladder.run"]), ("siege chain", ["twai_siege"])],
    "B-T09-7": [("wrapper a", ["twai_cavhold"]), ("wrapper b", ["twai_pikes"])],
    "B-T09-8": [("PS1", ["twai_engineposture"]), ("start plan", ["twai_startplan"]), ("village", ["twai_vilcmd"])],
    "B-T13-4": [("engineposture", ["twai_engineposture"]), ("VIL3", ["twai_vilcmd"])],
    "B-T08-3": [("SP2", ["twai_cavspear"]), ("ESC1", ["twai_escape"]), ("FR1", ["twai_flankround"])],
    "B-T08-2": [("faceguard", ["twai_faceguard"]), ("flankround", ["twai_flankround"]), ("escape", ["twai_escape"])],
    "B-T08-4": [("FACE1", ["twai_faceguard"]), ("ARB6", ["twai_framer"])],
    "B-T08-1": [("exec", ["twai_exec"]), ("faceguard", ["twai_faceguard"])],
    "B-T10-1": [("UF1", ["twai_underfire.attack"]), ("DW1", ["twai_defwait.recheck"]), ("DA1", ["twai_defattack._update"]), ("DEF2", ["twai_supattack._update"])],
    "B-T10-2": [("bridge phase", ["twai_exec"]), ("tactician phase", ["twai_tactics.Tactician.step"])],
    "B-T10-3": [("endgame modes", ["twai_tactics.Tactician.endgame_group"]), ("cavspear", ["twai_cavspear"])],
    "B-T12-2": [("citywall2", ["twai_citywall2"]), ("arbiter take", ["twai_arbiter"])],
    "B-T12-3": [("street way round SN4b", ["twai_cavapproach"]), ("field FR1", ["twai_flankround"]), ("PA1", ["twai_patharound"])],
    "B-T12-4": [("SCV1 attack", ["twai_siegecav"]), ("SN5a defence", ["twai_cavdefence"]), ("SN3a defence", ["twai_streetcav"])],
    "B-T12-1": [("siege a", ["twai_siege"]), ("citywall2", ["twai_citywall2"])],
    "B-T12-5": [("copy a", ["twai_siege"]), ("copy b", ["twai_citywall2"])],
    "B-T13-1": [("LND1", ["twai_landing"]), ("Z13z9 picker", ["twai_tactics.Tactician.beach_target"])],
    "B-T13-2": [("LND1 geometry", ["twai_landing"]), ("beach_target", ["twai_tactics.Tactician.beach_target"])],
    "B-T13-3": [("siege_ships", ["twai_tactics.Tactician.siege_ships"]), ("landing", ["twai_landing"])],
    "B-T14-1": [("cavhold", ["twai_cavhold"]), ("missiletarget", ["twai_missiletarget"]), ("seek", ["twai_seek"])],
    "B-T15-1": [("cavcycle", ["twai_cavcycle"]), ("backtoback", ["twai_backtoback"]), ("linekeep", ["twai_linekeep"])],
    "B-T11-2": [("cavhold", ["twai_cavhold"]), ("escape", ["twai_escape"])],
    "B-T11-3": [("seek", ["twai_seek"]), ("cavhold", ["twai_cavhold"])],
    "B-T17-1": [("arbclaim", ["twai_arbclaim"]), ("advtell", ["twai_advtell"]), ("arbiter", ["twai_arbiter"])],
}
# rows whose variants differ in no situation by their own reason check (naming, pattern, copy, timing)
NO_AXIS = {"B6", "B-T09-2", "B-T09-3", "B-T09-7", "B-T10-2", "B-T10-3", "B-T13-2", "B-T08-4"}


class SiteScope(object):
    def __init__(self, eng):
        self.eng = eng
        self.res = eng.compute()
        self.bymod = collections.defaultdict(list)
        for k in self.res:
            if k.startswith("fn:"):
                self.bymod[k[3:].partition(".")[0]].append(k)
        self.warn = []

    def keys_of(self, spec):
        """Overlay ids of a site: every function of a module, or one function."""
        if spec.startswith("twai_") and spec in self.eng.idx.mods and "." not in spec:
            return list(self.bymod.get(spec, []))
        k = "fn:" + spec
        if k in self.res:
            return [k]
        cand = [x for x in self.res if x.startswith("fn:" + spec.split(".")[0] + ".") and x.endswith("." + spec.split(".")[-1])]
        return cand[:1]

    def site(self, spec):
        """Stored scope of a module (dominant scope of its functions) or of one function."""
        if spec.startswith("twai_") and spec in self.eng.idx.mods and "." not in spec:
            ks = self.bymod.get(spec, [])
            if ks:
                stored = [to_stored(self.res[k][0]) for k in ks]
            else:       # no overlay entries: use the defs of the file with area and guards only
                stored = [to_stored(combine(self.eng.module_area(spec), self.eng.guard_of(spec, q), {})[0])
                          for (mm, q) in self.eng.fns if mm == spec]
                if not stored:
                    self.warn.append("no functions: " + spec)
                    return {}
            out = {}
            for ax in AXES:
                have = [from_stored(s).get(ax) for s in stored]
                have = [h for h in have if h]
                if len(have) * 2 >= len(stored):
                    u = set()
                    for h in have:
                        u |= h
                    if u != set(VOCAB[ax]):
                        out[ax] = u
            return to_stored(out)
        ks = self.keys_of(spec)
        if not ks:
            self.warn.append("unresolved: " + spec)
            return {}
        return to_stored(self.res[ks[0]][0])

    def rule_scope(self, spec):
        """A site seen through its rules: per axis the union of the rule scopes when at least half of the rules restrict it
        (the rule text can narrow a function: outside the walls, near a breach), plus the trigger tags and target classes."""
        rules = []
        for k in self.keys_of(spec):
            rules += self.eng.ann[k].get("rules") or []
        sc = {}
        for ax in AXES:
            have = [from_stored(r.get("scope")).get(ax) for r in rules]
            have = [h for h in have if h]
            if rules and len(have) * 2 >= len(rules):
                u = set()
                for h in have:
                    u |= h
                if u != set(VOCAB[ax]):
                    sc[ax] = u
        unk = set()
        for ax in AXES:
            if ax not in sc and rules and sum(1 for r in rules if ax in (r.get("scope_unk") or [])) * 2 >= len(rules):
                unk.add(ax)
        trig = collections.Counter(t for r in rules for t in (r.get("trig") or []))
        tgt = collections.Counter(t for r in rules for t in (r.get("tgt") or []))
        for k in self.keys_of(spec):
            tgt.update(self.eng.ann[k].get("tgt") or [])
        return to_stored(sc), unk, trig, tgt, len(rules)

    def variant(self, specs):
        """(stored scope, unknown axes, trigger counter, target counter) of one variant (a list of sites)."""
        parts = [self.rule_scope(sp) for sp in specs]
        base = [self.site(sp) for sp in specs]
        sc = scope_union([p[0] if p[0] else b for p, b in zip(parts, base)])
        unk = set.intersection(*[p[1] for p in parts]) if parts else set()
        trig, tgt = collections.Counter(), collections.Counter()
        for p in parts:
            trig.update(p[2])
            tgt.update(p[3])
        precise = all("." in sp[5:] for sp in specs)          # function level sites only: a module mixes too many triggers
        return sc, {ax for ax in unk if ax not in sc}, trig, tgt, sum(p[4] for p in parts), precise


def fmt_scope(v):
    sc, unk, trig, tgt = v[:4]
    out = " ".join("%s=%s" % (ax[0] if ax != "unit" else "u", "/".join(x)) for ax, x in sc.items()) or "any"
    if unk:
        out += "  unknown: " + ",".join(sorted(unk))
    if trig:
        out += "  trig: " + ",".join(t[5:] for t, n in trig.most_common(6))
    if tgt:
        out += "  tgt: " + ",".join(t for t, n in tgt.most_common(4))
    return out


# Trigger and target tags are noisy when summed over a module: a tag only separates two variants when it was vetted against the
# words of the reason check of that row (the tag the owner's reason names) and the sites are single functions.
TRIG_VETTED = {"B2": {"trig:hold_s"}, "B-T07-5": {"trig:handled"}, "B-T09-6": {"trig:fallback"}, "B-T16-4": {"trig:hold_s", "trig:power_known"},
               "B-T09-4": {"trig:prio"}, "B-T10-1": {"trig:enemy_charge", "trig:hold_s", "trig:power_known"},
               "B-T04-2": {"trig:leash", "trig:power_known"}, "B-T12-2": {"trig:take"}, "B-T13-1": {"trig:no_target", "trig:fallback"}}
TGT_VETTED = {"B-T04-3": {"bound_foot"}}


def trig_sep(ta, tb, vetted):
    """Vetted trigger tags that one variant has on at least one rule and the other has on none."""
    return sorted({t for t in vetted if bool(ta.get(t)) != bool(tb.get(t))})


def tgt_sep(ta, tb, vetted):
    """Vetted target classes that only one variant names."""
    return sorted({t for t in vetted if bool(ta.get(t)) != bool(tb.get(t))})


def conflict_result(ss, cid):
    """Per conflict: variant scopes, pairwise results, a verdict word. A pair is separated by place (an axis where both are
    restricted and disjoint), by trigger or by target class."""
    vs = [(lab, ss.variant(specs)) for lab, specs in CONFLICT_SITES[cid]]
    pairs = []
    for i in range(len(vs)):
        for j in range(i + 1, len(vs)):
            ok, dis = scopes_overlap(vs[i][1][0], vs[j][1][0])
            both = vs[i][1][5] and vs[j][1][5]
            ts = trig_sep(vs[i][1][2], vs[j][1][2], TRIG_VETTED.get(cid, ())) if both else []
            gs = tgt_sep(vs[i][1][3], vs[j][1][3], TGT_VETTED.get(cid, ())) if both else []
            pairs.append((vs[i][0], vs[j][0], ok, dis, ts, gs))
    nsep = sum(1 for p in pairs if (not p[2]) or p[4] or p[5])
    if cid in NO_AXIS:
        word = "no situation axis"
    elif nsep == 0:
        word = "overlap"
    else:
        def why(p):
            w = []
            if p[3]:
                w.append("place " + "/".join(p[3]))
            if p[4]:
                w.append("trigger " + "/".join(t[5:] for t in p[4]))
            if p[5]:
                w.append("target " + "/".join(p[5]))
            return "; ".join(w)
        if nsep == len(pairs):
            axes = sorted({a for p in pairs for a in p[3]})
            if not any(p[4] or p[5] for p in pairs):
                word = "disjoint (%s)" % ", ".join(axes)
            else:
                word = "separated (%s)" % " + ".join(sorted({why(p) for p in pairs if why(p)}))[:160]
        else:
            word = "partly (%s)" % ", ".join("%s|%s: %s" % (p[0], p[1], why(p)) for p in pairs if (not p[2]) or p[4] or p[5])
    return vs, pairs, word


AXIS_HINTS = [("kind", r"field|siege|village|settlement|city|naval|ship|landing|fort|street"),
              ("unit", r"foot|rider|cavalry|elephant|general|missile|spear|pike|javelin"),
              ("phase", r"contact|melee|endgame|phase|timer|moment|forming|deploy"),
              ("side", r"attacker|attack side|defen[cs]e side|defender"), ("area", r"street|wall|gate")]


# both-needed rows whose scopes still overlap after round 2, and why (no " | " in the text: the row parser splits on it)
REMAIN = {
    "B2": "same tag hold_s on both (15 s against 45 s); votes against signs is no tag in the list",
    "B3": "the verdict is a battle-wide measure, it overlaps both readers by design; flag and give-up are separated by kind",
    "B-T06-3": "relief2 in contact lies inside genabil's range: same result by design, so a real overlap",
    "B-T04-2": "nine hunters share place and tags; they differ by their own riders, ratios and leash numbers",
    "B-T09-4": "priority 50 against 60 is a number, not a tag value; same place",
    "B-T10-1": "UF1 is separated by enemy_charge; DW1, DA1 and DEF2 share power ratio and timer, they differ by thresholds",
    "B-T12-2": "order of take inside one function; no tag, no place difference",
    "B-T13-1": "LND1 and the old picker share place; they differ by the search outcome, and the landing target rows carry no tag",
}


def missing_axis(reason):
    t = re.sub(r"\*\*[^*]+\*\*:?", "", reason).lower()
    hits = [ax for ax, rx in AXIS_HINTS if re.search(rx, t)]
    return hits


def decisions_rows():
    L = open(DECISIONS, encoding="utf-8").read().split("\n")
    i = [k for k, l in enumerate(L) if l.startswith("## A.")][0]
    return L, i


def verdict_of(reason):
    mt = re.match(r"\*\*([^*]+)\*\*", reason.strip())
    return mt.group(1) if mt else "?"


def scope_conflicts(write_decisions=False):
    eng = ScopeEngine()
    scope_apply(eng, write=False)
    ss = SiteScope(eng)
    L, i0 = decisions_rows()
    out, rowwords = [], {}
    for k in range(i0, len(L)):
        l = L[k]
        if k > i0 and l.startswith("## "):
            break
        if l.startswith("| id |") and "scope overlap" not in l:
            L[k] = l.rstrip() + " scope overlap |"
            continue
        if l.startswith("|---") and k < i0 + 4 and l.count("|") == 7:
            L[k] = l.rstrip() + "---|"
            continue
        if l.startswith("| ") and not l.startswith("| id") and not l.startswith("|---"):
            c = [x.strip() for x in l.strip().strip("|").split(" | ")]
            if len(c) not in (6, 7) or c[0] not in CONFLICT_SITES:
                continue
            cid = c[0]
            vs, pairs, word = conflict_result(ss, cid)
            verdict = verdict_of(c[5])
            note = word
            if verdict == "both needed" and word.startswith("overlap"):
                note += "; missing axis: " + (", ".join(missing_axis(c[5])) or "none named")
            if verdict == "both needed" and cid in REMAIN and (word.startswith("overlap") or word.startswith("partly")):
                note += "; remains: " + REMAIN[cid]
            L[k] = "| " + " | ".join(c[:6] + [note]) + " |"
            rowwords[cid] = (verdict, word, vs, note)
    if write_decisions:
        with open(DECISIONS, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(L))
    return rowwords, ss.warn


def scope_main(a):
    if a.conflicts or a.decisions:
        rows, warn = scope_conflicts(write_decisions=a.decisions)
        L = ["# scope of the conflict variants (%d ids)" % len(rows)]
        for cid, (verdict, word, vs, note) in rows.items():
            L.append("%s [%s] -> %s" % (cid, verdict, note))
            for lab, sc in vs:
                L.append("    %-22s %s" % (lab, fmt_scope(sc)))
        L += ["", "warnings: " + "; ".join(warn) if warn else "warnings: none"]
        return "\n".join(L)
    eng = ScopeEngine()
    stats = scope_apply(eng, write=a.write)
    return scope_text(stats) + ("\nwritten %s" % OVERLAY if a.write else "\n(dry run: add --write to store the scope in the overlay)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("theme", nargs="?")
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--emit", help="writers --emit withdraw: places that make a withdraw or rout order")
    ap.add_argument("--themes", action="store_true")
    ap.add_argument("--groups", action="store_true")
    ap.add_argument("--trace", action="store_true")
    ap.add_argument("--t01", action="store_true")
    ap.add_argument("--limit", type=int, default=60)
    ap.add_argument("--write", action="store_true", help="scope: store scope and scope_src in sysmap_overlay.json")
    ap.add_argument("--conflicts", action="store_true", help="scope: scopes of the variants of every conflict id of table A")
    ap.add_argument("--decisions", action="store_true", help="scope: write the column 'scope overlap' into OWNER_DECISIONS.md")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if a.themes:
        text = "\n".join("%-18s tags=%s rx=%s" % (k, ",".join(v["tags"]), v["rx"]) for k, v in THEMES.items())
    elif a.groups:
        text = groups_md()
    elif a.theme in ("writers", "readers") and (a.emit or a.rest):
        text = writers_text([x for r in a.rest for x in r.split(",") if x] or None, a.emit, a.theme == "readers")
    elif a.theme == "scope":
        text = scope_main(a)
    elif a.theme == "hooks":
        text = hooks_text(a.rest[0] if a.rest else None)
    elif a.theme == "rout" and (a.trace or a.t01):
        sc = RoutScan()
        rows = sc.rows()
        if a.t01:
            text = build_t01(sc, rows)
        else:
            text = trace_text(rows)
    elif a.theme:
        text = theme_scan(a.theme, a.limit)
    else:
        ap.print_help()
        return 0
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")
        print("written %s (%d lines)" % (a.out, text.count("\n") + 1))
    else:
        sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
