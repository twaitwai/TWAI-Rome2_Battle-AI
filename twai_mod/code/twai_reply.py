"""twai_reply.py - REPLY1 (owner 07.12., game test 20261207_191928): every move is checked against the enemy's reply.

Owner: "When a unit walks somewhere, it cannot be elsewhere. Who turns shows his back elsewhere. Who covers someone cannot
go elsewhere." No new rule list: the existing deciders (GEN3, CMD1, CH1, the forecast, ESC1, F5, CMD2) ask this module.
Game test: the lone light rider A1.10 rode the right wing hammer against the free riders E1.1 and E1.10 (CH1's army
ratio 1.31 counted the riders of the whole army), F5 turned its judged safe ESC1 run into a counter-charge at 34 m,
and GEN3 sent the general on a rear strike while E1.1 and E1.10 were "bound" with the losing A1.10 (free 15 s later).

(a) free_at(tac, st, e): seconds until enemy e is free. 0 = not in melee. In melee with own units: the enemies in that
    melee against the own units in it, STR1 strength (twai_strength.unit_value) with the GP flank factor. He wins when
    his side is at least REPLY1_WIN_R times ours or an own unit there is clearly losing (twai_relief2.losing): then
    T = REPLY1_FIGHT_S / ratio, or less when the own loss rate breaks the own unit sooner (REPLY1_ROUT_SHARE of its
    start men). Else he stays bound for the forecast (REPLY1_BOUND_S). free_cav() = tac.is_free_cav, plus a rider in
    melee that is free within the mover's action time. Used by GEN3 (timing), CMD1 (board free riders), CH1 (Ctx.free),
    the forecast (joiners), ESC1 (pursuers on the way: part d).
(b) wing_ratio(tac, own, enemy): own riders against free enemy riders, STR1 strength x GP flank. A wing hammer goes only
    at REPLY1_WING_R (not outnumbered): CH1 judges the hammer's own groups by the wing, not the army ratio; CMD2's
    cavalry task stays "cover" (wing_ok on the board).
(c) run_holds(): F5's counter-charge (arbiter class cycle) does not replace a run ESC1 (class safety) judges safe now,
    unless the rider is in contact.
Log prefix "REPLY1:". Switch REPLY1_ON (False = every hook exactly as before). Never raises. No import of twai_tactics
at load time."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

REPLY1_ON = True
REPLY1_WIN_R = 1.2        # GUESS (= FC_GO_R): his side in the melee this many times ours: he wins it
REPLY1_FIGHT_S = 30.0     # GUESS: a fight he wins at ratio 1 lasts this long; T = REPLY1_FIGHT_S / ratio (A1.10: 19 s)
REPLY1_ROUT_SHARE = 0.5   # GUESS: an own unit breaks near this share of its start men (loss-rate time)
REPLY1_LOSS_S = 10        # loss rate window (tac.losses)
REPLY1_BOUND_S = 999.0    # the own side holds: bound for the whole forecast
REPLY1_BOARD_S = 25.0     # CMD1 board: free within this (= twai_forecast.FC_WINDOW_S)
REPLY1_WING_R = 1.0       # owner (brief 07.12.): a wing hammer only when its riders are not outnumbered
REPLY1_WING_KEEP_R = 0.8  # GUESS: a running wing hammer go is kept down to this ratio (no go and hold flapping)
REPLY1_SAY_S = 30
REPLY1B_ON = True         # REPLY1b: one owner for a held hammer, the help ride's whole span, the place a move leaves
REPLY1B_NEAR_M = 60.0    # GUESS (= CMD5_ESCORT_M): own units this near the general or the slot still cover it
REPLY1B_SHIFT_M = 60.0   # GUESS: CH1's wait point moves at most this far out of a faster rider's ring


from twai_unitq import mod_get as _m


from twai_unitq import dist_xz as _d


def _mem(tac, now):
    m = tac.__dict__.get("_reply1")
    if m is None or now < m.get("tick", now):
        m = tac.__dict__["_reply1"] = {"tick": now, "fa": {}, "said": {}}
    if m["tick"] != now:
        m["tick"], m["fa"] = now, {}
    return m


def say(tac, key, text, now):
    """One REPLY1 log line per key, at most every REPLY1_SAY_S."""
    try:
        s = _mem(tac, now)["said"]
        if key in s and now - s[key] < REPLY1_SAY_S:
            return
        s[key] = now
        tac.log("REPLY1: " + text)
    except Exception:  # noqa
        pass


def _val(tac, units):
    STR = _m("twai_strength")
    return sum(STR.unit_value(tac, u) for u in units)


def wing_ratio(tac, own, enemy):
    """STR1 strength x GP flank of the own units against the enemy units (INF without enemies)."""
    own, enemy = list(own or ()), list(enemy or ())
    if not enemy:
        return float("inf")
    GP = _m("twai_gangpower")
    return _val(tac, own) * GP.flank(GP.count(tac, own), GP.count(tac, enemy)) / max(1e-6, _val(tac, enemy))


def free_at(tac, st, e, own=None):
    """(a) Seconds until enemy e is free of its melee with own units: 0 now, REPLY1_BOUND_S while the own side holds."""
    try:
        now = st.get("tick") or 0
        mem = _mem(tac, now)
        own = [o for o in (tac.own(st) if own is None else own) if not o.get("routing") and (o.get("men") or 0) > 0]
        opp = tac.contacts(e, own)
        key = (e["id"], tuple(sorted(o["id"] for o in opp)))
        if key in mem["fa"]:
            return mem["fa"][key]
        t = 0.0
        if opp:
            foes = [f for f in tac.foes(st) if not TRIP.rt(f, "T01-427", "twai_reply.free_at")]
            his = [f for f in foes if f["id"] == e["id"] or tac.contacts(f, opp)]
            r = 1.0 / max(1e-6, wing_ratio(tac, opp, his))
            R2 = _m("twai_relief2")
            losing = any(R2.losing(tac, o, tac.contacts(o, his), now)[0] for o in opp)
            if r < REPLY1_WIN_R and not losing:
                t = REPLY1_BOUND_S
            else:
                t = REPLY1_FIGHT_S / max(0.5, r)
                rate = sum(tac.losses(o["id"], now, REPLY1_LOSS_S) for o in opp) / float(REPLY1_LOSS_S)
                left = sum(max(0.0, o["men"] - REPLY1_ROUT_SHARE * tac.init_men.get(o["id"], o["men"])) for o in opp)
                if rate > 0:
                    t = min(t, left / rate)
        mem["fa"][key] = t
        return t
    except Exception as ex:  # noqa
        say(tac, ("err", type(ex).__name__), "error in free_at (%s: %s), %s counts as bound" % (
            type(ex).__name__, ex, e.get("id")), st.get("tick") or 0)
        return REPLY1_BOUND_S


def free_cav(tac, st, e, own, within, shock_only=False):
    """tac.is_free_cav, plus (a): a rider in melee that wins it within `within` s counts free."""
    if tac.is_free_cav(e, own, shock_only):
        return True
    try:
        T = _m("twai_tactics")
        r = tac.db.role_of(e)
        if not T.is_cav(r) or (shock_only and r == "missile_cav"):
            return False
        if e["men"] < 0.3 * tac.init_men.get(e["id"], e["men"]):
            return False
        return free_at(tac, st, e, own) <= within
    except Exception:  # noqa
        return False


def wing_ok(tac, st, board, side):
    """(b) CMD2: own riders (not the general) in sector `side` against the board's free enemy riders there."""
    try:
        WP = _m("twai_wingpic")
        if WP.on() and WP.state_of(tac, st, side) is not None:   # REPLY1 fix 15.12.: the one wing picture decides
            return WP.state_of(tac, st, side) != "cover"
        secs = (board or {}).get("sectors") or {}
        F = ((board or {}).get("formations") or {}).get("cavalry") or {}
        by = st.get("by_id") or {u["id"]: u for u in st.get("units") or ()}
        own = [by[k] for k, v in (F.get("units") or {}).items() if v.get("sector") == side and k in by]
        es = [by[r["id"]] for r in ((secs.get(side) or {}).get("free_riders") or ()) if r["id"] in by]
        if not es:
            return True
        r = wing_ratio(tac, own, es)
        if r < REPLY1_WING_R:
            say(tac, ("cmd2", side), "cavalry task cover, no hammer %s: own riders %s against free riders %s, "
                "ratio %.2f under %.1f" % (side, "+".join(u["id"] for u in own) or "none",
                                           "+".join(e["id"] for e in es), r, REPLY1_WING_R), st.get("tick") or 0)
            return False
        return True
    except Exception:  # noqa
        return True


