"""twai_guardmode.py - GRD1 (owner rule C 06.12.: "Blocks and phalanx hold. There is a defence stance in the game (guard
mode): use it where possible.").

In the defence of a walled city a melee foot unit that holds a place gets the game's guard mode while it holds:
- holders: siege roles block (gate block), choke (passage holder), square (square holder), door (SG1 wall door block),
  and the final groups "Fall back A1.x" (the Z13z9/SB2 fall back line) and "Rear guard A1.x" (RG1); phalanx and pike
  blocks (PH1) hold through these roles;
- holding: its final group is a halt, or a move/zone whose point for the unit lies within GRD1_AT_M of it, for
  GRD1_SETTLE_S ticks in a row (arrived, not just passing): then one line o=ID,guard,1;
- leaving: any other order (attack, release, a move farther than GRD1_LEAVE_M, a sally, no holder role any more):
  one line o=ID,guard,0 in the same tick. The gap GRD1_AT_M / GRD1_LEAVE_M and the settle time stop toggle spam.
Only with the bridge call guard (state cap token "guard", Z13y kind with its own crash guard); without it nothing is
sent (logged once). Units SIEGE_GUARD_DOCK already put in guard (tac.extras_sent) are left alone. Melee foot only
(no missiles, cavalry, general, elephants, chariots, artillery, ships).
Hook: Tactician.siege_finish after the Z13y extra lines (final groups; the lines are added after the release filter,
so a released holder still gets its off line). Defence only (siege_def). Logs "GRD1: A1.4 guard mode on (holds: Block
A1.4)" / "off (attack E1.5)", one per change. State tac._grd1. Never raises (no lines on an error, logged once)."""
import math

GRD1_ON = False            # switch GRD1. Off since 07.12.: the bridge has no guard_mode call (game test), and the owner says TWAI already holds the units in place, guard mode would only add complexity
GRD1_AT_M = 15.0           # guess: a hold point this near the unit counts as reached
GRD1_LEAVE_M = 30.0        # guess: a guarded unit keeps the mode while its hold point stays within this
GRD1_SETTLE_S = 2          # ticks in a row in its hold before the mode goes on
HOLD_ROLES = ("block", "choke", "square", "door")
HOLD_GROUPS = ("Fall back ", "Rear guard ")
NOT_ROLES = ("shock_cav", "melee_cav", "missile_cav", "general", "chariot", "missile_inf", "artillery",
             "javelin_inf", "elephant", "ship")   # twai_tactics is_cav / is_missile plus elephant, ship
LBL = "GRD1: "


def _mem(tac):
    m = getattr(tac, "_grd1", None)
    if m is None:
        m = {"on": set(), "ok": {}, "nocap": False, "err": False}
        tac._grd1 = m
    return m


def _foot(tac, u):
    """Melee foot as the siege blocks take it (Tactician.siege_assign fighter)."""
    r = tac.eff_role(u)
    return not (tac.is_general(u) or u.get("kind") in ("cav", "ship") or r in NOT_ROLES)


def _point(g, uid):
    p = next((q for q in g.get("positions") or [] if q.get("unit") == uid), None)
    if p is not None:
        return (p["x"], p["z"])
    return tuple(g["to"][:2]) if g.get("to") else None


def _holder(tac, uid, g):
    """True: uid has a holder role or a holder group name."""
    r = ((getattr(tac, "siege_roles", None) or {}).get(uid) or ("",))[0]
    return r in HOLD_ROLES or bool(g and g.get("name", "").startswith(HOLD_GROUPS))


def _state(tac, u, g, guarded):
    """('hold' | 'leave', why) for the unit's final group."""
    uid = u["id"]
    if g is None:
        return "leave", "no order"
    if not _holder(tac, uid, g):
        return "leave", "%s %s" % (g.get("name", "?"), g.get("task", "?"))
    if uid in (getattr(tac, "sally", None) or ()):
        return "leave", "sally"
    task = g.get("task")
    if task == "halt":
        return "hold", g.get("name", "halt")
    if task in ("move", "zone"):
        p = _point(g, uid)
        if p is None:
            return "leave", "%s without a point" % task
        d = math.hypot(p[0] - u["x"], p[1] - u["z"])
        lim = GRD1_LEAVE_M if guarded else GRD1_AT_M
        if d <= lim:
            return "hold", g.get("name", task)
        return "leave", "%s %.0f m away" % (task, d)
    return "leave", "%s%s" % (task, (" " + str(g["target"])) if g.get("target") else "")


def lines(tac, st, groups):
    """Hook, Tactician.siege_finish: the guard lines of this tick (on and off, one per change). Never raises."""
    if not GRD1_ON:
        return []
    try:
        return _lines(tac, st, groups)
    except Exception as ex:  # noqa: BLE001
        m = _mem(tac)
        if not m["err"]:
            m["err"] = True
            tac.log(LBL + "error %s: %s, no guard lines" % (type(ex).__name__, ex))
        return []


def _lines(tac, st, groups):
    m = _mem(tac)
    if not tac.cap("guard"):
        if not m["nocap"]:
            m["nocap"] = True
            tac.log(LBL + "the bridge reports no guard call (cap), no guard mode sent")
        return []
    by = st["by_id"]
    grp = {}
    for g in groups:
        for x in g.get("units") or ():
            grp.setdefault(x, g)
    dock = getattr(tac, "extras_sent", None) or {}
    out = []
    for uid in sorted(set(m["on"]) | set(m["ok"])):
        if uid not in by or by[uid].get("men", 0) <= 0:
            m["on"].discard(uid)
            m["ok"].pop(uid, None)
    for u in tac.own(st):
        uid = u["id"]
        if "guard" in dock.get(uid, ()) or not _foot(tac, u):
            continue
        g = grp.get(uid)
        on = uid in m["on"]
        if not on and not _holder(tac, uid, g):
            m["ok"].pop(uid, None)
            continue
        kind, why = _state(tac, u, g, on)
        if kind == "hold":
            m["ok"][uid] = m["ok"].get(uid, 0) + 1
            if not on and m["ok"][uid] >= GRD1_SETTLE_S:
                m["on"].add(uid)
                out.append("o=%s,guard,1" % uid)
                tac.log(LBL + "%s guard mode on (holds: %s)" % (uid, why))
        else:
            m["ok"].pop(uid, None)
            if on:
                m["on"].discard(uid)
                out.append("o=%s,guard,0" % uid)
                tac.log(LBL + "%s guard mode off (%s)" % (uid, why))
    return out
