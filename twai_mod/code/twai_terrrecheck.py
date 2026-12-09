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

MX5 (game test 07.12., battle C): the same for TERR2b, the attacker's hill choice (twai_attackpos). Battle C decided
"TERR2b: straight (no position with known heights)" at 12:26:55 with one live cell, the map attached two seconds
later, and nothing asked TERR2b again (MX4 is TERR1 only, and it stops when the line stands at the anchor, which for
the attacker is its start spot). Rule: once per attached map, when TERR2b's choice is straight or flat, was made
without a map source (its src is not "game map files" or "Claude's preview map"), the plan is still TERR2b's
(attackpos._ours), the phase is deploy or form and attackpos.gate passes, attackpos.decide runs again from the first
anchor of that choice, once TERR1's map fit (twai_position.source) passes too (else the next tick). A new hill choice
moves the anchor and restarts the form phase (as attackpos.step_to's open choice does); a flat way or straight
replaces the old choice. Rides on the MX4 hook (twai_tactics calls update only while MX4_ON). Switch MX5_ON (off: no
TERR2b recheck). Log: "MX5: TERR2b rechecked with the battle map (was ...)".
"""
import math
import sys

MX4_ON = True
MX4_REACHED_M = 40.0      # chosen: the line stands this close to the anchor: reached, no recheck
MX4_ENGINE_M = 10.0       # the plan anchor this close to the anchor TERR1 left: the engine's own plan
MX4_BLIND_ON = True       # game test 08.12.: a TERR1 check made blind (no map) never counts as "reached"; engine plan redone
MX5_ON = True             # game test 07.12.: TERR2b asked again when the map attaches; False = MX4 only
MAP_SRC = ("game map files", "Claude's preview map")   # twai_position.source labels of a map source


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
    for on, f, tag in ((MX4_ON, _update, "MX4"), (MX5_ON, _mx5, "MX5")):
        if not on:
            continue
        try:
            f(tac, st)
        except Exception as e:  # noqa: BLE001
            try:
                tac.log("%s error: %s: %s" % (tag, type(e).__name__, e))
            except Exception:  # noqa: BLE001
                pass


def _mx5(tac, st):
    d = tac.__dict__.get("terr2") or {}
    if d.get("state") != "checked" or d.get("mx5") or tac.anchor is None or tac.plan is None:
        return
    AQ = _mod("twai_attackpos")
    s = AQ._state(tac, st)
    if not s or s.get("mode") not in ("straight", "flat") or s.get("done") or str(s.get("src") or "").startswith(
            MAP_SRC) or not AQ.gate(tac, tac.posture())[0] or not AQ._ours(tac, s):
        d["mx5"] = True   # nothing to recheck for this map
        return
    if tac.phase in ("deploy", "form") and not str(_mod("twai_position").source(tac)[1]).startswith(MAP_SRC):
        return   # TERR1's map fit (6 live cells, rms 8 m) not met yet: try again next tick, the one try not spent
    d["mx5"] = True   # once per attached map
    was = s["mode"]
    if tac.phase not in ("deploy", "form"):
        tac.log("MX5: no TERR2b recheck with the battle map (phase %s, past forming; was %s)" % (tac.phase, was))
        return
    fwd, _ = tac.axes()
    roles = [{"unit": u, "role": r} for u, r in sorted((tac.roles or {}).items())]
    old = list(s.get("anchors") or [tuple(tac.anchor)])
    n = AQ.decide(tac, st, old[0], fwd, roles, mid=True)
    n["anchors"] = list(dict.fromkeys([tuple(a) for a in old + n["anchors"] + [tuple(tac.plan.get("anchor") or ())] if a]))
    tac.log("MX5: TERR2b rechecked with the battle map (was %s, now %s)" % (was, n["mode"]))
    AQ._say(tac, n)
    if n["mode"] == "take":
        tac.anchor = n["pos"]
        tac.face = (n["pos"][0] + n["face"][0] * 300.0, n["pos"][1] + n["face"][1] * 300.0)
        if tac.phase == "form":
            tac.set_phase("form", st)   # the form phase walks (or runs, TERR2c) to the hill, hold() times the wait


def _redo(tac, st, posture, base, fwd, rl):
    """Blind engine plan: PS1 posture and TR1's default anchor again (the map is known now). (posture, anchor)."""
    new = posture
    PS = _mod("twai_engineposture")
    if PS.PS1_ON:
        new = PS.posture(tac, st, posture)
    c = _mod("twai_terraintac").take_cache(tac)   # TR1 owns tac._tr1_anchor
    start = tuple(c["base"]) if c and c.get("base") else tuple(base)
    if _mod("twai_terrainmap").TR1_ON and c and c.get("base"):
        start = tuple(_mod("twai_terraintac").default_anchor(tac, st, start, fwd, new, rl))
        tac.log("MX4: TR1 anchor again with the battle map: (%.0f, %.0f) -> (%.0f, %.0f)" % (
            base[0], base[1], start[0], start[1]))
    return new, start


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
    old = tac.__dict__.get("_terr1")
    blind = bool(MX4_BLIND_ON and (not old or (old.get("src") is not None and not str(old["src"]).startswith(MAP_SRC))))
    if blind and not str(TP.source(tac)[1]).startswith(MAP_SRC):
        d["mx4"] = False   # TERR1's map fit (6 live cells, rms 8 m) not met yet: the one recheck waits (as MX5)
        return
    if c is None or (_d(c, tac.anchor) <= MX4_REACHED_M and not blind):
        tac.log("MX4: no TERR1 recheck with the battle map (the line stands at the anchor)")
        return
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
    new_post = posture
    if blind and (_mod("twai_posture").is_default(tac.plan) or tac.last_ask is None):
        engine = True   # the engine's own plan: PS1 posture and TR1 anchor again with the map known (cost ratio unchanged)
        new_post, base = _redo(tac, st, posture, base, fwd, rl)
    anchor, nf = TP.plan_anchor(tac, st, base, fwd, new_post, rl)
    anchor = (float(anchor[0]), float(anchor[1]))
    new = tac.__dict__.get("_terr1") or {}
    moved = (bool(new.get("taken")) or (blind and engine)) and _d(anchor, tac.anchor) >= TP.TERR1_STEP_M
    if blind and engine and new_post != posture:
        tac.plan["posture"] = new_post
        tac.plan["intent"] = "Default plan: form a line, %s, cavalry on both wings." % (
            "advance and attack" if new_post == "attack" else "Stellung halten")
        tac.log("MX4: engine posture %s -> %s with the battle map (PS1 ratio x TR1 terrain, blind check before)" % (
            posture, new_post))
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
