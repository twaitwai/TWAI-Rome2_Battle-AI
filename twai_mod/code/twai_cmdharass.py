"""twai_cmdharass.py - CMD4e (owner decision 06.12. "1D", part C): missile riders skirmish in the stand-off.

Why: game test 20261206_000910 battle 2 (field attack). In the stand-off (CMD2 "break the stand-off", SO1 up to 265 s)
the javelin riders waited as hammers: A1.5 (Equites Campaniae, 450 javelins) "Hammer right waits" until 00:38:21,
A1.4 "Hammer left waits" from 00:27:30 to 00:39:31 (trace 117 and 137 samples). Tactician.hammer_groups starts a
hammer only with line 1 contact in the phase engage; the CMD4a group forms only against enemy riders that reach its
skirmisher (it stayed in hold); CMD2's cavalry task ("cover", "wait") had no reader. Existing skirmish behaviour is
reused, not rebuilt: CMD4a's fire attack (_attack with keep_range_m) switches SK1's game skirmish mode on (one fire
attack, the game kites), SV1/SV2/SV3 evade enemy melee units, ESC1 judges every run, SP1 never makes a keep range
attack a melee charge.

Board (CMD2, twai_cmdgoal.formation_tasks): under the army goal "break the stand-off" the formation "cavalry" that
holds a missile rider (json role missile_cav) with ammunition gets "skirmish <main or centre>" (task()).
Leader (hook at the end of twai_cmdcav.apply, field step, only while the CMD4a group is in hold; members from CMD4a's
candidates(): the cavalry formation, no Claude group, no CMD5 loan, no exit or emergency claim, no ADV45 hint, not
wavering, not in melee with foot): a missile rider (json role missile_cav, ammunition left, not the general) whose
group this tick is its hammer wait ("Hammer left waits", "Hammer right waits") or its own sortie rides sorties:
  out   it rested CMD4E_REST_S at its slot, his nearest visible melee foot (no rider, elephant, missile or artillery
        unit) lies within CMD4E_REACH_M of the slot and no free enemy rider (CH1's free list) is within CMD4E_SAFE_M
        of the unit or of that target: a fire attack "Cav group <uid> skirmishes <eid>" (CMD4a's _attack);
  back  a free enemy rider within CMD4E_ABORT_M of the unit (abort), the ammunition spent, the target gone with no
        safe other one, CMD4E_FIRE_S after it first came within its range + CMD4E_PAD_M, CMD4E_OUT_S after the start,
        or the goal or task gone: a run to its slot "Cav group <uid> rides back" (the hammer wait point of this
        tick); an SV1/SV2 evade on the way is kept and counts as back;
  rest  within CMD4E_AT_M of the slot or after CMD4E_BACK_S: the unit is free again (its hammer wait holds it).
A unit whose group is no longer its hammer wait, its sortie or an SV evade (another writer took it, the hammer
started) leaves CMD4e at once. CMD4e never writes tac._cmd4 (state, members, answered riders): twai_cmdcav.answers
stays False for every enemy rider, so a sortie never relaxes ML1's protection of the missile foot (CMD7b's relax).
CMD8a: a unit out or riding back is held for the writers ("cavalry", held()).
Log "CMD4e: A1.5 rides out on E1.3 (no free enemy rider within 250 m)", "CMD4e: A1.5 rides back (E1.6 140 m)",
"CMD4e: A1.5 rests at its slot"; one line per change; one "CMD4e error" line per battle. State tac._cmd4e.
Switch CMD4E_ON (False: the board task and the riders exactly as before). Never raises.
CMD4f (twai_cmdbait, switch CMD4F_ON): the board task "bait <sector>" runs the same sorties in any bait goal, on the
bait target only (only()); a sortie rides back at once when the bait ends (abort()); held() also names CMD4f's strike
waiters for CMD8a.
"""
import math
import sys

