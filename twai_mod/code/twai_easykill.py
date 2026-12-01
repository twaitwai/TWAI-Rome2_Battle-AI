"""twai_easykill.py - EK1 (GT2, game test 20261129_172557 battle 2): never pass up an easy kill with a good ratio.

Why: the player's general E1.1 (29 men) and his javelin rider E1.2 rode alone round TWAI's army from the south to join
his reinforcements in the north east (17:44:00 to 17:45:30). "CMD4: cavalry group screens against E1.1, E1.2 (ratio
2.77 without the general, needs 1.5): A1.4, A1.5" at 17:44:56: the cavalry leader charges only when an enemy rider
commits (melee, bound, within 40 m, closing in), so A1.4 (Tarantine riders, 83 men, 7.5 m/s against his general's
6.5 m/s) and A1.5 only screened for 31 s until his second general E1.3 came near ("falls back (ratio 0.82)").
Owner rule: the power ratio of the units that really take part decides; never pass up an easy kill with a good ratio.

Rule (hook in twai_cmdcav._apply, hold and screen state, only when no enemy rider commits; switch EK1_ON):
- The group rides without the general (CMD4 mode solo: "the general is more important") and its ratio (CMD4's value
  of this tick) is at least EK1_RATIO.
- A target among the free enemy riders in reach of the group (CMD4's ens), his general first, then the weakest
  (Tactician.power), then the nearest, that is
  - catchable: a melee rider of the group (not a javelin skirmisher) runs at least as fast as the target (speed_run
    of the unit json), and reaches it within EK1_REACH_S;
  - alone: no other enemy unit (not routing, known) within EK1_ALONE_M of it, and none that reaches it before the strike
    is over (its ETA at least the group's ETA plus EK1_FIGHT_S); his riders of the group itself do not count.
- Then CMD4 charges that target (its charge orders: melee riders attack at a run, skirmishers keep firing while it is
  free); the target is kept while it lives, does not rout and stays in reach, as for a committing rider.
Log through CMD4: "cavalry group charges E1.1 (easy kill: ratio 2.77, alone (nearest other enemy 260 m), A1.4 7.5 vs
6.5 m/s, in 14 s); ...". Never raises ((None, None)). No import of twai_tactics.
"""
import math
import sys

EK1_ON = True            # GT2: new switch on (owner 29.11.: build it, he turns it off if his test shows a problem)
EK1_RATIO = 2.0          # chosen by us: the owner's "good ratio" (CMD4 with the general 2.0, CS1 superiority 2.0)
EK1_ALONE_M = 200.0      # chosen by us: no other enemy unit within this of the target
EK1_FIGHT_S = 20.0       # chosen by us: the strike lasts about this long; help that comes later does not count
EK1_REACH_S = 30.0       # chosen by us: a melee rider of the group reaches the target within this


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _speed(tac, u):
    try:
        return float((tac.db.get(u["type"]) or {}).get("speed_run") or 0.0)
    except Exception:  # noqa: BLE001
        return 0.0


def _power(tac, u):
    try:
        return float(tac.power(u))
    except Exception:  # noqa: BLE001
        return float(u.get("men") or 0)


def _general(tac, u):
    try:
        return bool(tac.is_general(u))
    except Exception:  # noqa: BLE001
        return bool(u.get("general"))


def _eta(ctx, u, p):
    try:
        return float(ctx.eta(u, p))
    except Exception:  # noqa: BLE001
        v = _speed(ctx.tac, u) or 1.0
        return _d(_p(u), p) / v


def pick(ctx, team, ens, r, now=None):
    """(enemy, why) for an easy kill of the CMD4 group, else (None, None). Never raises."""
    if not EK1_ON:
        return None, None
    try:
        return _pick(ctx, team, ens, r)
    except Exception as e:  # noqa: BLE001
        try:
            if not ctx.tac.__dict__.get("_ek1_err"):
                ctx.tac.__dict__["_ek1_err"] = True
                ctx.tac.log("EK1 error: %s" % e)
        except Exception:  # noqa: BLE001
            pass
        return None, None


def _pick(ctx, team, ens, r):
    if not team or not ens or r is None or r < EK1_RATIO:
        return None, None
    tac = ctx.tac
    if any(_general(tac, u) for u in team):
        return None, None   # only the riders without the general (CMD4 mode solo): the general is more important
    C4 = _mod("twai_cmdcav")
    melee = [u for u in team if not C4._skirm(tac, u)]
    if not melee:
        return None, None
    prey = {e["id"] for e in ens}
    others = [o for o in getattr(ctx, "fight", None) or () if o["id"] not in prey and not o.get("routing")]
    order = sorted(ens, key=lambda e: (not _general(tac, e), _power(tac, e),
                                       min(_d(_p(e), _p(u)) for u in melee), e["id"]))
    for e in order:
        if e.get("routing") or e.get("visible") is False:
            continue
        ve = _speed(tac, e)
        fast = [u for u in melee if _speed(tac, u) >= ve]
        if not fast:
            continue
        a = min(fast, key=lambda u: (_eta(ctx, u, _p(e)), u["id"]))
        t_in = _eta(ctx, a, _p(e))
        if t_in > EK1_REACH_S:
            continue
        near = min((_d(_p(o), _p(e)) for o in others), default=None)
        if near is not None and near <= EK1_ALONE_M:
            continue
        if any(_eta(ctx, o, _p(e)) < t_in + EK1_FIGHT_S for o in others):
            continue
        return e, "easy kill: ratio %.2f, alone (nearest other enemy %s), %s %.1f vs %.1f m/s, in %d s" % (
            r, "none" if near is None else "%d m" % round(near), a["id"], _speed(tac, a), ve, round(t_in))
    return None, None
