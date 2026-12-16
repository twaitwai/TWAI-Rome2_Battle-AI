"""twai_hammerside.py - HS1: Claude says who hits whom, TWAI's own rear job picks the way; far or rallied foot is no
end of his line for the hammer arc.

Owner 01.12., session 20261201_000321 battle 3 (GL 1071 to 2304, TWAI defends): at 00:34:30 Claude sent A1.1 (general)
and A1.5 (javelin riders, ammunition spent) into the rear of his general E1.1 at (122,-224), cut off in melee with A1.4.
Both rode "Hammer: outwards around E1.1" to the far end of his line instead (A1.1 to (152,257), A1.5 to (165,165)),
past his rallied routers E1.6 / E1.7 at (106,142) / (109,77), and the directive ran out before they arrived.
Cause: Tactician.directive_groups ran its own hammer arc (flank_order, _hammer_route) with the side taken from where
OUR rider stood (+z), and the arc went FLANK_OUT past the end of his foot line on that side, made by the far rallied
units. Owner: "TWAI already does this by itself, so Claude does not have to do it in addition"; "the rear is more
effective, when it is free"; far or rallied foot is no line end for the normal hammers either.

1. Directive (switch HS1_ON, hook in directive_groups, cavalry branch: attack_from or a spear target): the rider gets
   the order TWAI gives its own idle hammer riders (Tactician.free_group kind "hammer": attack, attack_from rear, run).
   The executor's existing chain picks the way: FL1 gate (free target: frontal or wait), FR1 (pikes and phalanx walk
   round), Executor.flank_point (in front of the target: its flank point first, then the rear point; OS1 side free of
   own units; FLANK_CONTACT / FLANK_TIMEOUT attack), PA1 path round unit blocks, SP1 guard (no spear front charge).
   No tactician arc for a directive any more.
2. Normal hammers (hook in flank_order after enemy_line): the body for the arc (_hammer_route end_lat) keeps only his
   foot of his line. Core = his foot within HS1_CORE_M of an own unit, rallied units never core. The line grows from
   the core unit by unit while the gap to a line unit is at most HS1_FAR_M (HS1b fix: a long line keeps its far end);
   a rallied router (H1 rally_at, or seen routing here) joins only within HS1_RALLY_M of a line unit and links nothing.
   No core: the body as before.
3. Rear way (HS1 fix 15.12., rear_way in Executor.attack_order). Fix 15.12. (session 20261215_083702, switch
   HS1_STUCK_ON): the side points of a spear in a village gap mouth lay in houses, the engine did not carry the move
   out and the riders stood for minutes. A point in a house goes to the nearest open point on its circle (village model
   from st["vil1_model"]); a rider still for HS1_STUCK_S under the rear way drops it for SP2_SET_S (ex._hs1w).
State tac._hs1 {"routed": his ids seen routing, "said": {uid: target}}. Log "HS1: ..." once per directive target.
Never raises: any error returns the old value and logs "HS1 error: ..." at most once per minute."""
import math

HS1_ON = True               # owner bug 01.12.: Claude says who on whom, TWAI's rear job rides; no far line ends
HS1_CORE_M = 35.0           # his foot this close to an own unit is in melee: the core of his line (FL1_BOUND_M)
HS1_FAR_M = 150.0           # his foot cut off from every unit of his line by more than this is no line end
HS1_RALLY_M = 100.0         # a rallied router counts as his line only this close to a line unit
HS1_ERR_S = 60              # an error is logged at most once per this many seconds
HS1_REAR_WAY_ON = True      # HS1 fix 15.12.: a rear job never turns into a charge at a spear or pike front (off: old)
HS1_MELEE_M = 10.0          # HS1 fix: a rider this close to the target is in the melee already, no way round any more
HS1_STUCK_ON = True         # HS1 fix 15.12. (session 20261215_083702): a still rider drops the rear way (off: old)
HS1_STUCK_S = 10            # ... after this many s within HS1_STUCK_M (above twai_exec STUCK_TICKS 8: one resend first)
HS1_STUCK_M = 8.0           # ... "still" = moved less than this from where the clock started (twai_exec STUCK_REPORT_DIST)
HS1_STUCK_GAP_S = 3         # ... a rider not under the rear way this long starts a new clock
HS1_HOUSE_ON = True         # HS1 fix 15.12.: side and rear points in a village house move to an open point (off: old)
HS1_HOUSE_STEP_DEG = 15.0   # a side point in a house: other points on the same circle, this many degrees apart


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


