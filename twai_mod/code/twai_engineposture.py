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
NOT_FIELD = ("siege", "naval")


def is_field(tac):
    """True in field-like battles (field, ambush, settlement without walls, unknown); not in sieges and sea battles."""
    if (tac.battle or {}).get("kind") in NOT_FIELD:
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
    if not getattr(tac, "_ps1_logged", False):
        tac._ps1_logged = True
        tac.log("PS1: power ratio %.2f (no Claude rule: over %.1f attacks), default posture %s (men rule said %s)" % (
            r, PS1_ATTACK_OVER, new, old))
    return new