def run_holds(tac, st, u, g, nc, foes, own, now):
    """(c) F5 (class cycle) may not replace the run of u that ESC1 (class safety) judges safe now; True = keep it.
    In contact the counter stands (caught)."""
    try:
        AC, ESC, NR = _m("twai_arbclaim"), _m("twai_escape"), _m("twai_noretreat")
        if AC.CLASSES[AC._SRC_CLS.get("F5", "cycle")][0] >= AC.CLASSES[AC._SRC_CLS.get("ESC1", "safety")][0]:
            return False
        if not ESC.ESC1_ON or g is None or g.get("task") not in ESC.TASKS or NR.touching(u, foes):
            return False
        by = st.get("by_id") or {x["id"]: x for x in st.get("units") or ()}
        to = ESC.dest(g, u, by)
        if to is None or ESC._skip(tac, st, u, g, now):
            return False
        res = ESC.can_escape(tac, st, u, to, foes, own, now, (u["id"],))
        if not res or not res[0]:
            return False
        say(tac, ("run", u["id"], nc["id"]), "%s keeps its run (ESC1 safety over F5 cycle): no counter on %s "
            "(%.0f m), %s" % (u["id"], nc["id"], _d(u, nc), res[2]), now)
        return True
    except Exception:  # noqa
        return False


