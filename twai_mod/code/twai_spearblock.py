"""twai_spearblock.py - SPR1: spear blockers hold in settlements (owner report 19.12.).

Owner report 19.12.: in settlement battles units that block a street, a gap or an entry did not wait when an enemy
attacked them: they ran at it. Owner rule: "Spears shall stay standing when they block. All other units may keep
counter-charging." (Wait like a phalanx until the enemy hits and the melee runs, then fight.)

Rule (switch SPR1_ON): in a settlement defence a spear unit that holds a blocker post does not leave its post to attack
an enemy that comes at it or nears it. Its post writer asks hold() before its own attack; with an answer it gives the
post's hold instead, under its own group name: within SPR1_HOLD_M of the hold point a halt where it stands facing the
enemy (the shape of VIL5's brace), farther away the move back to the hold point, facing the enemy; but never a move
with the enemy within SPR1_NEAR_M of the holder (VIL4e's M1 contact band): then the halt where it stands. Once the
melee runs (the enemy touches it, twai_noretreat.touching, with melee evidence, twai_noretreat.fighting) the writer's
attack goes through: it fights where it stands. Formation: the existing logic (PH1/PHX1 keep the phalanx on for a
halted pike or hoplite unit with enemy foot in front); SPR1 sends no ability line.

Settlement (settlement()): the walled city defence (tac.siege_def()) or the VIL1 village defence (twai_village.village
and the AI defends). The VIL1 hooks act on VIL1's own state only: FORT1 reuses the VIL1 code for fort battles with its
own state and keeps its gap fight (fort pikes have FORT1's own gap rules). Field, sea, siege attack, fort: unchanged.
Spear unit (spear()): own foot (not the general, not cavalry, no ship) with twai_unitq.holder_rank 0 to 2 (pikes,
hoplites, spears: the VIL1/VIL5 holder test, pike by twai_pikes.pike, hoplites by role pike_inf or the "spear phalanx"
label, spears by role spear_inf), or a melee_inf unit with the spear flag of the unit json or of the bridge (type name
words; the flag of twai_tactics.is_spear), so a spear unit with a melee role counts too. Swords, axes, missiles,
cavalry and the general keep their counter-charge.
Blocker posts and their writers (one hook each, the writer keeps its group name and claim; no late rewrite, no new
owner, so the claim order of twai_arbclaim and ARB0/ARB5 see the same writers as before):
  gate block    Tactician.siege_step "Block <uid>"           enemy inside within SIEGE_BLOCK_ENGAGE_M of the block spot
  passage       Tactician.choke_group "Choke <uid>"          within SIEGE_CHOKE_REACT_M of the passage point
  square        Tactician.siege_step react "Square <uid>"    within SIEGE_SQUARE_REACT_M (after SB1's filter)
  wall door     twai_citywall2.doors "SG1 door <uid>"         within SG1_DOOR_FIGHT_M of the door foot
  street mouth  twai_cityshrink.groups "SG1 mouth <uid>"      within SHR1_ENGAGE_M of the mouth slot
  fall back     Tactician.fallback_override "Fall back <uid>" (melee): the executor's engage_within reflex (25 m around
                the line point) shrinks to SPR1_HOLD_M (engage()); the fall back march itself is unchanged
  gap           twai_village._defend "VIL1 hold <gap> <uid> fight" (gap_fight): the hold is "VIL1 hold <gap> <uid>"
  square entry  twai_vilsquare.groups "VIL1 hold square <entry> <uid> fight", after VIL5's brace (VIL5 only brakes for
                an enemy closing on it; SPR1 also for a standing or passing one): the hold is the "... brace" group
Lets the writer's attack through (old order):
  - the holder is in melee (touching with melee evidence, any enemy): NR1, ARB3 and ARB7a keep the melee;
  - a rescue: the enemy fights another own unit (twai_blockhold.rescued): SB1's owner rule (18.11.) decides that;
  - the enemy stands within SPR1_HOLD_M of the hold point (the fight is at the post);
  - a routing, withdrawn, retreating or hands-off unit (safety first).
Not touched (other writers keep their rules): RG1's rear strike within RG_HIT_M and RGL1's lent holder (the
interceptor, "Rear guard <uid>"), RG1's second unit turn and posted guards (they fight only in melee), Z13z9's
"Rearguard" of the fall back, the walls-lost fall back march, exit writers (withdraw, retreat, last stand, rout),
Claude's directives (directive_groups with siege_directive_check and SB1), CTY1b (reserves only), WS1b's settlement
brace and VIL5's brace (both already halt). Releasing a holder (role ends, fall back, VIL4e change) moves as before.
Logs "SPR1: A1.4 (spears, gate block) holds its post at (120, 40) facing E1.5 (38 m) instead of charging", once per
episode (holder, enemy); an episode ends SPR1_CLEAR_S after its last hold. State tac._spr1. Never raises ("SPR1 error:
..." once, then the old order). No import of twai_tactics.
"""
import math
import sys

