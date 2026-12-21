"""twai_forecast.py: forecast before a LONG fight (owner rule 18.11., switch twai_genplus.GN1_ON). Used by GN1 (enemy
general, 2 against 1, hunt) and F5 (turn on enemy cavalry instead of riding out). Not used for hammer cycles,
flank_order, SP1/SP2 charges or SU1 rear strikes (owner: they work well).
- Own side: the rider, its mates and own units in melee with the target, plus free own units (no group or the "others"
  hold last tick, no SU1 job, not in melee, not routing, not withdrawn or retreating, no missile role, not the escort
  while free enemy shock cavalry is near the general) that reach the target within FC_WINDOW_S.
- Enemy side: the target, its free helpers within FC_HELP_M, plus enemy units not in melee that reach it in the window.
- Arrival = path / json speed_run; path straight or one dogleg (FC_DOGLEG_M) round the nearest unit of the other side
  within FC_LANE_M of the line (as SU1, FE._seg_d). Strength = F2._power (cost x men share) on both sides.
- Escape ok: no enemy joiner arrives before impact + FC_FIGHT_S + the ride out (F5_OUT_M at his speed), or he is faster
  than the target and every enemy joiner.
- PK2 (owner 18.11., switch twai_pikepin.PK2_ON, field only): an enemy joiner or helper that is busy (in melee with
  another own unit, or pinned in st["pk1_pinned"]) weighs FC_BUSY_W, one on the far side of the target FC_FAR_W;
  a pinned spear or pike target hit in its side or rear weighs FC_PIN_HIT_W.
- Go: urgent (he is under attack), or escape ok and ratio >= FC_GO_R; alone (no mate, no joiner) only a clear win, ratio
  >= FC_ALONE_R. One log line per go, a no-go at most every FC_SAY_S per rider and target. Never raises."""
import math
import sys

import twai_groundfx as GX   # TR1: ground effects in power, speed on the way, height in the ratio (TM.TR1_ON)
import twai_terrainmap as TM
import twai_strength as STR   # STR1: busy own units and GP flank in the ratio

FC_WINDOW_S, FC_FIGHT_S = 25.0, 10.0   # owner: forecast window; fight time before the ride out
FC_GO_R, FC_ALONE_R = 1.2, 2.0        # owner: ratio at the end of the window; one against one only as a clear win
FC_HELP_M, FC_LANE_M, FC_DOGLEG_M = 35.0, 40.0, 45.0   # as SU1: helpers beside the target, lane, dogleg
FC_SAY_S = 30
KU_FC_ON = True     # KU1 fix 15.12.: the forecast go asks twai_judge (goal, kind) instead of FC_GO_R / FC_ALONE_R; False = old bars
FC_BUSY_W = 0.3     # PK2 (owner 18.11.): weight of a busy enemy (melee with another own unit, pinned) in the enemy sum
FC_FAR_W = 0.3      # PK2 (owner 18.11.): weight of an enemy on the far side of the target in the enemy sum
FC_FAR_COS = 0.5    # far side: farther from the rider than the target and cos(target->enemy, rider->target) above this
FC_PIN_HIT_W = 0.5  # PK2: a pinned spear or pike target that the rider hits in its side or rear weighs this much
MISSILE_ROLES = ("missile_inf", "missile_cav", "javelin_inf", "artillery")
PT1B_ON = True      # PT1b (game test 20261206_000910 B2): own side = only units their owners let come (False = old)
PT1B_DG1_S = 3      # PT1b: a DG1 withdraw record published this many seconds ago still counts

_d = lambda a, b: math.hypot(a["x"] - b["x"], a["z"] - b["z"])   # noqa: E731
_p = lambda u: (u["x"], u["z"])   # noqa: E731


def _mods():
    import twai_cavcycle as CC
    import twai_farfoes as FE
    import twai_front2 as F2
    import twai_noretreat as NR
    return CC, FE, F2, NR


def power(tac, units):
    """Men x stats of the units (STR1: twai_strength.unit_value, else F2._power), the same measure for both sides."""
    F2 = _mods()[2]
    if TM.TR1_ON:   # TR1: a unit standing or fighting on a ground type gets its effects
        return sum(STR.fc_power(tac, u, F2) * GX.unit_factor(tac, u) for u in units)
    return sum(STR.fc_power(tac, u, F2) for u in units)


