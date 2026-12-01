"""make_karte.py - static code map of TWAI (twai_mod\\code), generated, never hand-edited.

A new session reads gen\\KARTE.md (a few thousand tokens) instead of the long hand-written docs. The map shows the
modules, their packages and switches, who calls whom and in which tick order, the shared values (st keys and tac
attributes) that couple the modules, the battle kinds a module serves, the unit traits it uses, tests and Nachtraege.
Static analysis only (ast + regex): no runtime module is imported. Python 3 standard library only.

Start: python twai_dev\\tools\\make_karte.py [--root <root>] [--out <dir>] [--units <json>]
Root default: two folders above this file. Out default: <root>\\twai_dev\\docs\\karte\\gen. Units default:
<root>\\twai_mod\\data\\twai_units.json, else the largest twai_units_*.json there.
Page assignment: <root>\\twai_dev\\docs\\karte\\areas.json (hand-kept)."""
import argparse
import ast
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict

PAGES = ["core", "battle_common", "battle_field", "battle_river", "battle_ambush", "battle_naval", "battle_city",
         "battle_settlement", "area_foot", "area_spears_pikes", "area_cavalry", "area_missile", "area_general",
         "area_large", "area_estimates", "area_endgame", "area_claude", "area_orders", "area_bridge_data"]
# Owner battle kinds (owner decision 2026-11-20), each attack and defence.
OWNER_KINDS = ["field", "river", "city", "settlement", "fort", "ambush", "naval"]
PLAIN_KEYS = ["buildings", "by_id", "caps", "last_seq", "phase", "tick", "units", "vehicles"]
STEP_SELF = {"directive_groups", "observe", "update_phase", "abilities", "siege_finish", "siege_step",
             "siege_attack_finish"}
CODE_KINDS = {"siege": "city", "settlement": "settlement", "ambush": "ambush", "naval": "naval", "field": "field"}
WORD_HINTS = {"ford": "river", "river": "river", "fort": "fort", "palisade": "fort"}   # mentions, word in source
STR_HINTS = {"sally": "city"}   # mentions, inside string literals
MUTATORS = {"add", "append", "extend", "update", "insert", "discard", "remove", "clear", "setdefault", "pop",
            "popitem", "appendleft"}
ZONES = ["all", "field", "city", "tac", "exec", "cmd"]
CORE = {"twai_tactics", "twai_siege", "twai_exec", "twai_general2", "twai_general"}
PAGE_KINDS = {"battle_field": ["field"], "battle_river": ["river"], "battle_city": ["city"],
              "battle_settlement": ["settlement", "fort"], "battle_ambush": ["ambush"], "battle_naval": ["naval"]}
KIND_NOTE = ("Invarianten.md section 0: settlement (no wall ring) and ambush run through the field step, "
             "and so does a siege without a city model.")
ID_RE = re.compile(r"\b[A-Z]{1,6}\d+[a-z]?\d*[a-z]?\b(?!\.\d)")
PAREN_DROP = re.compile(r"\b(owner|Entscheidungen\w*|session|Befund|SollIst\w*)\b", re.I)
LOG_RE = re.compile(r"^([A-Za-z0-9 ]{1,24}):")
CAPS_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
SOFT_TYPE = {"tac": "twai_tactics", "sa": "twai_siege"}
ORDER_FUNCS = [("twai_tactics", "Tactician", "step"), ("twai_tactics", "Tactician", "siege_finish"),
               ("twai_siege", "SiegeAttack", "step"), ("twai_exec", "Executor", "step"),
               ("twai_exec", "Executor", "order_lines"), ("twai_general2", "Commander", "tick")]
KARTE_MAX = 16 * 1024


# ---------------------------------------------------------------- small helpers

def read_text(path, problems):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError as e:
        problems.append("unreadable: %s (%s)" % (path, e.__class__.__name__))
        return None


def literal_value(node):
    """True/False/number literal (also -1) or the sentinel None when it is something else."""
    if isinstance(node, ast.Constant) and (isinstance(node.value, (bool, int, float))):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant) \
            and isinstance(node.operand.value, (int, float)) and not isinstance(node.operand.value, bool):
        return -node.operand.value
    return None


def walk_local(node):
    """Descendants of node that do not sit inside a nested function or class (the nested def itself is yielded)."""
    todo = list(ast.iter_child_nodes(node))
    while todo:
        n = todo.pop()
        yield n
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            todo.extend(ast.iter_child_nodes(n))


def soft_target(expr):
    """twai module that expr itself evaluates to: a soft import (sys.modules, __import__, import_module,
    type(tac).__module__), also as `a or b`. Nested soft imports deeper inside expr do not count."""
    for n in (expr.values if isinstance(expr, ast.BoolOp) else [expr]):
        if isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Constant) \
                and isinstance(n.args[0].value, str) and n.args[0].value.startswith("twai_"):
            f = n.func
            if (isinstance(f, ast.Name) and f.id == "__import__") or \
                    (isinstance(f, ast.Attribute) and f.attr == "import_module") or \
                    (isinstance(f, ast.Attribute) and f.attr == "get" and _is_sys_modules(f.value)):
                return n.args[0].value
        if isinstance(n, ast.Subscript) and _is_sys_modules(n.value):
            s = n.slice
            if isinstance(s, ast.Constant) and isinstance(s.value, str) and s.value.startswith("twai_"):
                return s.value
            if isinstance(s, ast.Attribute) and s.attr == "__module__" and isinstance(s.value, ast.Call) \
                    and isinstance(s.value.func, ast.Name) and s.value.func.id == "type" and s.value.args \
                    and isinstance(s.value.args[0], ast.Name) and s.value.args[0].id in SOFT_TYPE:
                return SOFT_TYPE[s.value.args[0].id]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" \
                and _is_sys_modules(n.func.value) and n.args and isinstance(n.args[0], ast.Attribute) \
                and n.args[0].attr == "__module__" and isinstance(n.args[0].value, ast.Call) \
                and n.args[0].value.args and isinstance(n.args[0].value.args[0], ast.Name) \
                and n.args[0].value.args[0].id in SOFT_TYPE:
            return SOFT_TYPE[n.args[0].value.args[0].id]
    return None


def is_tac(n):
    """`tac` or `self.tac`."""
    return (isinstance(n, ast.Name) and n.id == "tac") or (isinstance(n, ast.Attribute) and n.attr == "tac"
                                                            and isinstance(n.value, ast.Name) and n.value.id == "self")


def is_tac_dict(n):
    return isinstance(n, ast.Attribute) and n.attr == "__dict__" and is_tac(n.value)


def st_key(n):
    """Key k when n is st["k"], st.get("k") or st.setdefault("k", ...) (st or state), else None."""
    if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id in ("st", "state") \
            and isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str):
        return n.slice.value
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("get", "setdefault") \
            and isinstance(n.func.value, ast.Name) and n.func.value.id in ("st", "state") and n.args \
            and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
        return n.args[0].value
    return None


