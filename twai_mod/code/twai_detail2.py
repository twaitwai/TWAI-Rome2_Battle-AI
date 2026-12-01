"""twai_detail2.py - DD1 helpers for twai_detail.py (same switch twai_detail.DETAIL_ON, no hook of its own).

Geometry, the enemy clustering, Claude's first group (PT1 task targets and directive targets), the anchor units
of the own army (no lone riders) and the closing history of the far group (fix 18.11., coordinator round 1).
"""
import math


def _T():
    import sys
    return sys.modules.get("twai_tactics") or __import__("twai_tactics")


def _p(u):
    return (u["x"], u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _c(units):
    units = list(units) or [{"x": 0.0, "z": 0.0}]
    return (sum(u["x"] for u in units) / len(units), sum(u["z"] for u in units) / len(units))


def _toward(a, b, k):
    d = max(1e-6, _d(a, b))
    return (a[0] + (b[0] - a[0]) * k / d, a[1] + (b[1] - a[1]) * k / d)


def _r(p):
    return [round(p[0], 1), round(p[1], 1)]


def clusters(foes, gap):
    """Single linkage: lists of units, a unit farther than gap from every unit of a list starts a new list."""
    out = []
    for u in foes:
        hit = [c for c in out if any(_d(_p(u), _p(x)) <= gap for x in c)]
        out = [c for c in out if c not in hit] + [[u] + [x for c in hit for x in c]]
    return out


def _armies(ids):
    return "/".join(sorted({i.split(".")[0] for i in ids}))


def _names(units):
    return ", ".join(sorted((u["id"] for u in units), key=lambda i: (len(i), i)))


def claude_targets(tac):
    """Targets of Claude's open PT1 tasks and of his valid directives (tac.directives: id -> (d, until, t0))."""
    import twai_plantask as PT
    out = [PT.current(t) for t in PT.state(tac)["tasks"].values() if t.get("status") != "done"]
    now = getattr(tac, "tick", None)
    for v in (getattr(tac, "directives", None) or {}).values():
        d, until = (v[0], v[1]) if isinstance(v, (tuple, list)) else (v, None)
        if isinstance(d, dict) and d.get("target") and (until is None or now is None or until >= now):
            out.append(d["target"])
    return out


def first(tac, real, oc):
    """Near group: the one most of Claude's targets point at (whatever the distance), else the nearest one."""
    cur = claude_targets(tac)
    hits = [sum(1 for u in c if u["id"] in cur) for c in real]
    if max(hits) > 0:
        return max(range(len(real)), key=lambda i: (hits[i], -_d(_c(real[i]), oc))), "Claude's plan targets it"
    return min(range(len(real)), key=lambda i: _d(_c(real[i]), oc)), "nearest to the own army"


def anchors(tac, own, skip):
    """Own units the far group's distance is measured to: foot, not the delay or hold units (no lone rider on a
    wing); all of them when there is no such foot."""
    T = _T()
    rest = [u for u in own if u["id"] not in skip] or own
    foot = [u for u in rest if u.get("kind") != "cav" and not T.is_cav(tac.db.role_of(u))]
    return foot or rest


def closing(s, now, dist, span, gain):
    """True when dist (far group to the own army) dropped by gain over the last span s; keeps s["hist"] and
    s["closed_t"] (tick of the last closing)."""
    old = [d for t, d in s["hist"] if now - span <= t < now]
    yes = bool(old) and old[0] - dist >= gain
    s["hist"] = [(t, d) for t, d in s["hist"] if t >= now - span] + [(now, dist)]
    if yes:
        s["closed_t"] = now
    return yes


def stalled(s, now, t0, span):
    """True when the far group has not closed in for span s (since t0 when it never did)."""
    last = s.get("closed_t")
    return now - (t0 if last is None else last) >= span