def path(u, x, others):
    """Path length from u to x: straight, or one dogleg round the nearest unit of `others` in the lane."""
    FE = _mods()[1]
    a, b = _p(u), _p(x)
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    blk = [f for f in others if f["id"] not in (u["id"], x["id"]) and FE._seg_d(_p(f), a, b) <= FC_LANE_M]
    if not blk or L < 1e-6:
        return L
    f = min(blk, key=lambda q: _d(q, u))
    n = (-(b[1] - a[1]) / L, (b[0] - a[0]) / L)
    s = -1.0 if (f["x"] - a[0]) * n[0] + (f["z"] - a[1]) * n[1] > 0 else 1.0
    w = (f["x"] + s * n[0] * FC_DOGLEG_M, f["z"] + s * n[1] * FC_DOGLEG_M)
    return math.hypot(w[0] - a[0], w[1] - a[1]) + math.hypot(b[0] - w[0], b[1] - w[1])


def eta(tac, u, x, others):
    v = _mods()[3].speed(tac, u)
    if v and TM.TR1_ON:   # TR1: speed factor of the ground along the way
        v *= GX.path_speed(tac, u, (x["x"], x["z"]))
    return path(u, x, others) / v if v else None


def _weight(tac, st, u, x, f, own, pin):
    """PK2 weight of enemy f in the enemy sum (1.0 without the switch or in a siege, see the module text)."""
    if f["id"] == x["id"]:
        if x["id"] in pin and pin[x["id"]] != u["id"]:
            import twai_spearguard as SPG
            if SPG._face(x) is not None and not SPG.front(x, u):
                return FC_PIN_HIT_W
        return 1.0
    others = [m for m in own if m["id"] != u["id"]]
    if pin.get(f["id"]) not in (None, u["id"]):
        return FC_BUSY_W
    if _mods()[3].touching(f, others):   # REPLY1 (a): busy only while he does not win that fight in the window
        RP = _m("twai_reply")
        return 1.0 if RP.REPLY1_ON and RP.free_at(tac, st, f, others) <= FC_WINDOW_S else FC_BUSY_W
    a, b = (f["x"] - x["x"], f["z"] - x["z"]), (x["x"] - u["x"], x["z"] - u["z"])
    n = math.hypot(*a) * math.hypot(*b)
    if _d(f, u) > _d(x, u) and n > 1e-6 and (a[0] * b[0] + a[1] * b[1]) / n > FC_FAR_COS:
        return FC_FAR_W
    return 1.0


def _enemy(tac, st, u, x, units, own):
    """Enemy strength of the target, its helpers and joiners; PK2 weights on the field with the switch on."""
    import twai_pikepin as PP
    if not PP.PK2_ON or not PP.field(tac):
        return power(tac, units)
    pin, F2 = PP.pinned(st, tac), _mods()[2]
    if TM.TR1_ON:   # TR1: ground effects under each enemy
        return sum(_weight(tac, st, u, x, f, own, pin) * STR.fc_power(tac, f, F2) * GX.unit_factor(tac, f)
                   for f in units)
    return sum(_weight(tac, st, u, x, f, own, pin) * STR.fc_power(tac, f, F2) for f in units)


def _free_own(tac, st, u, foes, own, x=None):
    NR = _mods()[3]
    import twai_genescape as GE   # GE1 (owner 18.11.): the own general and spent or skirmishing missile riders join
    last = {m: grp for grp in (getattr(tac, "last_groups", None) or []) for m in (grp.get("units") or ())}
    jobs = set((getattr(tac.__dict__.get("su1"), "jobs", None) or {}))
    off = set(getattr(tac, "withdrawn", ()) or ()) | set(getattr(tac, "retreating", {}) or {}) | jobs
    gen = next((m for m in own if tac.is_general(m)), None)
    esc = (getattr(tac, "sp", None) or {}).get("escort")
    if gen is not None and any(tac.is_free_cav(e, own, True) and _d(e, gen) < 150.0 for e in foes):
        off.add(esc)
    out = []
    for m in own:
        grp = last.get(m["id"])
        if m["id"] == u["id"] or m["id"] in off or m.get("routing") or NR.touching(m, foes):
            continue
        if not GE.joiner(tac, st, m, x) and (tac.is_general(m) or tac.db.role_of(m) in MISSILE_ROLES
                                             or (grp is not None and grp.get("name") != "others")):
            continue
        out.append(m)
    return out


from twai_unitq import mod_get as _m


def _gone(tac, m, now, come=True):
    """PT1b: why own unit m leaves the fight (withdrawn or WF1, retreating, DG1 withdraw), or None. come: m still has
    to come (a joiner), then a wavering unit is left out too; a friend already in the fight counts while wavering."""
    uid = m["id"]
    if uid in (getattr(tac, "withdrawn", ()) or ()) or uid in (getattr(tac, "retreating", {}) or {}) \
            or uid in _m("twai_disengage").withdrawing(tac, now, PT1B_DG1_S):
        return "withdraws"
    try:
        lv = tac.h1.level(uid)
    except Exception:  # noqa
        lv = None
    if come and lv is not None and lv >= getattr(_m("twai_spearring"), "SR1_WAVER_LEVEL", 4):
        return "wavering"
    return None