def _is_sys_modules(n):
    return isinstance(n, ast.Attribute) and n.attr == "modules" and isinstance(n.value, ast.Name) and n.value.id == "sys"


def short(s, n):
    s = " ".join(s.split())
    return s if len(s) <= n else s[:n - 3].rstrip() + "..."


def cell_ids(cell):
    """Package IDs of a STAND.md Package cell ("F5 (+H3)" -> F5, H3; "1111b" -> 1111b)."""
    ids = ID_RE.findall(cell)
    return ids or re.findall(r"[A-Za-z0-9]+", cell)[:1]


def doc_ids(doc):
    """Package IDs from the first 3 lines of the text. Parentheses about owner, session, Befund are dropped first."""
    text = " ".join(doc.splitlines()[:3])
    while True:
        m = re.search(r"\(([^()]*)\)", text)
        if not m:
            break
        inner = m.group(1)
        text = text[:m.start()] + ("" if PAREN_DROP.search(inner) else "[" + inner + "]") + text[m.end():]
    out = []
    text = re.sub(r"\bthe owner G\w+", "the owner", text)   # game test labels like G13w2 are no package
    for i in ID_RE.findall(text):
        if i not in out:
            out.append(i)
    return out


def switch_refs(test, own_mod, from_names, aliases):
    """Switches (`module:NAME`) referenced in an If test."""
    out = []
    for n in ast.walk(test):
        if isinstance(n, ast.Name) and n.id.endswith("_ON"):
            out.append("%s:%s" % (from_names.get(n.id, own_mod), n.id))
        elif isinstance(n, ast.Attribute) and n.attr.endswith("_ON"):
            m = aliases(n.value.id) if isinstance(n.value, ast.Name) else None
            out.append("%s:%s" % (m or own_mod, n.attr))
    return sorted(set(out))


# ---------------------------------------------------------------- per module scan

def module_aliases(node, mods):
    """Import aliases, from-imported names and soft aliases directly in node (not in nested defs)."""
    al, fr, soft = {}, {}, set()
    nodes = walk_local(node) if not isinstance(node, ast.Module) else _walk_module_level(node)
    for n in nodes:
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name.startswith("twai_"):
                    al[a.asname or a.name] = a.name
        elif isinstance(n, ast.ImportFrom) and n.module and n.module.startswith("twai_") and not n.level:
            for a in n.names:
                if a.name != "*":
                    fr[a.asname or a.name] = n.module
        elif isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) \
                and not isinstance(n.value, ast.Lambda):
            t = soft_target(n.value)
            if t:
                al[n.targets[0].id] = t
                soft.add(n.targets[0].id)
    return al, fr, soft


def _walk_module_level(tree):
    for n in walk_local(tree):
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            yield n


def soft_funcs(tree):
    """Functions or lambdas whose result is a twai module: name -> module (e.g. _T(tac) -> twai_tactics)."""
    out = {}
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for r in ast.walk(n):
                if isinstance(r, ast.Return) and r.value is not None:
                    t = soft_target(r.value)
                    if t:
                        out[n.name] = t
                        break
        elif isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) \
                and isinstance(n.value, ast.Lambda):
            t = soft_target(n.value.body)
            if t:
                out[n.targets[0].id] = t
    return out


