#!/usr/bin/env python3
"""make_sysmap.py - SYSMAP: read-only code map of the TWAI runtime code.

Run from the repo root:  python twai_dev\\tools\\make_sysmap.py
Scans twai_mod/code (*.py via ast, *.lua via regex, *.md prompt files), twai_dev/tests/test_*.py, STAND.md section 1
and KNOWN_FIXES.md. Writes twai_dev/docs/sysmap/gen/{sysmap.json,dup_candidates.json,STATS.md}.
Area rules live in twai_dev/docs/sysmap/areas_sysmap.json (hand-editable). Nothing under twai_mod is touched.
Output is deterministic (sorted); only the "generated" field and the git hash change between runs on a clean tree."""
import ast
import builtins
import fnmatch
import hashlib
import json
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CODE = ROOT / "twai_mod" / "code"
TESTS = ROOT / "twai_dev" / "tests"
DOCS = ROOT / "twai_dev" / "docs"
SYSDIR = DOCS / "sysmap"
OUT = SYSDIR / "gen"
AREAS_FILE = SYSDIR / "areas_sysmap.json"
STAND = DOCS / "STAND.md"
KNOWN = DOCS / "KNOWN_FIXES.md"

AREAS = ["field", "city", "village", "fort", "naval", "general", "cavalry", "missile", "retreat", "claude", "core", "infra"]
SW_RE = re.compile(r"^[A-Z0-9_]+_ON$")
CONST_RE = re.compile(r"^_?[A-Z][A-Z0-9_]*$")
PKG_RE = re.compile(r"[A-Z]{1,8}[0-9]+[a-z]?[0-9]*[a-z]?")
BUILTIN_NAMES = set(dir(builtins))
BUILTIN_METHODS = set()
for _t in (list, dict, str, set, tuple, bytes, frozenset, int, float):
    BUILTIN_METHODS.update(n for n in dir(_t) if not n.startswith("__"))
BUILTIN_METHODS.update(["read", "write", "close", "seek", "readline", "readlines", "join", "exists", "isdir", "isfile",
                        "flush", "open", "debug", "info", "warning", "error", "match", "search", "sub", "group", "groups",
                        "total_seconds", "isoformat", "hexdigest", "sort", "most_common", "elapsed", "startswith"])
for _n in ("update", "step", "run"):          # project method names: let them go through the unique-name resolver
    BUILTIN_METHODS.discard(_n)
LOG_FUNCS = {"log", "_log", "log_once", "_log_once", "_logrow", "log_line", "print", "glog", "_glog", "log_slots",
             "log_owners", "_log_contact"}
UNIT_NAMES = {"u", "unit", "un", "uu", "foe", "ou", "eu", "fu"}
STATE_NAMES = {"st"}
HOSTS = ["twai_tactics.Tactician.step", "twai_tactics.Tactician.siege_finish", "twai_tactics.Tactician.siege_attack_finish",
         "twai_siege.SiegeAttack.step"]
SAME_NAME_EXCLUDE = sorted({"update", "__init__", "step", "run", "main", "log", "_log", "_log_once", "log_once", "apply",
                            "reset", "get", "set", "load", "save", "init", "setup", "check", "__repr__", "__str__",
                            "__enter__", "__exit__", "__len__", "__iter__", "__eq__", "__hash__", "__call__", "_logrow",
                            "finish", "start", "stop", "close", "open", "read", "write", "name", "value", "items",
                            "keys", "values", "copy", "clear", "add", "remove", "pop", "append", "test", "build", "parse",
                            "new", "make", "decide", "tick", "begin", "end", "info", "debug", "show", "dump"})
NEAR_K = 5
NEAR_MIN_LINES = 6
EXACT_MIN_LINES = 4
NEAR_THRESHOLD = 0.55
NEAR_CAP = 3000
DF_CAP = 400


def rel(p):
    return Path(p).resolve().relative_to(ROOT).as_posix()


# ----------------------------------------------------------------------------------------------------------- graph

class Graph:
    def __init__(self):
        self.nodes = {}
        self.edges = {}

    def node(self, nid, kind, **attrs):
        n = self.nodes.get(nid)
        if n is None:
            n = {"kind": kind}
            self.nodes[nid] = n
        n.update(attrs)
        return n

    def edge(self, src, dst, kind, file=None, line=None, **extra):
        key = (src, dst, kind, file or "", line or 0)
        if key not in self.edges:
            self.edges[key] = extra or None


# ------------------------------------------------------------------------------------------------- module collection

class FnInfo:
    __slots__ = ("id", "mod", "qual", "node", "cls", "parent", "nested", "line", "end", "name", "top_cls")

    def __init__(self):
        self.nested = {}
        self.parent = None
        self.cls = None
        self.top_cls = None


class ModInfo:
    def __init__(self, name, path, tree, src):
        self.name = name
        self.path = path
        self.rel = rel(path)
        self.tree = tree
        self.nlines = src.count("\n") + 1
        self.aliases = {}         # alias -> code module name
        self.from_imports = {}    # local name -> (code module, original name)
        self.ext_names = set()    # names bound to non-code imports
        self.top_fns = {}         # name -> fn id
        self.top_cls = {}         # name -> cls id
        self.cls_methods = {}     # class qual -> {name: fn id}
        self.cls_bases = {}       # class qual -> [base descriptors]
        self.cls_attr_types = defaultdict(dict)   # class qual -> {attr: (mod, class qual)}
        self.consts = {}          # name -> const id (or sw id)
        self.sw = {}              # name -> sw id
        self.fns = []             # FnInfo list
        self.getters = {}         # top function name -> code module it returns (sys.modules / __import__ pattern)
        self.dyn = {}             # module-level NAME -> code module (dynamic alias)
        self.name_alias = {}      # module-level NAME = alias.attr  -> (module, attr)
        self.imp_line = {}        # code module -> first import line
        self.str_consts = {}      # module-level NAME -> str value (log label constants)
        self.doc = ast.get_docstring(tree) or ""
        self.src_lines = src.split("\n")


ABS_PATH_RE = re.compile(r"[A-Za-z]:[\\/]|^/(home|Users)/")


def scrub(v):
    """Absolute paths must not appear in the output (rule: repo relative paths only)."""
    if isinstance(v, str) and ABS_PATH_RE.search(v):
        return "<absolute path removed>"
    if isinstance(v, (list, tuple)):
        return [scrub(x) for x in v]
    return v


def first_line(s):
    s = (s or "").strip()
    return s.split("\n", 1)[0][:200] if s else ""


def sub_stmts(node):
    for f in ("body", "orelse", "finalbody", "handlers", "cases"):
        v = getattr(node, f, None)
        if isinstance(v, list):
            for c in v:
                if isinstance(c, ast.AST):
                    yield c


def lit(node):
    try:
        v = ast.literal_eval(node)
    except Exception:  # noqa: BLE001
        return None
    return v


def collect_module(mi, code_names, graph):
    """Pass A: imports, defs, constants, switches."""
    tree = mi.tree
    # imports (anywhere in the file; function-level imports are rare but real)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                base = a.name.split(".")[0]
                local = a.asname or base
                if a.name in code_names:
                    mi.aliases[local] = a.name
                    mi.imp_line.setdefault(a.name, node.lineno)
                else:
                    mi.ext_names.add(local)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module in code_names:
                mi.imp_line.setdefault(node.module, node.lineno)
                for a in node.names:
                    mi.from_imports[a.asname or a.name] = (node.module, a.name)
            elif node.level == 0 and node.module:
                for a in node.names:
                    mi.ext_names.add(a.asname or a.name)
                    # "from pkg import twai_x" style

    def visit(parent, prefix, cls_q, parent_fn, top_cls):
        for child in sub_stmts(parent):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fi = FnInfo()
                qual = prefix + child.name
                fid = "fn:%s.%s" % (mi.name, qual)
                if fid in graph.nodes:
                    fid = "%s@%d" % (fid, child.lineno)
                fi.id, fi.mod, fi.qual, fi.node = fid, mi.name, qual, child
                fi.cls, fi.parent, fi.top_cls = cls_q, parent_fn, (cls_q or top_cls)
                fi.line = child.lineno
                fi.end = getattr(child, "end_lineno", child.lineno)
                fi.name = child.name
                mi.fns.append(fi)
                if parent_fn is not None:
                    parent_fn.nested[child.name] = fid
                elif cls_q is not None:
                    mi.cls_methods.setdefault(cls_q, {})[child.name] = fid
                else:
                    mi.top_fns.setdefault(child.name, fid)
                graph.node(fid, "fn", file=mi.rel, line=fi.line, end_line=fi.end, n_lines=fi.end - fi.line + 1,
                           **{"class": cls_q, "doc": first_line(ast.get_docstring(child)),
                              "decorators": sorted(ast.unparse(d)[:60] for d in child.decorator_list),
                              "nested": parent_fn is not None, "module": mi.name, "qual": qual})
                graph.edge("mod:" + mi.name, fid, "defines", mi.rel, fi.line)
                visit(child, qual + ".<locals>.", None, fi, fi.top_cls)
            elif isinstance(child, ast.ClassDef):
                qual = prefix + child.name
                cid = "cls:%s.%s" % (mi.name, qual)
                graph.node(cid, "cls", file=mi.rel, line=child.lineno, end_line=getattr(child, "end_lineno", child.lineno),
                           doc=first_line(ast.get_docstring(child)), module=mi.name, qual=qual)
                graph.edge("mod:" + mi.name, cid, "defines", mi.rel, child.lineno)
                if parent_fn is None and cls_q is None:
                    mi.top_cls.setdefault(child.name, cid)
                mi.cls_bases[qual] = [b for b in child.bases]
                mi.cls_methods.setdefault(qual, {})
                visit(child, qual + ".", qual, None, qual)
            else:
                visit(child, prefix, cls_q, parent_fn, top_cls)

    visit(tree, "", None, None, None)
    # module level constants (also inside top-level if/try blocks, not inside def/class)
    def consts_in(stmts):
        for st in stmts:
            if isinstance(st, (ast.Assign, ast.AnnAssign)):
                targets = st.targets if isinstance(st, ast.Assign) else [st.target]
                value = st.value
                for t in targets:
                    if isinstance(t, ast.Name):
                        yield t.id, value, st.lineno
            elif isinstance(st, (ast.If, ast.Try, ast.With, ast.For, ast.While)):
                for f in ("body", "orelse", "finalbody"):
                    yield from consts_in(getattr(st, f, []) or [])
                for h in getattr(st, "handlers", []) or []:
                    yield from consts_in(h.body)

    seen_sw = {}
    seen_const = {}
    for name, value, line in consts_in(tree.body):
        if SW_RE.match(name):
            v = lit(value) if value is not None else None
            seen_sw.setdefault(name, []).append((line, v if v is not None else (ast.unparse(value)[:60] if value is not None else None)))
        elif CONST_RE.match(name) and value is not None:
            v = lit(value)
            if isinstance(v, (int, float, str, tuple, bool)) and not (isinstance(v, str) and len(v) > 120):
                if isinstance(v, tuple) and len(v) > 12:
                    continue
                seen_const.setdefault(name, []).append((line, v))
    for name, lst in sorted(seen_sw.items()):
        sid = "sw:%s.%s" % (mi.name, name)
        line, val = lst[0]
        graph.node(sid, "sw", file=mi.rel, line=line, value=val, module=mi.name, lines=[l for l, _ in lst],
                   value_last=lst[-1][1])
        graph.edge("mod:" + mi.name, sid, "defines", mi.rel, line)
        mi.sw[name] = sid
        mi.consts[name] = sid
    for name, lst in sorted(seen_const.items()):
        if name in mi.sw:
            continue
        cid = "const:%s.%s" % (mi.name, name)
        line, val = lst[0]
        graph.node(cid, "const", file=mi.rel, line=line, value=scrub(val), module=mi.name)
        graph.edge("mod:" + mi.name, cid, "defines", mi.rel, line)
        mi.consts[name] = cid
        if isinstance(lst[0][1], str):
            mi.str_consts[name] = lst[0][1]