def _gen_hold(tac, st, g, x, foes, now):
    """PT1b: why a hold keeps our general g from x (CMD4 group on another target, GE4/GN2 place), or None."""
    C4 = _m("twai_cmdcav")
    if C4.holds_general(tac, st, g, foes, now) and (tac.__dict__.get("_cmd4") or {}).get("tgt") != x["id"]:
        return "held CMD4"
    GR = _m("twai_genradius")
    if not (GR.GN2_ON and GR._field(tac)):
        return None
    h, p = GR.home(tac, st, g), _p(x)
    if math.hypot(h[0] - p[0], h[1] - p[1]) > GR.GN2_RADIUS_M + GR.GN2_MARGIN_M \
            or GR._cutter(tac, st, g, p, h, foes, x["id"], True) is not None:
        grp = next((gr for gr in (getattr(tac, "last_groups", None) or []) if g["id"] in (gr.get("units") or ())), None)
        return "held GE4" if _m("twai_command").held_by(tac, g["id"], grp) == "GE4" else "held GN2"
    return None


def _loan(tac, u, m, now):
    """PT1b: why the loan book (CMD5a) keeps helper m with its owner, or None. A core shared with u is no bar."""
    CH = _m("twai_cmdhelp")
    if not CH.CMD5A_ON:
        return None
    mem = tac.__dict__.get("_cmd5")
    rec = CH._live(tac, mem).get(m["id"]) if mem else None
    if rec:
        return "on loan %s to %s" % (rec[0], rec[1] or "a side")
    core = CH._core(tac, m["id"], "PT1", now)
    return core if core and core != CH._core(tac, u["id"], "PT1", now) else None


def really(tac, st, u, x, foes, here, join, mates=()):
    """PT1b: (here, join, drops): only units that will really come; drops = [(id, why)]. The caller's mates (the friend
    GN1 rescues, LR1/PF1 co-attackers) always stay. Never raises."""
    if not PT1B_ON:
        return here, join, []
    try:
        now, drops = st["tick"], []
        h2 = [u]
        for m in here[1:]:
            why = None if m["id"] in mates else _gone(tac, m, now, False)
            h2.append(m) if why is None else drops.append((m["id"], why))
        j2 = []
        for m, t in join:
            why = _gone(tac, m, now) or (_gen_hold(tac, st, m, x, foes, now) if tac.is_general(m) else None) \
                or _loan(tac, u, m, now) or _m("twai_vilcmd").stays(tac, m["id"], now)   # VIL3: a VIL1 group keeps it
            j2.append((m, t)) if why is None else drops.append((m["id"], why))
        return h2, j2, drops
    except Exception as ex:  # noqa
        if not tac.__dict__.get("_pt1b_err"):
            tac.__dict__["_pt1b_err"] = True
            tac.log("PT1b: error (%s: %s), forecast counts as before" % (type(ex).__name__, ex))
        return here, join, []


def decide(tac, st, u, x, foes, own, mates=(), urgent=False, who="GN1", span=None, whole=()):
    """(go, ratio) for rider u taking on x in a long fight; logs the decision (see the module text).
    span (REPLY1, optional): the whole move in seconds when the caller knows it (strike plus way back, a hammer cycle,
    a help ride): ENEMY joiners are counted over max(FC_WINDOW_S, span) and the escape over it too; None = 25 s."""
    try:
        return _decide(tac, st, u, x, foes, own, mates, urgent, who, span, whole)
    except Exception as ex:  # noqa
        tac.log("%s: forecast error (%s: %s), no long fight" % (who, type(ex).__name__, ex))
        return False, 0.0