class Scan(ast.NodeVisitor):
    """Hook sites (alias uses), guards, constant reads, switch references, st keys, tac attributes, log words."""

    def __init__(self, mod, tree, init_map):
        self.mod = mod
        self.scope = []
        al, fr, soft = module_aliases(tree, None)
        self.al_stack = [al]
        self.fr_stack = [fr]
        self.soft = set(soft)
        self.sfun = soft_funcs(tree)
        self.init_map = init_map
        self.guards = []
        self.sites, self.const_reads, self.sw_refs = [], [], []
        self.st_w, self.st_r = defaultdict(list), defaultdict(list)
        self.tac_w, self.tac_r = defaultdict(list), defaultdict(list)
        self.self_r, self.self_w = set(), set()
        self.kind_checks = []
        self.mut = set()   # ids of st["k"] / st.get("k") nodes that are only changed, not read
        self.logs = Counter()
        self.soft_links = set(self.sfun.values()) | {al[a] for a in soft}
        self.imports = {}
        for d in (al, fr):
            for k, v in d.items():
                self.imports.setdefault(v, set()).add(k)

    # scope
    def qual(self):
        return ".".join(self.scope) if self.scope else "<module>"

    def alias(self, name):
        for d in reversed(self.al_stack):
            if name in d:
                return d[name]
        return None

    def from_name(self, name):
        for d in reversed(self.fr_stack):
            if name in d:
                return d[name]
        return None

    def from_all(self):
        out = {}
        for d in self.fr_stack:
            out.update(d)
        return out

    def visit_ClassDef(self, n):
        self.scope.append(n.name)
        self.generic_visit(n)
        self.scope.pop()

    def visit_FunctionDef(self, n):
        self.scope.append(n.name)
        al, fr, soft = module_aliases(n, None)
        for d in (al, fr):
            for k, v in d.items():
                self.imports.setdefault(v, set()).add(k)
        self.soft_links |= {al[a] for a in soft}
        self.al_stack.append(al)
        self.fr_stack.append(fr)
        self.generic_visit(n)
        self.al_stack.pop()
        self.fr_stack.pop()
        self.scope.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    # guards
    def _guarded(self, test, body, orelse):
        self.visit(test)
        refs = switch_refs(test, self.mod, self.from_all(), self.alias)
        self.guards.append(refs)
        for b in (body if isinstance(body, list) else [body]):
            self.visit(b)
        self.guards.pop()
        for b in (orelse if isinstance(orelse, list) else [orelse]):
            self.visit(b)

    def visit_If(self, n):
        self._guarded(n.test, n.body, n.orelse)

    def visit_IfExp(self, n):
        self._guarded(n.test, n.body, n.orelse)

    def cur_guards(self):
        return sorted({g for gs in self.guards for g in gs})

    def record(self, to, attr, line, via):
        if to == self.mod:
            return
        if CAPS_RE.match(attr):
            self.const_reads.append((to, attr))
            return
        self.sites.append({"to": to, "attr": attr, "func": self.qual(), "line": line, "via": via,
                           "guards": self.cur_guards()})

    # alias uses, tac and st
    def visit_Attribute(self, n):
        v = n.value
        if n.attr.endswith("_ON") and CAPS_RE.match(n.attr):
            m = self.alias(v.id) if isinstance(v, ast.Name) else None
            self.sw_refs.append(("%s" % (m or "?"), n.attr))
        if isinstance(v, ast.Name):
            m = self.alias(v.id)
            if m:
                self.record(m, n.attr, n.lineno, v.id)
                return
            if v.id == "tac" and n.attr != "__dict__":
                (self.tac_w if isinstance(n.ctx, (ast.Store, ast.Del)) else self.tac_r)[n.attr].append(n.lineno)
            elif v.id == "self" and self.mod == "twai_tactics" and self.scope[:1] == ["Tactician"]:
                (self.self_w if isinstance(n.ctx, (ast.Store, ast.Del)) else self.self_r).add(n.attr)
        elif is_tac(v) and n.attr != "__dict__":
            (self.tac_w if isinstance(n.ctx, (ast.Store, ast.Del)) else self.tac_r)[n.attr].append(n.lineno)
        elif isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id in self.sfun:
            self.record(self.sfun[v.func.id], n.attr, n.lineno, v.func.id + "()")
        elif isinstance(v, (ast.Call, ast.Subscript, ast.BoolOp)) and soft_target(v):
            self.record(soft_target(v), n.attr, n.lineno, "soft")
        elif isinstance(v, ast.Attribute) and isinstance(v.value, ast.Name) and v.value.id == "self" \
                and v.attr in self.init_map:
            self.record(self.init_map[v.attr], n.attr, n.lineno, "self." + v.attr)
        self.generic_visit(n)

    def visit_Name(self, n):
        if isinstance(n.ctx, ast.Load):
            m = self.from_name(n.id)
            if m:
                if n.id.endswith("_ON"):
                    self.sw_refs.append((m, n.id))
                self.record(m, n.id, n.lineno, "from")
            elif n.id.endswith("_ON") and CAPS_RE.match(n.id):
                self.sw_refs.append((self.mod, n.id))

    def visit_Subscript(self, n):
        v, s = n.value, n.slice
        if isinstance(v, ast.Name) and v.id in ("st", "state") and isinstance(s, ast.Constant) \
                and isinstance(s.value, str) and id(n) not in self.mut:
            (self.st_w if isinstance(n.ctx, (ast.Store, ast.Del)) else self.st_r)[s.value].append(n.lineno)
        k = st_key(v)
        if k and isinstance(n.ctx, (ast.Store, ast.Del)):   # st["k"][x] = ...: the value of k is changed
            self.st_w[k].append(n.lineno)
            self.mut.add(id(v))
        if is_tac_dict(v) and isinstance(s, ast.Constant) and isinstance(s.value, str):
            (self.tac_w if isinstance(n.ctx, (ast.Store, ast.Del)) else self.tac_r)[s.value].append(n.lineno)
        t = soft_target(n)
        if t:
            self.soft_links.add(t)
        self.generic_visit(n)

    def visit_Compare(self, n):
        if isinstance(n.left, ast.Constant) and isinstance(n.left.value, str) and len(n.ops) == 1 \
                and isinstance(n.ops[0], (ast.In, ast.NotIn)) and isinstance(n.comparators[0], ast.Name) \
                and n.comparators[0].id in ("st", "state"):
            self.st_r[n.left.value].append(n.lineno)
        if all(isinstance(o, (ast.Eq, ast.NotEq, ast.In, ast.NotIn)) for o in n.ops):
            found = set()
            for x in [n.left] + list(n.comparators):
                vals = x.elts if isinstance(x, (ast.Tuple, ast.List, ast.Set)) else [x]
                for e in vals:
                    if isinstance(e, ast.Constant) and isinstance(e.value, str) and e.value in CODE_KINDS:
                        found.add(CODE_KINDS[e.value])
            for k in sorted(found):
                self.kind_checks.append({"kind": k, "func": self.qual(), "line": n.lineno})
        self.generic_visit(n)

    def visit_Call(self, n):
        f = n.func
        arg0 = n.args[0] if n.args else None
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in ("st", "state") \
                and isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
            if f.attr == "get" and id(n) not in self.mut:
                self.st_r[arg0.value].append(n.lineno)
            elif f.attr == "setdefault":
                self.st_w[arg0.value].append(n.lineno)
            elif f.attr == "pop":
                self.st_w[arg0.value].append(n.lineno)
                self.st_r[arg0.value].append(n.lineno)
        if isinstance(f, ast.Attribute) and f.attr in MUTATORS:   # st["k"].add(...), st.setdefault("k", x).append
            k = st_key(f.value)
            if k:
                self.st_w[k].append(n.lineno)
                self.mut.add(id(f.value))
        if isinstance(f, ast.Attribute) and f.attr in ("get", "setdefault", "pop") and is_tac_dict(f.value) \
                and isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
            (self.tac_r if f.attr == "get" else self.tac_w)[arg0.value].append(n.lineno)
        if isinstance(f, ast.Name) and f.id in ("getattr", "setattr", "hasattr") and len(n.args) >= 2 \
                and is_tac(n.args[0]) \
                and isinstance(n.args[1], ast.Constant) and isinstance(n.args[1].value, str):
            (self.tac_w if f.id == "setattr" else self.tac_r)[n.args[1].value].append(n.lineno)
        if isinstance(f, ast.Attribute) and f.attr == "log" and arg0 is not None:
            txt = log_text(arg0)
            if txt:
                m = LOG_RE.match(txt)
                if m:
                    self.logs[m.group(1).strip()] += 1
        t = soft_target(n)   # soft links like getattr(sys.modules.get("twai_pikes"), "PK1_ON")
        if t:
            self.soft_links.add(t)
        self.generic_visit(n)


def log_text(a):
    if isinstance(a, ast.Constant) and isinstance(a.value, str):
        return a.value
    if isinstance(a, ast.BinOp):
        return log_text(a.left)
    if isinstance(a, ast.JoinedStr) and a.values and isinstance(a.values[0], ast.Constant):
        return str(a.values[0].value)
    if isinstance(a, ast.Call) and isinstance(a.func, ast.Attribute) and a.func.attr == "format":
        return log_text(a.func.value)
    return None


def docstring_nodes(tree):
    ids = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body:
            b = n.body[0]
            if isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant) and isinstance(b.value.value, str):
                ids.add(id(b.value))
    return ids


def module_switches(tree):
    """Module-level ALL_CAPS = literal: (main switches *_ON, bool sub flags, other number constants)."""
    main, sub, nums = {}, {}, {}
    todo = list(tree.body)
    while todo:
        n = todo.pop(0)
        if isinstance(n, (ast.If, ast.Try)):
            todo.extend(n.body + n.orelse + getattr(n, "finalbody", []) +
                        [s for h in getattr(n, "handlers", []) for s in h.body])
            continue
        if isinstance(n, ast.Assign):
            targets, value = n.targets, n.value
        elif isinstance(n, ast.AnnAssign) and n.value is not None:
            targets, value = [n.target], n.value
        else:
            continue
        v = literal_value(value)
        if v is None:
            continue
        for t in targets:
            if isinstance(t, ast.Name) and CAPS_RE.match(t.id) and not t.id.startswith("_"):
                if t.id.endswith("_ON"):
                    main[t.id] = v
                elif isinstance(v, bool):
                    sub[t.id] = v
                else:
                    nums[t.id] = v
    return main, sub, nums


def find_func(tree, cls, name):
    for n in tree.body:
        if isinstance(n, ast.ClassDef) and n.name == cls:
            for m in n.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name == name:
                    return m
    return None


