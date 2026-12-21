"""twai_ladgame.py - LG1: ladder and tower carriers go to the game AI when TWAI's wall assault cannot work (owner rule of the
rams, Z13z5: "let the game do what TWAI does not manage"; owner game tests 20261221_134418, _144323, _150343).

Cause: in 134418 every attack_building on a wall piece said "unknown building 28129": the city map numbers its buildings
in its file order (28146), the game had 28107 and a mod list of its own, so the wall numbers do not fit. The carriers then
stood 60 s and were dropped ("no siege equipment, waits with the others"): the ladders never moved. A bridge scan of the
game's walls (WSC1) stopped the bridge timer twice (as the DPL1 item dump on 30.11.), so the bridge cannot look them up.

LG1, siege attack only, wall piece jobs only (gates keep their own rules):
1. unsure(sa): the city model's building count differs from the game's (twai_mapfp count of this battle): the wall numbers
   of the map are not the game's. Then every ladder or tower carrier goes to the game AI at once (release); the game sets
   up its ladders and towers itself.
2. refuse(sa, j, ...): a carrier that did not get on (60 s without moving, or 45 s at the wall without getting up) goes to
   the game AI instead of waiting with the others, when the numbers do not fit or it is the crew of a live vehicle (a
   unit that only looked narrow keeps the old drop: it may have no equipment).
3. keep(j): a job with the game AI stays (no TWAI order) until the unit is on the wall: twai_siege then takes it back as
   for every climbed unit (follow, fight on the wall); TK2 in the bridge holds its first order 2 ticks.
WSH1: when twai_wallshift has a plan the numbers are known (unsure False), and a refused or stuck carrier still ends with the
game AI (refuse). Switch LG1_ON. State sa._lg1. Log "LG1:". Hooks in twai_siege (_carrier_group, _update_job). Never raises.
"""
LG1_ON = True
LBL = "LG1: "
_CARRY = ("tower", "ladder", "engine", "unknown")


def _st(sa):
    m = sa.__dict__.get("_lg1")
    if m is None:
        m = sa.__dict__["_lg1"] = {"unsure": None, "said": set()}
    return m


def unsure(sa):
    """True when the map's building numbers are not the game's: building count of the city model != the game's count from
    twai_mapfp (read once per siege attack). None (unknown) counts as False."""
    m = _st(sa)
    try:
        import twai_wallshift as WSH   # WSH1: the shifted wall numbers are known, the bridge checks each one (asked every time)
        if WSH.sure(sa.tac):
            if "wsh1" not in m["said"]:
                m["said"].add("wsh1")
                sa.tac.log(LBL + "WSH1 knows the game's wall piece numbers: ladders and towers keep their orders")
            return False
    except Exception:  # noqa
        pass
    if m["unsure"] is None:
        try:
            import twai_mapfp as F
            import twai_paths as P
            fp = F.read(P.game_dir())
            n = fp.get("count") if isinstance(fp, dict) else None
            city = getattr(getattr(sa.tac, "city", None), "city", None)
            mine = len(getattr(city, "buildings", None) or []) or None
            m["unsure"] = bool(n and mine and n != mine)
            m["counts"] = (mine, n)
            if m["unsure"]:
                sa.tac.log(LBL + "the city map has %d buildings, the game %d: the map's wall numbers are not the game's, "
                           "ladder and tower carriers go to the game AI (owner rule: let the game do what TWAI does not "
                           "manage)" % (mine, n))
        except Exception:  # noqa
            m["unsure"] = False
    return m["unsure"]


def _carrier(sa, uid):
    return (getattr(sa, "kinds", None) or {}).get(uid) in _CARRY or uid in (getattr(sa, "veh_crew", None) or {}).values()


def hand(sa, j, u, now):
    """_carrier_group: True when the wall piece job j of u is with the game AI (then the group is a release)."""
    if not LG1_ON or j.get("what") != "wall piece":
        return False
    try:
        if j.get("game"):
            return True
        if unsure(sa) and _carrier(sa, u["id"]):
            j["game"] = now
            sa.tac.log(LBL + "%s takes its %s to wall piece %d with the game AI" % (
                u["id"], sa.kinds.get(u["id"]) or "equipment", j["k"]))
            return True
    except Exception:  # noqa
        return False
    return False


def refuse(sa, j, uid, now, why):
    """_update_job, a wall piece carrier did not get on: True = it goes to the game AI (the job stays) instead of being
    dropped."""
    if not LG1_ON or j.get("what") != "wall piece" or j.get("game"):
        return False
    try:
        # a unit that only looked narrow may have no equipment at all (the old drop is right then): only with numbers
        # that do not fit, or for the crew of a live vehicle
        import twai_wallshift as WSH   # WSH1: a wall order the bridge may refuse (item does not fit): the 60 s drop ends with the game AI
        if not _carrier(sa, uid) or not (unsure(sa) or WSH.sure(sa.tac) or uid in (getattr(sa, "veh_crew", None) or {}).values()):
            return False
        j["game"] = now
        sa.tac.log(LBL + "%s %s at wall piece %d: its %s goes to the game AI (owner rule: let the game do what TWAI does "
                   "not manage)" % (uid, why, j["k"], sa.kinds.get(uid) or "equipment"))
        return True
    except Exception:  # noqa
        return False


def keep(j):
    """_update_job after the climb check: True = the job is with the game AI, no TWAI check."""
    return bool(LG1_ON and j.get("what") == "wall piece" and j.get("game"))
