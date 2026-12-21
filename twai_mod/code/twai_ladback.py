"""twai_ladback.py - LG2: TWAI takes back a unit that climbed with the game AI (owner game test 20261221_195615; repairs the
LG1 keep() / Z13v is_up take-back, Nachtrag_LG1 item 3).

Finding: A1.2 and A1.3 (with the game AI since LG1 handed their towers over) climbed via their towers (A1.2 about 20:05:08,
A1.3 about 20:06:13), but TWAI never took them back: A1.2 stood 328 s inside 7 m from the wall with enemies 50 to 64 m away
until it was hit and routed, A1.3 was walked about 120 m into the city by the game AI and routed. Cause: twai_siege._update_job
takes a unit back only when is_up() holds, and the next line (LG1 keep) keeps every job of the game AI. is_up needs the
height above the ground nearby (SIEGE_WALL_HEIGHT_M 8 m); here the outside ground is 711.7, the city ground 716.7 and the wall or
tower deck 719 to 722, so a climbed unit is only 3 to 5 m above the ground nearby (elevated() says False, not None, so the
climb history fallback ATT_CLIMB_M is never asked) and the hold needs a wall distance under 25 m.

LG2, wall piece jobs with j["game"] only. inside(sa, j, u, now) is True when, for LG2_SAMPLES samples (state ticks) in a row,
it stands at least LG2_RISE_M above its lowest recorded height (the siege motion history and the job's own memory of the
last LG2_MEM_S s) inside the walls (city.is_inside), or, outside within LG2_NEAR_M of the wall line (on a tower deck), at least
LG2_RISE_M above the ground nearby (tac.ground_at; without a ground sample: above the job's own memory only, because on a hill
the army deploys lower than the wall foot and the battle-long history would count the slope as a climb).
The rise is the unit's own height now against its lowest, never a past maximum: a tower docking lifts the height for one
tick, and is_inside flickers at the wall foot, so the wall foot outside (height of the ground) and a single deck sample do
not count.
Hook: twai_siege._update_job at the is_up take-back (`is_up(...) or inside(...)`: the existing climbed branch logs "is on the
wall", pops the job and follows). Switch LG2_ON, SIEGE_WALL_HEIGHT_M and ATT_CLIMB_M stay (owner question). State: key lg2 of
the job. Log "LG2:". Never raises.
"""
LG2_ON = True
LG2_RISE_M = 3.0       # a climbed unit is 3 to 5 m above the ground nearby on this map (outside 711.7, deck 719 to 722)
LG2_NEAR_M = 25.0      # near the wall line (the hold distance of is_up)
LG2_SAMPLES = 2        # state ticks in a row (a tower docking lifts the height for one tick)
LG2_MEM_S = 300        # the job remembers its heights this long (the siege motion history holds 40 ticks)
LBL = "LG2: "


def inside(sa, j, u, now):
    """_update_job: True = the unit of the game AI job j climbed and stands on or behind the wall: TWAI takes it back."""
    if not LG2_ON or not j.get("game") or j.get("what") != "wall piece":
        return False
    try:
        s = j.setdefault("lg2", {"n": 0, "t": None, "h": []})
        alt = u.get("alt")
        if alt is None:
            s["n"] = 0
            return False
        if s["t"] == now:
            return s["n"] >= LG2_SAMPLES      # asked twice in one tick: counted once
        tac = sa.tac
        s["h"] = [p for p in s["h"] if now - p[0] <= LG2_MEM_S] + [(now, alt)]
        c = tac.city
        if c.is_inside(u["x"], u["z"]) is True:
            # inside the walls: the unit's own height against its lowest recorded one (siege motion plus the job's memory)
            low = min([p[1] for p in s["h"]] + [p[3] for p in tac.siege_motion.h.get(u["id"], []) if p[3] is not None])
            ok = alt - low >= LG2_RISE_M
        elif c.wall_dist(u["x"], u["z"]) <= LG2_NEAR_M:
            # near the wall line outside (tower deck): above the ground nearby, as tac.elevated does but with LG2_RISE_M. The
            # battle-long history is no base here: on a hill the army deploys lower than the wall foot
            g = tac.ground_at(u["x"], u["z"]) if hasattr(tac, "ground_at") else None
            ok = alt - (g if g is not None else min(p[1] for p in s["h"])) >= LG2_RISE_M
        else:
            ok = False
        s["t"] = now
        s["n"] = s["n"] + 1 if ok else 0
        if s["n"] < LG2_SAMPLES:
            return False
        if s["n"] == LG2_SAMPLES:
            tac.log(LBL + "%s climbed with the game AI and stands inside: TWAI takes it back" % u["id"])
        return True
    except Exception as ex:  # noqa
        try:
            sa.tac.log(LBL + "error %r" % (ex,))
        except Exception:  # noqa
            pass
        return False
