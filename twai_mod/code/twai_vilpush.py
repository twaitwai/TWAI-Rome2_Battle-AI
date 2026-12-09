"""twai_vilpush.py - VIL4a fix (owner 09.12.): the village attack pushes in as one army: own column points, the whole
attack as ALN1c's team, the gap approach at the battle start, a relieved phalanx leaves in a village.

Game test 20261209_103058 (roman_minor_city_c, the AI attacks, evaluation 09.12.):
  A. stacking: VIL1 gave every unit of a gap group the SAME point ("through" -> the gap's inner point, "to the centre"
     -> the plaza; VIL4a free single points, never spread); ALN1c then clamped them to one grid spot.
  B. standstill: ALN1c measured the gap group alone (5 foot vs the 5 defenders at the plaza: 1.38 to 1.46 under
     ALN1_VALUE 1.5) while riders, the general, elephants and missiles stood behind (army ratio 2.7).
  C. late start: VIL1 acted only once an enemy was seen or remembered, the army marched as a field line for 200 s
     although the map pick was sure, and the go fired on the 60 s timeout.
Fixes (switches in twai_village unless named, default on, off = the old behaviour):
  1. VIL4a fix (VIL4A_COL_ON): every gap attack unit that walks through or to the centre gets its OWN point: a column
     along the street way from the plaza back through the gap (twai_vilattr._column: STR.path + RT.knots), slot 0 at the
     plaza, VIL1_STAGE_STEP_M apart, never two units within VIL4D_Q_MIN_M (10 m) of each other over all gaps (the next
     slot moves on along its own column). Ranks in plan order, units the attrition queue or the street walk took this
     tick left out (twai_vilattr keeps its queue). A unit at its own point counts as through; a point outside the gap
     gets no gap waypoint (the VIL4a nowp latch).
  2. VIL4g fix (VIL4G_TEAM_ON): ALN1c's team for a VIL1 attack unit = every own unit committed to the village attack
     (all VIL1 groups of this tick: every gap's foot, the street walk, the riders, the general, the VIL4b missiles; plus
     own elephants), measured by ALN1's value (twai_gangpower stats ratios); FORT1 and the field keep the old team.
     Fix 09.12. (proxy: a 2-unit gap group counted the other group across the village and went in alone): an own unit
     outside the gap group team counts only when it joins the fight in time: within ALN1_R_M of the fight (ALN1c's own
     reach), or its street walk there (twai_phaloff.street_m over the village net, PH5b, less GRP1's reach: missile range or GRP1_SIDE_M) at its
     speed_run arrives no
     later than its gap group's arrival (the last unit) plus GRP1_PATH_TOL_S (GRP1's path-joiner margin).
  3. VIL1 fix (VIL1_EARLY_ON): with a sure village map (VIL1b "sure") and no enemy known yet the gap approach starts
     at the battle start (stage at the gaps' outer points); the go clock starts only once a gap unit is near its stage
     point; the first sighting before the go makes the gap plan anew. The VIL4d withdraw may be taken at the plan.
  4. NRP1 fix (NRP1_VIL_ON, here): the VIL4d attrition hand-over (it passed NR1 relievers()) lets a phalanx in
     the NR1d hold leave in a village too; only that relief (the unit walking back to the queue end).
State only in the VIL1 state dict (keys vcol, early). Never raises into the caller (an error: the old points/team)."""
import math
import sys

VILP_LOG = "VIL4a: "
NRP1_VIL_ON = True   # NRP1 fix 09.12.: a relieved phalanx leaves the NR1d hold in a village too (VIL4d hand-over only)


def _m(name):
    return sys.modules.get(name) or __import__(name)


def _v():
    return _m("twai_village")


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ---------------------------------------------------------------- 1. own column points (VIL4a fix)

def _line(tac, s, m, g):
    """The column line of gap g (cached per map and gap): plaza -> street knots -> inner -> gap -> 600 m out."""
    c = s.setdefault("vcol", {})
    k = (id(m), g["name"])
    if k not in c:
        pts = _m("twai_vilattr")._column(tac, m, g, tuple(m.plaza))
        c[k] = (pts, _along(pts, g["pt"]))
    return c[k]


