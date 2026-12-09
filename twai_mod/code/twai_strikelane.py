"""twai_strikelane.py - GS1: the general's strike never runs through own units (owner 23.11., switch GS1_ON).

Owner (owner 23.11.): the general's last strike must not run through own units. Session 20261122_231325 battle 2:
SU1 sent the general on a rear strike on E1.2 (GL1217) while E1.2 was already in melee with A1.2, A1.7 and A1.10;
FR1 led him round to (127, 2) and the final leg ran straight over A1.8 (82, -8) and A1.10 (73, -7) into the scrum.

Rules here:
1. Sides rear, left and right of the target (left and right GS1_SIDE_DEG off its facing, owner D1: more than 90).
   A side is free when no own unit stands within GS1_EDGE_M of the target edge in a +-GS1_SECTOR_DEG sector and its
   approach lane (GS1_RUNUP_M from the run-up point to the edge, general width + GS1_LANE_PAD_M wide) is clear of
   own units. The shortest free side (route from the general, round the target when the straight way crosses it)
   is taken; a side is kept unless another free one is GS1_SWITCH_M shorter.
2. No strike when the target is surrounded (GS1_SURROUND_N own units on it) or no side is free.
3. Re-checked every tick. The general rides to the run-up point (move, PA1 goes round own blocks), then straight in.
   An own unit in the lane within GS1_ABORT_M ahead of him: he holds GS1_HOLD_M off it for GS1_HOLD_S, then the
   sides are judged again. In contact with the target he stays (GS1 never pulls him out).
Hooks: twai_support.Support.general (SU1 strike: start check, group shape), twai_genstrike (H5: candidates, running
strike, group), twai_flankround.order (FR1 final leg of the general on pikes and phalanx: lane within GS1_ABORT_M).
Log "GS1: A1.1 strikes E1.2 from the left (rear blocked by A1.8)". State tac._gs1. Never raises (old behaviour).
"""
import math