def init_attr_map(tree, aliases):
    """Instance attributes set from an alias call in any class of the module: attr -> (module, call)
    (self.fatigue = FA.Fatigue() in Tactician, self.sk1 = SK.Skirm() in Executor, self.b2b = BU.update(...))."""
    out = {}
    for n in tree.body:
        if isinstance(n, ast.ClassDef):
            for a in ast.walk(n):
                if isinstance(a, ast.Assign) and len(a.targets) == 1 and isinstance(a.targets[0], ast.Attribute) \
                        and isinstance(a.targets[0].value, ast.Name) and a.targets[0].value.id == "self":
                    val = a.value.body if isinstance(a.value, ast.IfExp) else a.value
                    if isinstance(val, ast.Call) and isinstance(val.func, ast.Attribute) \
                            and isinstance(val.func.value, ast.Name) and val.func.value.id in aliases:
                        out.setdefault(a.targets[0].attr, (aliases[val.func.value.id],
                                                           "%s.%s" % (val.func.value.id, val.func.attr)))
    return out


# ---------------------------------------------------------------- tick order

def is_siege_test(test):
    for n in ast.walk(test):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) \
                and n.func.value.id == "self" and n.func.attr in ("siege_att", "siege_def"):
            return True
    return False


def step_zones(fn):
    """(first siege If line or None, [(start, end) of siege If bodies])."""
    first, city = None, []
    for s in fn.body:
        if isinstance(s, ast.If) and is_siege_test(s.test):
            if first is None:
                first = s.lineno
            city.append((s.body[0].lineno, s.body[-1].end_lineno))
    return first, city


def zone_of(line, zones):
    first, city = zones
    if first is None or line < first:
        return "all"
    for a, b in city:
        if a <= line <= b:
            return "city"
    return "field"


def ordered_calls(fn, aliases, init_map, own_mod, from_names, with_step=False):
    """Alias calls (and listed self calls) in source order with their guards."""
    out = []

    def alias_of(name):
        return aliases.get(name)

    def walk(node, guards):
        if isinstance(node, (ast.If, ast.IfExp)):
            walk(node.test, guards)
            g = guards + switch_refs(node.test, own_mod, from_names, alias_of)
            for b in (node.body if isinstance(node.body, list) else [node.body]):
                walk(b, g)
            for b in (node.orelse if isinstance(node.orelse, list) else [node.orelse]):
                walk(b, guards)
            return
        if isinstance(node, ast.Call):
            e = call_entry(node, aliases, init_map, with_step)
            if e:
                e["guards"] = sorted({x.split(":")[1] for x in guards})
                out.append(e)
        for c in ast.iter_child_nodes(node):
            walk(c, guards)

    for s in fn.body:
        walk(s, [])
    out.sort(key=lambda e: (e["line"], e["col"]))
    return out


def call_entry(node, aliases, init_map, with_step):
    f = node.func
    if not isinstance(f, ast.Attribute):
        return None
    v = f.value
    if isinstance(v, ast.Name) and v.id in aliases:
        return {"call": "%s.%s" % (v.id, f.attr), "module": aliases[v.id], "line": node.lineno, "col": node.col_offset}
    if isinstance(v, ast.Attribute) and isinstance(v.value, ast.Name) and v.value.id == "self" and v.attr in init_map:
        return {"call": "self.%s.%s" % (v.attr, f.attr), "module": init_map[v.attr][0], "line": node.lineno,
                "col": node.col_offset}
    if isinstance(v, ast.Name) and v.id == "self" and (f.attr.endswith("_groups") or f.attr in STEP_SELF):
        return {"call": "self.%s" % f.attr, "module": "", "line": node.lineno, "col": node.col_offset}
    if with_step and f.attr == "step":
        return {"call": ast.unparse(f), "module": "", "line": node.lineno, "col": node.col_offset}
    return None


# ---------------------------------------------------------------- STAND, units, tests, areas

def stand_packages(path, problems):
    txt = read_text(path, problems) if os.path.isfile(path) else None
    out = defaultdict(list)
    if not txt:
        return out
    sec = re.search(r"^## 1\. Done.*?$(.*?)(?=^## )", txt + "\n## ", re.M | re.S)
    if not sec:
        problems.append("STAND.md has no section '## 1. Done'")
        return out
    for line in sec.group(1).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3 or set(cells[0]) <= set("-: ") or cells[0].lower() == "package":
            continue
        pkg = cells[0].strip("` ")
        for mod in sorted(set(re.findall(r"\b(twai_\w+)\.py\b", " ".join(cells[1:])))):
            if pkg not in out[mod]:
                out[mod].append(pkg)
    return out


def find_units(root, units):
    if units:
        return units if os.path.isfile(units) else None
    data = os.path.join(root, "twai_mod", "data")
    p = os.path.join(data, "twai_units.json")
    if os.path.isfile(p):
        return p
    try:
        c = [os.path.join(data, f) for f in os.listdir(data)
             if re.match(r"^twai_units_.+\.json$", f) and f != "twai_unitsets.json"]
    except OSError:
        c = []
    return max(c, key=os.path.getsize) if c else None


def unit_vocab(path, problems):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            d = json.load(f)
    except (OSError, ValueError) as e:
        problems.append("unit json not readable: %s (%s)" % (path, e.__class__.__name__))
        return None
    voc = {}
    for kind, key in (("role", "role"), ("attribute", "attributes"), ("ability", "active_abilities")):
        c = Counter()
        for u in d.values():
            if not isinstance(u, dict):
                continue
            v = u.get(key)
            if isinstance(v, str):
                c[v] += 1
            elif isinstance(v, list):
                for x in set(v):
                    if isinstance(x, str):
                        c[x] += 1
        for name, n in c.items():
            voc.setdefault(name, {"kinds": [], "units": 0})
            voc[name]["kinds"].append(kind)
            voc[name]["units"] = max(voc[name]["units"], n)
    return {"file": os.path.basename(path), "units": len(d), "vocab": voc}


def internal_key(name):
    return name.startswith("a_mp_test_") or name.startswith("dylans_test_")


def test_links(tests_dir, mods, problems):
    out = defaultdict(list)
    try:
        files = sorted(f for f in os.listdir(tests_dir) if re.match(r"^test_twai_.*\.py$", f))
    except OSError:
        problems.append("tests folder not readable: %s" % tests_dir)
        return out
    for f in files:
        txt = read_text(os.path.join(tests_dir, f), problems)
        if txt is None:
            continue
        try:
            tree = ast.parse(txt)
        except SyntaxError:
            problems.append("syntax error in test %s" % f)
            continue
        found = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                found |= {a.name for a in n.names}
            elif isinstance(n, ast.ImportFrom) and n.module:
                found.add(n.module)
            elif isinstance(n, ast.Constant) and isinstance(n.value, str):
                m = re.match(r"^(twai_\w+?)(\.py)?$", n.value)
                if m:
                    found.add(m.group(1))
        for m in sorted(found & mods):
            out[m].append(f)
    return out


