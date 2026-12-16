"""test_twai_kf1_names.py - KF1: name clash guard over the runtime code (twai_mod/code/*.py), static, no game.

Why: SO1 (12.11., twai_battlefield: sally out on a field map = field battle, state tac._so1) was silently disabled on
23.11. when GT24b's stand-off breaker (twai_standoff) also called itself SO1 and wrote tac._so1. Each module test still
passed because it tests its module alone. This test looks at all modules together:
  A. every private Tactician attribute (tac._x = ..., tac.__dict__["_x"] = ..., tac.__dict__.setdefault("_x", ...),
     setattr(tac, "_x", ...), self._x = ... inside class Tactician) has exactly one writer module, unless it is in
     SHARED_ATTRS with a reason. Content changes by other modules (tac._x[k] = v, tac._x.pop(...)) are only listed.
  B. every package ID used as a log prefix ("<ID>:" or "<ID> error:" in a log/say/note call) belongs to one module,
     unless it is in SHARED_PREFIXES with a reason.
  C. every switch constant *_ON (module level) is defined in one module only (a re-export X_ON = M.X_ON is fine).
  D. every package ID in a module docstring head ("twai_x.py - <ID>: ...") names one module, unless in SHARED_HEADS.
PENDING lists attribute clashes that are bugs with a fix on the way: they FAIL until the fix lands. A new clash
needs a fix or an allow list entry with its reason (CLAUDE.md working rule 11).
Start: python twai_dev\\tests\\test_twai_kf1_names.py   (-v prints every list)"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import ast
import collections
import glob
import os
import re
import sys

CODE = _twaipath.MOD_CODE
VERBOSE = "-v" in sys.argv
fails = []
N = [0]

TAC_NAMES = {"tac", "self.tac", "cmd.tac", "c.tac", "commander.tac", "tactician"}
LOG_CALLS = {"log", "_log", "say", "_say", "note", "_note", "_log_once", "_sayb", "lg", "ask", "print", "warn",
             "_warn", "info"}
MUTATE_CALLS = {"append", "extend", "pop", "update", "clear", "add", "discard", "remove", "setdefault", "insert"}
ID_RE = re.compile(r"^([A-Z][A-Z0-9]*[0-9][A-Za-z0-9]*)(?::| error\b)")

# A. attributes that are written by several modules on purpose: name -> reason
SHARED_ATTRS = {
    "_ambush_sprung": "AM1 (twai_ambush2) springs Claude's ambush role in Tactician.ambush_groups on purpose",
    "_cmd1": "CMD2 (twai_cmdgoal) nests its memory in the CMD1 memory (key cmd2) so the tactician gets no new attribute",
    "_fc_esc": "scratch flag of twai_forecast.escape_ok: GE1 (twai_genfight) and PT1 (twai_plancheck) reset it first",
    "_terr1": "MX4 (twai_terrrecheck) clears the TERR1 cache of twai_position once so it recomputes with the battle map",
}
# bugs with a fix on the way: attribute -> (writer module that must go, note). FAIL while that module still writes it.
PENDING = {
    "_so1": ("twai_battlefield", "SO1 sally check and GT24b stand-off breaker share tac._so1 (SO1b renames it)"),
}
# B. log prefixes used by several modules on purpose: ID -> reason
SHARED_PREFIXES = {
    "ARB1": "twai_skirmevade logs ARB1 claim refusals of its SV1 evade (arbiter decision lines)",
    "GE1": "GE1 is built in two modules: twai_genescape (escape) and twai_genfight (fight help)",
    "FX1": "FX1 is built in two modules: twai_churnfix (churn fixes) and twai_advhint (box_free, GE3 FX1 fix 09.12.)",
    "PK1": "twai_pikepin (PK2) runs inside PK1 of twai_pikes and logs the PK1 pike state",
    "PT1": "PT2/PT3 (twai_plancheck) log the PT1 plan task lines of twai_plantask",
    "SR1": "twai_cavsweep (CS1) logs why a SR1 spear ring rider is no CS1 hunter",
    "SU1": "twai_su1reinf is the SU1 fix 15.12. (the general reinforces a losing line unit, no new ID) and logs 'SU1: general ... (SU1 fix 15.12.)'",
    "SV1": "SV1 is built in two modules: twai_skirmcav and twai_skirmevade",
    "SV2": "SV2 is built in two modules: twai_skirmintent and its fix twai_evadeodds",
    "VIL4d": "the VIL4d fix (owner 09.12.) lives in twai_vilattr; twai_village keeps the VIL4d mass plan lines",
    "VIL1": "the VIL1 fix 09.12. (early approach, VIL1_EARLY_ON) lives in twai_vilpush; twai_village keeps the VIL1 lines",
    "VIL4g": "the VIL4g fix 09.12. (ALN1c whole-attack team, VIL4G_TEAM_ON) lives in twai_vilpush; twai_village keeps "
             "the VIL4g lines",
    "TR1": "TR1 is built in two modules: twai_terrainmap (source) and twai_terraintac (TR1c/TR1d tactics)",
    "FE1": "twai_farmissile is the FE1 fix 15.12. (one rider hunts a lone missile or artillery unit, FE1M_ON, no new ID)",
    "CMD4": "twai_cavjob is the CMD4 fix 15.12. (the cavalry job book: rear, pack, ride, hunt offers, CMD4_JOB_ON, no new ID)",
}
# C. switch names defined in several modules on purpose: name -> reason
SHARED_SWITCHES = {
}
# D. package IDs claimed in several module docstring heads on purpose: ID -> reason
SHARED_HEADS = {
    "DD1": "twai_detail2 holds the helpers of twai_detail (same switch DETAIL_ON)",
    "SU1": "twai_su1reinf is the SU1 fix 15.12. (the general reinforces a losing own line unit), twai_support the package",
    "GS1": "twai_gsrider is the GS1 fix 14.12. (strike side avoids free enemy riders, GS1_RIDER_SIDE_ON), twai_strikelane the package",
    "F3": "twai_gangpower is the F3 fix of 17.11. (gang strength), used by twai_gangup",
    "LND1": "twai_landatt is the LND1 fix 08.12. (6) attack (the attacker's ships), twai_landing the package (LND1_ATT_ON)",
    "PT1": "twai_planbrief is the PT1 fix of 19.11. (briefing row), twai_plantask the engine part",
    "SG1": "package SG1 is built in three modules (twai_citywall2 master switch, twai_cityfire, twai_cityatt)",
    "SV2": "twai_evadeodds is the SV2 fix of 19.11., twai_skirmintent the package",
    "GE4": "twai_genhome is the GE4 fix 14.12. (every general behind his own line or gap group, GE4_MULTI_ON), twai_genpos the package",
    "FE1": "twai_farmissile is the FE1 fix 15.12. (one rider hunts a lone missile or artillery unit, FE1M_ON), twai_farfoes the package",
    "SCV1": "twai_scvspear is the SCV1 fix 15.12. (a rider is not kept in melee with, nor sent through, spears the pin gate refuses), "
            "twai_siegecav the package",
    "SO1": "KNOWN clash: the GT24b stand-off breaker (twai_standoff) reused the ID of the 12.11. sally check "
           "(twai_battlefield); tolerated only with separate state (check A) and switches; never reuse an ID again",
}


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def _recv(node):
    try:
        return ast.unparse(node)
    except Exception:  # noqa
        return ""


def _private(name):
    return isinstance(name, str) and name.startswith("_") and not name.startswith("__")


def _dict_key(node):
    """'_x' for <tac>.__dict__["_x"], else None."""
    if (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == "__dict__"
            and _recv(node.value.value) in TAC_NAMES):
        k = node.slice
        if isinstance(k, ast.Constant) and _private(k.value):
            return k.value
    return None


def _tac_attr(node):
    """'_x' for <tac>._x or <tac>.__dict__["_x"], else None."""
    if isinstance(node, ast.Attribute) and _private(node.attr) and _recv(node.value) in TAC_NAMES:
        return node.attr
    return _dict_key(node)


class Scan(ast.NodeVisitor):
    def __init__(self, mod):
        self.mod = mod
        self.cls = []
        self.writes = collections.defaultdict(list)    # attr -> [line]
        self.mutates = collections.defaultdict(list)
        self.prefixes = collections.defaultdict(list)  # ID -> [line]

    def visit_ClassDef(self, n):
        self.cls.append(n.name)
        self.generic_visit(n)
        self.cls.pop()

    def _target(self, t, line):
        a = _tac_attr(t)
        if a is None and self.mod == "twai_tactics" and self.cls[-1:] == ["Tactician"] and isinstance(t, ast.Attribute) \
                and _private(t.attr) and _recv(t.value) == "self":
            a = t.attr
        if a is not None:
            self.writes[a].append(line)
            return
        if isinstance(t, ast.Subscript):
            a = _tac_attr(t.value)
            if a is not None:
                self.mutates[a].append(line)
        if isinstance(t, (ast.Tuple, ast.List)):
            for e in t.elts:
                self._target(e, line)

    def visit_Assign(self, n):
        for t in n.targets:
            self._target(t, n.lineno)
        self.generic_visit(n)

    def visit_AugAssign(self, n):
        self._target(n.target, n.lineno)
        self.generic_visit(n)

    def visit_AnnAssign(self, n):
        self._target(n.target, n.lineno)
        self.generic_visit(n)

    def visit_Call(self, n):
        f = n.func
        # setattr(tac, "_x", v)
        if isinstance(f, ast.Name) and f.id == "setattr" and len(n.args) >= 2 and _recv(n.args[0]) in TAC_NAMES \
                and isinstance(n.args[1], ast.Constant) and _private(n.args[1].value):
            self.writes[n.args[1].value].append(n.lineno)
        if isinstance(f, ast.Attribute):
            # tac.__dict__.setdefault("_x", v)
            if f.attr == "setdefault" and isinstance(f.value, ast.Attribute) and f.value.attr == "__dict__" \
                    and _recv(f.value.value) in TAC_NAMES and n.args and isinstance(n.args[0], ast.Constant) \
                    and _private(n.args[0].value):
                self.writes[n.args[0].value].append(n.lineno)
            # tac._x.pop(...), tac.__dict__["_x"].update(...)
            elif f.attr in MUTATE_CALLS:
                a = _tac_attr(f.value)
                if a is not None:
                    self.mutates[a].append(n.lineno)
            name = f.attr
        else:
            name = getattr(f, "id", "")
        if name in LOG_CALLS:
            for a in n.args:
                s = a.left if isinstance(a, ast.BinOp) else a
                if isinstance(s, ast.JoinedStr) and s.values and isinstance(s.values[0], ast.Constant):
                    s = s.values[0]
                if isinstance(s, ast.Constant) and isinstance(s.value, str):
                    m = ID_RE.match(s.value)
                    if m:
                        self.prefixes[m.group(1)].append(n.lineno)
        self.generic_visit(n)


HEAD_RE = re.compile(r"^\s*(?:twai_\w+\.py\s*[-:]+\s*)?(.*)")
HEAD_ID_RE = re.compile(r"\b([A-Z][A-Z0-9]*[0-9][A-Za-z0-9]*)\b")


def head_ids(tree):
    """Package IDs the module claims in its docstring head: first line, after the file name, up to the first ':' or
    '(' ("twai_standoff.py - SO1: the attacker ..." -> {"SO1"})."""
    doc = ast.get_docstring(tree) or ""
    m = HEAD_RE.match(doc.split("\n", 1)[0])
    if not m:
        return set()
    head = re.split(r"[:(]", m.group(1), maxsplit=1)[0]
    return set(HEAD_ID_RE.findall(head))


def switches(tree):
    """{NAME_ON: is_reexport} of the module level assignments."""
    out = {}
    for n in tree.body:
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name) and t.id.endswith("_ON"):
                    v = n.value
                    out[t.id] = isinstance(v, ast.Attribute) and v.attr == t.id
    return out


def scan_all(code=CODE):
    attrs = collections.defaultdict(dict)       # attr -> {mod: [lines]}
    muts = collections.defaultdict(dict)
    prefixes = collections.defaultdict(dict)
    sw = collections.defaultdict(list)          # name -> [mod] (re-exports left out)
    heads = collections.defaultdict(set)        # package ID in the module docstring head -> {mod}
    errors = []
    for p in sorted(glob.glob(os.path.join(code, "*.py"))):
        mod = os.path.splitext(os.path.basename(p))[0]
        try:
            with open(p, "r", encoding="utf-8") as f:
                tree = ast.parse(f.read(), filename=p)
        except Exception as e:  # noqa
            errors.append("%s: %s" % (mod, e))
            continue
        s = Scan(mod)
        s.visit(tree)
        for a, ls in s.writes.items():
            attrs[a][mod] = ls
        for a, ls in s.mutates.items():
            muts[a][mod] = ls
        for i, ls in s.prefixes.items():
            prefixes[i][mod] = ls
        for name, reexp in switches(tree).items():
            if not reexp:
                sw[name].append(mod)
        for i in head_ids(tree):
            heads[i].add(mod)
    return attrs, muts, prefixes, sw, heads, errors


def clashes(table, allowed, pending=()):
    return {k: v for k, v in sorted(table.items()) if len(v) > 1 and k not in allowed and k not in pending}


def fmt(d):
    return "; ".join("%s: %s" % (k, ", ".join(sorted(v))) for k, v in sorted(d.items()))


ATTRS, MUTS, PREFIXES, SW, HEADS, ERRORS = scan_all()

# 1-4: the scanner itself
check("every runtime module parses", not ERRORS, ERRORS)
check("scanner finds Tactician attribute writers (> 50)", len(ATTRS) > 50, len(ATTRS))
check("scanner finds tac._x = writers (_ambush_sprung in twai_ambush2, self._x in Tactician)",
      "twai_ambush2" in ATTRS.get("_ambush_sprung", {}) and "twai_tactics" in ATTRS.get("_ambush_sprung", {}),
      ATTRS.get("_ambush_sprung"))
check("scanner finds __dict__ writers (_am1 in twai_ambush2)", "twai_ambush2" in ATTRS.get("_am1", {}),
      ATTRS.get("_am1"))
check("scanner finds setdefault writers (_mx2 in twai_arbhold)", "twai_arbhold" in ATTRS.get("_mx2", {}),
      ATTRS.get("_mx2"))
check("scanner finds log prefixes (SO1 in twai_standoff)", "twai_standoff" in PREFIXES.get("SO1", {}),
      PREFIXES.get("SO1"))
check("scanner finds switches (SO1_ON, FIELD_CHECK_ON)", SW.get("SO1_ON") == ["twai_standoff"]
      and SW.get("FIELD_CHECK_ON") == ["twai_battlefield"], (SW.get("SO1_ON"), SW.get("FIELD_CHECK_ON")))

# 8-10: the scanner on synthetic code: a clash is seen, a re-export and a reader are not
_tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "testdata", "kf1_names")
_a2, _m2, _p2, _s2, _h2, _e2 = scan_all(_tmp)
check("synthetic: _foo written by two modules is a clash, package ID X9 claimed twice",
      set(clashes(_a2, {})) == {"_foo"} and set(clashes(_h2, {})) == {"X9"}, (fmt(clashes(_a2, {})), fmt(_h2)))
check("synthetic: X9: prefix in two modules, FOO_ON defined twice, re-export not counted",
      set(clashes(_p2, {})) == {"X9"} and set(clashes(_s2, {})) == {"FOO_ON"} and "BAR_ON" not in clashes(_s2, {}),
      (fmt(clashes(_p2, {})), fmt(clashes(_s2, {}))))
check("synthetic: content change and __dict__.get read are no writers", "_bar" not in _a2 and "twai_kfb" in
      _m2.get("_foo", {}), (dict(_a2), dict(_m2)))

# 11-12: allow lists are current (no stale entries)
check("SHARED_ATTRS entries all still shared", all(len(ATTRS.get(k, {})) > 1 for k in SHARED_ATTRS),
      [k for k in SHARED_ATTRS if len(ATTRS.get(k, {})) <= 1])
check("SHARED_PREFIXES and SHARED_SWITCHES entries all still shared",
      all(len(PREFIXES.get(k, {})) > 1 for k in SHARED_PREFIXES) and all(len(SW.get(k, ())) > 1
                                                                         for k in SHARED_SWITCHES),
      ([k for k in SHARED_PREFIXES if len(PREFIXES.get(k, {})) <= 1],
       [k for k in SHARED_SWITCHES if len(SW.get(k, ())) <= 1]))

# 13: A. one writer module per Tactician attribute
ca = clashes(ATTRS, SHARED_ATTRS, PENDING)
check("A: every private Tactician attribute has one writer module (or a SHARED_ATTRS reason)", not ca, fmt(ca))
# 14: the known SO1 clash (FAILS until SO1b lands)
for attr, (mod, why) in PENDING.items():
    still = mod in ATTRS.get(attr, {}) and len(ATTRS.get(attr, {})) > 1
    if still:
        print("KNOWN %s written by %s: %s. EXPECTED FAIL until SO1b" % (attr, ", ".join(sorted(ATTRS[attr])), why))
    check("A: %s no longer written by %s (%s)" % (attr, mod, why), not still, fmt({attr: ATTRS.get(attr, {})}))

# 15: B. one module per log prefix
cp = clashes(PREFIXES, SHARED_PREFIXES)
check("B: every log prefix <ID>: belongs to one module (or a SHARED_PREFIXES reason)", not cp, fmt(cp))
# 16: C. unique switch names
cs = clashes({k: set(v) for k, v in SW.items()}, SHARED_SWITCHES)
check("C: every *_ON switch name is defined in one module (or a SHARED_SWITCHES reason)", not cs, fmt(cs))
cs2 = {k: v for k, v in SW.items() if len(v) != len(set(v))}
check("C: no switch defined twice in one module", not cs2, cs2)

# 18-19: the SO1 lesson: a switch named after a package sits in the module that logs that package's prefix
dup_ids = {k for k in SW if k.endswith("_ON") and k[:-3] in PREFIXES and len(PREFIXES[k[:-3]]) > 1
           and k[:-3] not in SHARED_PREFIXES}
check("switch <ID>_ON and log prefix <ID>: not split over modules", not dup_ids, sorted(dup_ids))
check("switch SO1_ON module also owns the SO1: log prefix", set(PREFIXES.get("SO1", {})) <= set(SW.get("SO1_ON", ())),
      PREFIXES.get("SO1"))

# 20-21: D. one module per package ID in the module docstring head (the SO1 case: two modules called themselves SO1)
ch = clashes(HEADS, SHARED_HEADS)
check("D: every package ID in a module docstring head names one module (or a SHARED_HEADS reason)", not ch, fmt(ch))
check("SHARED_HEADS entries all still shared", all(len(HEADS.get(k, ())) > 1 for k in SHARED_HEADS),
      [k for k in SHARED_HEADS if len(HEADS.get(k, ())) <= 1])
for pid in SHARED_HEADS:
    if SHARED_HEADS[pid].startswith("KNOWN") and len(HEADS.get(pid, ())) > 1:
        print("KNOWN package ID %s claimed by %s" % (pid, ", ".join(sorted(HEADS[pid]))))

if VERBOSE:
    print("--- shared attributes (allowed): " + fmt({k: ATTRS.get(k, {}) for k in SHARED_ATTRS}))
    print("--- content changes by other modules: " + fmt({k: v for k, v in MUTS.items()
                                                         if set(v) - set(ATTRS.get(k, {}))}))
    print("--- shared prefixes (allowed): " + fmt({k: PREFIXES.get(k, {}) for k in SHARED_PREFIXES}))
    print("--- shared switches (allowed): " + fmt({k: SW.get(k, ()) for k in SHARED_SWITCHES}))
print("KF1 names: %d attributes, %d log prefixes, %d switches scanned" % (len(ATTRS), len(PREFIXES), len(SW)))
print("RESULT: %s (%d of %d checks)" % ("OK" if not fails else "FAILED (%d)" % len(fails), N[0] - len(fails), N[0]))
sys.exit(len(fails))