def _mem(tac):
    m = tac.__dict__.get("_hs1")
    if m is None:
        m = tac._hs1 = {"routed": set(), "said": {}}
    return m


def _err(tac, what, ex):
    try:
        m = _mem(tac)
        now = getattr(tac, "tick", 0) or 0
        if now - m.get("err_t", -10 ** 9) >= HS1_ERR_S:
            m["err_t"] = now
            tac.log("HS1 error: %s: %s" % (what, ex))
    except Exception:  # noqa
        pass


def _rallied(tac, m, e):
    if e["id"] in m["routed"]:
        return True
    mem = getattr(getattr(tac, "h1", None), "mem", None)
    rec = mem.get(e["id"]) if isinstance(mem, dict) else None
    return rec is not None and getattr(rec, "rally_at", None) is not None


def line_body(tac, st, body):
    """flank_order: his foot line for the hammer arc without far or rallied units (the old body without a core)."""
    try:
        m = _mem(tac)
        m["routed"].update(x["id"] for x in st["units"] if x.get("side") == "E" and x.get("routing"))
        own = [_p(a) for a in tac.own(st)]
        core = [e for e in body if not e.get("routing") and any(_d(_p(e), a) < HS1_CORE_M for a in own)]
        core = [e for e in core if not _rallied(tac, m, e)] or core   # a rallied unit in a pursuit fight is no core
        if not core:
            return body
        # HS1b: the line grows from the core unit by unit (gap HS1_FAR_M), so a long line keeps its far end; only
        # foot cut off from it by more than HS1_FAR_M is no line end. Rallied units join only near it, never link.
        kept, rest = list(core), [e for e in body if e not in core and not _rallied(tac, m, e)]
        grow = True
        while grow:
            add = [e for e in rest if any(_d(_p(e), _p(k)) <= HS1_FAR_M for k in kept)]
            rest = [e for e in rest if e not in add]
            kept += add
            grow = bool(add)
        line = list(kept)
        kept += [e for e in body if e not in line and _rallied(tac, m, e)
                 and any(_d(_p(e), _p(k)) <= HS1_RALLY_M for k in line)]
        return [e for e in body if e in kept] or body
    except Exception as ex:  # noqa
        _err(tac, "line_body", ex)
        return body


def job(tac, u, t):
    """directive_groups: Claude's cavalry attack as TWAI's own rear job (Tactician.free_group kind "hammer")."""
    uid, tid = u["id"], t["id"]
    g = tac.free_group(uid, tid, "hammer")
    __import__("twai_arb5rider").offer(tac, uid, "HS1", g, "rear", tid, None)   # ARB5 fix 15.12.: the resolver values it
    try:
        m = _mem(tac)
        tac.notes[uid] = "rides into the rear of %s (TWAI's rear job picks the way, HS1)" % tid
        if m["said"].get(uid) != tid:
            m["said"][uid] = tid
            tac.log("HS1: %s on %s: Claude's target, TWAI's rear job picks the way (flank point, rear point, "
                    "path round blocks), no tactician arc" % (uid, tid))
    except Exception as ex:  # noqa
        _err(tac, "job", ex)
    return g


def _xlog(ex, text):
    """Executor-side log line through the general log the commander hands to PJ2 every tick (twai_pilanow.mark)."""
    try:
        log = getattr(getattr(ex, "pj2", None), "log", None)
        if log is not None:
            log(text)
    except Exception:  # noqa
        pass


def _house_fn(st):
    """in_house(x, z) of the village model when a village tick published it (st["vil1_model"]), else None."""
    vm = (st or {}).get("vil1_model") if (st or {}).get("vil1") else None
    return getattr(vm, "in_house", None)