CMD4E_ON = True          # owner decision 06.12. "1D" (new switches on)
CMD4E_SAFE_M = 250.0     # guessed, owner to check: no free enemy rider this close to the rider or its target at the start
CMD4E_ABORT_M = 150.0    # guessed, owner to check (= CMD7_THREAT_M, MS3, MS1, CMD5): a free enemy rider this close aborts
CMD4E_REACH_M = 400.0    # guessed, owner to check: the target lies at most this far from the slot
CMD4E_PAD_M = 10.0       # in range = within the rider's range + this
CMD4E_FIRE_S = 20        # guessed, owner to check: it throws this long after it first came in range, then rides back
CMD4E_OUT_S = 60         # guessed, owner to check: a sortie lasts at most this long
CMD4E_REST_S = 15        # guessed, owner to check: it rests this long at its slot before the next sortie
CMD4E_AT_M = 30.0        # this close to its slot the ride back is over
CMD4E_BACK_S = 40        # a ride back ends at the latest after this
CMD4E_FRESH_S = 2        # the board may be this old (SPD1 window, as CMD7a)

STANDOFF = "break the stand-off"
TASK = "skirmish "
WAITS = ("Hammer left waits", "Hammer right waits")
PREFIX = "Cav group "
NOT_TARGET = ("missile_inf", "javelin_inf", "missile_cav", "artillery", "elephant", "chariot")
INF = float("inf")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa: BLE001
        return None


def _ammo(u):
    return not (u.get("ammo") is not None and u["ammo"] <= 0)


# ---------------------------------------------------------------- board (CMD2)
def task(tac, st, F, goal, main, t):
    """twai_cmdgoal.formation_tasks hook: "skirmish <main or centre>" for a cavalry formation with a missile rider that
    has ammunition under the stand-off goal, else t."""
    if not CMD4E_ON or goal != STANDOFF:
        return t
    try:
        by = st.get("by_id") or {}
        for uid in F.get("members") or ():
            u = by.get(uid)
            if u is not None and _role(tac, u) == "missile_cav" and _ammo(u) and not tac.is_general(u):
                return TASK + (main or "centre")
    except Exception:  # noqa: BLE001
        pass
    return t


# ---------------------------------------------------------------- memory, log
def _mem(tac, now):
    m = tac.__dict__.get("_cmd4e")
    if not isinstance(m, dict) or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_cmd4e"] = {"tick": None, "u": {}, "err": False}
    m["tick"] = now
    return m


