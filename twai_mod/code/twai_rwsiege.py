"""twai_rwsiege.py - RW1g (owner 21.12.): the general of a siege or settlement attack and the withdraw (fix of RW1, GW3, SG1).
Player report (overhaul mods): "during a siege the AI commander's unit shattered although its morale was extremely high
(sitting on a capture point, not in combat, no casualties)". Cause: a withdraw order for the general that does not move him
(inside the walls or on a point the unit cannot leave) makes WF1 (twai_withdraw) force a rout after 12 s. WF1 stays as it is.
Rules (battle profile city or settlement, side attack, see twai_giveup.profile):
  1. The general never withdraws alone (Claude's withdraw, endgame flight, the alone rule of the tactician): refused, once
     logged. He leaves only with the whole army: every other living own land unit has withdrawn (or is in the same batch).
  2. Even then he stays while he stands inside the walls (city model, or the wall walk) or inside the village ring, or on a
     capture point (plaza, gate and tower points). The rest of the army withdraws as decided, he fights / holds.
  3. A general that is already withdrawn and stands inside or on a point gets his withdraw taken back (revoke): no WF1 rout.
  4. Claude's withdraw directive in these battles gets a plausibility check like the field's (claude_wd_refused): refused
     while own foot stands inside, a gate is open, an own unit holds a capture point or the own power is at least the
     enemy's; TWAI's own lost rules allow it, else the field's balance and loss numbers decide.
Capture points: the bridge sends no capture state, so "holds" = stands within the point's radius (the city model's plaza and
side points, the village / fort model's plaza). Hooks (switch RW1G_ON): twai_retreat (claude_wd_refused, directives,
endgame_flight, withdrawn_groups), twai_cityatt.withdraw, twai_giveup.unit_group, twai_tactics.general_withdraw. A missing
model or any error = the old rule. Logs start with "RW1g: ". Never raises. No import of twai_tactics, twai_retreat."""
import math

import twai_giveup as GU
from twai_unitq import is_general as _is_gen
from twai_unitq import mem_get as _mem_get

RW1G_ON = True              # owner 21.12.: default ON; off = the rules before 21.12.
RW1G_POINT_MIN_M = 20.0     # guessed: capture point radius of the square: at least this (the model has 2 x radius)
RW1G_SIDE_M = 20.0          # guessed: radius of a gate or tower point (the city model has the position only)
RW1G_POWER = 1.0            # guessed: Claude's withdraw refused when the own power is at least this times the enemy's


def _mem(tac):
    return _mem_get(tac, "rw1g", lambda: {"said": set()})


def _say(tac, key, text):
    s = _mem(tac)["said"]
    if key in s:
        return
    if len(s) > 60:
        s.clear()
    s.add(key)
    tac.log("RW1g: " + text)


def applies(tac, force=False):
    """True in a siege or settlement attack (give-up profile city or settlement, side attack); force: the caller already
    knows it is one (twai_cityatt). Never raises."""
    if not RW1G_ON:
        return False
    if force:
        return True
    try:
        p = GU.profile(tac)
        return p.get("kind") in ("city", "settlement") and p.get("side") == "attack"
    except Exception:  # noqa: BLE001
        return False


def models(tac):
    """The geometry models of this battle: the city model, the village / fort model when it is loaded (read only, the
    loader is never started here)."""
    out = []
    c = getattr(tac, "city", None)
    if c is not None and getattr(c, "plaza", None) is not None:
        out.append(c)
    m = __import__("twai_mapgate").confirmed_model(tac, "RW1g") if hasattr(tac, "__dict__") else None   # the one gate
    if m is not None and m is not c and getattr(m, "plaza", None) is not None:
        out.append(m)
    return out


def points(m):
    """[(x, z, radius)] the capture points of a model: the plaza first, then gate and tower points."""
    pl = m.plaza
    out = [(float(pl[0]), float(pl[1]), max(float(getattr(m, "plaza_r", 0) or 0), RW1G_POINT_MIN_M))]
    for p in getattr(m, "points", None) or []:
        if isinstance(p, dict) and p.get("pos"):
            out.append((float(p["pos"][0]), float(p["pos"][1]), RW1G_SIDE_M))
    return out


