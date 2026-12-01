"""twai_formrun.py - RN1: the forming phase is run at a run (owner 23.11., game test 20261123_151227: walking to the slots
took 126 s of battle time before the line advanced).

Rule: field battle, phase form, nearest living enemy more than RN1_ENEMY_M away: every move group with own foot gets
"run": True. Not for groups of tired units (twai_fatigue.WALK_ABOVE_LEVEL, B1b), not for exit groups (those run
already or must not). The phalanx stays on while running (owner rule PH3). Hook: Tactician.step after the late pass
(2 lines). Never raises. Switch RN1_ON (False: the groups exactly as before).
"""
RN1_ON = True
RN1_ENEMY_M = 200.0      # the nearest enemy land unit is farther than this from every unit of the group


def apply(tac, st, groups, foes):
    if not RN1_ON:
        return
    try:
        _apply(tac, st, groups)
    except Exception as e:  # noqa: BLE001
        try:
            tac.log("RN1 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa
            pass


def _apply(tac, st, groups):
    if getattr(tac, "phase", None) != "form":
        return
    import twai_defattack as DA
    if not DA.PS.is_field(tac):
        return
    import twai_fatigue as FA
    his = DA.his_units(tac, st)
    by = st.get("by_id") or {u["id"]: u for u in st["units"]}
    n = 0
    for g in groups:
        if g.get("task") not in ("move", None) or g.get("run"):
            continue
        us = [by[x] for x in g.get("units") or [] if x in by]
        if not us:
            continue
        if not any(u.get("kind") == "inf" for u in us):
            continue   # riders and ranged units only walk to their slots in a few seconds anyway (IV3 scene 4: I4)
        if any(DA._d(DA._p(u), DA._p(e)) < RN1_ENEMY_M for u in us for e in his):
            continue
        try:
            fat = getattr(tac, "fatigue", None)
            if fat is not None and any((fat.level(u["id"]) or 0) > FA.WALK_ABOVE_LEVEL for u in us):
                continue
        except Exception:  # noqa: BLE001
            pass
        g["run"] = True
        n += 1
    s = tac.__dict__.setdefault("_rn1", {"said": False})
    if n and not s["said"]:
        s["said"] = True
        tac.log("RN1: forming phase at a run (%d groups)" % n)