def _along(pts, p):
    """Metres along the polyline pts to the point on it nearest p (0 at pts[0])."""
    best, run = (1e18, 0.0), 0.0
    for a, b in zip(pts, pts[1:]):
        L = _d(a, b)
        if L > 0:
            k = max(0.0, min(1.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / (L * L)))
            q = (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
            if _d(q, p) < best[0]:
                best = (_d(q, p), run + k * L)
        run += L
    return best[1]


def _slots(pts, n, taken, step, near):
    """n points along pts from its start, step apart, none within near of a taken point (a taken spot: 5 m on)."""
    at = _m("twai_vilattr")._at
    total = sum(_d(a, b) for a, b in zip(pts, pts[1:]))
    out, d = [], 0.0
    while len(out) < n and d <= total:
        p = at(pts, d)
        if all(_d(p, q) >= near for q in taken + out):
            out.append(p)
            d += step
        else:
            d += 5.0
    while len(out) < n:   # never with 600 m outside: the last point once more further out
        out.append(at(pts, total))
    return out


def spots(tac, st, s, m, gs, want, walk):
    """{uid: (x, z)} the own through / centre point of every gap attack unit this tick (after the go, VIL1 only, switch
    VIL4A_COL_ON), else {} (the old shared points). Units in walk (attrition queue, street walk) get none. A slot
    outside the gap point adds the unit to the nowp latch (no gap waypoint behind it)."""
    V = _v()
    if not (V.VIL4A_COL_ON and V.VIL4A_ON and s.get("go") and V._src(s) == V.SRC):
        return {}
    try:
        VA = _m("twai_vilattr")
        out, taken, near = {}, [], VA.VIL4D_Q_MIN_M
        step = V.VIL1_STAGE_STEP_M
        for g in gs:
            us = [u for u in want.get(g["name"]) or [] if u["id"] not in walk]
            gl = [tuple(g["inner"]), tuple(g["pt"]), tuple(V._add(g["pt"], g["out"], 600.0))]   # the through column

            def thr(u):   # the through latch of twai_village._attack (VIL4a, VIL4g), known before its loop
                p = V._pos(u)
                return (s["through"].get(u["id"]) or (V.VIL4A_WP_ON and m.is_inside(*p))
                        or _d(p, g["pt"]) <= V.VIL1_THROUGH_M or (V.VIL4G_ON and _d(p, g["inner"]) <= V.VIL1_READY_M))
            ins = [u for u in us if thr(u)]
            outs = [u for u in us if u not in ins]
            pre = dict(zip([u["id"] for u in outs], _slots(gl, len(outs), list(taken), step, near)))
            for u in outs:
                if _d(V._pos(u), pre[u["id"]]) <= V.VIL1_READY_M:   # at its own through point: through (latched)
                    s["through"][u["id"]] = True
                    ins.append(u)
            outs = [u for u in us if u not in ins]
            pts, _ = _line(tac, s, m, g)   # the centre column: plaza back along the street
            for u, p in zip(ins, _slots(pts, len(ins), taken, step, near)):
                out[u["id"]] = p
                taken.append(p)
            gap_at = _d(gl[0], gl[1])
            for u, p in zip(outs, _slots(gl, len(outs), taken, step, near)):
                out[u["id"]] = p
                taken.append(p)
                if _along(gl, p) > gap_at + 1.0:
                    s.setdefault("nowp", set()).add(u["id"])   # its point lies outside the gap: no gap waypoint
        return out
    except Exception as ex:  # noqa
        V._say(tac, s, "vilp_err", VILP_LOG + "column points error %s: %s (the shared points)" % (type(ex).__name__, ex))
        return {}


def clamp_spot(tac, st, m, u, p, fwd, tgt=None):
    """ALN1c hook (twai_alone._clamp, after the grid): a VIL1 attack unit's stop point moves back along its axis by
    VIL1_STAGE_STEP_M while another stop point of this tick or another VIL1 unit's target (tgt) lies within
    VIL4D_Q_MIN_M (a column clamped onto one plane collapses to one point: evidence A, A1.3 and A1.7 at (135, -130)).
    Else p unchanged."""
    try:
        V = sys.modules.get("twai_village")
        s = tac.__dict__.get("_vil1")
        if V is None or not (V.VIL4A_COL_ON and s and u["id"] in (s.get("mine") or ()) and V._src(s) == V.SRC):
            return p
        now = (st or {}).get("tick") or 0
        vs = s.get("vstops")
        if not vs or vs[0] != now:
            vs = s["vstops"] = (now, [])
        near, step = _m("twai_vilattr").VIL4D_Q_MIN_M, V.VIL1_STAGE_STEP_M
        mine = s.get("mine") or ()
        busy = vs[1] + [tuple(q) for x, q in (tgt or {}).items() if x != u["id"] and x in mine]
        q, k = tuple(p), 0
        while any(_d(q, x) < near for x in busy) and k < 20:
            k += 1
            q = (p[0] - fwd[0] * step * k, p[1] - fwd[1] * step * k)
        vs[1].append(q)
        return q
    except Exception:  # noqa
        return p


# ---------------------------------------------------------------- 2. whole-attack team (VIL4g fix)

def _attack_on(tac, s):
    V = sys.modules.get("twai_village")
    return (V is not None and V.VIL4G_TEAM_ON and s is not None and V._src(s) == V.SRC and s.get("model") is not None
            and not s.get("open") and (getattr(tac, "battle", None) or {}).get("ai") != "defender" and V.village(tac))


def team(tac, st, u, own, team0, ens):
    """ALN1c hook (twai_alone._clamp): the team of a VIL1 attack unit = every own unit committed to the village attack
    (the units VIL1 claimed this tick plus own elephants), living, not routing, not withdrawn or handed off; else team0
    (FORT1, the field, the switch off, a unit outside the VIL1 attack). Logs once per unit when it frees the unit."""
    try:
        s = tac.__dict__.get("_vil1")
        if not _attack_on(tac, s) or u["id"] not in (s.get("mine") or ()):
            return team0
        V = _v()
        skip = set(getattr(tac, "withdrawn", None) or ()) | set(getattr(tac, "hands_off", None) or ())
        mine = s.get("mine") or set()
        out = [x for x in own if (x["id"] in mine or V._role(tac, x) == "elephant") and (x.get("men") or 0) > 0
               and not x.get("routing") and x["id"] not in skip and x.get("kind") != "ship"]
        if u["id"] not in {x["id"] for x in out}:
            out.append(u)
        out = _in_time(tac, s, u, out, team0, ens)
        AL = _m("twai_alone")
        v0, v1 = AL.value(tac, team0, ens), AL.value(tac, out, ens)
        if v0 < AL.ALN1_VALUE <= v1:
            V._say(tac, s, ("vil4g_team", u["id"]), "VIL4g: ALN1c team of %s = the whole village attack (%d units, value "
                   "%.2f; its gap group alone %d units, %.2f)" % (u["id"], len(out), v1, len(team0), v0))
        return out
    except Exception as ex:  # noqa
        try:
            tac.log("VIL4g: team error %s: %s (the gap group team)" % (type(ex).__name__, ex))
        except Exception:  # noqa
            pass
        return team0


def _in_time(tac, s, u, out, team0, ens):
    """VIL4g fix 09.12.: the members of out that join u's fight in time (see the module text, fix 2); team0 always."""
    AL, NR, PH, G = _m("twai_alone"), _m("twai_noretreat"), _m("twai_phaloff"), _m("twai_grpcheck")
    m = s.get("model")
    fp = (sum(e["x"] for e in ens) / len(ens), sum(e["z"] for e in ens) / len(ens))   # the fight: his units there
    def arrive(x):   # GRP1 path joiners: street metres to the fight less its reach (missile range, GRP1_SIDE_M)
        v = NR.speed(tac, x)
        return max(0.0, PH.street_m(m, (x["x"], x["z"]), fp)[0] - G._reach_m(tac, x)) / v if v else None
    ts = [t for t in (arrive(x) for x in team0 + [u]) if t is not None]
    if not ts:
        return team0
    tu = max(ts)   # the gap group's own arrival: its last unit
    keep = {x["id"] for x in team0}
    res = []
    for x in out:
        here = (x["x"], x["z"])
        if x["id"] in keep or math.hypot(here[0] - fp[0], here[1] - fp[1]) <= AL.ALN1_R_M:
            res.append(x)
            continue
        tx = arrive(x)
        if tx is not None and tx <= tu + G.GRP1_PATH_TOL_S:
            res.append(x)
    res += [x for x in team0 if x["id"] not in {y["id"] for y in res}]
    return res


# ---------------------------------------------------------------- 3. early approach (VIL1 fix)

def early(tac, st, s, m, foes):
    """groups() gate: True while the VIL1 attack approaches before any enemy is known (switch VIL1_EARLY_ON, the AI
    attacks, the village map pick is sure for this model). s["early"]: True (running), "done" (it ran, an enemy is
    known now), "seen" (an enemy was known before it could start). The first sighting before the go makes the gap
    plan anew."""
    V = _v()
    try:
        if not V.VIL1_EARLY_ON or m is None or V._src(s) != V.SRC or (tac.battle or {}).get("ai") == "defender":
            return False
        e = s.get("early")
        if e in ("done", "seen"):
            return False
        known = bool(foes) or bool(V._his(st, tac))
        if e:
            if known:
                s["early"] = "done"
                if not s.get("go"):
                    s["aplan"] = None
                    s.pop("stage_m", None)
                    s.pop("wait_s", None)
                    s["said"].discard("amode")
                tac.log("VIL1: first enemy seen during the early approach%s" % (
                    "" if s.get("go") else ": the gap plan is made anew with his positions"))
            return not known
        if known:
            s["early"] = "seen"
            return False
        ld = s.get("load")
        if not (isinstance(ld, dict) and ld.get("model") is m and ld.get("sure")):
            return False
        s["early"] = True
        tac.log("VIL1: early approach: the village map %s is sure (%s), the gap approach starts at the battle start "
                "(no enemy seen yet; stage at the gaps' outer points)" % (getattr(m, "tile", "?"), ld.get("sure")))
        return True
    except Exception as ex:  # noqa
        tac.log("VIL1: early approach error %s: %s (VIL1 waits for the first sighting)" % (type(ex).__name__, ex))
        return False


def hold_go(tac, s, gs, want, now):
    """_attack hook: True while the early approach runs (no enemy known) and no gap unit is near its stage point: the
    go clock (s["t0"]) does not run yet, the army is still on the march."""
    V = _v()
    if not (V.VIL1_EARLY_ON and s.get("early") is True) or s.get("go"):
        return False
    try:
        by = {g["name"]: g for g in gs}
        for n, us in want.items():
            for i, u in enumerate(us):
                st_pt = V._add(by[n]["pt"], by[n]["out"], V._stage_m(s, n) + i * V.VIL1_STAGE_STEP_M)
                if _d(V._pos(u), st_pt) <= V.VIL1_READY_M:
                    return False
        return True
    except Exception:  # noqa
        return False


def plan_withdraw(s):
    """twai_vilattr.withdraw_now: the withdraw may be taken at the plan (before the go) once the early approach ran."""
    return bool(_v().VIL1_EARLY_ON and s.get("early") in (True, "done"))


# ---------------------------------------------------------------- 4. village phalanx hand-over (NRP1 fix)

def handed(tac, uid):
    """twai_noretreat.gate (NRP1_VIL_ON): True when uid is the unit the VIL4d attrition relief handed over (it walks
    back to the queue end; the hand-over passed NR1 relievers()). Only that relief, only the VIL1 attack."""
    if not NRP1_VIL_ON:
        return False
    try:
        s = tac.__dict__.get("_vil1")
        return bool(s) and uid in ((s.get("va") or {}).get("back") or {})
    except Exception:  # noqa
        return False
