"""twai_large.py - L4c: elephants and chariots as shock units (session 20261111_005834, battle 5).

Game test 20261111_005834 (owner 11.11. 01:50: "why were the elephants not used?"):
1. Mounted-archer elephants (MERC_Syri_Mercenary_Elephants_Start, arrow 180 m) become kind "ranged" in
   twai_exec.parse_state (range >= RANGED_MIN_RANGE). attack_mode then sends every attack in fire mode: Claude's
   directive "A1.9 attack E1.18 from the flank" left the elephant standing 60 s at (210,-30), shooting.
   melee_groups() sets g["melee"] on attack groups whose ranged members are all elephants/chariots, so the bridge
   switches melee mode on and the unit charges.
2. matchup() counted the elephant as 13 men against 103 levies (6*log(13/103) = -12.4): the reserve sent poor
   Greek Citizens against E1.18 while the elephant stood 57 m away. mass_bonus() adds the mass ratio of a large unit
   to its target (values from the variant json, field "mass"), capped at MASS_CAP.
Hook: twai_tactics.matchup (score) and before the rounding loops in Tactician.step (groups), switch LARGE_ON.
"""
import math

LARGE_ROLES = ("elephant", "chariot")
MASS_CAP = 20.0      # mass ratio cap: an elephant (380) counts at most 20 times the men of light foot
MASS_WEIGHT = 6.0    # same weight as the men term in matchup (6 * log(men_a / men_e))


def is_large(role):
    return role in LARGE_ROLES


def mass_bonus(da, ra, de, re_):
    """Extra matchup score for an own large unit (elephant, chariot) against a lighter target.
    da/de: unit data from the variant json, ra/re_: roles. 0 when the own unit is not large or the target is large too."""
    if not is_large(ra) or is_large(re_):
        return 0.0
    ma = da.get("mass") or 0.0
    me = de.get("mass") or 0.0
    if ma <= 0 or me <= 0 or ma <= me:
        return 0.0
    return MASS_WEIGHT * math.log(min(ma / me, MASS_CAP))


def needs_melee(tac, st, g):
    """True if the attack group should go in in melee mode: its ranged members are all large units that the plan
    does not use as missiles, and the group is not told to keep its distance."""
    if g.get("task") != "attack" or g.get("keep_range_m") or g.get("melee"):
        return False
    ranged = []
    for uid in g.get("units") or []:
        u = st["by_id"].get(uid)
        if u is None:
            continue
        if u.get("kind") == "ranged":
            ranged.append(u)
    if not ranged:
        return False
    for u in ranged:
        if not is_large(tac.db.role_of(u)):
            return False
        if (tac.roles or {}).get(u["id"]) == "missile":
            return False   # Claude made it a missile unit: it shoots
    return True


def melee_groups(tac, st, groups):
    """Sets g["melee"] = True on attack groups of large ranged units (see module doc). Logs each unit and target once."""
    done = tac.__dict__.setdefault("large_melee_logged", {})
    n = 0
    for g in groups:
        if not needs_melee(tac, st, g):
            continue
        g["melee"] = True
        n += 1
        for uid in g.get("units") or []:
            if done.get(uid) != g.get("target"):
                done[uid] = g.get("target")
                tac.log("Large unit %s attacks %s in melee mode (elephant/chariot charges instead of shooting)"
                        % (uid, g.get("target")))
    return n