def load_areas(path, problems):
    txt = read_text(path, problems) if os.path.isfile(path) else None
    if not txt:
        problems.append("areas.json missing: %s" % path)
        return {}, []
    try:
        d = json.loads(txt)
    except ValueError as e:
        problems.append("areas.json invalid: %s" % e)
        return {}, []
    unsure = d.get("_unsure", []) if isinstance(d.get("_unsure"), list) else []
    return {k: v for k, v in d.items() if not k.startswith("_") and isinstance(v, str)}, unsure


def git_head(root):
    try:
        r = subprocess.run(["git", "-C", root, "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                           timeout=10)
        return r.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


# ---------------------------------------------------------------- build

def build(root, out, units=None):
    """Scan the tree under root, write the map into out, return the extracted data."""
    root = os.path.abspath(root)
    out = os.path.abspath(out)
    code = os.path.join(root, "twai_mod", "code")
    problems = []
    files = []
    try:
        files = sorted(f for f in os.listdir(code) if re.match(r"^twai_\w+\.py$", f))
    except OSError:
        problems.append("code folder not readable: %s" % code)
    trees, texts, mods = {}, {}, {}
    for f in files:
        name = f[:-3]
        txt = read_text(os.path.join(code, f), problems)
        if txt is None:
            continue
        try:
            tree = ast.parse(txt)
        except SyntaxError as e:
            problems.append("syntax error: %s line %s" % (f, e.lineno))
            continue
        trees[name], texts[name] = tree, txt
    names = set(trees)
    stand = stand_packages(os.path.join(root, "twai_dev", "docs", "STAND.md"), problems)

    init_maps = {n: init_attr_map(t, module_aliases(t, None)[0]) for n, t in trees.items()}
    scans = {}
    for name in sorted(trees):
        tree, txt = trees[name], texts[name]
        doc = ast.get_docstring(tree) or ""
        first = next((l.strip() for l in doc.splitlines() if l.strip()), "")
        main, sub, nums = module_switches(tree)
        sc = Scan(name, tree, {k: v[0] for k, v in init_maps[name].items()})
        sc.visit(tree)
        scans[name] = sc
        dnodes = docstring_nodes(tree)
        strings = set()
        hints = Counter()
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in dnodes:
                strings.add(n.value)
                low = n.value.lower()
                for w, k in STR_HINTS.items():
                    if re.search(r"(?<![a-z])%s(?![a-z])" % w, low):
                        hints[w] += 1
        for w in WORD_HINTS:
            c = len(re.findall(r"\b%s\b" % w, txt, re.I))
            if c:
                hints[w] += c
        pk = []
        for cell in stand.get(name, []):
            for i in cell_ids(cell):
                if i not in pk:
                    pk.append(i)
        # STAND IDs first; the first docstring ID is added too, because STAND rows such as "1111b"
        # bundle several packages (twai_withdraw is WF1 inside 1111b).
        for i in doc_ids(first)[:1]:
            if i not in pk:
                pk.append(i)
        if name in CORE:
            pk = []
        mods[name] = {
            "lines": len(txt.splitlines()), "kb": round(len(txt.encode("utf-8")) / 1024.0, 1),
            "doc": short(first, 140), "packages": pk, "switches": main, "flags": sub, "constants": nums,
            "imports": {m: sorted(a) for m, a in sorted(sc.imports.items())},
            "soft_links": sorted(sc.soft_links - {name}), "logs": [w for w, _ in sorted(
                sc.logs.items(), key=lambda kv: (-kv[1], kv[0]))[:3]],
            "hints": sorted(hints), "_strings": strings,
        }

    # hook sites
    hooks_in = defaultdict(list)
    for name, sc in scans.items():
        for s in sc.sites:
            hooks_in[s["to"]].append(dict(s, frm=name))
    for k in hooks_in:
        hooks_in[k].sort(key=lambda s: (s["frm"], s["line"], s["attr"]))
    missing_imports = sorted({"%s imports %s" % (n, m) for n, d in mods.items()
                              for m in list(d["imports"]) + d["soft_links"] if m not in names})

    # guards -> switch attach
    guard_count = defaultdict(Counter)
    for to, sites in hooks_in.items():
        for s in sites:
            for g in s["guards"]:
                guard_count[to][g] += 1
    all_sw = {}
    for n, d in mods.items():
        for k, v in d["switches"].items():
            all_sw["%s:%s" % (n, k)] = v
        for k, v in d["flags"].items():
            all_sw["%s:%s" % (n, k)] = v
    for n, d in mods.items():
        own = list(d["switches"])   # source order
        gs = sorted(((c, g) for g, c in guard_count[n].items() if g in all_sw), key=lambda x: (-x[0], x[1]))
        d["guarded_by"] = ["%s (%d)" % (g, c) for c, g in gs]
        ids = [re.sub(r"[^A-Z0-9]", "", i.upper()) for i in d["packages"]]
        exact = [s for i in ids for s in own if i and s == i + "_ON"]
        start = [s for i in ids for s in own if i and s.startswith(i)]
        # Order: own switch named after a package, any own switch, then a guard from another module.
        # Core modules hold the switches of many packages: no main switch (the cell shows the count).
        if n in CORE:
            d["main_switch"] = None
        elif exact or start:
            best = (exact or start)[0]
            d["main_switch"] = {"name": best, "module": n, "value": d["switches"][best], "rule": "package"}
        elif own:
            d["main_switch"] = {"name": own[0], "module": n, "value": d["switches"][own[0]], "rule": "first"}
        elif gs:
            g = gs[0][1]
            d["main_switch"] = {"name": g.split(":")[1], "module": g.split(":")[0], "value": all_sw[g],
                                "rule": "guard"}
        else:
            d["main_switch"] = None

    # switches never referenced
    refs = set()
    for n, sc in scans.items():
        for m, s in sc.sw_refs:
            refs.add((m, s))
    str_refs = {s for d in mods.values() for s in d["_strings"] if s.endswith("_ON")}
    unref = []
    for n, d in sorted(mods.items()):
        for s in sorted(d["switches"]):
            if (n, s) in refs or ("?", s) in refs or s in str_refs:
                continue
            unref.append("%s.%s" % (n, s))

    # tick order
    order = {}
    zones = (None, [])
    for mod, cls, fn in ORDER_FUNCS:
        if mod not in trees:
            continue
        f = find_func(trees[mod], cls, fn)
        if f is None:
            problems.append("ordered function not found: %s.%s.%s" % (mod, cls, fn))
            continue
        al = dict(module_aliases(trees[mod], None)[0])
        al.update(module_aliases(f, None)[0])
        imap = init_maps.get(mod, {})
        entries = ordered_calls(f, al, imap, mod, module_aliases(trees[mod], None)[1], with_step=(fn == "tick"))
        if (mod, fn) == ("twai_tactics", "step"):
            zones = step_zones(f)
            for e in entries:
                e["zone"] = zone_of(e["line"], zones)
        for e in entries:
            e.pop("col", None)
        order["%s.%s.%s" % (mod, cls, fn)] = entries

    # runs in: zones of the direct hook sites, no propagation
    def site_zone(s):
        frm, parts = s["frm"], s["func"].split(".")
        if frm == "twai_tactics":
            if parts[0] == "Tactician" and len(parts) > 1:
                if parts[1] == "step":
                    return zone_of(s["line"], zones)
                if parts[1] in ("siege_finish", "siege_step", "siege_attack_finish"):
                    return "city"
            return "tac"
        if frm == "twai_siege":
            return "city"
        if frm == "twai_exec" and parts[0] == "Executor":
            return "exec"
        if frm == "twai_general2" and parts[0] == "Commander":
            return "cmd"
        return "via " + sm(frm)

    for n, d in mods.items():
        z = {site_zone(s) for s in hooks_in.get(n, [])}
        d["runs_in"] = [k for k in ZONES if k in z] + sorted(k for k in z if k.startswith("via "))
    kind_sites = defaultdict(list)
    for n, sc in scans.items():
        for c in sc.kind_checks:
            kind_sites[c["kind"]].append(dict(c, module=n))
    coverage = {}
    for k in OWNER_KINDS:
        own_path = sorted(n for n, d in mods.items() if k in ("field", "city") and k in d["runs_in"])
        sites = sorted(kind_sites.get(k, []), key=lambda c: (c["module"], c["line"]))
        ment = sorted(n for n, d in mods.items()
                      if any((WORD_HINTS.get(h) or STR_HINTS.get(h)) == k for h in d["hints"]))
        coverage[k] = {"own_path": own_path, "check_sites": sites,
                       "check_modules": sorted({c["module"] for c in sites}), "mentions": ment}
    gaps = [k for k in OWNER_KINDS if not coverage[k]["own_path"]]

    # shared values
    st_keys = defaultdict(lambda: {"w": set(), "r": set()})
    for n, sc in scans.items():
        for k in sc.st_w:
            st_keys[k]["w"].add(n)
        for k in sc.st_r:
            st_keys[k]["r"].add(n)
    plain_seen = sorted(k for k in st_keys if k in PLAIN_KEYS)
    st_tab = {k: {"written_by": sorted(v["w"]), "read_by": sorted(v["r"])} for k, v in sorted(st_keys.items())
              if k not in PLAIN_KEYS}
    tac_attr = defaultdict(lambda: {"w": set(), "r": set()})
    for n, sc in scans.items():
        for a in sc.tac_w:
            tac_attr[a]["w"].add(n)
        for a in sc.tac_r:
            tac_attr[a]["r"].add(n)
    if "twai_tactics" in scans:
        tsc = scans["twai_tactics"]
        cls = next((c for c in trees["twai_tactics"].body if isinstance(c, ast.ClassDef) and c.name == "Tactician"),
                   None)
        meths = {m.name for m in cls.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))} if cls else set()
        others = {a for a, v in tac_attr.items() if (v["w"] | v["r"]) - {"twai_tactics"}}
        for a in others:
            if a in tsc.self_w:
                tac_attr[a]["w"].add("twai_tactics")
            if a in tsc.self_r:
                tac_attr[a]["r"].add("twai_tactics")
        for a in meths:   # methods are calls, not shared values, unless another module writes them
            if a in tac_attr and not (tac_attr[a]["w"] - {"twai_tactics"}):
                tac_attr.pop(a)
    tac_tab = {}
    for a, v in sorted(tac_attr.items()):
        if v["w"] and v["r"] and any(w != r for w in v["w"] for r in v["r"]):
            tac_tab[a] = {"written_by": sorted(v["w"]), "read_by": sorted(v["r"])}
    for n, d in mods.items():
        d["st_writes"] = sorted(k for k, v in st_tab.items() if n in v["written_by"])
        d["st_reads"] = sorted(k for k, v in st_tab.items() if n in v["read_by"])
        d["tac_writes"] = sorted(a for a, v in tac_tab.items() if n in v["written_by"])
        d["tac_reads"] = sorted(a for a, v in tac_tab.items() if n in v["read_by"])

    # unit traits
    upath = find_units(root, units)
    traits = None
    if upath:
        voc = unit_vocab(upath, problems)
        if voc:
            used = {}
            for name, v in voc["vocab"].items():
                ms = sorted(n for n, d in mods.items() if name in d["_strings"])
                used[name] = dict(v, modules=ms, internal=internal_key(name))
            traits = {"file": voc["file"], "units": voc["units"], "vocab": dict(sorted(used.items()))}
            for n, d in mods.items():
                d["traits"] = sorted(t for t, v in used.items() if n in v["modules"])
    else:
        problems.append("no unit json found: trait section skipped")
    for d in mods.values():
        d.setdefault("traits", [])

    # tests, Nachtraege, pages
    tl = test_links(os.path.join(root, "twai_dev", "tests"), names, problems)
    nd = os.path.join(root, "twai_dev", "docs", "nachtraege")
    try:
        nfiles = set(os.listdir(nd))
    except OSError:
        nfiles = set()
    areas, unsure = load_areas(os.path.join(root, "twai_dev", "docs", "karte", "areas.json"), problems)
    area_warn = sorted("areas.json names %s, which does not exist" % k for k in areas if k not in names)
    area_warn += sorted("areas.json gives %s the unknown page %s" % (k, v) for k, v in areas.items()
                        if k in names and v not in PAGES)
    try:
        tfiles = sorted(f for f in os.listdir(os.path.join(root, "twai_dev", "tests"))
                        if re.match(r"^test_twai_\w+\.py$", f))
    except OSError:
        tfiles = []
    for n, d in mods.items():
        d["tests"] = tl.get(n, [])
        own_t = set()
        for i in d["packages"]:
            if "test_twai_%s.py" % i.lower() in tfiles:
                own_t.add(i.lower())
        for f in tfiles:
            stem = f[len("test_twai_"):-3]
            if re.search(r"(^|_)%s(_|$)" % re.escape(sm(n)), stem):
                own_t.add(stem)
        d["own_tests"] = sorted(own_t)
        ids = []
        for p in d["packages"]:
            for i in ID_RE.findall(p) + re.findall(r"\b\w+\b", p):
                if i not in ids:
                    ids.append(i)
        d["nachtraege"] = sorted({"Nachtrag_%s.md" % i for i in ids if "Nachtrag_%s.md" % i in nfiles})
        d["page"] = areas.get(n) if areas.get(n) in PAGES else None
        d["hooks_in"] = [{k: s[k] for k in ("frm", "func", "line", "attr", "via", "guards")}
                         for s in hooks_in.get(n, [])]
        d["hooks_in_count"] = len(d["hooks_in"])
    for d in mods.values():
        d.pop("_strings", None)
    unassigned = sorted(n for n, d in mods.items() if not d["page"])
    no_tests = sorted(n for n, d in mods.items() if not d["tests"])
    no_own = sorted(n for n, d in mods.items() if not d["own_tests"])
    n_sw = sum(len(d["switches"]) + len(d["flags"]) for d in mods.values())
    n_hooks = sum(d["hooks_in_count"] for d in mods.values())

    data = {"root": root, "generated": time.strftime("%Y-%m-%d %H:%M:%S"), "git_head": git_head(root),
            "modules": mods, "tick_order": order,
            "step_zones": {"first_siege_if": zones[0], "city": zones[1]},
            "coverage": coverage, "gaps": gaps, "owner_kinds": OWNER_KINDS, "kind_note": KIND_NOTE,
            "shared": {"st": st_tab, "tac": tac_tab, "plain_keys_excluded": plain_seen},
            "traits": traits, "unsure": unsure,
            "problems": {"unassigned": unassigned, "no_tests": no_tests, "no_own_test": no_own,
                         "unreferenced_switches": unref,
                         "missing_imports": missing_imports, "areas": area_warn, "other": sorted(problems)},
            "counts": {"modules": len(mods), "switches": n_sw, "hook_sites": n_hooks, "unassigned": len(unassigned)}}
    write_all(data, out)
    return data


