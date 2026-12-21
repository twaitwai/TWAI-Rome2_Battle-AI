"""twai_genclaude.py: GW3 (owner rules general.9 22.11. and GN2 21.11.; game test 20261122_133832). Claude's orders for
the general follow the owner's general rules in a field battle. Switch GW3_ON.
(a) Claude's withdraw of the general (twai_retreat.directives) in a field battle not lost goes through GW2's last-resort
check (twai_genstay.ways): a way to save him exists = the withdraw is refused, the way is started as GW2 does it and the
line "GW3: Claude's withdraw of the general A1.1 refused (battle critical, not lost): <way>" is logged. No way, or the
battle is lost = the withdraw goes ahead as before.
(b) Claude's attack directive for the general (twai_genplus.final): at the start the target must lie within GN2's radius
of his place with no faster rider cutting off the way back (twai_genradius.start_ok); a running directive ends when he
would leave the radius (twai_genradius.end_why). Refused or ended: the directive is dropped, a move to his place replaces
the group, the log says why and Claude is told like PT1 ("Plan task broken", twai_plancheck.ask).
Siege, hold profile and the switch off: unchanged (RW1g, twai_rwsiege: in a siege or settlement attack the general never
withdraws alone and stays inside the walls and on capture points). Never raises (an error = the old rule). No import of twai_tactics."""
import sys
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

import twai_genstay as GW
from twai_unitq import err_mem as _err_mem   # P2b B err
from twai_unitq import mem_get as _mem_get   # P2b B mem

GW3_ON = True


def _mem(tac):
    return _mem_get(tac, "gw3", lambda: {"run": {}, "said": set(), "err": False})


def _log_once(tac, key, text):
    s = _mem(tac)["said"]
    if key in s:
        return
    if len(s) > 60:
        s.clear()
    s.add(key)
    tac.log(text)


def _err(tac, ex):
    _err_mem(tac, _mem(tac), "GW3: error (%s: %s), old rule", ex)


# ---------------------------------------------------------------- (a) Claude's withdraw
def withdraw_refused(tac, st, u, foes):
    """Hook twai_retreat.directives: the refusal text when Claude's withdraw of the general is refused, else None."""
    if not GW3_ON:
        return None
    try:
        if not GW.gw2_applies(tac, u):     # GW2 on, general, field battle, not lost, not retreating
            return None
        c, way, _why = GW.ways(tac, st, u, foes)
        if not way:                          # no prospect to save him: the withdraw is allowed
            return None
        v = getattr(getattr(tac, "verdict", None), "level", None) or "?"
        text = "Claude's withdraw of the general %s refused (battle %s, not lost): %s" % (u["id"], v, way["text"])
        _log_once(tac, ("W", u["id"], way["kind"], (st.get("tick") or 0) // 30), "GW3: " + text)
        if c is not None and way["kind"] in ("foot", "spears", "cav", "help"):
            GW._start(tac, st, u, c, way)
        return text
    except Exception as ex:  # noqa
        _err(tac, ex)
        return None


# ---------------------------------------------------------------- (b) Claude's attack
def _home_move(tac, st, g, grp, groups, GR):
    h = GR.home(tac, st, g)
    new = {"name": "General GW3 back", "units": [g["id"]], "task": "move", "to": [h[0], h[1]], "shape": "free",
           "positions": [{"unit": g["id"], "x": h[0], "z": h[1]}], "run": True}
    grp["units"] = [x for x in grp["units"] if x != g["id"]]
    if grp["units"]:
        groups.append(new)
    else:
        grp.clear()
        grp.update(new)
    tac.notes[g["id"]] = "GW3: Claude's attack for the general refused, he stays near his place"


def _tell(tac, st, g, why):
    try:
        import twai_plancheck as PTC
        PTC.ask(tac, st, g["id"], "attack refused: " + why)
    except Exception:  # noqa
        pass


def attack(tac, st, g, grp, groups):
    """Hook twai_genplus.final: True when Claude's attack group for the general was refused or ended (the group is
    replaced by a move to his place and the directive is dropped)."""
    HC = sys.modules.get("twai_huntchain") or __import__("twai_huntchain")
    route = HC.claude_route(tac, g, grp)   # GH5: Claude's hammer route (a move) is gated as his attack
    if not GW3_ON or not (grp.get("name") or "").startswith("Claude:") or (grp.get("task") != "attack" and not route):
        return False
    try:
        GR = sys.modules.get("twai_genradius") or __import__("twai_genradius")
        if not GR.GN2_ON or not GW.field(tac) or GW.lost(tac):
            return False
        m, now, uid = _mem(tac), st.get("tick") or 0, g["id"]
        t = st["by_id"].get(grp.get("target") or route or "")
        if t is None:
            return False
        foes = tac.foes(st)
        run = m["run"].get(uid)
        if run is not None and run["tid"] == t["id"] and now - run["seen"] <= SPD.window(tac, 3):   # SPD1
            run["seen"] = now
            why = GR.end_why(tac, st, g, foes, "Claude attack")
            if why is None:
                return False
            m["run"].pop(uid, None)
            _log_once(tac, ("E", uid, t["id"], now // 30), "GW3: Claude's attack for the general ends (%s)" % why)
            kind = "ends"
        else:
            if not GR.start_ok(tac, st, g, (t["x"], t["z"]), foes, "Claude attack on %s" % t["id"], skip=t["id"]):
                kind, why = "refused", _why_start(tac, st, g, t, foes, GR)
                _log_once(tac, ("R", uid, t["id"], now // 30),
                          "GW3: Claude's attack %s for the general refused (%s)" % (t["id"], why))
                (sys.modules.get("twai_advtell") or __import__("twai_advtell")).note(
                    tac, uid, "attack", t["id"], "%s attack %s (GW3: the general stays near his place, %s)" % (
                        uid, t["id"], why))   # ADV3
            else:
                m["run"][uid] = {"tid": t["id"], "seen": now}
                return False
        (getattr(tac, "directives", None) or {}).pop(uid, None)
        _tell(tac, st, g, "%s on %s %s, %s" % ("attack", t["id"], kind, why))
        _home_move(tac, st, g, grp, groups, GR)
        return True
    except Exception as ex:  # noqa
        _err(tac, ex)
        return False


def _why_start(tac, st, g, t, foes, GR):
    """GN2's reason in words (start_ok logged it already as its own line)."""
    import math
    h = GR.home(tac, st, g)
    d = math.hypot(h[0] - t["x"], h[1] - t["z"])
    if d > GR.GN2_RADIUS_M:
        return "%.0f m from his place behind the centre, limit %.0f m" % (d, GR.GN2_RADIUS_M)
    e = GR._cutter(tac, st, g, (t["x"], t["z"]), h, foes, t["id"], True)
    return "%s cuts off the way back" % (e["id"] if e else "a rider")
