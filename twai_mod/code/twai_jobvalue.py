"""twai_jobvalue.py - the value of one rider job offer (ARB5 fix 15.12., cavalry leader design step 3, part P9).

Owner 15.12.: among rider jobs the BEST wins, not the last writer and not a fixed rank. One value for every offer, from
existing measures only, in STR1 power units (twai_strength.unit_value: K_role x stats x fatigue x men x morale):

    v = G x P - R

G, the gain
  attack on a unit      unit_value(target)
  attack on his general unit_value(g) plus the H6 general modifier (twai_verdict: one vote) converted at H6's own
                        strength step: one vote equals the loss of (1 - KEEP_EDGE) of the enemy fighting power
  routing target        0 while twai_pursuit2 keeps the chase gate closed (PU2 decides, not this module)
  attack on an enemy    CMD3 fix 15.12. (JV_COVERGEN_ON): unit_value(target) plus the general at risk: one H6 vote against us
  in melee with our     ((1 - KEEP_EDGE) of the own fighting power, as general_edge for his) shared by the n enemies that
  general               are in melee with him (taking one of n takes 1/n of the danger away)
  cover, wait, pack     the own power the rider's absence leaves open (twai_reply.leaves_open_units), else 0
P, the chance           r / (1 + r) of the job's strength ratio r. A rider or general target: the wing picture
                        (twai_wingpic.ratio_for), else CAU1's local ratio; a foot target: twai_forecast.decide with the
                        mates and the units already in melee with the target (run silent: no log, no KU1 shadow record,
                        no forecast memory). Cover, wait, pack: P = 1. The ratio is taken at the fatigue the rider has on
                        arrival (twai_fatigue dei_rate of its running key x ride seconds, STR1 q).
R, the risk             (1 - P) x unit_value(rider at arrival). The free enemy riders that join on the way are inside r
                        already (the forecast's "come" list, the wing picture's enemy riders), so they are not charged a
                        second time (design text said: plus the help_span riders; code facts: help_span only gives the
                        ride seconds, which go to the forecast as its span).

hold_value(wait, blocked) (ARB5 fix 15.12.b): CH1's wait as a veto, its value plus the risk of the best job it blocks.

value(tac, st, uid, offer) -> (v, gain, chance, risk). offer: dict with src, job ("attack" or a move kind), tid, mates
(ids of the other riders of the same offer), ratio (optional fallback), to (point of a move job), and for a move job the
optional gain and risk of the job book (CMD4 fix 15.12.: pack = the own power the free enemy riders reach, ride = the
other wing's gain, the uncovered wing as risk; P = 1 as for cover and wait). Reusable by the chess
check of step 5 and the later matchup package. Never raises (an error gives zeros and one log line).
"""
INF = float("inf")
JV_COVERGEN_ON = True   # CMD3 fix 15.12.: attacking an enemy in melee with our general also gains the general at risk


def _m(name):
    from twai_unitq import mod_get
    return mod_get(name)


def _swallow(tac, exc):
    try:
        _m("twai_diag").swallow(getattr(tac, "log", None), "ARB5 rider", exc, None)
    except Exception:  # noqa: BLE001
        pass


def _alive(u):
    return u is not None and (u.get("men") or 0) > 0


def enemy_power(tac, st):
    """The enemy fighting power: STR1 unit_value of his live units (ships and routers left out)."""
    STR = _m("twai_strength")
    return sum(STR.unit_value(tac, e) for e in (st.get("units") or ()) if e.get("side") == "E"
               and e.get("kind") != "ship" and _alive(e) and not e.get("routing"))


def general_edge(tac, st):
    """The H6 general modifier of the enemy general in STR1 units: one vote = (1 - KEEP_EDGE) of the enemy power."""
    VD = _m("twai_verdict")
    return (1.0 - float(VD.KEEP_EDGE)) * enemy_power(tac, st)


def own_edge(tac, st, t):
    """CMD3 fix 15.12.: the value of our general at risk for an attack on t, in STR1 units: 0 unless t is in melee with
    a live own general; else (1 - KEEP_EDGE) x the own fighting power / the number of enemies in melee with him."""
    if not JV_COVERGEN_ON:
        return 0.0
    NR, STR, VD = _m("twai_noretreat"), _m("twai_strength"), _m("twai_verdict")
    foes = [e for e in tac.foes(st) if _alive(e) and not e.get("routing")]
    for g in tac.own(st):
        if not (_alive(g) and tac.is_general(g)):
            continue
        near = NR.touching(g, foes)
        if any(e["id"] == t["id"] for e in near):
            own = sum(STR.unit_value(tac, a) for a in tac.own(st) if a.get("kind") != "ship" and _alive(a)
                      and not a.get("routing"))
            return (1.0 - float(VD.KEEP_EDGE)) * own / max(1, len(near))
    return 0.0


def arrival_factor(tac, u, ride_s):
    """STR1 q at the fatigue level the rider has after ride_s seconds at its DeI running rate, over q now (<= 1)."""
    try:
        fat = getattr(tac, "fatigue", None)
        lv = fat.level(u["id"], None) if fat is not None else None
        if lv is None or not ride_s:
            return 1.0
        FT, STR = _m("twai_fatigue"), _m("twai_strength")
        d = tac.db.get(u["type"]) or {}
        lv2 = min(5.0, lv + FT.dei_rate(FT.run_key(d)) * float(ride_s) / 20.0)   # twai_fatigue.level_of: points / 20
        w = STR.ref_weight(tac, u)
        q1 = STR.q(tac.db, u["type"], max(0, min(5, int(lv))), w)
        q2 = STR.q(tac.db, u["type"], max(0, min(5, int(lv2))), w)
        return min(1.0, q2 / q1) if q1 > 0 else 1.0
    except Exception:  # noqa: BLE001
        return 1.0


