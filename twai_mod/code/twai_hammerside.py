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
        ex.status[u["id"]] = "HS1: rides round the spears of %s to its side or rear (no charge into the front)" % t["id"]
        return ("move", p[0], p[1], "run", SPG._bearing_to(p, _p(t)))
    except Exception:  # noqa
        return None