# ---------------------------------------------------------------- writing

def pkg_cell(p):
    return ", ".join(p[:2]) + (" +%d" % (len(p) - 2) if len(p) > 2 else "")


def sw_cell(d, mod):
    m = d.get("main_switch")
    if not m:
        return ("%d own _ON" % len(d["switches"])) if d["switches"] else "-"
    pre = "" if m["module"] == mod else sm(m["module"]) + "."
    more = len(d["switches"]) - (1 if m["module"] == mod else 0)
    return "%s%s=%s%s" % (pre, m["name"], m["value"], (" +%d" % more) if more > 0 else "")


def runs_cell(d, nv=2):
    z = [k for k in d["runs_in"] if not k.startswith("via ")]
    v = [k[4:] for k in d["runs_in"] if k.startswith("via ")]
    if v:
        z.append("via " + ",".join(v[:nv]) + (" +%d" % (len(v) - nv) if len(v) > nv else ""))
    return ",".join(z) or "-"


def tests_cell(d, n=3):
    t = d["own_tests"]
    if t:
        return ",".join(t[:n]) + (" +%d" % (len(t) - n) if len(t) > n else "")
    return ("%d imp" % len(d["tests"])) if d["tests"] else "none"


def sm(n):
    return n[5:] if n.startswith("twai_") else n