def where(tac, u):
    """Text where the unit stands when that keeps a general in place (on a capture point, inside the walls or the village
    ring, on the wall walk), else None."""
    x, z = float(u["x"]), float(u["z"])
    ms = models(tac)
    for m in ms:
        for px, pz, r in points(m):
            if math.hypot(x - px, z - pz) <= r:
                return "on the capture point at (%d, %d)" % (round(px), round(pz))
    for m in ms:
        if m.is_inside(x, z) is True:
            return "inside the %s" % ("walls" if getattr(m, "walled", False) else "village")
    el = getattr(tac, "elevated", None)
    if el is not None and any(getattr(m, "walled", False) for m in ms) and el(u) is True:
        return "on the wall"
    return None


def _live(u):
    return (u.get("men") or 0) > 0 and not u.get("routing") and u.get("kind") != "ship"


def army_going(tac, st, g, extra=()):
    """True when every other living, not routing own land unit has withdrawn (tac.withdrawn) or is in extra (ids of the
    same batch of withdraw orders)."""
    gone = set(tac.withdrawn) | set(extra)
    return all(u["id"] in gone for u in tac.own(st) if u["id"] != g["id"] and _live(u))


def gen_stays(tac, st, u, army, force=False):
    """The reason text when the general u must not withdraw now (logged once), else None. army: the whole army withdraws
    (twai_cityatt, the hopeless path, army_going). Not a general, not a siege or settlement attack, switch off or an error:
    None (the old rule)."""
    try:
        if not applies(tac, force) or not _is_gen(tac, u):
            return None
        uid = u["id"]
        if not army:
            why = "he would withdraw alone: only the whole army may take him"
            _say(tac, ("alone", uid), "the general %s stays: %s (siege or settlement attack)" % (uid, why))
            return why
        w = where(tac, u)
        if w is None:
            return None
        why = "he stands %s" % w
        _say(tac, ("pos", uid, w), "the general %s stays: %s, the rest of the army withdraws as decided "
                                   "(siege or settlement attack)" % (uid, why))
        return why
    except Exception as ex:  # noqa: BLE001
        m = _mem(tac)
        if not m.get("err"):
            m["err"] = True
            tac.log("RW1g: error (%s: %s), old rule" % (type(ex).__name__, ex))
        return None


def revoke(tac, st):
    """A general who withdrew earlier and now stands inside or on a capture point gets his withdraw taken back, so WF1 never
    forces a rout on him (the old group, hands-off and check records of the withdraw go). Returns the ids."""
    out = []
    try:
        if not applies(tac) or not tac.withdrawn:
            return out
        for u in tac.own(st):
            uid = u["id"]
            if uid not in tac.withdrawn or u.get("routing") or not _is_gen(tac, u):
                continue
            w = where(tac, u)
            if w is None:
                continue
            tac.withdrawn.discard(uid)
            (getattr(tac, "rw_why", None) or {}).pop(uid, None)
            ((getattr(getattr(tac, "wdf", None), "rec", None)) or {}).pop(uid, None)
            for nm in ("wd_pass", "kick", "hands_off"):
                s = getattr(tac, nm, None)
                if s is not None and hasattr(s, "discard"):
                    s.discard(uid)
            _say(tac, ("revoke", uid), "the general %s stands %s: his withdraw is taken back, no forced rout "
                                       "(siege or settlement attack)" % (uid, w))
            out.append(uid)
    except Exception as ex:  # noqa: BLE001
        _say(tac, ("err", "revoke"), "revoke error (%s: %s), old rule" % (type(ex).__name__, ex))
    return out


def facts(tac, st):
    """Why Claude's withdraw is implausible in this siege or settlement attack, text, or None (then the field numbers
    decide). Own foot inside, a gate open, an own unit on a capture point, the own power at least the enemy's."""
    try:
        if not applies(tac):
            return None
        own = [u for u in tac.own(st) if _live(u)]
        inside = [u for u in own if u.get("kind") != "cav" and not _is_gen(tac, u) and where(tac, u)]
        holders = [u for u in own if (where(tac, u) or "").startswith("on the capture point")]
        sa = getattr(tac, "siege_attack", None)
        why = []
        if inside:
            why.append("own foot inside (%d)" % len(inside))
        if getattr(sa, "open_gates", None):
            why.append("a gate is open")
        if holders:
            why.append("capture point held by %s" % holders[0]["id"])
        try:
            import twai_cityatt as CA
            op, fp = CA.power_ratio(tac, st)
            if fp > 0 and op >= RW1G_POWER * fp:
                why.append("power %.0f against %.0f" % (op, fp))
        except Exception:  # noqa: BLE001
            pass
        return ", ".join(why) or None
    except Exception:  # noqa: BLE001
        return None
