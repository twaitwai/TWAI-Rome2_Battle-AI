"""twai_gsrider.py: GS1 fix 14.12. (owner, game test 20261214_005304 battle 4, general A1.1, 01:30:29 to 01:31:19).

The general rode a GS1 strike side where the player's cavalry stood everywhere. H5's way_side (twai_genstrike) only
looked at enemy foot near the way. Now a side whose way or end point lies within reach of a free enemy rider (not
bound in melee, tac.is_free_cav) counts as dangerous: way_side prefers the first clear side that is also rider safe.
When every clear side is dangerous the old choice (the first clear side by length) stays; GEN3's timing gate refuses
a strike the general cannot ride back from. The rider measure is GN2's twai_genguard.cuts_off (a rider reaches a
point of the way before the general, with his time loss), as twai_genradius uses it. The SU1 gate (twai_support.
su1_gate) calls the same way_side, so both paths agree. Switch GS1_RIDER_SIDE_ON; False = way_side exactly as before.
"""
import sys

GS1_RIDER_SIDE_ON = True   # False = way_side takes the first side clear of enemy foot, riders not considered


def _GG():
    return sys.modules.get("twai_genguard") or __import__("twai_genguard")


def rider_on(tac, g, pts, foes, own, skip=None):
    """Id of a free (not bound in melee) enemy rider, not the strike target skip, that cuts off the general's way pts
    (general, waypoint, run-up, edge): he reaches a point of it before the general (GN2's cuts_off). None when the
    way is safe. Never raises (an error counts as safe)."""
    try:
        GG = _GG()
        gp = pts[0]
        for e in foes:
            if (e["id"] == skip or e.get("routing") or e.get("visible") is False or e.get("hidden")
                    or not tac.is_free_cav(e, own)):
                continue
            for q in pts[1:]:
                if GG.cuts_off(tac, g, e, gp, q, False):
                    return e["id"]
        return None
    except Exception:  # noqa: BLE001
        return None