def names(ms, n=None):
    ms = [sm(x) for x in ms]
    if n is not None and len(ms) > n:
        return ", ".join(ms[:n]) + " +%d" % (len(ms) - n)
    return ", ".join(ms)


def coverage_lines(data):
    L = ["## Battle kind coverage",
         "Owner kinds (2026-11-20, attack and defence each). Own path: runs in field or city. Kind checks: "
         "compares with the kind string (siege = city). Mentions: words in the source.",
         data["kind_note"]]
    for k in data["owner_kinds"]:
        c = data["coverage"][k]
        own = ("own path %d modules" % len(c["own_path"])) if c["own_path"] else "no own path"
        chk = ("kind checks: %d sites in %d modules: %s" % (len(c["check_sites"]), len(c["check_modules"]),
                                                           names(c["check_modules"]))) if c["check_sites"] \
            else "no kind checks"
        L.append("- %s: %s; %s" % (k, own, chk))
        if c["mentions"]:
            L.append("  - mentions (%s): %s" % (k, names(c["mentions"])))
    L.append("- gaps (no own code path): %s" % (", ".join(data["gaps"]) or "none"))
    return L


def write_karte(data, compact=False, tight=False):
    """compact: fewer names per cell, used only when the normal text is over KARTE_MAX.
    tight: second stage, also drops the log column; used only when the compact text is still over KARTE_MAX."""
    L = []
    L.append("# TWAI code map (KARTE)")
    L.append("")
    L.append("Generated by make_karte.py on %s, git %s. Do not edit by hand: regenerate. Line numbers move, names "
             "are stable." % (data["generated"], data["git_head"]))
    L.append("Module names without the prefix twai_. Details per page in <page>.md, coupling in shared.md, "
             "all data in karte.json.")
    L.append("")
    L.append("## Tick order")
    L.append("Zones in Tactician.step: all (before the siege If), city (siege If bodies), field (after). "
             "[X_ON] = guarding switch.")
    for key, entries in data["tick_order"].items():
        L.append("")
        L.append("### %s" % key.split(".", 1)[1])
        for e in entries:
            z = e.get("zone", "")
            g = (" [%s]" % ",".join(e["guards"])) if e["guards"] else ""
            m = " (%s)" % sm(e["module"]) if e["module"] else ""
            L.append("- %sL%d %s%s%s" % ((z + " ") if z else "", e["line"], e["call"], m, g))
    L.append("")
    L.append("## Modules")
    if tight:
        L.append("runs in: zones of direct hook sites, see the page files. tests: own files, else n imp.")
    else:
        L.append("runs in: zones of direct hook sites (all/field/city of Tactician.step, city also siege_finish and "
                 "twai_siege, tac other Tactician method, exec Executor, cmd Commander, via caller module). "
                 "+n: more own *_ON. tests: own test files, else n imp.")
    L.append("")
    if tight:
        L.append("| module | pkg | page | switch=value | runs in | tests |")
        L.append("|---|---|---|---|---|---|")
    else:
        L.append("| module | pkg | page | switch=value | runs in | log | tests |")
        L.append("|---|---|---|---|---|---|---|")
    mods = data["modules"]
    order = sorted(mods, key=lambda n: (PAGES.index(mods[n]["page"]) if mods[n]["page"] else 99, n))
    for n in order:
        d = mods[n]
        head = "| %s | %s | %s | %s | %s |" % (
            sm(n), pkg_cell(d["packages"]) or "-", (d["page"] or "?").replace("battle_", "b_").replace("area_", "a_"),
            sw_cell(d, n), runs_cell(d, 1 if compact else 2))
        if tight:
            L.append("%s %s |" % (head, tests_cell(d, 1)))
        else:
            L.append("%s %s | %s |" % (head, ",".join(d["logs"][:2]) or "-", tests_cell(d)))
    L.append("")
    L += coverage_lines(data)
    L.append("")
    L.append("## Unit traits")
    t = data["traits"]
    if not t:
        L.append("No unit json: section skipped.")
    else:
        L.append("From %s (%d units). trait (units): modules." % (t["file"], t["units"]))
        used = sorted([(k, v) for k, v in t["vocab"].items() if v["modules"]], key=lambda kv: (-kv[1]["units"], kv[0]))
        for k, v in used:
            if v["modules"] != ["twai_tactics"]:
                L.append("- %s (%d): %s" % (k, v["units"], names(v["modules"], 1 if tight else (2 if compact else 4))))
        only = ["%s (%d)" % (k, v["units"]) for k, v in used if v["modules"] == ["twai_tactics"]]
        if only:
            L.append("- used only in tactics: %s" % ", ".join(only))
        un = [(k, v) for k, v in t["vocab"].items() if not v["modules"]]
        un.sort(key=lambda kv: (-kv[1]["units"], kv[0]))
        top = 5 if tight else 25
        L.append("- unused (top %d of %d): %s" % (top, len(un), ", ".join(
            "%s (%d%s)" % (k, v["units"], ", internal key" if v["internal"] else "") for k, v in un[:top])))
    L.append("")
    L.append("## Problems")
    p = data["problems"]
    L.append("- unassigned: %s" % (names(p["unassigned"]) or "none"))
    L.append("- no own test: %s" % (names(p["no_own_test"]) or "none"))
    L.append("- *_ON never referenced: %s" % (names(p["unreferenced_switches"]) or "none"))
    L.append("- imports of missing modules: %s" % ("; ".join(p["missing_imports"]) or "none"))
    for w in p["areas"] + p["other"]:
        L.append("- %s" % w)
    return "\n".join(L) + "\n"