def _quiet(tac, fn):
    """Run fn() with no log line, no KU1 shadow record and the forecast's memories (said, escape) put back."""
    KU = _m("twai_judge")
    d = tac.__dict__
    gone = object()
    saved = (d.get("log", gone), d.get("_fc_said", gone), d.get("_fc_esc", gone), KU.KU1_MODE)
    d["log"] = lambda *a, **k: None
    d["_fc_said"] = dict(saved[1]) if isinstance(saved[1], dict) else {}
    KU.KU1_MODE = "off"
    try:
        return fn()
    finally:
        KU.KU1_MODE = saved[3]
        for k, v in zip(("log", "_fc_said", "_fc_esc"), saved[:3]):
            if v is gone:
                d.pop(k, None)
            else:
                d[k] = v


def _is_rider_target(tac, t):
    return bool(_m("twai_unitq").is_cav(tac, t) or tac.is_general(t))


def ratio_of(tac, st, u, t, offer, foes, own):
    """(r, ride_s): the job's strength ratio against target t and the ride seconds to it (None: not known)."""
    FC = _m("twai_forecast")
    mates = set(offer.get("mates") or ())
    ride = None
    try:
        ride = FC.eta(tac, u, t, foes)
    except Exception:  # noqa: BLE001
        ride = None
    r = None
    if _is_rider_target(tac, t):
        r = _m("twai_wingpic").ratio_for(tac, st, u["id"], t)
        if r is None:
            bound = [x for x in own if x["id"] in mates]
            r = _m("twai_caution").ratio_of(tac, st, u, t, "rider_rider", foes, bound)
    else:
        span = None
        try:
            span = _m("twai_reply").help_span(tac, st, u, t, foes)
        except Exception:  # noqa: BLE001
            span = None
        res = _quiet(tac, lambda: FC.decide(tac, st, u, t, foes, own, mates, False, "ARB5v", span))
        r = res[1] if res and res[1] else None
        if r is None:
            bound = [x for x in own if x["id"] in mates]
            r = _m("twai_caution").ratio_of(tac, st, u, t, "rider_foot", foes, bound)
    if r is None and offer.get("ratio") is not None:
        r = float(offer["ratio"])
    if offer.get("pack") is not None and (r is None or float(offer["pack"]) > r):
        r = float(offer["pack"])   # CS1 fix 15.12.: a rider job of a superior pack counts the pack's ratio (the sweep's own bar), not the wing's
    return r, ride


def _protected(tac, st, u, now):
    """The own power that u's absence leaves open (twai_reply.leaves_open_units), else 0."""
    try:
        why, stay = _m("twai_reply").leaves_open_units(tac, st, u, now)
        if not why:
            return 0.0
        STR = _m("twai_strength")
        return sum(STR.unit_value(tac, x) for x in stay)
    except Exception:  # noqa: BLE001
        return 0.0


def hold_value(wait, blocked):
    """ARB5 fix 15.12.b: (v, gain, chance, risk) of CH1's wait as a veto. wait = value() of the wait (the power it
    protects, P = 1), blocked = value() of the best attack job it blocks. The wait also carries the risk it avoids: the
    blocked job's R, (1 - P) x the rider's power at arrival (the same measure the job pays), added to v and the gain. So
    a job beats the wait only when G x P - R is above R. Pure, never raises."""
    try:
        extra = max(0.0, float(blocked[3]))
        return wait[0] + extra, wait[1] + extra, wait[2], wait[3]
    except Exception:  # noqa: BLE001
        return wait


def value(tac, st, uid, offer):
    """(v, gain, chance, risk) of one offer for rider uid, v = gain x chance - risk. Never raises."""
    try:
        STR = _m("twai_strength")
        by = st.get("by_id") or {x["id"]: x for x in st.get("units") or ()}
        u = by.get(uid)
        if not _alive(u):
            return 0.0, 0.0, 0.0, 0.0
        now = st.get("tick") or 0
        vr = STR.unit_value(tac, u)
        tid = offer.get("tid")
        if offer.get("job") != "attack" or tid is None:   # cover, wait, pack, ride: the power it protects, no fight
            if offer.get("gain") is not None:   # CMD4 fix 15.12.: the job book states the gain (pack, ride) and its risk
                g, rk = float(offer["gain"]), float(offer.get("risk") or 0.0)
                return g - rk, g, 1.0, rk
            g = _protected(tac, st, u, now)
            return g, g, 1.0, 0.0
        t = by.get(tid)
        if not _alive(t):
            return -vr, 0.0, 0.0, vr
        if t.get("routing"):   # PU2 owns the chase gate; closed: nothing to gain
            if not _m("twai_pursuit2").chase_ok(tac, st):
                return 0.0, 0.0, 1.0, 0.0
            g = STR.unit_value(tac, t)
            return g, g, 1.0, 0.0
        foes = [e for e in tac.foes(st)]
        own = list(tac.own(st))
        r, ride = ratio_of(tac, st, u, t, offer, foes, own)
        f = arrival_factor(tac, u, ride)
        r = 0.0 if r is None else (INF if r == INF else float(r) * f)
        p = 1.0 if r == INF else r / (1.0 + r)
        g = STR.unit_value(tac, t)
        if tac.is_general(t):
            g += general_edge(tac, st)
        g += own_edge(tac, st, t)   # CMD3 fix 15.12.: t is in melee with our general
        risk = (1.0 - p) * vr * f
        return g * p - risk, g, p, risk
    except Exception as e:  # noqa: BLE001
        _swallow(tac, e)
        return 0.0, 0.0, 0.0, 0.0