GS1_ON = True             # GS1 switch (owner 23.11.); False = SU1, H5 and FR1 exactly as before
GS1_EDGE_M = 12.0         # a side is taken when an own unit stands this close to the target edge ...
GS1_SECTOR_DEG = 45.0     # ... within this angle of the side direction
GS1_LANE_PAD_M = 10.0     # lane width = the general's width + this
GS1_RUNUP_M = 40.0        # run-up point this far out from the edge; the side lane runs from there to the edge
GS1_ABORT_M = 40.0        # strike: an own unit in the lane this close ahead of the general: abort ...
GS1_HOLD_M = 30.0         # ... and hold this far off it ...
GS1_HOLD_S = 5            # ... for this long, then the sides are judged again
GS1_SURROUND_N = 3        # this many own units on the target: surrounded, no strike
GS1_ON_M = 25.0           # an own unit is on the target within this (or its half width + GS1_EDGE_M)
GS1_SIDE_DEG = 105.0      # left and right run-up directions this far off the target's facing
GS1_HALF_DEPTH_M = 10.0   # half depth of the target (the state has no depth)
GS1_OWN_R_M = 8.0         # an own unit blocks the lane within the lane half width plus this
GS1_REACHED_M = 15.0      # run-up point reached: the strike runs
GS1_SWITCH_M = 30.0       # the side changes only when another free side is this much shorter
GS1_ROUND_M = 40.0        # the way round the target: circle of its half width plus this
GS1_SAY_S = 10            # the same line again after this long at the earliest
SIDES = (("rear", 180.0), ("left", -GS1_SIDE_DEG), ("right", GS1_SIDE_DEG))
_SAID = {}                # executor side (FR1 leg): (unit, target, what) -> tick


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _dd(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _ang(v):
    return math.degrees(math.atan2(v[0], v[1]))


def _vec(deg):
    r = math.radians(deg)
    return (math.sin(r), math.cos(r))


def _off(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


def _half(u):
    try:
        import twai_patharound as PA
        return PA.half_width(u)
    except Exception:  # noqa
        return 20.0


def _alive(a):
    return a.get("men", 0) > 0


def _on(a, t):
    """a stands on t: centre within GS1_ON_M, or within t's half width plus GS1_EDGE_M (the end of a wide unit)."""
    return _dd(_p(a), _p(t)) <= max(GS1_ON_M, _half(t) + GS1_EDGE_M)


def _mem(tac):
    return tac.__dict__.setdefault("_gs1", {"jobs": {}, "said": {}, "ctx": {}, "broken": False})


def prefer_side(tac, gid, tid, side):
    """H5 fix 09.12.: the strike of gid on tid rides this side while it is free (not the shortest free one)."""
    _mem(tac).setdefault("pref", {})[gid] = (tid, side)


def _say(tac, key, text):
    now = getattr(tac, "tick", 0) or 0
    said = _mem(tac)["said"]
    if now - said.get(key, -1e9) >= GS1_SAY_S:
        said[key] = now
        tac.log(text)


def _broken(tac, ex):
    m = _mem(tac)
    if not m["broken"]:
        m["broken"] = True
        try:
            tac.log("GS1 error: %s: %s (old strike rules)" % (type(ex).__name__, ex))
        except Exception:  # noqa
            pass


def _facing(t, g, own):
    """Facing bearing (deg) of t: its bearing, else towards the own units on it, else towards the general."""
    if t.get("bearing") is not None:
        return float(t["bearing"])
    on = [a for a in own if _on(a, t)]
    ref = (sum(a["x"] for a in on) / len(on), sum(a["z"] for a in on) / len(on)) if on else _p(g)
    return _ang((ref[0] - t["x"], ref[1] - t["z"]))


def _lane_blocker(p, e, others, half, upto=None, lo=-GS1_OWN_R_M):
    """Nearest own unit (along the lane) in the lane from p to e (half width half), only up to `upto` m along."""
    L = _dd(p, e)
    if L < 1e-6:
        return None
    v = ((e[0] - p[0]) / L, (e[1] - p[1]) / L)
    top = L if upto is None else min(L, upto)
    best = None
    for a in others:
        q = (a["x"] - p[0], a["z"] - p[1])
        s, l = q[0] * v[0] + q[1] * v[1], abs(q[0] * v[1] - q[1] * v[0])
        if lo <= s <= top and l < half + GS1_OWN_R_M and (best is None or s < best[0]):
            best = (s, a)
    return best[1] if best else None


def _seg_dist(c, a, b):
    ab = (b[0] - a[0], b[1] - a[1])
    n = ab[0] ** 2 + ab[1] ** 2
    k = 0.0 if n < 1e-9 else max(0.0, min(1.0, ((c[0] - a[0]) * ab[0] + (c[1] - a[1]) * ab[1]) / n))
    return _dd(c, (a[0] + k * ab[0], a[1] + k * ab[1]))


def _route(g, c, run, hw):
    """(length, waypoint or None) from the general to the run-up point, round the target circle when needed."""
    gp = _p(g)
    if _seg_dist(c, gp, run) >= hw + GS1_EDGE_M:
        return _dd(gp, run), None
    rad = hw + GS1_ROUND_M
    a0, a1 = _ang((gp[0] - c[0], gp[1] - c[1])), _ang((run[0] - c[0], run[1] - c[1]))
    dphi = (a1 - a0 + 180.0) % 360.0 - 180.0
    length = abs(_dd(gp, c) - rad) + math.radians(abs(dphi)) * rad + abs(_dd(run, c) - rad)
    step = max(-45.0, min(45.0, dphi))
    v = _vec(a0 + step)
    return length, (c[0] + v[0] * rad, c[1] + v[1] * rad)


def evaluate(tac, g, t, own):
    """{"on": [ids on t], "sides": {name: {...}}}: free flag, blocker, route length, edge, run-up point, waypoint."""
    others = [a for a in own if a["id"] != g["id"] and _alive(a)]
    on = [a["id"] for a in others if _on(a, t)]
    c, f, hw = _p(t), _facing(t, g, own), _half(t)
    half = _half(g) + GS1_LANE_PAD_M / 2.0
    sides = {}
    for name, off in SIDES:
        deg = f + off
        v = _vec(deg)
        ext = abs(math.cos(math.radians(off))) * GS1_HALF_DEPTH_M + abs(math.sin(math.radians(off))) * hw
        edge = (c[0] + v[0] * ext, c[1] + v[1] * ext)
        run = (edge[0] + v[0] * GS1_RUNUP_M, edge[1] + v[1] * GS1_RUNUP_M)
        by = None
        for a in others:
            q = (a["x"] - c[0], a["z"] - c[1])
            if math.hypot(*q) > 1e-6 and _off(_ang(q), deg) <= GS1_SECTOR_DEG \
                    and q[0] * v[0] + q[1] * v[1] - ext <= GS1_EDGE_M:
                by = a
                break
        by = by or _lane_blocker(run, edge, others, half)
        length, way = _route(g, c, run, hw)
        sides[name] = {"free": by is None, "by": by["id"] if by else None, "len": length, "edge": edge,
                       "run": run, "way": way, "dir": v, "ext": ext}
    return {"on": on, "sides": sides}


def _refuse(ev):
    """None or the reason why there is no strike."""
    if len(ev["on"]) >= GS1_SURROUND_N:
        return "surrounded (%s on it)" % ", ".join(sorted(ev["on"]))
    if not any(s["free"] for s in ev["sides"].values()):
        return "no free side (%s)" % _blocked(ev)
    return None


def _blocked(ev, skip=None):
    return ", ".join("%s blocked by %s" % (n, s["by"]) for n, _o in SIDES for s in (ev["sides"][n],)
                     if not s["free"] and n != skip)


def ok(tac, g, t, own):
    """Start and running check (H5, SU1): True when a strike on t may run (a free side, not surrounded)."""
    try:
        mem = _mem(tac)
        mem["ctx"] = {"tick": getattr(tac, "tick", None), "g": g, "own": own,
                      "t": dict(mem["ctx"].get("t") or {}, **{t["id"]: t})
                      if mem["ctx"].get("tick") == getattr(tac, "tick", None) else {t["id"]: t}}
        if g is None or t is None or _on(g, t):
            return True                       # in contact he stays: GS1 never pulls him out
        ev = evaluate(tac, g, t, own)
        j = mem["jobs"].get(g["id"])
        if j is not None and j["tid"] == t["id"] and (_held(j, tac) or (j.get("hold") is None
                                                                       and _abort(tac, j, g, t, ev, own))):
            return True                       # he holds off an own unit in his lane: shape() gives the hold
        why = _refuse(ev)
        if why:
            _say(tac, ("no", g["id"], t["id"], why[:4]), "GS1: %s no strike on %s: %s" % (g["id"], t["id"], why))
            mem["jobs"].pop(g["id"], None)
            return False
        return True
    except Exception as ex:  # noqa
        _broken(tac, ex)
        return True


def _held(j, tac, now=None):
    now = getattr(tac, "tick", 0) if now is None else now
    return j.get("hold") is not None and now < j["hold"][0]


def _abort(tac, j, g, t, ev, own, now=None):
    """Strike phase: an own unit in the lane within GS1_ABORT_M ahead of him: hold GS1_HOLD_M off it (True)."""
    if j.get("phase") != "strike" or not j.get("side"):
        return False
    s, gp = ev["sides"][j["side"]], _p(g)
    others = [a for a in own if a["id"] != g["id"] and _alive(a)]
    b = _lane_blocker(gp, s["edge"], others, _half(g) + GS1_LANE_PAD_M / 2.0, GS1_ABORT_M, 0.0)
    if b is None:
        return False
    now = getattr(tac, "tick", 0) if now is None else now
    bp = _p(b)
    d = _dd(gp, bp)
    p = gp if d >= GS1_HOLD_M or d < 1e-6 else (bp[0] + (gp[0] - bp[0]) / d * GS1_HOLD_M,
                                                 bp[1] + (gp[1] - bp[1]) / d * GS1_HOLD_M)
    j["hold"] = (now + GS1_HOLD_S, p)
    _say(tac, ("hold", g["id"], t["id"], b["id"]), "GS1: %s holds %d m off %s: %s in the lane to %s" % (
        g["id"], GS1_HOLD_M, b["id"], b["id"], t["id"]))
    tac.notes[g["id"]] = "General: GS1 holds, %s in the lane to %s" % (b["id"], t["id"])
    return True


def _hold_group(grp, gid, p, t):
    return {"name": grp.get("name") or "General", "units": [gid], "task": "move", "to": [p[0], p[1]],
            "shape": "free", "positions": [{"unit": gid, "x": p[0], "z": p[1]}], "run": True,
            "face": [t["x"], t["z"]]}


def shape(tac, st, g, t, own, grp):
    """The general's strike group this tick: move to the run-up point, straight attack, hold off, or None (no strike)."""
    try:
        if g is None or t is None or grp is None:
            return grp
        return _shape(tac, st, g, t, own, grp)
    except Exception as ex:  # noqa
        _broken(tac, ex)
        return grp


def _shape(tac, st, g, t, own, grp):
    gid, tid = g["id"], t["id"]
    now = (st or {}).get("tick", getattr(tac, "tick", 0)) or 0
    jobs = _mem(tac)["jobs"]
    if _on(g, t):
        return grp
    ev = evaluate(tac, g, t, own)
    j = jobs.get(gid)
    if j is not None and j["tid"] == tid:
        if j["hold"] is not None and not _held(j, tac, now):
            j.update(hold=None, side=None, phase="approach")   # the hold is over: the sides are judged again
        elif _held(j, tac, now) or _abort(tac, j, g, t, ev, own, now):
            return _hold_group(grp, gid, j["hold"][1], t)
    why = _refuse(ev)
    if why:
        _say(tac, ("no", gid, tid, why[:4]), "GS1: %s no strike on %s: %s" % (gid, tid, why))
        jobs.pop(gid, None)
        return None
    if j is None or j["tid"] != tid:
        j = jobs[gid] = {"tid": tid, "side": None, "phase": "approach", "hold": None}
    free = sorted((s["len"], n) for n, s in ev["sides"].items() if s["free"])
    side = j["side"]
    pref = _mem(tac).get("pref", {}).get(gid)
    want = pref[1] if pref and pref[0] == tid and ev["sides"][pref[1]]["free"] else None
    if want:
        keep = side == want
        side = want
    else:
        keep = not (side is None or not ev["sides"][side]["free"]
                    or free[0][0] < ev["sides"][side]["len"] - GS1_SWITCH_M)
    if not keep:
        side = side if want else free[0][1]
        if side != j["side"]:
            b = _blocked(ev)
            _say(tac, ("side", gid, tid, side), "GS1: %s strikes %s from the %s (%s)" % (
                gid, tid, side, b or "shortest free side"))
            j.update(side=side, phase="approach")
    s = ev["sides"][side]
    gp = _p(g)
    q = (gp[0] - s["edge"][0], gp[1] - s["edge"][1])
    along, lat = q[0] * s["dir"][0] + q[1] * s["dir"][1], abs(q[0] * s["dir"][1] - q[1] * s["dir"][0])
    if j["phase"] != "strike" and (_dd(gp, s["run"]) <= GS1_REACHED_M
                                   or (0.0 <= along <= GS1_RUNUP_M + GS1_REACHED_M and lat <= _half(g) + 5.0)):
        j["phase"] = "strike"
    if j["phase"] == "strike":
        if _abort(tac, j, g, t, ev, own, now):
            return _hold_group(grp, gid, j["hold"][1], t)
        out = {k: v for k, v in grp.items() if k != "attack_from"}
        out.update(cycle=False, run=True)
        tac.notes[gid] = "General: GS1 strike on %s from the %s" % (tid, side)
        return out
    p = s["way"] or s["run"]
    tac.notes[gid] = "General: GS1 rides to the %s of %s" % (side, tid)
    return _hold_group(grp, gid, p, t)


def shape_in(tac, grp):
    """H5 group hook (in place): shape with the context of this tick's ok() call; nothing without it."""
    try:
        ctx = _mem(tac)["ctx"]
        if ctx.get("tick") != getattr(tac, "tick", None):
            return grp
        t = (ctx.get("t") or {}).get(grp.get("target"))
        new = shape(tac, None, ctx.get("g"), t, ctx.get("own") or [], grp)
        if new is not None and new is not grp:
            grp.clear()
            grp.update(new)
        return grp
    except Exception as ex:  # noqa
        _broken(tac, ex)
        return grp


def fr1_leg(u, t, st, gait, contact):
    """FR1 final leg (executor): the general holds GS1_HOLD_M off an own unit in his lane within GS1_ABORT_M.
    None = the leg may run (old behaviour)."""
    try:
        if not GS1_ON or contact or not u.get("general") or t is None:
            return None
        own = [a for a in (st or {}).get("units") or () if a.get("side") == u.get("side") and a["id"] != u["id"]
               and _alive(a) and a.get("kind") != "ship"]
        up, tp = _p(u), _p(t)
        d = _dd(up, tp)
        b = _lane_blocker(up, tp, own, _half(u) + GS1_LANE_PAD_M / 2.0, min(GS1_ABORT_M, d - GS1_HALF_DEPTH_M), 0.0)
        if b is None:
            return None
        bp = _p(b)
        db = _dd(up, bp)
        key = (u["id"], t["id"], b["id"])
        now = (st or {}).get("tick") or 0
        if now - _SAID.get(key, -1e9) >= GS1_SAY_S:
            _SAID[key] = now
            import twai_flankround as FR
            FR._say("GS1: %s holds %d m off %s: %s in the lane to %s (FR1 last leg)" % (
                u["id"], GS1_HOLD_M, b["id"], b["id"], t["id"]))
        face = _ang((tp[0] - up[0], tp[1] - up[1])) % 360.0
        if db >= GS1_HOLD_M or db < 1e-6:
            return ("halt", up[0], up[1], face)
        p = (bp[0] + (up[0] - bp[0]) / db * GS1_HOLD_M, bp[1] + (up[1] - bp[1]) / db * GS1_HOLD_M)
        return ("move", p[0], p[1], gait, face)
    except Exception:  # noqa
        return None