def _decide(tac, st, u, x, foes, own, mates, urgent, who, span=None, whole=()):
    CC, FE, F2, NR = _mods()
    now = st["tick"]
    live = [m for m in own if not m.get("routing")]
    here = [u] + [m for m in live if m["id"] != u["id"] and (m["id"] in mates or tac.contacts(m, [x]))]
    hid = {m["id"] for m in here}
    join = []
    for m in _free_own(tac, st, u, foes, own, x):
        t = eta(tac, m, x, foes) if m["id"] not in hid else None
        if t is not None and t <= FC_WINDOW_S:
            join.append((m, t))
    here, join, drops = really(tac, st, u, x, foes, here, join, mates)   # PT1b: only units their owners let come
    fighting = [f for f in foes if not f.get("routing")]
    help_ = [f for f in fighting if f["id"] != x["id"] and _d(f, x) <= FC_HELP_M]   # the cluster round x, in melee too
    hel = {f["id"] for f in help_} | {x["id"]}
    come = []
    RP = _m("twai_reply")   # REPLY1 (a): an enemy in melee joins when he wins his fight within the rider's action
    vu = NR.speed(tac, u) or 0.0
    t_out = (0.0 if NR.touching(u, [x]) else (eta(tac, u, x, foes) or 0.0)) + FC_FIGHT_S \
        + CC.F5_OUT_M / max(0.1, vu)
    win_e = FC_WINDOW_S if not (RP.REPLY1_ON and span) else max(FC_WINDOW_S, float(span))   # REPLY1: the whole move
    t_out = t_out if win_e == FC_WINDOW_S else max(t_out, win_e)
    for f in fighting:
        if f["id"] in hel:
            continue
        fa = 0.0
        if NR.touching(f, own):
            fa = RP.free_at(tac, st, f, live) if RP.REPLY1_ON else None
            if fa is None or fa > win_e:
                continue
        t = eta(tac, f, x, live)
        t = t if t is None else max(t, fa)   # REPLY1: a bound enemy rides from the end of his fight
        if t is not None and t <= win_e:
            come.append((f, t))
    come += _m("twai_grpcheck").path_joiners(tac, st, u, x, fighting, hel | {f["id"] for f, _ in come}, live,
                                             win_e)   # GRP1 (REPLY1 d): free enemies reaching his side or rear on the way
    fl, busy, ow = 1.0, [], power(tac, here + [m for m, _ in join])
    if STR.STR1_ON:   # STR1: own units busy elsewhere count less or not at all; GP flank on the unit counts
        here, ow, fl, busy = STR.fc_own(tac, u, x, here, [m for m, _ in join], [x] + help_ + [f for f, _ in come],
                                        fighting, power, FC_BUSY_W)
    for m in [m for m in live if m["id"] in whole and m not in here]:   # SCV1 fix 21.12.: a committed pack counts
        here.append(m)                                                 # every rider riding at x in full
        ow += power(tac, [m])
    r = fl * ow / max(1e-6, _enemy(tac, st, u, x, [x] + help_ + [f for f, _ in come], own))
    if TM.TR1_ON:   # TR1: the rider's height over the target (kv rules of the load order)
        r *= GX.height_ratio(tac, u, x)
    alone = len(here) == 1 and not join
    esc =all(t > t_out for _, t in come) or all(vu > (NR.speed(tac, f) or 0.0) for f in [x] + [f for f, _ in come])
    go = urgent or (esc and r >= (FC_ALONE_R if alone else FC_GO_R))
    KU = _m("twai_judge")   # KU1 (15.12. live, KU_FC_ON / KU_VIL3_ON): the ratio bar is KU1's (goal, kind), escape and urgent stay
    if KU.KU1_MODE != "off":
        go = KU.decide(tac, st, who, u, x, KU.kind_of(tac, st, u, x, alone, own), r, go, FC_ALONE_R if alone else FC_GO_R,
                       extra=lambda ok: urgent or (esc and ok), on=KU_FC_ON and (who != "VIL3" or _m("twai_vilcmd").KU_VIL3_ON))
    tac.__dict__["_fc_esc"] = esc   # PT1: escape_ok reads the escape part
    said = tac.__dict__.setdefault("_fc_said", {})
    last = said.get((u["id"], x["id"]))
    if last is None or last[1] != go or now - last[0] >= FC_SAY_S:   # a new decision, else every FC_SAY_S
        said[(u["id"], x["id"])] = (now, go)
        tac.log("%s: forecast %s vs %s: own %s%s, enemy %s%s, ratio %.1f, escape %s: %s" % (
            who, u["id"], x["id"], "+".join(m["id"] for m in here),
            "".join(" (+%s in %.0f s)" % (m["id"], t) for m, t in join), "+".join(sorted(hel)),
            "".join(" (+%s in %.0f s)" % (f["id"], t) for f, t in come), r, "ok" if esc else "no",
            "go" + (" (under attack)" if urgent else "") if go else "no" + (" (one against one)" if alone else "")))
        if busy or fl != 1.0:   # STR1: busy own units and the flank factor
            STR.fc_log(tac, u, x, fl, busy)
        if drops:   # PT1b: who the forecast left out and why
            tac.log("PT1b: forecast %s vs %s drops %s: ratio %.1f: %s" % (
                u["id"], x["id"], ", ".join("%s (%s)" % d for d in drops), r, "go" if go else "no"))
    return go, r


def escape_ok(tac, st, u, x, foes, own, span=None):
    """PT1 (owner 18.11.): the escape part of the forecast alone (SU1 general cover runs only when it is ok).
    span (REPLY1b): the whole help ride (twai_reply.help_span)."""
    tac.__dict__["_fc_esc"] = False
    decide(tac, st, u, x, foes, own, who="SU1 cover (PT1)", span=span)
    return bool(tac.__dict__.get("_fc_esc"))