from twai_unitq import dist_pt as _dp


def _ring_foe(tac, st, u, pt, foes, ring):
    """The nearest enemy rider within ring of pt that charges faster than u runs (GEN4 early_cav's rider test; his
    35 m nearness to an own unit is not counted, it flickers), or None. Only missile riders (GEN4's evaders)."""
    G4 = _m("twai_gen4")
    if not G4.GEN4_ON or u.get("kind") != "cav" or G4._role(tac, u) != "missile_cav":
        return None
    best = None
    for e in foes or ():
        if e.get("side") != "E" or not G4._alive(e) or e.get("visible") is False or G4.faster_rider(tac, u, e) is None:
            continue
        d = _dp(pt, (e["x"], e["z"]))
        if d <= ring and (best is None or d < best[1]):
            best = (e, d)
    return best


def hold_point(tac, st, u, pt, foes, now):
    """REPLY1b (one owner): CH1's wait point pt for held rider u, moved straight away from a faster free rider until it
    lies outside SV1's keep ring (GEN4_EVADE_CAV_M x SV1_KEEP_F), at most REPLY1B_SHIFT_M. CH1 walked the rider back
    into the ring SV1 had just left (fx1 scene 4: CH1 wait / SV1 escape in turns at 120 m)."""
    try:
        if not (REPLY1_ON and REPLY1B_ON):
            return pt
        ring = _m("twai_gen4").GEN4_EVADE_CAV_M * _m("twai_skirmevade").SV1_KEEP_F
        f = _ring_foe(tac, st, u, pt, foes, ring)
        if f is None:
            return pt
        e, d = f
        k = min(ring - d, REPLY1B_SHIFT_M) / max(d, 1.0)
        out = (pt[0] + (pt[0] - e["x"]) * k, pt[1] + (pt[1] - e["z"]) * k)
        say(tac, ("hold", u["id"], e["id"]), "%s holds at (%d, %d), not at its spear point (%d, %d): %s charges faster "
            "and is %d m from it" % (u["id"], round(out[0]), round(out[1]), round(pt[0]), round(pt[1]), e["id"], d), now)
        return out
    except Exception:  # noqa
        return pt


def help_span(tac, st, g, x, foes):
    """REPLY1b: the whole help ride of the general g on enemy x in seconds (twai_forecast decide span): the way there
    (twai_forecast.eta), FC_FIGHT_S and the way back from x to his place (twai_genradius.home, else where he stands).
    None when off or not known (the forecast then keeps its 25 s window)."""
    try:
        if not (REPLY1_ON and REPLY1B_ON):
            return None
        FC, NR = _m("twai_forecast"), _m("twai_noretreat")
        there, v = FC.eta(tac, g, x, foes or ()), NR.speed(tac, g)
        if there is None or not v:
            return None
        try:
            home = _m("twai_genradius").home(tac, st, g)
        except Exception:  # noqa
            home = None
        home = home or (g["x"], g["z"])
        return there + FC.FC_FIGHT_S + _dp(home, (x["x"], x["z"])) / v
    except Exception:  # noqa
        return None


