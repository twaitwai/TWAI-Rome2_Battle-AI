"""twai_misscrew.py - MSC1 (owner 21.12., game test 20261221_152207): a missile unit that pushes a tower or ladder drops it,
a melee unit takes it over.

Cause: A1.7 and A1.8 (crossbows) stood narrow at the start, so twai_siege took them for tower carriers (vehicles 2 and 3).
They got no wall job (missiles), SGM1 kept them out of tower range and they pushed both towers back to the missile line.
Owner: "stattdessen Gerät fallen lassen und eine andere Nahkampfeinheit besetzen lassen".

Existing rules used, not copied: the drop line of GAL1 (twai_galdrop, o=<id>,drop, cap drop) and the take-over of a vehicle
without a crew (twai_siege.update_vehicles, Z13x reocc). MSC1:
1. step(sa, st): the crew of a live vehicle (tower, ladder, ram; not a gallery) that is a missile unit (the roles of
   twai_siegecav._NOT_FIT) gets a drop line (one retry after MSC1_RETRY_S); it leaves veh_crew, its equipment guess and any job,
   and may not take a vehicle again (no_reocc). The vehicle is free at once for the take-over.
2. melee(tac, u): the take-over picks a melee foot unit (hook in update_vehicles): never a missile unit for any vehicle.
Switch MSC1_ON. State sa._msc1. Log "MSC1:". Hooks in twai_siege (update_vehicles). Never raises.
"""
MSC1_ON = True
MSC1_RETRY_S = 10      # a crew still on its vehicle this long after the drop line gets one more (at most MSC1_TRIES)
MSC1_TRIES = 2
LBL = "MSC1: "
_MISS = ("missile_inf", "javelin_inf", "artillery")


def missile(tac, u):
    """True for a missile foot unit (the role TWAI uses for it)."""
    try:
        return u.get("kind") == "ranged" or tac.eff_role(u) in _MISS
    except Exception:  # noqa
        return False


def melee(tac, u):
    """A foot unit that may crew a vehicle: foot and no missile unit."""
    return u.get("kind") == "inf" and not missile(tac, u)


def step(sa, st):
    """Once per siege step before the take-over: drop lines for missile crews. Never raises."""
    if not MSC1_ON or getattr(sa, "phase", None) not in ("approach", "assault", "breach"):
        return
    try:
        import twai_galdrop as GD
        if not GD.active(sa):
            return
        tac, now = sa.tac, st["tick"]
        veh = st.get("vehicles") or {}
        own = {u["id"]: u for u in tac.own(st)}
        m = sa.__dict__.setdefault("_msc1", {})
        for i, uid in sorted((getattr(sa, "veh_crew", None) or {}).items()):
            u = own.get(uid)
            if i not in veh or u is None or sa.veh_kind.get(i) == "gallery" or not missile(tac, u):
                continue
            r = m.get(uid)
            if r is not None and (now - r["t"] < MSC1_RETRY_S or r["n"] >= MSC1_TRIES):
                continue
            GD._mem(sa)["lines"].append("o=%s,drop" % uid)
            m[uid] = {"i": i, "t": now, "n": (r["n"] if r else 0) + 1}
            kind = sa.veh_kind.get(i) or sa.kinds.get(uid) or "equipment"
            sa.no_reocc.add(uid)
            sa.jobs.pop(uid, None)
            sa.kinds.pop(uid, None)
            sa.no_equip.add(uid)
            sa.veh_crew.pop(i, None)
            sa.veh_free[i] = now - getattr(__import__("twai_siege"), "ATT_VEH_FREE_S", 10)
            tac.log(LBL + "%s is a missile unit: it drops its %s (vehicle %d), a melee unit takes it over (owner 21.12.)" % (
                uid, kind, i))
    except Exception as ex:  # noqa
        try:
            sa.tac.log(LBL + "error %r, no drop" % (ex,))
        except Exception:  # noqa
            pass