# ------------------------------------------------------------------------------------------------------- resolution

class Index:
    def __init__(self, mods):
        self.mods = mods
        self.method_index = defaultdict(list)   # method name -> [fn ids] (class methods only)
        for mi in mods.values():
            for cq, meths in mi.cls_methods.items():
                for n, fid in meths.items():
                    self.method_index[n].append(fid)
        self.tac_mod = "twai_tactics"
        self.tac_cls = "Tactician"

    def resolve_class(self, mi, node):
        """base expression -> (mod, class qual) or None"""
        if isinstance(node, ast.Name):
            if node.id in mi.top_cls:
                return (mi.name, node.id)
            if node.id in mi.from_imports:
                m, o = mi.from_imports[node.id]
                if o in self.mods[m].top_cls:
                    return (m, o)
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in mi.aliases:
            m = mi.aliases[node.value.id]
            if node.attr in self.mods[m].top_cls:
                return (m, node.attr)
        return None

    def find_method(self, mod, cls, name, depth=0):
        mi = self.mods.get(mod)
        if mi is None or depth > 6:
            return None
        meths = mi.cls_methods.get(cls, {})
        if name in meths:
            return meths[name]
        for b in mi.cls_bases.get(cls, []):
            rc = self.resolve_class(mi, b)
            if rc:
                r = self.find_method(rc[0], rc[1], name, depth + 1)
                if r:
                    return r
        return None

    def attr_type(self, mod, cls, attr):
        mi = self.mods.get(mod)
        if mi is None:
            return None
        return mi.cls_attr_types.get(cls, {}).get(attr)


TAC_ATTR_HINTS = {"db": ("twai_tactics", "UnitDB")}   # manual hint: Tactician.db is handed in as the UnitDB


def scan_attr_types(mods, idx):
    tm = mods.get("twai_tactics")
    if tm is not None:
        for a, t in TAC_ATTR_HINTS.items():
            tm.cls_attr_types["Tactician"].setdefault(a, t)
    for mi in mods.values():
        for fi in mi.fns:
            if fi.top_cls is None and fi.cls is None:
                continue
            cq = fi.cls or fi.top_cls
            for node in ast.walk(fi.node):
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                    rc = idx.resolve_class(mi, node.value.func)
                    if not rc:
                        continue
                    for t in node.targets:
                        if (isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self"):
                            mi.cls_attr_types[cq].setdefault(t.attr, rc)


def dyn_module(expr, mi, idx):
    """Code module a dynamic-import expression stands for (sys.modules.get("m"), __import__("m"), getter call)."""
    for n in ast.walk(expr):
        if isinstance(n, ast.Call):
            f = n.func
            fname = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else None)
            a0 = n.args[0] if n.args else None
            if isinstance(a0, ast.Constant) and isinstance(a0.value, str) and a0.value in idx.mods:
                if fname in ("__import__", "import_module"):
                    return a0.value
                if fname == "get" and isinstance(f, ast.Attribute) and isinstance(f.value, ast.Attribute) \
                        and f.value.attr == "modules":
                    return a0.value
            if isinstance(f, ast.Name) and f.id in mi.getters:
                return mi.getters[f.id]
            if isinstance(f, ast.Name) and f.id in ("_mod", "_m", "_get", "_imp", "_import", "_ext", "_load") \
                    and isinstance(a0, ast.Constant) and a0.value in idx.mods:
                return a0.value
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in mi.aliases:
                g = idx.mods[mi.aliases[f.value.id]].getters
                if f.attr in g:
                    return g[f.attr]
        elif isinstance(n, ast.Subscript) and isinstance(n.value, ast.Attribute) and n.value.attr == "modules" \
                and isinstance(n.slice, ast.Constant) and n.slice.value in idx.mods:
            return n.slice.value
        elif isinstance(n, ast.Attribute) and n.attr == "__module__" and isinstance(n.value, ast.Call) \
                and isinstance(n.value.func, ast.Name) and n.value.func.id == "type":
            return "twai_tactics"
    return None


def scan_dynamic(mods, idx):
    for mi in mods.values():
        for st in mi.tree.body:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)) and (getattr(st, "end_lineno", st.lineno) - st.lineno) <= 8:
                for r in ast.walk(st):
                    if isinstance(r, ast.Return) and r.value is not None:
                        m = dyn_module(r.value, mi, idx)
                        if m:
                            mi.getters[st.name] = m
                            break
    for mi in mods.values():     # second round: getters that call other getters
        for st in mi.tree.body:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)) and st.name not in mi.getters \
                    and (getattr(st, "end_lineno", st.lineno) - st.lineno) <= 8:
                for r in ast.walk(st):
                    if isinstance(r, ast.Return) and r.value is not None:
                        m = dyn_module(r.value, mi, idx)
                        if m:
                            mi.getters[st.name] = m
                            break
    for mi in mods.values():
        for st in mi.tree.body:
            if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                m = dyn_module(st.value, mi, idx)
                if m:
                    mi.dyn[st.targets[0].id] = m
                v = st.value
                if isinstance(v, ast.Attribute) and isinstance(v.value, ast.Name) and v.value.id in mi.aliases:
                    mi.name_alias[st.targets[0].id] = (mi.aliases[v.value.id], v.attr)


def sw_ref(mi, idx, node):
    """expression -> switch id or None (Name X_ON, Attribute alias.X_ON)."""
    if isinstance(node, ast.Name) and SW_RE.match(node.id):
        if node.id in mi.sw:
            return mi.sw[node.id]
        if node.id in mi.from_imports:
            m, o = mi.from_imports[node.id]
            return idx.mods[m].sw.get(o)
        return None
    if isinstance(node, ast.Attribute) and SW_RE.match(node.attr) and isinstance(node.value, ast.Name):
        a = node.value.id
        if a in mi.aliases:
            return idx.mods[mi.aliases[a]].sw.get(node.attr)
        if a in mi.from_imports:
            m, o = mi.from_imports[a]
            tm = idx.mods[m]
            return tm.sw.get(node.attr)
    return None


def test_switches(mi, idx, test):
    """(positive switch ids, negated switch ids) of an if test."""
    pos, neg = [], []

    def go(n, negated):
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            go(n.operand, not negated)
        elif isinstance(n, ast.BoolOp):
            for v in n.values:
                go(v, negated)
        elif isinstance(n, (ast.Name, ast.Attribute)):
            s = sw_ref(mi, idx, n)
            if s:
                (neg if negated else pos).append(s)
        elif isinstance(n, ast.Compare):
            go(n.left, negated)
            for c in n.comparators:
                go(c, negated)
    go(test, False)
    return pos, neg


def terminates(stmts):
    return bool(stmts) and isinstance(stmts[-1], (ast.Return, ast.Raise, ast.Continue, ast.Break))


# ------------------------------------------------------------------------------------------------- function analysis

