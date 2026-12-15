"""twai_engineposture.py - PS1: without Claude the field posture follows the power ratio (owner rule karte field.3).

Over PS1_ATTACK_OVER the default posture is attack, at that value or under it is defend (owner 22.11.: at exactly
1.0 defend). The ratio is the F1 ratio (twai_posture.ratio, own power sum / enemy power sum). Without enemy power the
old posture (the men based guess) stays. Only the DEFAULT PLAN is touched, so this is the posture at level easy and
until Claude answers at normal and hard. With Claude nothing changes: F1 sets attack at 1.3+ and defend at 0.8-
over the default plan, in between Claude decides. Not in sieges and sea battles (their default plan stays as it was).
Hook: Tactician.default_plan, right after the men based posture line. No import of twai_tactics (no cycle).
"""
import twai_posture as PO
import twai_groundfx as GX   # TR1: ground and height in the posture ratio (switch twai_terrainmap.TR1_ON)
import twai_terrainmap as TM

PS1_ON = True            # PS1 (owner wish: every new switch on)
PS1_ATTACK_OVER = 1.0    # owner value: ratio over 1.0 attacks, 1.0 or under defends
PS3_ON = True            # PS3 (owner 13.12.2026, player report "never fights head-on, I win by skirmishing"): a side that
PS3_MISSILE_R = 0.7      # is clearly weaker at range (own / his missile power under this) does not wait in defend ...
PS3_MIN_R = 0.7          # ... when the power ratio is at least this (as twai_underfire.ATR1_ATTACK_R): default posture attack
NOT_FIELD = ("siege", "naval")


def village_kind(tac):
    """True in a village battle (twai_village.village: kind siege or settlement, no sally, no walls). Owner 12.12.: a
    village is a village, whichever kind the campaign wrote. Never raises."""
    try:
        return bool(__import__("twai_village").village(tac))
    except Exception:  # noqa
        return False


def is_field(tac):
    """True in field-like battles (field, ambush, unknown); not in sieges, sea battles and villages (a village is a
    village, kind siege or settlement alike, owner 12.12.; the VIL3 gate vilcmd.on keeps the command chain on)."""
    if (tac.battle or {}).get("kind") in NOT_FIELD:
        return False
    if village_kind(tac):
        return False
    return not (tac.siege_known_def() or tac.siege_known_att())


def posture(tac, st, old):
    """Default posture by power ratio, `old` without a ratio or outside field battles."""
    if not is_field(tac) and not __import__("twai_vilcmd").on(tac):   # VIL3: a village without walls counts
        return old
    r = PO.ratio(tac, st)
    if r is None:
        return old
    if TM.TR1_ON:   # TR1: ground effects, and the height when his foot stands higher (twai_groundfx)
        r *= GX.posture_factor(tac, st)
    new = "attack" if r > PS1_ATTACK_OVER else "defend"
    mr = missile_ratio(tac, st) if PS3_ON and new == "defend" and r >= PS3_MIN_R else None
    if mr is not None and mr < PS3_MISSILE_R:
        new = "attack"
        tac.log("PS3: power ratio %.2f, but his missiles are stronger (own / his missile power %.2f under %.2f): no "
                "waiting in his range, default posture attack" % (r, mr, PS3_MISSILE_R))
    if not getattr(tac, "_ps1_logged", False):
        tac._ps1_logged = True
        tac.log("PS1: power ratio %.2f (no Claude rule: over %.1f attacks), default posture %s (men rule said %s)" % (
            r, PS1_ATTACK_OVER, new, old))
    return new


def missile_power(tac, units):
    """PS3: STR1 power (tac.power) of the living missile units with ammunition (role by tac.eff_role)."""
    T = __import__("twai_tactics")
    out = 0.0
    for u in units:
        try:
            a = u.get("ammo")
            if (u.get("men") or 0) > 0 and T.is_missile(tac.eff_role(u)) and (a is None or a > 0):
                out += float(tac.power(u))
        except Exception as e:  # noqa: BLE001
            __import__("twai_diag").swallow(getattr(tac, "log", None), "PS3", e)   # W0
            continue
    return out


def missile_ratio(tac, st):
    """PS3: own / his missile power, None when he has none (then PS3 changes nothing)."""
    try:
        his = missile_power(tac, PO.enemies(tac, st))
        if his <= 0:
            return None
        return missile_power(tac, tac.own(st)) / his
    except Exception as e:  # noqa: BLE001
        return __import__("twai_diag").swallow(getattr(tac, "log", None), "PS3", e, None)   # W0