from twai_unitq import holder_rank
from twai_unitq import mod_get as _mod

SPR1_ON = True            # switch SPR1 (owner 17.11.: new switches default ON)
SPR1_HOLD_M = 12.0        # chosen: the hold radius around the hold point (about half a unit depth; the gate block's
                          # move runs from 40 m, a contact is 25 m centre to centre)
SPR1_CLEAR_S = 8          # an episode ends this long after its last hold (RG1/SB1 episode end)
SPR1_RUN_M = 40.0         # the move back to the hold point runs beyond this (the gate block's own run rule)
SPR1_NEAR_M = 35.0        # VIL4e's M1 contact band (1.4 x CONTACT): an enemy this near, no move order, halt in place
WORD = ("pikes", "hoplites", "spears")
SIEGE_POSTS = {"block": "gate block", "choke": "passage", "square": "square"}
SAFE = ("withdrawn", "retreating", "hands_off")
LBL = "SPR1: "


def _mem(tac):
    m = tac.__dict__.get("_spr1")
    if m is None:
        m = tac.__dict__["_spr1"] = {"ep": {}, "err": False}
    return m


def _err(tac, ex):
    try:
        m = _mem(tac)
        if not m["err"]:
            m["err"] = True
            tac.log(LBL.rstrip(": ") + " error: %s: %s (old order)" % (type(ex).__name__, ex))
    except Exception:  # noqa: BLE001
        pass


