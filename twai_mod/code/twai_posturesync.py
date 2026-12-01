"""twai_posturesync.py - PS2: after a new battle plan the phase follows the posture (G-FX23 23.11.).

Why: game test G-FX23 (session 20261122_231325, battle 2): the default plan (attack) had the phase at advance (tick 92)
when Claude's defend plan came; set_plan resets the phase only when the anchor moves more than 60 m (Claude's plan
moved it 39 m), so the advance branch of update_phase kept stepping the anchor forward (z -282 -> -131 in 70 s, AP1)
under a defend plan, and the hold branch (DW1 re-check) never ran.
Rule, at the end of Tactician.set_plan (a new plan, not a keep_plan review), field battles only
(twai_engineposture.is_field; sieges and sea battles unchanged):
- posture defend and phase advance -> phase hold (the anchor stays where it is);
- posture attack and phase hold -> phase advance.
Phases form, engage and pursuit are left alone (form picks by posture itself). DW1, UF1 and DA1 still turn defence
into attack later (they set posture and phase themselves, not through set_plan). Never raises ("PS2 error: ...").
Hook: Tactician.set_plan after the anchor/form line (2 lines). No import of twai_tactics (no cycle).
"""
import twai_engineposture as PS

PS2_ON = True     # PS2 switch (owner: new switches on); False = set_plan exactly as before


def sync(tac, st):
    """Phase to match the posture of the plan just set. Returns the new phase or None (no change)."""
    if not PS2_ON:
        return None
    try:
        if tac.plan is None or not PS.is_field(tac):
            return None
        posture, phase = tac.posture(), tac.phase
        if posture == "defend" and phase == "advance":
            new = "hold"
        elif posture == "attack" and phase == "hold":
            new = "advance"
        else:
            return None
        tac.log("PS2: posture %s in phase %s: phase %s (%s)" % (
            posture, phase, new, "the anchor stops" if new == "hold" else "the line advances"))
        tac.set_phase(new, st)
        return new
    except Exception as e:  # noqa: BLE001
        try:
            tac.log("PS2 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa
            pass
        return None
