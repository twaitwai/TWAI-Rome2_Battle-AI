"""twai_elstrength.py - EL6: matchup in 5 grades, elephant targets by gang strength, fire arrows on elephants among
his units (owner 25.11., switch EL6_ON; hooks in twai_startplan.py, twai_localplan.py and twai_elshock.py).

A. MATCHUP grades (START PLAN DATA table and the LV1 situation table): twai_startplan.verdict keeps its 3 grades
   (wins, even, loses, never; every engine reader stays as it is). grade5 splits them by the same matchup score:
   "wins" above EL6_CLEAR_SCORE is "wins clearly", "loses" below -EL6_CLEAR_SCORE is "loses clearly". "never" and a
   pike front "loses" by rule stay as they are. Readers use WIN, LOSE, GOOD and BAD below (old 3 word records too).
B. Elephant target (twai_elshock.pick, EL2): the score gets EL6_GANG_W x log of the gang strength ratio, clamped to
   EL6_GANG_CAP: the elephant plus own units already fighting the target against the target plus his units within
   EL6_HIS_NEAR_M of it (twai_gangpower strength and flank_u as twai_support does; morale and H1 break incl.
   fatigue inside). A target it beats clearly ranks first, one it loses to clearly last. No ban from strength alone;
   real pikes from the front stay forbidden by twai_elshock.allowed before this term.
C. Fire arrows (twai_startplan.missile_focus_m, all missile target picks): an enemy elephant within the flaming
   range of a unit that has flaming missiles (Z24 ammo table, else the flaming projectile of its bow or javelin),
   ammunition left, flaming allowed (no twai_flaming_off.txt, no twai_rain.txt), with at least EL6_FIRE_MIN_NEAR other
   enemy units or his general within EL6_FIRE_NEAR_M, takes EL6_FIRE_M metres off its distance (burning elephants run
   wild and hit their own side). Z24 then loads the flaming arrows by itself ("fire frightens elephants").
EL6_ON False: everything exactly as before. Never raises.
"""
import math

EL6_ON = True               # EL6 switch (owner 25.11.: new switches on); False = 3 grades, EL2 pick and missile picks as before
EL6_CLEAR_SCORE = 20.0      # matchup score beyond this (2.5 x twai_startplan.VERDICT_WIN 8): "wins/loses clearly"
EL6_GANG_W = 10.0           # elephant pick: this many score points per log unit of the gang strength ratio ...
EL6_GANG_CAP = 1.4          # ... clamped to +-this (ratio about 4 or 1/4: about +-14 points, more than contact 12)
EL6_HIS_NEAR_M = 40.0       # his units this close to the target count on his side
EL6_FIRE_M = 150.0          # missile pick: metres taken off the distance of an elephant among his units
EL6_FIRE_NEAR_M = 40.0      # his units this close to the elephant count ...
EL6_FIRE_MIN_NEAR = 2       # ... at least this many (or his general alone)

WIN = ("wins clearly", "wins")
LOSE = ("loses", "loses clearly")
GOOD = WIN + ("even",)
BAD = ("never",) + LOSE
GRADES = ("wins clearly", "wins", "even", "loses", "loses clearly", "never")


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def score(tac, a, e):
    """The matchup score twai_startplan.verdict grades (matchup plus TR1 ground)."""
    import twai_startplan as SP
    import twai_terrainmap as TM
    T = SP._T(tac)
    db = tac.db
    s = T.matchup(db, a, db.role_of(a), e, db.role_of(e))
    if TM.TR1_ON:
        s += SP.GX.delta(tac, a, e)
    return s


def grade5(v, s):
    """5 grades from the 3 grade verdict v and the matchup score s."""
    if v == "wins" and s > EL6_CLEAR_SCORE:
        return "wins clearly"
    if v == "loses" and s < -EL6_CLEAR_SCORE:
        return "loses clearly"
    return v


def verdict(tac, a, e):
    """twai_startplan.verdict with 5 grades when EL6_ON."""
    import twai_startplan as SP
    v, k = SP.verdict(tac, a, e)
    if EL6_ON and v in ("wins", "loses"):
        try:
            v = grade5(v, score(tac, a, e))
        except Exception:  # noqa
            pass
    return v, k


# ---------------------------------------------------------------- B. elephant target by gang strength

def gang(tac, u, e, bound, foes):
    """Gang strength ratio: u plus bound (own units fighting e) against e plus his units near e (1.0 = even)."""
    import twai_gangpower as GP
    hl = [f for f in foes if f["id"] != e["id"] and _d(f, e) < EL6_HIS_NEAR_M]
    ms = [u] + [a for a in bound if a["id"] != u["id"]]
    return sum(GP.strength(tac, m, e, hl) for m in ms) * GP.flank_u(tac, ms, [e] + hl)


def gang_bonus(tac, u, e, bound, foes):
    """(score points, ratio) for the EL2 pick; (0.0, None) on any error."""
    try:
        r = gang(tac, u, e, bound, foes)
        return EL6_GANG_W * max(-EL6_GANG_CAP, min(EL6_GANG_CAP, math.log(max(1e-6, r)))), r
    except Exception:  # noqa
        return 0.0, None


# ---------------------------------------------------------------- C. fire arrows on elephants among his units

def _flaming_proj(tac, u):
    import twai_siege as SG
    ent = SG.ammo_table().get(u["type"])
    if ent is not None:
        return ent.get("flaming")
    m = tac.db.get(u["type"]).get("missile") or {}
    return SG.flaming_projectile(u["type"], m.get("type"))[0] if m.get("type") in SG.FLAME_TYPES else None


def _flaming_ok(tac):
    import twai_artillery as ART
    gd = getattr(tac, "game_dir", None)
    if not ART.ammo_enabled(gd):
        return False
    am = getattr(tac, "ammo", None)
    return am.flaming_ok(tac) if am is not None else ART.SG.flaming_enabled(gd) and not ART.marker(gd, ART.RAIN_MARKER)


def fire_m(tac, u, e, foes):
    """Metres off the missile distance of enemy elephant e for own missile unit u (0.0 when the rule does not apply)."""
    if not EL6_ON or not foes:
        return 0.0
    try:
        if tac.db.role_of(e) != "elephant" or (u.get("ammo") is not None and u["ammo"] <= 0):
            return 0.0
        fp = _flaming_proj(tac, u)
        if not fp:
            return 0.0
        import twai_artillery as ART
        rng, _mn = ART.ranges(tac, u)
        if _d(u, e) > ART.AMMO_RANGE_K * ART.proj_range(fp, rng) or not _flaming_ok(tac):
            return 0.0
        near = [f for f in foes if f["id"] != e["id"] and _d(f, e) <= EL6_FIRE_NEAR_M]
        if len(near) >= EL6_FIRE_MIN_NEAR or any(tac.is_general(f) for f in near):
            return EL6_FIRE_M
    except Exception:  # noqa
        pass
    return 0.0