def str_prefix(node, res=None):
    """Literal start of a log message expression, or None. res(node) resolves a Name or alias.NAME to a str constant."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if res is not None and isinstance(node, (ast.Name, ast.Attribute)):
        return res(node)
    if isinstance(node, ast.JoinedStr):
        parts = []
        for v in node.values:
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                parts.append(v.value)
            else:
                break
        return "".join(parts) if parts else None
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mod, ast.Add)):
        return str_prefix(node.left, res)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
        return str_prefix(node.func.value, res)
    return None


def is_stringish(node, res=None):
    return str_prefix(node, res) is not None or isinstance(node, ast.JoinedStr)


PREFIX_COLON = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9_\-\. /\(\)']{0,38}?):")


def log_prefix(text):
    t = text.lstrip()
    m = PREFIX_COLON.match(t)
    if m and "%" not in m.group(1) and "{" not in m.group(1):
        return m.group(1).strip(), "colon"
    words = re.findall(r"[A-Za-z][A-Za-z0-9_\-]*", t)[:2]
    if words:
        return " ".join(words), "words"
    return None, None


class FnFacts:
    def __init__(self):
        self.calls = []        # (line, col, target, approx, guards, is_cross)
        self.attr_r = []       # (name, line)
        self.attr_w = []
        self.st_r = []         # (key, line)
        self.st_w = []
        self.uk_r = []
        self.uk_w = []
        self.logs = []         # (prefix, kind, line)
        self.tasks = []        # (value, line)
        self.fn_guards = []    # switch ids guarding the whole function
        self.tokens = None
        self.n_unresolved = 0


def local_names(fnode):
    names = set()
    for n in ast.walk(fnode):
        if isinstance(n, ast.arg):
            names.add(n.arg)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            names.add(n.id)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            names.add(n.name)
    return names


def analyze_function(fi, mi, idx, facts):
    fnode = fi.node
    skip_attr = set()
    top_cls = fi.top_cls
    is_tac_cls = (fi.mod == idx.tac_mod and top_cls == idx.tac_cls)

    def tac_recv(node):
        """True when node clearly is the tactician."""
        if isinstance(node, ast.Name):
            if node.id == "tac":
                return True
            if node.id == "self" and is_tac_cls:
                return True
        if isinstance(node, ast.Attribute) and node.attr == "tac" and isinstance(node.value, ast.Name) \
                and node.value.id == "self":
            return True
        return False

    def resolve_call(call):
        f = call.func
        if isinstance(f, ast.Name):
            n = f.id
            p = fi
            while p is not None:
                if n in p.nested:
                    return p.nested[n], False
                p = p.parent
            if n in mi.top_fns:
                return mi.top_fns[n], False
            if n in mi.top_cls:
                return mi.top_cls[n], False
            if n in mi.from_imports:
                m, o = mi.from_imports[n]
                tm = idx.mods[m]
                if o in tm.top_fns:
                    return tm.top_fns[o], False
                if o in tm.top_cls:
                    return tm.top_cls[o], False
                return "?%s.%s" % (m, o), False
            if n in mi.name_alias:
                m, o = mi.name_alias[n]
                tm = idx.mods[m]
                if o in tm.top_fns:
                    return tm.top_fns[o], False
                if o in tm.top_cls:
                    return tm.top_cls[o], False
            if n in BUILTIN_NAMES or n in mi.ext_names or n in LOG_FUNCS:
                return None, False
            return "?" + n, False
        if isinstance(f, ast.Attribute):
            m = f.attr
            b = f.value
            if isinstance(b, ast.Name):
                bn = b.id
                if bn in mi.aliases or (bn in dyn and bn not in mi.ext_names):
                    tm = idx.mods[mi.aliases.get(bn) or dyn[bn]]
                    if m in tm.top_fns:
                        return tm.top_fns[m], False
                    if m in tm.top_cls:
                        return tm.top_cls[m], False
                    return "?%s.%s" % (tm.name, m), False
                if bn in mi.ext_names:
                    return None, False
                if bn in ("self", "cls") and (fi.cls or top_cls):
                    cq = fi.cls or top_cls
                    r = idx.find_method(fi.mod, cq, m)
                    if r:
                        return r, False
                    if m in LOG_FUNCS:
                        return None, False
                    return "?self.%s" % m, False
                if bn == "tac":
                    r = idx.find_method(idx.tac_mod, idx.tac_cls, m)
                    if r:
                        return r, False
                    if m in LOG_FUNCS:
                        return None, False
                    return "?tac.%s" % m, False
            if isinstance(b, ast.Attribute):
                # self.obj.m / tac.obj.m / self.tac.obj.m
                obj = b.attr
                cq = None
                owner = None
                if isinstance(b.value, ast.Name) and b.value.id == "self" and (fi.cls or top_cls):
                    owner = (fi.mod, fi.cls or top_cls)
                if tac_recv(b.value):
                    owner = (idx.tac_mod, idx.tac_cls)
                if owner:
                    t = idx.attr_type(owner[0], owner[1], obj)
                    if t:
                        r = idx.find_method(t[0], t[1], m)
                        if r:
                            return r, False
                        return "?%s.%s.%s" % (t[0], t[1], m), False
                if isinstance(b.value, ast.Name) and b.value.id in mi.aliases:
                    pass
            if isinstance(b, ast.Call):
                dm = dyn_module(b, mi, idx)
                if dm:
                    tm = idx.mods[dm]
                    if m in tm.top_fns:
                        return tm.top_fns[m], False
                    if m in tm.top_cls:
                        return tm.top_cls[m], False
                    return "?%s.%s" % (dm, m), False
            if m in BUILTIN_METHODS:
                return None, False
            cands = idx.method_index.get(m, [])
            recv = b.id if isinstance(b, ast.Name) else "~"
            if len(cands) == 1:
                return cands[0], True
            return "?%s.%s" % (recv, m), False
        return None, False

    def str_res(node):
        if isinstance(node, ast.Name):
            if node.id in mi.str_consts:
                return mi.str_consts[node.id]
            if node.id in mi.from_imports:
                m, o = mi.from_imports[node.id]
                return idx.mods[m].str_consts.get(o)
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in mi.aliases:
            return idx.mods[mi.aliases[node.value.id]].str_consts.get(node.attr)
        return None

    dyn = dict(mi.dyn)
    for n in ast.walk(fnode):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            dm = dyn_module(n.value, mi, idx)
            if dm:
                dyn[n.targets[0].id] = dm
        elif isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Tuple) \
                and isinstance(n.value, ast.Tuple) and len(n.targets[0].elts) == len(n.value.elts):
            for tg, vv in zip(n.targets[0].elts, n.value.elts):
                if isinstance(tg, ast.Name):
                    dm = dyn_module(vv, mi, idx)
                    if dm:
                        dyn[tg.id] = dm

    def record_event(node, guards):
        t = type(node)
        if t is ast.Call:
            skip_attr.add(id(node.func))
            tgt, approx = resolve_call(node)
            if tgt is not None:
                cross = False
                if not tgt.startswith("?"):
                    tm = tgt.split(":", 1)[1].split(".", 1)[0]
                    cross = tm != fi.mod
                facts.calls.append((node.lineno, node.col_offset, tgt, approx, tuple(guards), cross))
                if tgt.startswith("?"):
                    facts.n_unresolved += 1
            f = node.func
            fname = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else None)
            if fname in LOG_FUNCS:
                cand = node.args[:4]
                if fname in ("_log_once", "log_once") and len(node.args) > 2:
                    cand = node.args[2:3]      # (tac, key, text): the text, not the key
                for a in cand:
                    if is_stringish(a, str_res):
                        pre = str_prefix(a, str_res)
                        if pre is not None:
                            p, kind = log_prefix(pre)
                            if p:
                                facts.logs.append((p, kind, node.lineno))
                        break
            if fname in ("getattr", "hasattr") and len(node.args) >= 2 and tac_recv(node.args[0]) \
                    and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
                facts.attr_r.append((node.args[1].value, node.lineno))
            if fname == "setattr" and len(node.args) >= 2 and tac_recv(node.args[0]) \
                    and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
                facts.attr_w.append((node.args[1].value, node.lineno, False))
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Attribute) and f.value.attr == "__dict__" \
                    and tac_recv(f.value.value) and f.attr in ("get", "setdefault", "pop") and node.args \
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                if f.attr in ("setdefault", "pop"):
                    facts.attr_w.append((node.args[0].value, node.lineno, False))
                facts.attr_r.append((node.args[0].value, node.lineno))
            # st.get / unit.get
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.attr in ("get", "setdefault", "pop") \
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                key = node.args[0].value
                if f.value.id in STATE_NAMES:
                    (facts.st_r if f.attr == "get" else facts.st_w).append((key, node.lineno))
                    if f.attr == "setdefault":
                        facts.st_r.append((key, node.lineno))
                elif f.value.id in UNIT_NAMES:
                    (facts.uk_r if f.attr == "get" else facts.uk_w).append((key, node.lineno))
                    if f.attr == "setdefault":
                        facts.uk_r.append((key, node.lineno))
            for kw in node.keywords:
                if kw.arg == "task":
                    for v in task_values(kw.value):
                        facts.tasks.append((v, node.lineno))
        elif t is ast.Attribute:
            if id(node) in skip_attr:
                return
            if tac_recv(node.value):
                if node.attr == "__dict__":
                    return
                if isinstance(node.ctx, ast.Store):
                    facts.attr_w.append((node.attr, node.lineno, False))
                elif isinstance(node.ctx, ast.Load):
                    facts.attr_r.append((node.attr, node.lineno))
        elif t is ast.Subscript:
            v = node.value
            if isinstance(v, ast.Attribute) and v.attr == "__dict__" and tac_recv(v.value) \
                    and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
                if isinstance(node.ctx, ast.Store):
                    facts.attr_w.append((node.slice.value, node.lineno, False))
                else:
                    facts.attr_r.append((node.slice.value, node.lineno))
            elif isinstance(node.ctx, ast.Store) and isinstance(v, ast.Attribute) and tac_recv(v.value):
                facts.attr_w.append((v.attr, node.lineno, True))
            if isinstance(v, ast.Name) and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
                key = node.slice.value
                if v.id in STATE_NAMES:
                    (facts.st_w if isinstance(node.ctx, ast.Store) else facts.st_r).append((key, node.lineno))
                elif v.id in UNIT_NAMES:
                    (facts.uk_w if isinstance(node.ctx, ast.Store) else facts.uk_r).append((key, node.lineno))
        elif t is ast.Dict:
            for k, v in zip(node.keys, node.values):
                if isinstance(k, ast.Constant) and k.value == "task":
                    for tv in task_values(v):
                        facts.tasks.append((tv, node.lineno))
        elif t is ast.Assign:
            for tg in node.targets:
                if isinstance(tg, ast.Subscript) and isinstance(tg.slice, ast.Constant) and tg.slice.value == "task":
                    for tv in task_values(node.value):
                        facts.tasks.append((tv, node.lineno))
        elif t is ast.AugAssign:
            tg = node.target
            if isinstance(tg, ast.Attribute) and tac_recv(tg.value):
                facts.attr_r.append((tg.attr, node.lineno))
            elif isinstance(tg, ast.Subscript) and isinstance(tg.value, ast.Name) \
                    and isinstance(tg.slice, ast.Constant) and isinstance(tg.slice.value, str):
                if tg.value.id in STATE_NAMES:
                    facts.st_r.append((tg.slice.value, node.lineno))
                elif tg.value.id in UNIT_NAMES:
                    facts.uk_r.append((tg.slice.value, node.lineno))

    def task_values(v):
        if isinstance(v, ast.Constant) and isinstance(v.value, str):
            return [v.value]
        if isinstance(v, ast.IfExp):
            return task_values(v.body) + task_values(v.orelse)
        return ["?expr"]

    def walk_expr(node, guards):
        stack = [node]
        while stack:
            n = stack.pop()
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n is not fnode:
                continue
            record_event(n, guards)
            # pre-order, left to right
            children = list(ast.iter_child_nodes(n))
            stack.extend(reversed(children))

    def block(stmts, guards):
        guards = list(guards)
        for st in stmts:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(st, ast.If):
                walk_expr(st.test, guards)
                pos, neg = test_switches(mi, idx, st.test)
                block(st.body, guards + pos)
                block(st.orelse, guards + neg)
                if terminates(st.body) and neg and not st.orelse:
                    guards = guards + neg
                continue
            compound = False
            for fname, val in ast.iter_fields(st):
                if isinstance(val, list) and val and all(isinstance(x, ast.AST) for x in val) \
                        and fname in ("body", "orelse", "finalbody", "handlers", "cases"):
                    compound = True
            if compound:
                for fname, val in ast.iter_fields(st):
                    if fname in ("body", "orelse", "finalbody", "handlers", "cases") and isinstance(val, list):
                        block_or_handlers(val, guards)
                    elif isinstance(val, ast.AST):
                        walk_expr(val, guards)
                    elif isinstance(val, list):
                        for x in val:
                            if isinstance(x, ast.AST):
                                walk_expr(x, guards)
            else:
                walk_expr(st, guards)

    def block_or_handlers(val, guards):
        stmts = []
        for x in val:
            if isinstance(x, ast.ExceptHandler):
                if x.type is not None:
                    walk_expr(x.type, guards)
                block(x.body, guards)
            elif isinstance(x, ast.match_case):
                block(x.body, guards)
            else:
                stmts.append(x)
        if stmts:
            block(stmts, guards)

    body = fnode.body
    block(body, [])
    # function level guards: early-return pattern and wrapping if at the top of the body
    fg = []
    stmts = list(body)
    if stmts and isinstance(stmts[0], ast.Expr) and isinstance(getattr(stmts[0], "value", None), ast.Constant):
        stmts = stmts[1:]
    for st in stmts:
        if isinstance(st, ast.If) and terminates(st.body) and not st.orelse:
            _, neg = test_switches(mi, idx, st.test)
            fg.extend(neg)
        else:
            break
    if len(stmts) == 1 and isinstance(stmts[0], ast.If):
        pos, _ = test_switches(mi, idx, stmts[0].test)
        fg.extend(pos)
    facts.fn_guards = sorted(set(fg))


# ---------------------------------------------------------------------------------------------- token / duplicate prep

def tokenize_fn(fnode, locs):
    out = []
    ap = out.append

    def stringish_arg(a):
        return is_stringish(a)

    def go(n):
        t = type(n).__name__
        if t == "Name":
            ap("_v" if n.id in locs else n.id)
            return
        if t == "Constant":
            v = n.value
            ap("S:" + v[:30] if isinstance(v, str) else repr(v)[:20])
            return
        if t == "arg":
            ap("arg")
            return
        if t == "Call":
            f = n.func
            fname = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else None)
            if fname in LOG_FUNCS:
                ap("LOG")
                for a in n.args:
                    if not stringish_arg(a):
                        go(a)
                return
        if t == "Attribute":
            ap("(")
            go(n.value)
            ap("." + n.attr)
            ap(")")
            return
        ap("(")
        ap(t)
        for fname, val in ast.iter_fields(n):
            if fname in ("lineno", "col_offset", "ctx", "type_comment"):
                continue
            if t in ("FunctionDef", "AsyncFunctionDef", "ClassDef") and fname == "name":
                continue
            if isinstance(val, list):
                items = val
                if fname == "body" and t in ("FunctionDef", "AsyncFunctionDef", "ClassDef") and items \
                        and isinstance(items[0], ast.Expr) and isinstance(items[0].value, ast.Constant) \
                        and isinstance(items[0].value.value, str):
                    items = items[1:]
                for x in items:
                    if isinstance(x, ast.AST):
                        go(x)
            elif isinstance(val, ast.AST):
                go(val)
            elif val is not None and fname in ("op", "attr", "id", "arg"):
                ap(str(val))
        ap(")")

    go(fnode)
    return out


def shingles_of(tokens):
    toks = [x for x in tokens if x not in ("(", ")")]
    if len(toks) < NEAR_K + 3:
        return None
    return {hash(tuple(toks[i:i + NEAR_K])) for i in range(len(toks) - NEAR_K + 1)}


# ------------------------------------------------------------------------------------------------------------ lua/md

LUA_PATTERNS = [
    re.compile(r"^\s*(?:local\s+)?function\s+([A-Za-z_][\w\.:]*)\s*\("),
    re.compile(r"^\s*(?:local\s+)?([A-Za-z_][\w\.]*)\s*=\s*function\s*\("),
]


def scan_lua(graph):
    files = []
    for p in sorted(CODE.glob("*.lua")):
        lines = p.read_text(encoding="utf-8", errors="replace").split("\n")
        fname = p.stem
        fid = "lua:" + fname
        first = ""
        for l in lines[:6]:
            if l.strip().startswith("--"):
                first = l.strip("- ").strip()[:200]
                break
        graph.node(fid, "luafile", file=rel(p), lines=len(lines), doc=first)
        funcs = []
        for i, l in enumerate(lines, 1):
            for pat in LUA_PATTERNS:
                m = pat.match(l)
                if m:
                    funcs.append((i, m.group(1)))
                    break
        used = set()
        for k, (ln, name) in enumerate(funcs):
            end = (funcs[k + 1][0] - 1) if k + 1 < len(funcs) else len(lines)
            nid = "lua:%s.%s" % (fname, name)
            if nid in used:
                nid = "%s@%d" % (nid, ln)
            used.add(nid)
            graph.node(nid, "luafn", file=rel(p), line=ln, end_line=end, n_lines=end - ln + 1, end_approx=True,
                       module=fname, name=name)
            graph.edge(fid, nid, "defines", rel(p), ln)
        files.append(fid)
    return files


def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:60] or "x"


def scan_prompts(graph):
    out = []
    for p in sorted(CODE.glob("*.md")):
        text = p.read_text(encoding="utf-8", errors="replace").split("\n")
        pid = "prompt:" + p.stem
        in_fence = False
        heads = []
        for i, l in enumerate(text, 1):
            if l.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if not in_fence:
                m = re.match(r"^(#{1,6})\s+(.*\S)", l)
                if m:
                    heads.append((i, len(m.group(1)), m.group(2).strip()))
        graph.node(pid, "prompt", file=rel(p), lines=len(text), title=heads[0][2][:120] if heads else "", n_headings=len(heads))
        used = Counter()
        for ln, lvl, title in heads:
            s = slug(title)
            used[s] += 1
            hid = "%s#%s" % (pid, s if used[s] == 1 else "%s-%d" % (s, used[s]))
            graph.node(hid, "prompt_heading", file=rel(p), line=ln, level=lvl, title=title[:160])
            graph.edge(pid, hid, "defines", rel(p), ln)
        out.append(pid)
    return out


# ------------------------------------------------------------------------------------------------------------ docs

def parse_table_rows(path, start_re=None, stop_re=None):
    lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
    active = start_re is None
    rows = []
    for i, l in enumerate(lines, 1):
        if start_re and not active and re.match(start_re, l):
            active = True
            continue
        if active and stop_re and re.match(stop_re, l):
            break
        if active and l.startswith("|"):
            cells = [c.strip() for c in l.strip().strip("|").split("|")]
            if cells and not set("".join(cells)) <= set("-: "):
                rows.append((i, cells))
    return rows


def pkg_ids_from_cell(cell):
    c = re.sub(r"[`*]", "", cell)
    ids = []
    for alt in re.split(r"\s*(?:,|/|\.\.|\+)\s*", c):
        alt = re.sub(r"\(.*?\)", "", alt).strip()
        if not alt:
            continue
        w = alt.split()[0]
        if re.match(r"^[A-Z][A-Za-z0-9\-]*$", w):
            ids.append(w)
    return ids


def scan_docs(graph, mods):
    sw_by_name = defaultdict(list)
    for nid, n in graph.nodes.items():
        if n["kind"] == "sw":
            sw_by_name[nid.split(".", 1)[1]].append(nid)
    fn_by_name = defaultdict(list)
    for nid, n in graph.nodes.items():
        if n["kind"] == "fn" and not n.get("nested"):
            fn_by_name[n["qual"].split(".")[-1]].append(nid)
    # --- packages
    rows = parse_table_rows(STAND, r"^## 1\. Done", r"^## 2\.")
    rows = [r for r in rows if r[1] and r[1][0] != "Package"]
    for ln, cells in rows:
        ids = pkg_ids_from_cell(cells[0])
        text = " ".join(cells)
        mnames = sorted(set(re.findall(r"twai_[a-z0-9_]+", text)) & set(mods))
        sws = sorted(set(re.findall(r"[A-Z][A-Z0-9_]*_ON", text)))
        for pid in ids:
            nid = "pkg:" + pid
            n = graph.nodes.get(nid)
            what = cells[1][:240] if len(cells) > 1 else ""
            if n is None:
                graph.node(nid, "pkg", in_stand=True, stand_lines=[ln], what=what, sources=["STAND.md"])
            else:
                n["in_stand"] = True
                n.setdefault("stand_lines", []).append(ln)
                if "STAND.md" not in n["sources"]:
                    n["sources"].append("STAND.md")
            for m in mnames:
                graph.edge("mod:" + m, nid, "belongs_pkg", rel(STAND), ln, source="stand_row")
            for s in sws:
                for sid in sw_by_name.get(s, []):
                    graph.edge(sid, nid, "belongs_pkg", rel(STAND), ln, source="stand_row")
    # --- docstring ids
    def doc_id(doc):
        l1 = first_line(doc)
        l1 = re.sub(r"^twai_\w+\.py\s*[-:–—]\s*", "", l1)
        m = re.match(r"^(%s)\b" % PKG_RE.pattern, l1)
        if m:
            return m.group(1)
        m = re.search(r"\b(%s):" % PKG_RE.pattern, l1)
        return m.group(1) if m else None

    for mi in mods.values():
        pid = doc_id(mi.doc)
        if pid:
            nid = "pkg:" + pid
            n = graph.nodes.get(nid)
            if n is None:
                graph.node(nid, "pkg", in_stand=False, stand_lines=[], what="", sources=["docstring"])
            elif "docstring" not in n["sources"]:
                n["sources"].append("docstring")
            graph.edge("mod:" + mi.name, nid, "belongs_pkg", mi.rel, 1, source="module_docstring")
    for nid, n in list(graph.nodes.items()):
        if n["kind"] == "fn" and n.get("doc") and not n.get("nested"):
            m = re.match(r"^(%s):" % PKG_RE.pattern, n["doc"])
            if m:
                pid = "pkg:" + m.group(1)
                if pid not in graph.nodes:
                    graph.node(pid, "pkg", in_stand=False, stand_lines=[], what="", sources=["docstring"])
                graph.edge(nid, pid, "belongs_pkg", n["file"], n["line"], source="fn_docstring")
    # --- known fixes
    rows = parse_table_rows(KNOWN)
    k = 0
    for ln, cells in rows:
        if len(cells) < 4 or cells[0] in ("ID",):
            continue
        k += 1
        fid = "fix:KF%d" % k
        text = " ".join(cells)
        graph.node(fid, "fix", row=k, file=rel(KNOWN), line=ln, fix_id=re.sub(r"[`*]", "", cells[0])[:40],
                   what=cells[1][:240])
        mnames = sorted(set(re.findall(r"twai_[a-z0-9_]+", text)) & set(mods))
        for m in mnames:
            graph.edge("mod:" + m, fid, "fixed_by", rel(KNOWN), ln)
        for mm in re.findall(r"(twai_[a-z0-9_]+)\.([A-Za-z_][A-Za-z0-9_]*)", text):
            if mm[0] in mods:
                tgt = mods[mm[0]].top_fns.get(mm[1])
                if tgt:
                    graph.edge(tgt, fid, "fixed_by", rel(KNOWN), ln)
                sid = mods[mm[0]].sw.get(mm[1])
                if sid:
                    graph.edge(sid, fid, "fixed_by", rel(KNOWN), ln)
        for s in sorted(set(re.findall(r"[A-Z][A-Z0-9_]*_ON", text))):
            for sid in sw_by_name.get(s, []):
                if sid.split(".")[0][3:] in mnames or len(sw_by_name[s]) == 1:
                    graph.edge(sid, fid, "fixed_by", rel(KNOWN), ln)
        for t in sorted(set(re.findall(r"test_twai_[a-z0-9_]+", text))):
            if ("test:%s.py" % t) in graph.nodes:
                graph.edge(fid, "test:%s.py" % t, "guard_test", rel(KNOWN), ln)
        for b in sorted(set(re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)\(?`", text))):
            cands = [f for f in fn_by_name.get(b, []) if f.split(":")[1].split(".")[0] in mnames]
            if len(cands) == 1:
                graph.edge(cands[0], fid, "fixed_by", rel(KNOWN), ln)


# ------------------------------------------------------------------------------------------------------------ tests

def scan_tests(graph, mods, code_names):
    test_files = sorted(TESTS.glob("test_*.py"))
    for p in test_files:
        tid = "test:" + p.name
        try:
            src = p.read_text(encoding="utf-8", errors="replace")
            tree = ast.parse(src)
        except (SyntaxError, ValueError):
            graph.node(tid, "test", file=rel(p), lines=0, parse_error=True, checks_static=0)
            continue
        aliases, froms = {}, {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.name in code_names:
                        aliases[a.asname or a.name] = a.name
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                if node.module in code_names:
                    for a in node.names:
                        froms[a.asname or a.name] = (node.module, a.name)
                elif node.module is None:
                    for a in node.names:
                        if a.name in code_names:
                            aliases[a.asname or a.name] = a.name
        # dynamic imports by name
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "__import__" \
                    and node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value in code_names:
                aliases["__dyn_" + node.args[0].value] = node.args[0].value
        checks = 0
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("check", "chk", "ok", "expect"):
                checks += 1
        graph.node(tid, "test", file=rel(p), lines=src.count("\n") + 1, checks_static=checks)
        tested_mods = set(aliases.values()) | {m for m, _ in froms.values()}
        for m in sorted(tested_mods):
            graph.edge(tid, "mod:" + m, "imports", rel(p), 1)
            graph.edge("mod:" + m, tid, "tested_by", rel(p), 1)
        refd = set()
        for node in ast.walk(tree):
            tgt = None
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in aliases:
                tm = mods[aliases[node.value.id]]
                tgt = tm.top_fns.get(node.attr) or tm.top_cls.get(node.attr) or tm.consts.get(node.attr)
            elif isinstance(node, ast.Name) and node.id in froms and isinstance(node.ctx, ast.Load):
                m, o = froms[node.id]
                tm = mods[m]
                tgt = tm.top_fns.get(o) or tm.top_cls.get(o) or tm.consts.get(o)
            if tgt and (tgt, node.lineno) not in refd:
                refd.add((tgt, node.lineno))
                graph.edge(tgt, tid, "tested_by", rel(p), node.lineno)
    return [p.name for p in test_files]


# ---------------------------------------------------------------------------------------------------------- areas

class AreaRules:
    def __init__(self, path):
        self.d = json.loads(path.read_text(encoding="utf-8"))
        self.fallback = self.d.get("fallback", "core")
        self.modules = {k: self._parse(v) for k, v in self.d.get("modules", {}).items()}
        self.globs = [(g["glob"], self._parse(g["area"])) for g in self.d.get("module_globs", [])]
        self.kw = self.d.get("keyword_modules", {})
        self.fn_over = [(k, self._parse(v)) for k, v in self.d.get("functions", {}).items()]
        self.other = {k: self._parse(v) for k, v in self.d.get("other", {}).items()}

    @staticmethod
    def _parse(s):
        if isinstance(s, dict):
            return s["primary"], list(s.get("secondary", []))
        p, _, sec = s.partition("|")
        return p.strip(), [x.strip() for x in sec.split(",") if x.strip()]

    def module_area(self, name):
        if name in self.modules:
            return self.modules[name], False
        for g, a in self.globs:
            if fnmatch.fnmatch(name, g):
                return a, False
        return (self.fallback, []), True

    def keyword_area(self, mod, leaf):
        cfg = self.kw.get(mod)
        if not cfg:
            return None
        toks = [t for t in re.split(r"_+", leaf.lower()) if t]
        for rule in cfg.get("rules", []):
            kws = rule["keywords"]
            for t in toks:
                if any(self._kw(t, k) for k in kws):
                    return self._parse(rule["area"])
        return None

    @staticmethod
    def _kw(tok, kw):
        """exact token, or prefix when the keyword ends with * (or is 7+ letters long)."""
        if kw.endswith("*"):
            return tok.startswith(kw[:-1])
        return tok == kw or (len(kw) >= 7 and tok.startswith(kw))

    def fn_area(self, fid, mod, qual):
        key = "%s.%s" % (mod, qual)
        for pat, a in self.fn_over:
            if fnmatch.fnmatch(key, pat):
                return a, False, "override"
        leaf = qual.split(".")[-1]
        a = self.keyword_area(mod, leaf)
        if a:
            return a, False, "keyword"
        if mod in self.kw:
            return self._parse(self.kw[mod].get("default", self.fallback)), True, "default"
        m, g = self.module_area(mod)
        return m, g, "module"


def assign_areas(graph, mods, rules, hooks_info):
    prim = {}   # node id -> (primary, secondaries, guess)
    for a in AREAS:
        graph.node("area:" + a, "area", desc=rules.d.get("areas", {}).get(a, ""))
    # modules
    mod_area = {}
    for name in mods:
        (p, s), g = rules.module_area(name)
        mod_area[name] = (p, s, g)
        prim["mod:" + name] = (p, s, g)
    # functions and classes
    city_targets = defaultdict(set)    # tactics fn -> zones calling it
    for hid, h in hooks_info.items():
        t = h.get("target")
        if t and t.startswith("fn:twai_tactics.") and h["host"] == "fn:twai_tactics.Tactician.step":
            city_targets[t].add(h["zone"])
        elif t and t.startswith("fn:twai_tactics.") and h["host"].endswith(("siege_finish", "siege_attack_finish")):
            city_targets[t].add("city")
    for nid, n in graph.nodes.items():
        k = n["kind"]
        if k == "fn":
            (p, s), g, how = rules.fn_area(nid, n["module"], n["qual"])
            if how == "default" and n["module"] == "twai_tactics":
                zs = city_targets.get(nid)
                if zs == {"city"}:
                    p, s = "city", []
            prim[nid] = (p, s, g)
            n["area_how"] = how
        elif k == "cls":
            p, s, g = mod_area[n["module"]]
            prim[nid] = (p, s, g)
        elif k in ("sw", "const"):
            prim[nid] = mod_area[n["module"]]
        elif k in ("luafile", "luafn"):
            key = nid.split(":", 1)[1].split(".")[0]
            a = rules.other.get("lua:" + key) or rules.other.get("lua:*")
            prim[nid] = (a[0], a[1], a is None) if a else (rules.fallback, [], True)
        elif k in ("prompt", "prompt_heading"):
            key = nid.split(":", 1)[1].split("#")[0]
            a = None
            for pat, v in rules.other.items():
                if pat.startswith("prompt:") and fnmatch.fnmatch(key, pat[7:]):
                    a = v
                    break
            prim[nid] = (a[0], a[1], False) if a else ("claude", [], True)
        elif k == "dock":
            a = rules.other.get(nid)
            prim[nid] = (a[0], a[1], False) if a else (rules.fallback, [], True)
        elif k == "task":
            pass
    return prim, mod_area


def derive_areas(graph, prim, mods):
    """areas for tests, pkgs, fixes, attrs, st, logs, tasks, hooks from their neighbours."""
    def vote(ids):
        c = Counter()
        for i in ids:
            if i in prim:
                c[prim[i][0]] += 1
        return c

    # neighbours via edges
    nb = defaultdict(set)
    for (s, d, k, f, l) in graph.edges:
        if k in ("imports",) and s.startswith("test:"):
            nb[s].add(d)
        elif k == "belongs_pkg":
            nb[d].add(s)
        elif k == "fixed_by":
            nb[d].add(s)
        elif k in ("writes_attr",):
            nb[d].add(s)
        elif k == "reads_attr":
            nb.setdefault(d, set())
            nb[d + "#r"].add(s)
        elif k in ("reads_st", "reads_ukey", "logs", "emits_task", "writes_st", "writes_ukey"):
            nb[d].add(s)
    for nid, n in sorted(graph.nodes.items(), key=lambda kv: (kv[1]["kind"] != "hook", kv[0])):
        if nid in prim:
            continue
        k = n["kind"]
        if k == "area":
            continue
        if k in ("st", "ukey"):
            prim[nid] = ("core", [], False)
            continue
        if k == "hook":
            tgt = n.get("target")
            if tgt and tgt in prim and n.get("cross"):
                p, s, g = prim[tgt]
                prim[nid] = (p, s, g)
            else:
                z = n.get("zone")
                prim[nid] = ({"city": "city", "field": "field"}.get(z, "core"), [], True)
            continue
        ids = nb.get(nid, set())
        if k == "attr" and not ids:
            ids = nb.get(nid + "#r", set())
        c = vote(ids)
        if k == "fix" and not c:
            c = vote(nb.get(nid, set()))
        if c:
            order = sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))
            p = order[0][0]
            sec = [a for a, _ in order[1:3]]
            prim[nid] = (p, sec, k in ("attr", "log") and len(order) > 1 and False)
        else:
            prim[nid] = ("core" if k != "test" else "infra", [], True)
    return prim


# ------------------------------------------------------------------------------------------------------------ docks

DOCKS = {
    "dock:G-CUST2": {
        "desc": "Custom battles through a script entry for custom-battle maps (STAND G-CUST2, PACK2 custom battle probe).",
        "pattern": re.compile(r"custom[ _\-]?battle|G-CUST2", re.I),
        "globs": ["twai_boot", "twai_campaign3", "twai_battlemap", "twai_campaign", "twai_diag", "twai_fullarmy",
                  "twai_localplan", "twai_seek", "twai_gangpower", "twai_mapfiles"],
    },
    "dock:SETTLE-HINTS": {
        "desc": "Settlement overhaul with hint lines: courtyards, chokepoints, approach lines (villages, streets, hint modules).",
        "pattern": re.compile(r"hint|courtyard|chokepoint|approach[ _]line|choke", re.I),
        "globs": ["twai_terrhints", "twai_chokepick", "twai_streets", "twai_streetnet", "twai_vil*",
                  "twai_village", "twai_stadt", "twai_citywall2", "twai_walldoor", "twai_route", "twai_hintmap"],
    },
    "dock:PSILOI-GENRES": {
        "desc": "Player feedback: psiloi behaviour and the general as a reserve (reserve, skirmisher and general modules).",
        "pattern": re.compile(r"psil|skirm|reserve|general_reserve", re.I),
        "globs": ["twai_reserve", "twai_skirm*", "twai_genrear", "twai_genmass", "twai_genguard", "twai_genstay",
                  "twai_rearlend", "twai_rearguard", "twai_relief2", "twai_reliefhold", "twai_gen4"],
    },
}


def build_docks(graph, mods):
    for did, cfg in sorted(DOCKS.items()):
        graph.node(did, "dock", placeholder=True, desc=cfg["desc"], evidence=[])
        ev = []
        targets = []
        for name in sorted(mods):
            if any(fnmatch.fnmatch(name, g) for g in cfg["globs"]):
                targets.append(name)
        if did == "dock:G-CUST2":
            for p in sorted(CODE.glob("*.lua")):
                if p.stem in cfg["globs"]:
                    targets.append("lua:" + p.stem)
        for t in targets:
            if t.startswith("lua:"):
                path = CODE / (t[4:] + ".lua")
                lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
                dst = t
                relp = rel(path)
            else:
                mi = mods[t]
                lines = mi.src_lines
                dst = "mod:" + t
                relp = mi.rel
            hits = [i for i, l in enumerate(lines, 1) if cfg["pattern"].search(l)][:3]
            if hits:
                for h in hits:
                    graph.edge(did, dst, "dock_at", relp, h)
                    ev.append({"file": relp, "line": h, "text": lines[h - 1].strip()[:100]})
            else:
                graph.edge(did, dst, "dock_at", relp, 1, note="name match only")
                ev.append({"file": relp, "line": 1, "text": "name match only"})
        graph.nodes[did]["evidence"] = ev[:40]
        graph.nodes[did]["n_targets"] = len(targets)


# ------------------------------------------------------------------------------------------------------------- main

def git_hash():
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=str(ROOT), text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def main():
    t0 = time.time()
    graph = Graph()
    paths = sorted(CODE.glob("*.py"))
    code_names = {p.stem for p in paths}
    mods = {}
    parse_errors = []
    for p in paths:
        src = p.read_text(encoding="utf-8", errors="replace")
        try:
            tree = ast.parse(src)
        except SyntaxError as e:
            parse_errors.append("%s: %s" % (rel(p), e))
            continue
        mi = ModInfo(p.stem, p, tree, src)
        mods[p.stem] = mi
        graph.node("mod:" + p.stem, "mod", file=mi.rel, lines=mi.nlines, doc=first_line(mi.doc))
    for name in sorted(mods):
        collect_module(mods[name], code_names, graph)
    idx = Index(mods)
    scan_attr_types(mods, idx)
    scan_dynamic(mods, idx)

    # --- function analysis
    facts_by_fn = {}
    token_by_fn = {}
    for name in sorted(mods):
        mi = mods[name]
        for fi in mi.fns:
            facts = FnFacts()
            analyze_function(fi, mi, idx, facts)
            facts_by_fn[fi.id] = facts
            n = graph.nodes[fi.id]
            locs = local_names(fi.node)
            toks = tokenize_fn(fi.node, locs)
            token_by_fn[fi.id] = toks
            n["emits_task"] = sorted({t for t, _ in facts.tasks})
            for sid in facts.fn_guards:
                graph.edge(fi.id, sid, "guarded_by", mi.rel, fi.line)
            # calls
            seen = set()
            for (line, col, tgt, approx, guards, cross) in facts.calls:
                key = (tgt, line)
                if key in seen:
                    continue
                seen.add(key)
                if approx:
                    graph.edge(fi.id, tgt, "calls", mi.rel, line, approx=True)
                else:
                    graph.edge(fi.id, tgt, "calls", mi.rel, line)
            for nm, ln in facts.attr_r:
                graph.edge(fi.id, "attr:" + nm, "reads_attr", mi.rel, ln)
            for nm, ln, sub in facts.attr_w:
                if sub:
                    graph.edge(fi.id, "attr:" + nm, "writes_attr", mi.rel, ln, sub=True)
                else:
                    graph.edge(fi.id, "attr:" + nm, "writes_attr", mi.rel, ln)
            for nm, ln in facts.st_r:
                graph.edge(fi.id, "st:" + nm, "reads_st", mi.rel, ln)
            for nm, ln in facts.st_w:
                graph.edge(fi.id, "st:" + nm, "writes_st", mi.rel, ln)
            for nm, ln in facts.uk_r:
                graph.edge(fi.id, "ukey:" + nm, "reads_ukey", mi.rel, ln)
            for nm, ln in facts.uk_w:
                graph.edge(fi.id, "ukey:" + nm, "writes_ukey", mi.rel, ln)
            for pre, kind, ln in facts.logs:
                graph.edge(fi.id, "log:" + pre, "logs", mi.rel, ln, prefix_kind=kind)
            for tv, ln in facts.tasks:
                graph.edge(fi.id, "task:" + tv, "emits_task", mi.rel, ln)
        # imports
        for target in sorted(set(mi.aliases.values()) | {t for t, _ in mi.from_imports.values()}):
            graph.edge("mod:" + name, "mod:" + target, "imports", mi.rel, mi.imp_line.get(target, 1))

    # --- create attr/st/ukey/log/task nodes from edges
    agg = defaultdict(lambda: {"r": set(), "w": set(), "wmods": set(), "files": set(), "wev": [], "m": set()})
    for (s, d, k, f, l), ex in graph.edges.items():
        if d.startswith(("attr:", "st:", "ukey:", "log:", "task:")) and s.startswith("fn:"):
            a = agg[d]
            if k == "writes_attr" and ex and ex.get("sub"):
                a["m"].add(s)
                a["files"].add(f)
                continue
            if k in ("writes_attr", "writes_st", "writes_ukey", "emits_task", "logs"):
                a["w"].add(s)
                a["wmods"].add(s.split(":", 1)[1].split(".", 1)[0])
                a["wev"].append((f, l, s))
            else:
                a["r"].add(s)
            a["files"].add(f)
    for d, a in sorted(agg.items()):
        kind = d.split(":", 1)[0]
        extra = {}
        if kind == "attr":
            extra = {"writers": sorted(a["w"]), "readers": sorted(a["r"]), "writer_modules": sorted(a["wmods"]),
                     "mutators": sorted(a["m"]),
                     "mutator_modules": sorted({x.split(":", 1)[1].split(".", 1)[0] for x in a["m"]})}
        elif kind in ("st", "ukey"):
            extra = {"writers": sorted(a["w"]), "n_readers": len(a["r"]), "reader_modules":
                     sorted({x.split(":", 1)[1].split(".", 1)[0] for x in a["r"]})}
        elif kind == "log":
            extra = {"emitters": sorted(a["w"]), "files": sorted(a["files"])}
        elif kind == "task":
            extra = {"emitters": sorted(a["w"])}
        graph.node(d, kind, **extra)

    # --- hooks
    hooks_info = build_hooks(graph, mods, idx, facts_by_fn)

    scan_lua(graph)
    scan_prompts(graph)
    # prompts loaded edges need prompt nodes first: redo
    for name, mi in sorted(mods.items()):
        for node in ast.walk(mi.tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.endswith(".md"):
                pid = "prompt:" + node.value.replace("\\", "/").split("/")[-1][:-3]
                if pid in graph.nodes:
                    graph.edge("mod:" + name, pid, "loads_prompt", mi.rel, node.lineno)

    # tests, docs
    scan_tests(graph, mods, code_names)
    scan_docs(graph, mods)
    build_docks(graph, mods)
    # hook pkg comments
    for hid, h in hooks_info.items():
        cid = h.get("comment_id")
        if cid and ("pkg:" + cid) in graph.nodes:
            graph.edge(hid, "pkg:" + cid, "belongs_pkg", graph.nodes[hid]["file"], h["line"], source="hook_comment")
    # pkg edges: fn -> pkg via module relation are on module level only
    # --- areas
    rules = AreaRules(AREAS_FILE)
    prim, mod_area = assign_areas(graph, mods, rules, hooks_info)
    prim = derive_areas(graph, prim, mods)
    for nid, (p, s, g) in sorted(prim.items()):
        n = graph.nodes[nid]
        n["area"] = p
        if s:
            n["areas2"] = s
        if g:
            n["area_guess"] = True
        graph.edge(nid, "area:" + p, "in_area", None, None, rank="primary", **({"guess": True} if g else {}))
        for a in s:
            graph.edge(nid, "area:" + a, "in_area", None, None, rank="secondary")
    # --- tested_by for tests -> areas already; dups
    dups = compute_dups(graph, mods, facts_by_fn, token_by_fn)
    write_outputs(graph, dups, mods, facts_by_fn, parse_errors, rules, t0)
    return graph


def build_hooks(graph, mods, idx, facts_by_fn):
    hooks = {}
    for host_q in HOSTS:
        host_id = "fn:" + host_q
        if host_id not in graph.nodes:
            continue
        facts = facts_by_fn[host_id]
        mi = mods[host_q.split(".", 1)[0]]
        hostnode = next(f for f in mi.fns if f.id == host_id).node
        # zones for Tactician.step
        zone_range = None
        if host_q == "twai_tactics.Tactician.step":
            sieges = []
            for st in hostnode.body:
                if isinstance(st, ast.If):
                    src = ast.dump(st.test)
                    if "siege_att" in src or "siege_def" in src:
                        sieges.append(st)
            if sieges:
                zone_range = (sieges[0].lineno, max(s.end_lineno for s in sieges))
        calls = sorted(facts.calls, key=lambda c: (c[0], c[1]))
        n = 0
        seen = set()
        for (line, col, tgt, approx, guards, cross) in calls:
            key = (line, col, tgt)
            if key in seen:
                continue
            seen.add(key)
            n += 1
            hid = "hook:%s#%d" % (host_q, n)
            if host_q == "twai_tactics.Tactician.step":
                if zone_range is None:
                    zone = "all"
                elif line < zone_range[0]:
                    zone = "all"
                elif line <= zone_range[1]:
                    zone = "city"
                else:
                    zone = "field"
            else:
                zone = "city"
            src_line = mi.src_lines[line - 1] if line - 1 < len(mi.src_lines) else ""
            cm = re.search(r"#\s*(%s)\b" % PKG_RE.pattern, src_line)
            gl = sorted(set(guards))
            hooks[hid] = {"host": host_id, "line": line, "target": None if tgt.startswith("?") else tgt,
                          "zone": zone, "comment_id": cm.group(1) if cm else None}
            graph.node(hid, "hook", host=host_id, order=n, file=mi.rel, line=line, col=col, target=tgt, zone=zone,
                       guards=gl, cross=bool(cross), approx=bool(approx), text=src_line.strip()[:120])
            graph.edge(host_id, hid, "hook_at", mi.rel, line)
            graph.edge(hid, tgt, "hook_at", mi.rel, line)
            for g in gl:
                graph.edge(hid, g, "guarded_by", mi.rel, line)
    return hooks


def compute_dups(graph, mods, facts_by_fn, token_by_fn):
    out = {"exact": [], "near": [], "same_name": [], "same_const": [], "multi_writer_attr": [], "multi_task_writer": []}
    fns = {nid: n for nid, n in graph.nodes.items() if n["kind"] == "fn"}

    def ev(fid):
        n = fns[fid]
        return {"id": fid, "file": n["file"], "line": n["line"], "n_lines": n["n_lines"]}

    # 1 exact
    groups = defaultdict(list)
    for fid, toks in token_by_fn.items():
        n = fns[fid]
        if n["n_lines"] < EXACT_MIN_LINES:
            continue
        h = hashlib.sha1("\x00".join(toks).encode("utf-8")).hexdigest()[:16]
        groups[h].append(fid)
    exact_hash = {}
    for h, ids in sorted(groups.items()):
        if len(ids) >= 2:
            for i in ids:
                exact_hash[i] = h
            mods_in = sorted({fns[i]["module"] for i in ids})
            out["exact"].append({"hash": h, "n_members": len(ids), "n_modules": len(mods_in),
                                 "n_lines": max(fns[i]["n_lines"] for i in ids),
                                 "members": [ev(i) for i in sorted(ids)]})
    out["exact"].sort(key=lambda e: (-e["n_lines"] * (e["n_members"] - 1), e["hash"]))

    # 2 near
    cand_ids = [fid for fid in sorted(token_by_fn) if fns[fid]["n_lines"] >= NEAR_MIN_LINES]
    sh = {}
    for fid in cand_ids:
        s = shingles_of(token_by_fn[fid])
        if s:
            sh[fid] = s
    ids = sorted(sh)
    inv = defaultdict(list)
    for i, fid in enumerate(ids):
        for h in sh[fid]:
            inv[h].append(i)
    pairs = []
    for i, fid in enumerate(ids):
        cnt = Counter()
        for h in sh[fid]:
            lst = inv[h]
            if len(lst) > DF_CAP:
                continue
            for j in lst:
                if j > i:
                    cnt[j] += 1
        a = sh[fid]
        for j, c in cnt.items():
            b = sh[ids[j]]
            if c < 4:
                continue
            inter = len(a & b)
            score = inter / (len(a) + len(b) - inter)
            if score < NEAR_THRESHOLD:
                continue
            f2 = ids[j]
            if exact_hash.get(fid) and exact_hash.get(fid) == exact_hash.get(f2):
                continue
            n1, n2 = fns[fid], fns[f2]
            if n1["module"] == n2["module"] and (n1["line"] <= n2["line"] <= n1["end_line"] or n2["line"] <= n1["line"] <= n2["end_line"]):
                continue
            pairs.append((round(score, 4), fid, f2))
    pairs.sort(key=lambda p: (-p[0], p[1], p[2]))
    for score, a, b in pairs[:NEAR_CAP]:
        out["near"].append({"score": score, "a": ev(a), "b": ev(b), "cross_module": fns[a]["module"] != fns[b]["module"]})
    out["_near_total"] = len(pairs)

    # 3 same name
    byname = defaultdict(list)
    for fid, n in fns.items():
        if n["nested"]:
            continue
        leaf = n["qual"].split(".")[-1]
        if leaf in SAME_NAME_EXCLUDE or (len(leaf) <= 2):
            continue
        byname[leaf].append(fid)
    for name, lst in sorted(byname.items()):
        mset = sorted({fns[i]["module"] for i in lst})
        if len(mset) >= 2:
            out["same_name"].append({"name": name, "n_modules": len(mset), "n_defs": len(lst),
                                     "members": [ev(i) for i in sorted(lst)][:40]})
    out["same_name"].sort(key=lambda e: (-e["n_modules"], e["name"]))
    out["_same_name_excluded"] = SAME_NAME_EXCLUDE

    # 4 same const
    consts = {nid: n for nid, n in graph.nodes.items() if n["kind"] in ("const", "sw")}
    byname = defaultdict(list)
    for nid, n in consts.items():
        if n["kind"] == "const":
            byname[nid.split(".", 1)[1]].append(nid)
    items = []
    for name, lst in sorted(byname.items()):
        mset = sorted({consts[i]["module"] for i in lst})
        if len(mset) >= 2 and len(name.strip("_")) > 4:
            vals = sorted({json.dumps(consts[i]["value"]) for i in lst})
            items.append({"type": "same_name", "name": name, "n_modules": len(mset), "values": vals[:6],
                          "same_value": len(vals) == 1,
                          "members": [{"id": i, "file": consts[i]["file"], "line": consts[i]["line"]} for i in sorted(lst)][:30]})
    # same numeric value + shared name token
    tokdf = Counter()
    nums = []
    for nid, n in consts.items():
        v = n.get("value")
        if n["kind"] == "const" and isinstance(v, (int, float)) and not isinstance(v, bool):
            toks = {t for t in nid.split(".", 1)[1].strip("_").split("_") if len(t) >= 3 and t not in
                    ("MAX", "MIN", "THE", "OFF", "TICK", "TICKS", "SEC", "SECS", "DIST", "TIME", "COUNT", "LIMIT", "SIZE", "STEP")}
            if v in (0, 1, 2, 3, -1) or not toks:
                continue
            nums.append((nid, v, toks))
            for t in toks:
                tokdf[t] += 1
    groups = defaultdict(list)
    for nid, v, toks in nums:
        for t in toks:
            if tokdf[t] <= 120:
                groups[(v, t)].append(nid)
    for (v, t), lst in sorted(groups.items(), key=lambda kv: (str(kv[0][0]), kv[0][1])):
        mset = sorted({consts[i]["module"] for i in lst})
        if len(mset) >= 2:
            items.append({"type": "same_value_similar_name", "value": v, "token": t, "n_modules": len(mset),
                          "members": [{"id": i, "file": consts[i]["file"], "line": consts[i]["line"]} for i in sorted(lst)][:30]})
    items.sort(key=lambda e: (-e["n_modules"], e["type"], str(e.get("name", e.get("token")))))
    out["same_const"] = items[:2500]
    out["_same_const_total"] = len(items)

    # 5 multi writer attr
    for nid, n in sorted(graph.nodes.items()):
        if n["kind"] == "attr" and len(n.get("writer_modules", [])) >= 2:
            out["multi_writer_attr"].append({"attr": nid, "n_modules": len(n["writer_modules"]),
                                             "writer_modules": n["writer_modules"], "writers": n["writers"][:30],
                                             "n_mutator_modules": len(n.get("mutator_modules", []))})
    # evidence lines for attr writers
    wlines = defaultdict(list)
    for (s, d, k, f, l), ex in graph.edges.items():
        if k == "writes_attr" and not (ex and ex.get("sub")):
            wlines[d].append({"fn": s, "file": f, "line": l})
    for e in out["multi_writer_attr"]:
        e["evidence"] = sorted(wlines[e["attr"]], key=lambda x: (x["file"], x["line"]))[:30]
    out["multi_writer_attr"].sort(key=lambda e: (-e["n_modules"], e["attr"]))

    # 6 multi task writer
    task_fns = defaultdict(set)
    fn_keys = {}
    for (s, d, k, f, l) in graph.edges:
        if k == "emits_task" and d != "task:?expr":
            task_fns[d].add(s)
    common = Counter()
    for fid, facts in facts_by_fn.items():
        keys = {k for k, _ in facts.st_r} | {"u." + k for k, _ in facts.uk_r}
        fn_keys[fid] = keys
        for k in keys:
            common[k] += 1
    trivial = {k for k, c in common.items() if c > 0.12 * len(facts_by_fn)}
    res = []
    for tk, fl in sorted(task_fns.items()):
        fl = sorted(fl)
        for i in range(len(fl)):
            for j in range(i + 1, len(fl)):
                a, b = fl[i], fl[j]
                if fns[a]["module"] == fns[b]["module"]:
                    continue
                sh_keys = (fn_keys[a] & fn_keys[b]) - trivial
                if len(sh_keys) >= 3:
                    score = len(sh_keys) / max(1, min(len(fn_keys[a] - trivial), len(fn_keys[b] - trivial)))
                    res.append((round(score, 3), tk, a, b, sorted(sh_keys)))
    res.sort(key=lambda r: (-r[0], r[1], r[2], r[3]))
    for score, tk, a, b, keys in res[:2000]:
        out["multi_task_writer"].append({"task": tk[5:], "score": score, "shared_keys": keys[:12],
                                         "a": ev(a), "b": ev(b)})
    out["_multi_task_total"] = len(res)
    return out


def dumps_lines(obj_map, indent_items=True):
    return obj_map


def write_outputs(graph, dups, mods, facts_by_fn, parse_errors, rules, t0):
    OUT.mkdir(parents=True, exist_ok=True)
    gh = git_hash()
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S")
    nodes = {k: graph.nodes[k] for k in sorted(graph.nodes)}
    edge_list = []
    for key in sorted(graph.edges):
        s, d, k, f, l = key
        e = {"src": s, "dst": d, "kind": k}
        if f:
            e["file"] = f
        if l:
            e["line"] = l
        extra = graph.edges[key]
        if extra:
            e.update(extra)
        edge_list.append(e)
    # sysmap.json: one node / edge per line, "generated" on its own first line
    with open(OUT / "sysmap.json", "w", encoding="utf-8", newline="\n") as fh:
        fh.write('{\n"generated": %s,\n"git": %s,\n"nodes": {\n' % (json.dumps(stamp), json.dumps(gh)))
        items = list(nodes.items())
        for i, (k, v) in enumerate(items):
            fh.write("%s: %s%s\n" % (json.dumps(k), json.dumps(v, sort_keys=True, ensure_ascii=True, default=str), "," if i + 1 < len(items) else ""))
        fh.write('},\n"edges": [\n')
        for i, e in enumerate(edge_list):
            fh.write("%s%s\n" % (json.dumps(e, sort_keys=True, ensure_ascii=True), "," if i + 1 < len(edge_list) else ""))
        fh.write("]\n}\n")
    dd = {"generated": stamp, "git": gh}
    for k in ("exact", "near", "same_name", "same_const", "multi_writer_attr", "multi_task_writer"):
        dd[k] = dups[k]
    dd["_meta"] = {"near_total_pairs": dups["_near_total"], "same_const_total": dups["_same_const_total"],
                   "multi_task_total": dups["_multi_task_total"], "same_name_excluded": dups["_same_name_excluded"],
                   "near_k": NEAR_K, "near_threshold": NEAR_THRESHOLD, "df_cap": DF_CAP}
    with open(OUT / "dup_candidates.json", "w", encoding="utf-8", newline="\n") as fh:
        fh.write('{\n"generated": %s,\n"git": %s' % (json.dumps(stamp), json.dumps(gh)))
        for k in ("exact", "near", "same_name", "same_const", "multi_writer_attr", "multi_task_writer", "_meta"):
            v = dd[k]
            if isinstance(v, list):
                fh.write(',\n%s: [\n' % json.dumps(k))
                for i, e in enumerate(v):
                    fh.write("%s%s\n" % (json.dumps(e, sort_keys=True), "," if i + 1 < len(v) else ""))
                fh.write("]")
            else:
                fh.write(',\n%s: %s' % (json.dumps(k), json.dumps(v, sort_keys=True)))
        fh.write("\n}\n")
    write_stats(graph, dups, mods, facts_by_fn, parse_errors, edge_list, t0, stamp, gh)


def write_stats(graph, dups, mods, facts_by_fn, parse_errors, edge_list, t0, stamp, gh):
    L = []
    w = L.append
    nk = Counter(n["kind"] for n in graph.nodes.values())
    ek = Counter(e["kind"] for e in edge_list)
    w("# SYSMAP statistics")
    w("")
    w("Generated by `twai_dev/tools/make_sysmap.py` (git %s). Do not edit; edit `areas_sysmap.json` and rerun." % gh)
    w("")
    w("## Nodes per kind")
    w("")
    w("| kind | count |")
    w("|---|---|")
    for k, v in sorted(nk.items()):
        w("| %s | %d |" % (k, v))
    w("| total | %d |" % sum(nk.values()))
    w("")
    w("## Edges per kind")
    w("")
    w("| kind | count |")
    w("|---|---|")
    for k, v in sorted(ek.items()):
        w("| %s | %d |" % (k, v))
    w("| total | %d |" % sum(ek.values()))
    w("")
    # per area
    w("## Per area (primary area)")
    w("")
    w("| area | nodes | modules | functions | function lines (non-nested) | guessed nodes |")
    w("|---|---|---|---|---|---|")
    for a in AREAS:
        nodes = [n for n in graph.nodes.values() if n.get("area") == a and n["kind"] != "area"]
        fnn = [n for n in nodes if n["kind"] == "fn"]
        loc = sum(n["n_lines"] for n in fnn if not n.get("nested"))
        w("| %s | %d | %d | %d | %d | %d |" % (a, len(nodes), sum(1 for n in nodes if n["kind"] == "mod"), len(fnn), loc,
                                              sum(1 for n in nodes if n.get("area_guess"))))
    w("")
    total_calls = sum(1 for e in edge_list if e["kind"] == "calls")
    unres = sum(1 for e in edge_list if e["kind"] == "calls" and e["dst"].startswith("?"))
    appr = sum(1 for e in edge_list if e["kind"] == "calls" and e.get("approx"))
    w("## Calls")
    w("")
    w("- call edges: %d, unresolved (dst starts with ?): %d (%.1f %%), approximate (unique method name): %d" % (
        total_calls, unres, 100.0 * unres / max(1, total_calls), appr))
    w("- builtins and stdlib calls are not counted as edges")
    w("")
    w("## Duplicate candidates")
    w("")
    w("| category | count |")
    w("|---|---|")
    w("| exact | %d |" % len(dups["exact"]))
    w("| near (kept %d of %d pairs found) | %d |" % (len(dups["near"]), dups["_near_total"], len(dups["near"])))
    w("| same_name | %d |" % len(dups["same_name"]))
    w("| same_const (kept of %d) | %d |" % (dups["_same_const_total"], len(dups["same_const"])))
    w("| multi_writer_attr | %d |" % len(dups["multi_writer_attr"]))
    w("| multi_task_writer (kept of %d) | %d |" % (dups["_multi_task_total"], len(dups["multi_task_writer"])))
    w("")
    w("Excluded trivial names for same_name: " + ", ".join(dups["_same_name_excluded"]))
    w("")
    w("### Top 30 exact")
    w("")
    for e in dups["exact"][:30]:
        w("- %d lines x %d: %s" % (e["n_lines"], e["n_members"], "; ".join("%s:%d" % (m["file"].split("/")[-1], m["line"]) for m in e["members"][:4])))
    w("")
    w("### Top 30 near")
    w("")
    for e in dups["near"][:30]:
        w("- %.2f %s:%d  ~  %s:%d" % (e["score"], e["a"]["file"].split("/")[-1], e["a"]["line"], e["b"]["file"].split("/")[-1], e["b"]["line"]))
    w("")
    w("### Top 30 same_name")
    w("")
    for e in dups["same_name"][:30]:
        w("- `%s` in %d modules (%d defs)" % (e["name"], e["n_modules"], e["n_defs"]))
    w("")
    w("### Top 30 same_const")
    w("")
    for e in dups["same_const"][:30]:
        if e["type"] == "same_name":
            w("- name %s in %d modules, values %s" % (e["name"], e["n_modules"], ", ".join(e["values"][:3])))
        else:
            w("- value %s, token %s, %d modules: %s" % (e["value"], e["token"], e["n_modules"], ", ".join(m["id"][6:] for m in e["members"][:4])))
    w("")
    w("### Top 30 multi_writer_attr")
    w("")
    for e in dups["multi_writer_attr"][:30]:
        w("- `%s` written by %d modules: %s" % (e["attr"][5:], e["n_modules"], ", ".join(e["writer_modules"][:6])))
    w("")
    w("### Top 30 multi_task_writer")
    w("")
    for e in dups["multi_task_writer"][:30]:
        w("- task %s score %.2f: %s:%d  ~  %s:%d (%s)" % (e["task"], e["score"], e["a"]["file"].split("/")[-1], e["a"]["line"],
                                                           e["b"]["file"].split("/")[-1], e["b"]["line"], ", ".join(e["shared_keys"][:4])))
    w("")
    un = sorted(nid for nid, n in graph.nodes.items() if n["kind"] != "area" and not n.get("area"))
    w("## Unassigned nodes: %d" % len(un))
    w("")
    for u in un[:100]:
        w("- " + u)
    w("")
    guessed = sorted(nid for nid, n in graph.nodes.items() if n.get("area_guess") and n["kind"] in ("mod",))
    w("## Modules assigned by fallback (area_guess): %d" % len(guessed))
    w("")
    for u in guessed[:200]:
        w("- " + u)
    w("")
    gk = Counter(n["kind"] for n in graph.nodes.values() if n.get("area_guess"))
    w("## Guessed nodes per kind")
    w("")
    for k, v in sorted(gk.items()):
        w("- %s: %d" % (k, v))
    w("")
    tm = Counter()
    for (e) in edge_list:
        if e["kind"] == "tested_by" and e["src"].startswith("mod:"):
            tm[e["src"]] += 1
    nt = sorted(nid for nid, n in graph.nodes.items() if n["kind"] == "mod" and nid not in tm)
    w("## Modules with no test edge: %d" % len(nt))
    w("")
    w(", ".join(x[4:] for x in nt))
    w("")
    if parse_errors:
        w("## Parse errors")
        w("")
        for p in parse_errors:
            w("- " + p)
        w("")
    w("## Hooks")
    w("")
    hk = Counter((n["host"].split(":", 1)[1], n["zone"]) for n in graph.nodes.values() if n["kind"] == "hook")
    for (h, z), c in sorted(hk.items()):
        w("- %s zone %s: %d hook sites" % (h, z, c))
    w("")
    dflt = sorted("%s.%s" % (n["module"], n["qual"]) for n in graph.nodes.values()
                  if n["kind"] == "fn" and n.get("area_how") == "default" and not n.get("nested"))
    w("## twai_tactics / twai_siege functions left at the keyword-module default (area_guess): %d" % len(dflt))
    w("")
    w("Edit `keyword_modules` or `functions` in areas_sysmap.json to move them. Names (module.qualname):")
    w("")
    w(", ".join(dflt))
    w("")
    with open(OUT / "STATS.md", "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")
    print("sysmap: %d nodes, %d edges, %.1f s" % (len(graph.nodes), len(edge_list), time.time() - t0))  # runtime: stdout only


if __name__ == "__main__":
    main()