def _err(tac, e):
    try:
        m = tac.__dict__.get("_cmd4e")
        if isinstance(m, dict) and m.get("err"):
            return
        if isinstance(m, dict):
            m["err"] = True
        else:   # an error before the first memory of this battle: one line all the same
            tac.__dict__["_cmd4e"] = {"tick": None, "u": {}, "err": True}
        tac.log("CMD4e error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _window(tac, now):
    try:
        return _mod("twai_gamespeed").window(tac, CMD4E_FRESH_S, now)
    except Exception:  # noqa: BLE001
        return CMD4E_FRESH_S


def _active(tac, now):
    """True when the fresh board's goal is the stand-off with the cavalry's skirmish task."""
    b = getattr(tac, "board", None)
    if not isinstance(b, dict) or not isinstance(b.get("goal"), dict) or b.get("tick") is None:
        return False
    if not 0 <= now - b["tick"] <= _window(tac, now):
        return False
    g = b["goal"]
    cav = str((g.get("formations") or {}).get("cavalry") or "")
    if _mod("twai_cmdbait").on_task(cav):   # CMD4f: the bait task runs the same sorties (twai_cmdbait.CMD4F_ON)
        return True
    return g.get("army") == STANDOFF and cav.startswith(TASK)


def held(tac, uid, now):
    """CMD8a (twai_cmdroute): "CMD4e <state>" while uid is out or rides back (this tick or the last), else None."""
    if not CMD4E_ON:
        return None
    w = _mod("twai_cmdbait").held(tac, uid, now)   # CMD4f: a strike waiter of the bait plan (twai_cmdbait.CMD4F_ON)
    if w:
        return w
    m = tac.__dict__.get("_cmd4e")
    r = (m.get("u") or {}).get(uid) if isinstance(m, dict) else None
    if r and r.get("st") in ("out", "back") and r.get("seen") is not None \
            and 0 <= (now or 0) - r["seen"] <= _window(tac, now or 0):
        return "CMD4e %s" % ("sortie on %s" % r.get("tgt") if r["st"] == "out" else "ride back")
    return None


# ---------------------------------------------------------------- hook: twai_cmdcav.apply
def apply(tac, st, groups, foes):
    """End of twai_cmdcav.apply (field step): the stand-off sorties of the missile riders. Never raises."""
    if not CMD4E_ON:
        return
    try:
        _apply(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def _rng(tac, st, u):
    try:
        r = _mod("twai_pilanow").rng(u, dict(st, pj2_db=getattr(tac, "db", None)))
    except Exception:  # noqa: BLE001
        r = None
    if not r:
        r = ((tac.db.get(u["type"]) or {}).get("missile") or {}).get("range") or u.get("range")
    return float(r or 0.0)


def _targets(tac, ctx):
    CH = _mod("twai_cavhold")
    return [e for e in ctx.fight if not CH.rider(tac, e) and _role(tac, e) not in NOT_TARGET
            and e.get("kind") != "ship"]


def _rider_near(ctx, pts, radius):
    """(distance, rider) of the nearest free enemy rider within radius of any of the points, or None."""
    best = None
    for e in ctx.free:
        dd = min(_d(_p(e), p) for p in pts)
        if dd <= radius and (best is None or dd < best[0]):
            best = (dd, e)
    return best


def _set(tac, r, uid, now, state, text):
    r["st"], r["t0"] = state, now
    if state != "out":
        r["in"] = None
    tac.log("CMD4e: %s %s" % (uid, text))


def _apply(tac, st, groups, foes):
    now = st.get("tick") or 0
    m = _mem(tac, now)
    C4, CH = _mod("twai_cmdcav"), _mod("twai_cavhold")
    m4 = tac.__dict__.get("_cmd4")
    on = _active(tac, now) and isinstance(m4, dict) and m4.get("state") == "hold"
    ctx = CH.Ctx(tac, st, {"u": {}})
    cand = C4.candidates(ctx, groups, now) if on else {}
    seen = set()
    for uid, r in list(m["u"].items()):
        u = ctx.by.get(uid)
        g = next((x for x in groups if uid in (x.get("units") or ())), None)
        name = str((g or {}).get("name") or "")
        if u is None or not tac.alive(u) or g is None:
            m["u"].pop(uid, None)
            continue
        if name.startswith(C4.KEEP):   # an SV1/SV2 evade: kept, it counts as the way back
            if r["st"] == "out":
                _set(tac, r, uid, now, "back", "evades (%s), then back to its slot" % name)
            r["seen"] = now
            seen.add(uid)
            continue
        if not name.startswith(WAITS):
            if r["st"] in ("out", "back"):
                tac.log("CMD4e: %s leaves the skirmish (%s)" % (uid, name or "no group"))
            m["u"].pop(uid, None)
            continue
        r["slot"] = list(g.get("to") or r.get("slot") or _p(u))
    for uid, (u, g, keep) in sorted(cand.items()):
        name = str((g or {}).get("name") or "")
        if keep or not name.startswith(WAITS) or uid in seen or tac.is_general(u) or _role(tac, u) != "missile_cav":
            continue
        if _mod("twai_cmdbait").busy_rider(tac, uid, now):   # CMD4f: under "bait" a JG1 hunter keeps its hunt
            continue
        r = m["u"].setdefault(uid, {"st": "rest", "t0": now - CMD4E_REST_S, "tgt": None, "in": None,
                                    "slot": list(g.get("to") or _p(u)), "seen": None})
        r["slot"] = list(g.get("to") or r["slot"])
        seen.add(uid)
        _unit(tac, st, ctx, groups, m, r, u, now)
    for uid, r in list(m["u"].items()):   # not a candidate this tick (CMD4a active, the goal gone, a loan ...)
        if uid in seen:
            continue
        u = ctx.by.get(uid)
        if r["st"] == "out" or (r["st"] == "back" and u is not None):
            if r["st"] == "out":
                _set(tac, r, uid, now, "back", "rides back (%s)" % ("goal or task gone" if not on else "not free"))
            if u is not None and _d(_p(u), r["slot"]) > CMD4E_AT_M and now - r["t0"] < CMD4E_BACK_S:
                C4._put(groups, {uid: C4._move(tac, u, r["slot"], _face(tac, r["slot"]), "rides back", run=True)})
                r["seen"] = now
                continue
        m["u"].pop(uid, None)


def _face(tac, p):
    try:
        fwd = tac.axes()[0]
    except Exception:  # noqa: BLE001
        fwd = (0.0, 1.0)
    return (p[0] + fwd[0] * 100.0, p[1] + fwd[1] * 100.0)


def _unit(tac, st, ctx, groups, m, r, u, now):
    """One missile rider: rest, out or back (module text)."""
    C4 = _mod("twai_cmdcav")
    uid = u["id"]
    slot = tuple(r["slot"])
    r["seen"] = now
    targets = _mod("twai_cmdbait").only(tac, _targets(tac, ctx), now)   # CMD4f: under "bait" the bait target only
    if r["st"] == "rest":
        if now - r["t0"] < CMD4E_REST_S or not _ammo(u):
            return
        near = [e for e in targets if _d(_p(e), slot) <= CMD4E_REACH_M]
        if not near:
            return
        e = min(near, key=lambda x: (_d(_p(x), slot), x["id"]))
        hot = _rider_near(ctx, (_p(u), _p(e)), CMD4E_SAFE_M)
        if hot is not None:
            return
        r["tgt"], r["in"] = e["id"], None
        _set(tac, r, uid, now, "out", "rides out on %s (no free enemy rider within %d m)" % (e["id"], CMD4E_SAFE_M))
    if r["st"] == "out":
        hot = _rider_near(ctx, (_p(u),), CMD4E_ABORT_M)
        e = ctx.by.get(r.get("tgt") or "")
        why = None
        if hot is not None:
            why = "%s %d m" % (hot[1]["id"], round(hot[0]))
        elif not _ammo(u):
            why = "no ammunition"
        elif now - r["t0"] >= CMD4E_OUT_S:
            why = "sortie over (%d s)" % CMD4E_OUT_S
        elif r.get("in") is not None and now - r["in"] >= CMD4E_FIRE_S:
            why = "volleys done (%d s in range)" % CMD4E_FIRE_S
        elif e is None or e not in targets:
            near = [x for x in targets if _d(_p(x), slot) <= CMD4E_REACH_M
                    and _rider_near(ctx, (_p(x),), CMD4E_SAFE_M) is None]
            if near:
                e = min(near, key=lambda x: (_d(_p(x), _p(u)), x["id"]))
                r["tgt"] = e["id"]
            else:
                why = "target gone"
        why = _mod("twai_cmdbait").abort(tac, now) or why   # CMD4f: the bait ended on the board: back at once
        if why is None:
            if r.get("in") is None and _d(_p(u), _p(e)) <= _rng(tac, st, u) + CMD4E_PAD_M:
                r["in"] = now
            C4._put(groups, {uid: C4._attack(tac, st, u, e, "skirmishes", fire=True)})
            return
        _set(tac, r, uid, now, "back", "rides back (%s)" % why)
    if r["st"] == "back":
        if _d(_p(u), slot) <= CMD4E_AT_M or now - r["t0"] >= CMD4E_BACK_S:
            _set(tac, r, uid, now, "rest", "rests at its slot")
            return
        C4._put(groups, {uid: C4._move(tac, u, slot, _face(tac, slot), "rides back", run=True)})