def open_point(st, t, u, p):
    """HS1 fix 15.12.: the side or rear point p, or when it lies in a house (village model) the nearest point to the
    rider on the same circle round t, off its spear front (SP1_FRONT_DEG) and outside the houses. None: no open point."""
    import twai_spearguard as SPG
    inh = _house_fn(st) if HS1_HOUSE_ON else None
    if inh is None or not inh(p[0], p[1]):
        return p
    tp, f = _p(t), SPG._face(t)
    if f is None:
        return None
    r = max(_d(tp, p), 1.0)
    cands = []
    for k in range(int(360.0 / HS1_HOUSE_STEP_DEG)):
        a = math.radians(k * HS1_HOUSE_STEP_DEG)
        q = (tp[0] + r * math.sin(a), tp[1] + r * math.cos(a))
        if SPG._angle(f, (q[0] - tp[0], q[1] - tp[1])) >= SPG.SP1_FRONT_DEG and not inh(q[0], q[1]):
            cands.append(q)
    return min(cands, key=lambda q: _d(q, _p(u))) if cands else None


def _stuck(ex, u, t, st):
    """HS1 fix 15.12.: True when the rear way to t is dropped for u: the rider stood within HS1_STUCK_M for HS1_STUCK_S
    under it (an order the engine does not carry out), then for twai_cavspear SP2_SET_S. State ex._hs1w (per battle)."""
    if not HS1_STUCK_ON:
        return False
    import twai_cavspear as CSP
    w = ex.__dict__.setdefault("_hs1w", {"run": {}, "ban": {}})
    now, uid, tid, here = st.get("tick") or 0, u["id"], t["id"], _p(u)
    b = w["ban"].get((uid, tid))
    if b is not None:
        if now < b:
            return True
        del w["ban"][(uid, tid)]
    r = w["run"].get(uid)
    if r is None or r[0] != tid or now - r[3] > HS1_STUCK_GAP_S or _d(here, (r[1], r[2])) > HS1_STUCK_M:
        w["run"][uid] = [tid, here[0], here[1], now, now]   # target, start x z, last seen, clock start
        return False
    r[3] = now
    if now - r[4] < HS1_STUCK_S:
        return False
    ban = getattr(CSP, "SP2_SET_S", 30)
    w["ban"][(uid, tid)] = now + ban
    w["run"].pop(uid, None)
    _xlog(ex, "HS1 fix: %s stuck on the rear way to %s (moved under %.0f m in %d s at (%.0f, %.0f)): no rear way to it "
              "for %d s, the old chain decides" % (uid, tid, HS1_STUCK_M, now - r[4], here[0], here[1], ban))
    return True


def rear_way(ex, u, m, t, foes, st, g):
    """Executor.attack_order, before the run-up logic: a rear or flank job (attack_from) on a spear or pike unit whose
    front faces the rider gets a move to its side (SP1 side point, then behind its front) instead of the plain attack.
    Flank_point and SP1's guard both give up inside their contact range (35 m / 25 m), so a rider that waited close in
    front of the spears charged straight in (iv3 I4, 15.12.). None: the old chain goes on. Never raises."""
    try:
        if not HS1_REAR_WAY_ON or not HS1_ON or t is None or u.get("kind") != "cav" or t.get("routing"):
            return None
        if not (g or {}).get("attack_from") or (g or {}).get("keep_range_m"):
            return None
        import twai_spearguard as SPG
        if not SPG.SP1_ON or _d(_p(u), _p(t)) < HS1_MELEE_M or not SPG.spear_front(t, u, st):
            return None
        p = SPG._side_point(t, u)
        if _d(_p(u), p) < SPG.SP1_REACHED_M:
            p = SPG._side_point(t, u, deep=True)
        if HS1_STUCK_ON:   # HS1 fix 15.12.: no point in a house, no rider that stands still under the rear way
            q = open_point(st, t, u, p)
            far = _d(_p(u), _p(t)) >= SPG.SP1_CONTACT_M   # closer: the old chain charges the front (iv3 I4), keep it
            if far and (q is None or _stuck(ex, u, t, st)):
                return None
            p = q or p
        ex.status[u["id"]] = "HS1: rides round the spears of %s to its side or rear (no charge into the front)" % t["id"]
        return ("move", p[0], p[1], "run", SPG._bearing_to(p, _p(t)))
    except Exception:  # noqa
        return None
