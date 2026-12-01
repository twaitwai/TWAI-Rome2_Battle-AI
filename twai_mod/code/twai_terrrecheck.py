"""twai_terrrecheck.py - MX4 (game test 20261130_000308): TERR1 runs once more when the TERR2 battle map attaches.

Why: the start plan's TERR1 check ran before the game battle map was there (battle 1: TERR1 at 00:05:51, map loaded
00:07:33 and attached 00:07:45; battle 2: TERR1 00:16:59, map 00:17:00, attached 00:17:10), so it saw live unit
heights only ("0 cells") and kept the anchor.

Rule (field battles, TERR1 gate twai_position.gate): once per battle map, the first tick after twai_battlemap set
tac.terr2["state"] to "checked" (map attached), and only
  - before contact: phase deploy or form, no own unit in melee contact (Tactician.contacts),
  - the plan's anchor still unreached: the line 1 centre (else the army centre) more than MX4_REACHED_M from it,
TERR1 is asked again (its cache dropped, twai_position.plan_anchor from the base anchor of the first check, the
plan's facing, posture and roles). The engine's own plan (default plan or level 1 local plan: the anchor is still
the one TERR1 left) takes a moved anchor (TERR1 moves it only in a defence); Claude's anchor stays, the new advice
is logged only. Log: "MX4: TERR1 rechecked with the battle map: ...".
Switch MX4_ON (off: no recheck). Never raises. No import of twai_tactics.
"""
import math
import sys

MX4_ON = True
MX4_REACHED_M = 40.0      # chosen: the line stands this close to the anchor: reached, no recheck
MX4_ENGINE_M = 10.0       # the plan anchor this close to the anchor TERR1 left: the engine's own plan


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _cent(us):
    us = list(us)
    if not us:
        return None
    return (sum(u["x"] for u in us) / len(us), sum(u["z"] for u in us) / len(us))


def update(tac, st):
    """Tactician.step hook (every tick, cheap). Never raises."""
    if not MX4_ON:
        return
    try:
        _update(tac, st)
    except Exception as e:  # noqa: BLE001
        try:
            tac.log("MX4 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass


def _update(tac, st):
    d = tac.__dict__.get("terr2") or {}
    if d.get("state") != "checked" or d.get("mx4") or tac.anchor is None or tac.plan is None:
        return
    d["mx4"] = True   # once per attached map
    TP = _mod("twai_position")
    ok, why = TP.gate(tac)
    if not ok:
        return
    own = tac.own(st)
    foes = tac.foes(st)
    if tac.phase not in ("deploy", "form"):
        tac.log("MX4: no TERR1 recheck with the battle map (phase %s, past forming)" % tac.phase)
        return
    if any(tac.contacts(u, foes) for u in own):
        tac.log("MX4: no TERR1 recheck with the battle map (contact)")
        return
    roles = tac.roles or {}
    line = [u for u in own if roles.get(u["id"]) == "line1"] or own
    c = _cent(line)
    if c is None or _d(c, tac.anchor) <= MX4_REACHED_M:
        tac.log("MX4: no TERR1 recheck with the battle map (the line stands at the anchor)")
        return
    old = tac.__dict__.get("_terr1")
    left = None
    if old:
        left = old["best"]["pos"] if old.get("taken") and old.get("best") else old.get("base")
    engine = left is not None and _d(tuple(left), tac.anchor) <= MX4_ENGINE_M
    base = tuple(old["base"]) if old and old.get("base") is not None else tuple(tac.anchor)
    fx, fz = tac.face[0] - tac.anchor[0], tac.face[1] - tac.anchor[1]
    n = math.hypot(fx, fz) or 1.0
    fwd = (fx / n, fz / n)
    posture = tac.plan.get("posture") or "attack"
    rl = [{"unit": u, "role": r} for u, r in sorted(roles.items())]
    tac.__dict__["_terr1"] = None
    anchor, nf = TP.plan_anchor(tac, st, base, fwd, posture, rl)
    anchor = (float(anchor[0]), float(anchor[1]))
    new = tac.__dict__.get("_terr1") or {}
    moved = bool(new.get("taken")) and _d(anchor, tac.anchor) >= TP.TERR1_STEP_M
    if moved and engine:
        old_a = tac.anchor
        tac.anchor = anchor
        tac.face = (anchor[0] + nf[0] * 300.0, anchor[1] + nf[1] * 300.0)
        tac.plan["anchor"], tac.plan["face"] = list(tac.anchor), list(tac.face)
        tac.log("MX4: TERR1 rechecked with the battle map: engine anchor (%.0f, %.0f) -> (%.0f, %.0f)" % (
            old_a[0], old_a[1], anchor[0], anchor[1]))
    elif moved:
        tac.log("MX4: TERR1 rechecked with the battle map: advice (%.0f, %.0f), Claude's anchor (%.0f, %.0f) stays" % (
            anchor[0], anchor[1], tac.anchor[0], tac.anchor[1]))
    else:
        tac.log("MX4: TERR1 rechecked with the battle map: anchor (%.0f, %.0f) stays" % (
            tac.anchor[0], tac.anchor[1]))