def _reach(tac, e, pt, within):
    """True when enemy e reaches the point pt within `within` s at its run speed."""
    v = _m("twai_noretreat").speed(tac, e)
    return bool(v) and _dp((e["x"], e["z"]), pt) / v <= within


def leaves_open_units(tac, st, u, now):
    """REPLY1b (b for the escort and the line): what own unit u's move away leaves open, as text, or None. The GE4
    escort while free enemy shock or melee riders (free_cav, also those that win their fight within REPLY1_BOARD_S)
    reach the general within REPLY1_BOARD_S, or a line 1 unit with a neighbour while free enemies reach its slot
    within REPLY1_BOARD_S: the own units that stay there (within REPLY1B_NEAR_M, not in melee, without u) against
    those enemies (wing_ratio) under REPLY1_WING_R. The CMD5 gate (twai_cmdhelp._why) refuses the strike, help, hunt
    or loan then. Never raises ((None, [])). Returns (text, the own units that stay and stand open): step 3 of the
    cavalry leader design (twai_jobvalue) reads their value."""
    try:
        if not (REPLY1_ON and REPLY1B_ON) or u is None:
            return None, []
        T, NR = _m("twai_tactics"), _m("twai_noretreat")
        by = st.get("by_id") or {x["id"]: x for x in st.get("units") or ()}
        own = [x for x in tac.own(st) if x["id"] != u["id"] and not x.get("routing")]
        foes = [e for e in by.values() if e.get("side") not in (None, "A") and not e.get("routing")
                and e.get("visible") is not False and (e.get("men") or 0) > 0]
        place, what, es = None, None, []
        GP = _m("twai_genpos")
        g = next((x for x in own if tac.is_general(x)), None)
        if g is not None and GP.on(tac) and GP._escort_id(tac) == u["id"]:
            pt = (g["x"], g["z"])
            es = [e for e in foes if T.is_cav(tac.db.role_of(e)) and tac.db.role_of(e) != "missile_cav"
                  and free_cav(tac, st, e, own + [u], REPLY1_BOARD_S, True) and _reach(tac, e, pt, REPLY1_BOARD_S)]
            place, what = pt, "GE4 escort of the general %s" % g["id"]
        if not es and u in tac.with_role(st, "line1"):
            pt = (u["x"], u["z"])
            nb = [x for x in tac.with_role(st, "line1") if x["id"] != u["id"] and not x.get("routing")
                  and _dp((x["x"], x["z"]), pt) <= REPLY1B_NEAR_M + float(x.get("width") or 0)]
            if nb:
                es = [e for e in foes if not T.is_missile(tac.db.role_of(e)) and not NR.touching(e, own + [u])
                      and _reach(tac, e, pt, REPLY1_BOARD_S)]
                place, what = pt, "line 1 slot beside %s" % "+".join(sorted(x["id"] for x in nb))
        if not es:
            return None, []
        stay = [x for x in own if _dp((x["x"], x["z"]), place) <= REPLY1B_NEAR_M and not NR.touching(x, foes)]
        r = wing_ratio(tac, stay, es)
        if r >= REPLY1_WING_R:
            return None, []
        why = "%s: %s reach it within %.0f s, what stays %s, ratio %.2f under %.1f" % (
            what, "+".join(sorted(e["id"] for e in es)), REPLY1_BOARD_S, "+".join(x["id"] for x in stay) or "none", r,
            REPLY1_WING_R)
        say(tac, ("open", u["id"]), "%s stays (%s)" % (u["id"], why), now)
        return why, stay
    except Exception as ex:  # noqa
        say(tac, ("err", "open"), "leaves_open error %s: %s" % (type(ex).__name__, ex), now or 0)
        return None, []


def leaves_open(tac, st, u, now):
    """leaves_open_units without the units: the text or None (the CMD5 gate and the callers before step 3)."""
    return leaves_open_units(tac, st, u, now)[0]