def _p(u):
    return float(u["x"]), float(u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def settlement(tac, st=None):
    """True in a settlement defence: the walled city defence, or the VIL1 village defence (the AI defends)."""
    try:
        if (st or {}).get("phase") == "deploy":
            return False
        if callable(getattr(tac, "siege_def", None)) and tac.siege_def():
            return True
        if (getattr(tac, "battle", None) or {}).get("ai") != "defender":
            return False
        return bool(_mod("twai_village").village(tac))
    except Exception:  # noqa: BLE001
        return False


def spear(tac, u):
    """The holder word ("pikes", "hoplites", "spears") of a spear unit (see the module text), else None."""
    if u is None or u.get("general") or u.get("kind") in ("cav", "ship"):
        return None
    try:
        if tac.is_general(u) or tac.is_cav_unit(u):
            return None
    except Exception:  # noqa: BLE001
        pass
    rk = holder_rank(tac, u)
    if rk is not None and rk <= 2:
        return WORD[rk]
    d = (tac.db.get(u.get("type")) or {}) if u.get("type") is not None else {}
    if rk == 3 and (d.get("spear") or u.get("spear")):   # melee_inf with the spear flag (twai_tactics.is_spear)
        return "spears"
    return None


def _foes(u, st):
    return [f for f in (st.get("units") or ()) if f.get("side") not in (None, u.get("side")) and f.get("kind") != "ship"
            and (f.get("men") or 0) > 0 and not f.get("routing")]


def _episode(tac, st, u, e, pt, word, post):
    m, now = _mem(tac), st.get("tick", 0)
    for k in [k for k, v in m["ep"].items() if now - v > SPR1_CLEAR_S]:
        m["ep"].pop(k)
    k = (u["id"], e["id"])
    if k not in m["ep"]:
        tac.log(LBL + "%s (%s, %s) holds its post at (%.0f, %.0f) facing %s (%.0f m) instead of charging" % (
            u["id"], word, post, pt[0], pt[1], e["id"], _d(_p(u), _p(e))))
    m["ep"][k] = now


def hold(tac, st, u, e, spot=None, post="post"):
    """The hold that replaces the attack of the blocker post writer on enemy e, or None (the attack as before).
    u: the holder, spot: its hold point (None: where it stands), post: the post's name for the log. Returns the group
    fields {"task": "halt", "face": [x, z]} (within SPR1_HOLD_M of spot, or e within SPR1_NEAR_M of u) or a move
    back to spot facing e."""
    if not SPR1_ON or u is None or e is None:
        return None
    try:
        if not settlement(tac, st) or u.get("routing") or (u.get("men") or 0) <= 0:
            return None
        if any(u["id"] in (getattr(tac, k, None) or ()) for k in SAFE):
            return None
        word = spear(tac, u) or _mod("twai_shieldwait").post_word(tac, st, u)   # UF2c: a waiting shield unit too
        if word is None:
            return None
        NR = _mod("twai_noretreat")
        near = NR.touching(u, _foes(u, st))
        if near and NR.fighting(tac, u, st.get("tick", 0), near):
            return None   # in melee: it fights where it stands (NR1, ARB3, ARB7a)
        if _mod("twai_blockhold").rescued(tac, st, u, e) is not None:
            return None   # e fights another own unit: SB1's rescue rule decides
        here = _p(u)
        pt = (float(spot[0]), float(spot[1])) if spot is not None else here
        if _d(_p(e), pt) <= SPR1_HOLD_M:
            return None   # the enemy is at the post: the fight is there
        face = [float(e["x"]), float(e["z"])]
        _episode(tac, st, u, e, pt, word, post)
        if _d(here, pt) <= SPR1_HOLD_M or _d(here, _p(e)) <= SPR1_NEAR_M:   # M1: no walk with the enemy that near
            return {"task": "halt", "face": face}
        return {"task": "move", "to": [pt[0], pt[1]], "shape": "free", "positions": [{"unit": u["id"], "x": pt[0],
                "z": pt[1]}], "face": face, "run": _d(here, pt) > SPR1_RUN_M}
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return None


def fix(tac, st, u, g, spot=None, post=None):
    """Writer hook: g (the writer's group for u) as it is, or, for an attack of a spear holder SPR1 stops, the hold
    under the same name and units. post None: the walled siege role of u names the post (gate block, passage, square;
    any other role: g as it is)."""
    if not SPR1_ON or not g or g.get("task") != "attack" or u is None:
        return g
    try:
        if post is None:
            post = SIEGE_POSTS.get(((getattr(tac, "siege_roles", None) or {}).get(u["id"]) or (None,))[0])
            if post is None:
                return g
        e = (st.get("by_id") or {}).get(g.get("target"))
        h = hold(tac, st, u, e, spot, post)
        if h is None:
            return g
        return dict({k: g[k] for k in ("name", "units") if k in g}, **h)
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return g


def engage(tac, st, u, ew):
    """Fall back hook: the engage_within reflex of a spear on the fall back line shrinks to SPR1_HOLD_M around its
    line point (settlement defence only); else ew as it is."""
    if not SPR1_ON or not ew:
        return ew
    try:
        if settlement(tac, st) and not u.get("routing") and spear(tac, u) is not None:
            return min(float(ew), SPR1_HOLD_M)
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
    return ew