def kind_block(data, kind):
    c = data["coverage"][kind]
    L = ["## Kind %s" % kind, data["kind_note"],
         "- own code path: %s" % (names(c["own_path"]) or "none")]
    by = defaultdict(list)
    for x in c["check_sites"]:
        by[x["module"]].append("%s L%d" % (x["func"], x["line"]))
    if by:
        L.append("- kind check sites (%d in %d modules):" % (len(c["check_sites"]), len(by)))
        for m in sorted(by):
            L.append("  - %s: %s" % (sm(m), ", ".join(by[m])))
    else:
        L.append("- kind check sites: none")
    L.append("- mentions: %s" % (names(c["mentions"]) or "none"))
    L.append("")
    return L


def write_page(data, page):
    mods = data["modules"]
    L = ["# Page %s" % page, "", "Generated by make_karte.py on %s. Do not edit by hand." % data["generated"], ""]
    mine = sorted(m for m in mods if mods[m]["page"] == page)
    if not mine:
        L += ["No module is assigned to this page.", ""]
    for kind in PAGE_KINDS.get(page, []):
        L += kind_block(data, kind)
    for n in mine:
        d = mods[n]
        L.append("## %s" % n)
        L.append("%s (%d lines, %.1f KB)" % (d["doc"] or "no docstring", d["lines"], d["kb"]))
        L.append("- packages: %s" % (", ".join(d["packages"]) or "none"))
        sw = ["%s=%s" % kv for kv in sorted(d["switches"].items())]
        fl = ["%s=%s" % kv for kv in sorted(d["flags"].items())]
        L.append("- switches: %s%s" % (", ".join(sw) or "none", ("; flags: " + ", ".join(fl)) if fl else ""))
        if d["main_switch"]:
            m = d["main_switch"]
            L.append("- main switch: %s.%s=%s (by %s)" % (sm(m["module"]), m["name"], m["value"], m["rule"]))
        if d["guarded_by"]:
            L.append("- guarded by: %s" % ", ".join(sm(g) for g in d["guarded_by"]))
        L.append("- runs in: %s%s" % (", ".join(d["runs_in"]) or "no hook site",
                                       ("; mentions: " + ", ".join(d["hints"])) if d["hints"] else ""))
        by = defaultdict(list)
        for s in d["hooks_in"]:
            by[(s["frm"], s["func"])].append("%s L%d" % (s["attr"], s["line"]))
        if by:
            L.append("- hooks into it (%d):" % d["hooks_in_count"])
            for (frm, fn), items in sorted(by.items()):
                L.append("  - %s %s: %s" % (sm(frm), fn, ", ".join(items)))
        else:
            L.append("- hooks into it: none")
        imp = ["%s as %s" % (sm(m), "/".join(a)) for m, a in d["imports"].items()]
        L.append("- imports: %s" % (", ".join(imp) or "none"))
        if d["soft_links"]:
            L.append("- soft links: %s" % ", ".join(sm(x) for x in d["soft_links"]))
        for lab, key in (("st writes", "st_writes"), ("st reads", "st_reads"), ("tac writes", "tac_writes"),
                         ("tac reads", "tac_reads")):
            if d[key]:
                L.append("- %s: %s" % (lab, ", ".join(d[key])))
        if d["logs"]:
            L.append("- log words: %s" % ", ".join(d["logs"]))
        if d["traits"]:
            L.append("- unit traits: %s" % ", ".join(d["traits"]))
        L.append("- own tests: %s; importing tests: %s" % (", ".join(d["own_tests"]) or "none",
                                                           ", ".join(d["tests"]) or "none"))
        if d["nachtraege"]:
            L.append("- nachtraege: %s" % ", ".join(d["nachtraege"]))
        L.append("")
    return "\n".join(L)


def write_shared(data):
    s = data["shared"]
    L = ["# Shared values", "", "Generated by make_karte.py on %s. Do not edit by hand." % data["generated"], "",
         "Plain parse_state keys left out: %s." % ", ".join(s["plain_keys_excluded"]),
         "st: subscript store, setdefault, pop and a change of the value (st[\"k\"].add(), st[\"k\"][x] = ...) "
         "write; load, get, `in` and pop read. tac (also self.tac): attribute store, setattr, __dict__ store and "
         "setdefault write; load, getattr, hasattr, __dict__ get and load read. In twai_tactics the Tactician's "
         "self.x counts for attributes another module also uses; Tactician methods are left out.",
         "", "## st keys", "", "| key | written by | read by |", "|---|---|---|"]
    for k, v in s["st"].items():
        L.append("| %s | %s | %s |" % (k, ", ".join(sm(x) for x in v["written_by"]) or "-",
                                       ", ".join(sm(x) for x in v["read_by"]) or "-"))
    L += ["", "## tac attributes", "", "| attribute | written by | read by |", "|---|---|---|"]
    for k, v in s["tac"].items():
        L.append("| %s | %s | %s |" % (k, ", ".join(sm(x) for x in v["written_by"]),
                                       ", ".join(sm(x) for x in v["read_by"])))
    return "\n".join(L) + "\n"


def write_all(data, out):
    os.makedirs(out, exist_ok=True)
    karte = write_karte(data)
    if len(karte.encode("utf-8")) > KARTE_MAX:
        karte = write_karte(data, compact=True)
    if len(karte.encode("utf-8")) > KARTE_MAX:
        karte = write_karte(data, compact=True, tight=True)
    files = {"KARTE.md": karte, "shared.md": write_shared(data)}
    for page in PAGES:
        files[page + ".md"] = write_page(data, page)
    files["karte.json"] = json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    for f, txt in files.items():
        with open(os.path.join(out, f), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(txt)
    data["karte_bytes"] = len(files["KARTE.md"].encode("utf-8"))


def main(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description="Generate the TWAI code map.")
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(here)))
    ap.add_argument("--out", default=None)
    ap.add_argument("--units", default=None)
    a = ap.parse_args(argv)
    out = a.out or os.path.join(a.root, "twai_dev", "docs", "karte", "gen")
    d = build(a.root, out, a.units)
    c = d["counts"]
    print("KARTE: %d modules, %d switches, %d hook sites, %d unassigned, written to %s" % (
        c["modules"], c["switches"], c["hook_sites"], c["unassigned"], os.path.abspath(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
