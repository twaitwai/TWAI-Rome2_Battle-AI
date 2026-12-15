"""twai_su1reinf.py: SU1 fix 15.12. (owner 15.12.): the general reinforces a losing own line unit from behind.

Players: "the general stays completely uninvolved". SU1's even line fight pick (twai_support.Support._even_pick, SU1_EVEN_ON)
strikes a bound enemy foot unit in the flank or rear, but in a continuous line every side passes enemy foot and GEN3 says a
free rider would catch him (scene bank: it never fires). Owner rule: when he cannot strike safely, he REINFORCES THE LINE.
- Start (fallback at the end of _even_pick, only when GEN3's general gates hold and every strike candidate was vetoed): the
  worst losing own foot unit c (GP strength of the own units on the enemy foot unit x under SU1_EVEN_LOSE_R, with him and
  the mates the gang still at SU1_GEN_GANG, within his reach: the same candidates as the strike) whose join spot S lies
  SU1R_BACK_M behind c (on the line from x through c, away from x) passes: the leg from him to S is clear of enemy foot
  (twai_genstrike._blocker_on) and of a free enemy rider that cuts it off (twai_gsrider.rider_on), and the CMD4c danger guard
  (twai_cmdstay._danger, CMD4C_DANGER_ALL_ON) sees no free enemy rider at the spot and no GE2 threat. (A wider rider radius
  was tried: free riders stand 70 to 150 m off in every scene bank scene, it vetoed every start.) PT1's escape forecast
  (PTX.gen_ok, a long strike alone) is not asked for a reinforce: it said no in all 34 picks of the bank, the guard above
  and the leave rules replace it. The old general rules
  in Support.general (men share, plan gate PTX.gen_ok, GN2 radius, rest, GE1 job, worn) stay.
- Job (the SU1 general job, group "General SU1 reinforce"): move to S behind c (GS1's move group), then a straight attack
  on x, no attack_from, no GS1 side (he fights beside his own unit, not past the enemy).
- Leave (hook in Support.general's end list, with SU1's own ends: x routs, c free after SU1_GEN_FREE_S, worn, 45 s, GN2 radius,
  reach lost): c routs or dies, the line wins without him (strength of the own units on x at SU1R_WIN_R), a GE1 escape job or
  a worn general, he lost more than SU1G_LOSS_10S of his start men in 10 s (SU1g's limit), the danger guard fires at him or at
  his spot, the leg to the spot is cut off. Logs "SU1: general ... (SU1 fix 15.12.)", at most once per key in SU1R_SAY_S.
Switch twai_support.SU1_REINFORCE_ON (default on; off = _even_pick returns None where it did). Never raises (no pick, no job). Tests:
twai_dev/tests/test_twai_su1_reinforce_1415.py."""
import math
import sys
from types import SimpleNamespace

SU1R_BACK_M = 30.0    # guessed: the join spot lies this far behind the losing unit's centre, on the line x -> c
SU1R_REACHED_M = 15.0  # as GS1_REACHED_M: spot reached, he attacks x straight
SU1R_WIN_R = 1.25     # the own units alone on x are worth this of it: the line wins, he leaves (loses at SU1_EVEN_LOSE_R 1.0)
SU1R_TRY_N = 3        # candidates (worst fight first) per tick
SU1R_SAY_S = 10       # the same refusal line at most this often
TAG = "reinforces"    # the pick text word that marks a reinforce pick (is_rf)


def _m(name):
    return sys.modules.get(name) or __import__(name)


def on():
    """The switch twai_support.SU1_REINFORCE_ON."""
    return bool(_m("twai_support").SU1_REINFORCE_ON)


def _mem(tac, now):
    m = tac.__dict__.get("_su1_reinforce")
    if m is None or now < m.get("last", now):   # a new battle (the tick runs back)
        m = tac.__dict__["_su1_reinforce"] = {"said": {}, "err": False, "last": now}
    m["last"] = now
    return m


def _say(tac, now, key, text):
    m = _mem(tac, now)
    if now - m["said"].get(key, -1e9) >= SU1R_SAY_S:
        if len(m["said"]) > 60:
            m["said"].clear()
        m["said"][key] = now
        tac.log("SU1: %s (SU1 fix 15.12.)" % text)


def _err(tac, ex):
    m = tac.__dict__.setdefault("_su1_reinforce", {"said": {}, "err": False, "last": 0})
    if not m.get("err"):
        m["err"] = True
        tac.log("SU1: reinforce error (%s: %s), no reinforce (SU1 fix 15.12.)" % (type(ex).__name__, ex))


def is_rf(got):
    """True: the pick (enemy, own unit, text) of Support.general is a reinforce pick."""
    return bool(got) and len(got) > 2 and str(got[2]).startswith(TAG)


def spot(x, c):
    """The join spot: SU1R_BACK_M behind the own unit c on the line from the enemy x through c (xz tuple)."""
    dx, dz = c["x"] - x["x"], c["z"] - x["z"]
    d = math.hypot(dx, dz)
    if d < 1e-6:
        return (c["x"], c["z"])
    return (c["x"] + dx / d * SU1R_BACK_M, c["z"] + dz / d * SU1R_BACK_M)


def danger(tac, st, g, p, foes, own, x):
    """Why the general must not be at the spot p (text) or None: the CMD4c guard (twai_cmdstay._danger, a free enemy rider
    at him, CMD4C_DANGER_ALL_ON, a GE2 threat) at p and at his own place; enemy foot and riders bound in melee are cover."""
    CS, RS = _m("twai_cmdstay"), _m("twai_gsrider")
    free = [e for e in foes if e.get("men", 1) and not e.get("routing") and tac.is_free_cav(e, own)]
    ids = {e["id"] for e in free}
    ctx = SimpleNamespace(tac=tac, st=st, enemy=foes, free=free)
    cover = {e["id"] for e in foes if e["id"] not in ids}   # only a FREE enemy rider is a danger here
    fight = {x["id"]}
    for gu in (dict(g, x=p[0], z=p[1]), g):
        why = CS._danger(ctx, gu, cover, fight)
        if why:
            return why
    gp = (g["x"], g["z"])
    e = RS.rider_on(tac, g, [gp, p], foes, own, x["id"])
    return "%s cuts off the way to the spot" % e if e else None


def way_blocker(tac, g, p, x, foes):
    """Id of an enemy foot unit (not x) within H5_WAY_CLEAR_M of his way to the spot, else None (H5's check)."""
    return _m("twai_genstrike")._blocker_on(tac, x, foes, [(g["x"], g["z"]), p])


def pick(tac, st, g, foes, own, cands, now):
    """(enemy x, own unit c, text) of the first candidate (fv, sp, x, c) that passes the way and danger checks, else None.
    cands are the even strike candidates of Support._even_pick (losing own unit, reachable, gang ratio held). Never raises."""
    try:
        if not on():
            return None
        for fv, _sp, x, c in sorted(cands, key=lambda t: t[:2])[:SU1R_TRY_N]:
            SU = _m("twai_support")
            lv = SU._h1(tac, "level", c["id"]) or 0
            if lv > SU.SU1_LEVEL_MAX:   # SU1's helper rule: a unit past waver (H1 level over 3) breaks before he arrives
                _say(tac, now, ("lvl", c["id"]), "general %s no reinforce of %s: H1 level %d" % (g["id"], c["id"], lv))
                continue
            p = spot(x, c)
            b = way_blocker(tac, g, p, x, foes)
            if b:
                _say(tac, now, ("way", c["id"], b), "general %s no reinforce of %s: %s on his way to the spot" % (g["id"], c["id"], b))
                continue
            why = danger(tac, st, g, p, foes, own, x)
            if why:
                _say(tac, now, ("danger", c["id"], why[:6]), "general %s no reinforce of %s: %s" % (g["id"], c["id"], why))
                continue
            return x, c, "%s behind %s against %s, %s loses (%.2f)" % (TAG, c["id"], x["id"], c["id"], fv)
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
    return None


def line_wins(tac, g, x, own, touch):
    """True when the own foot units on the enemy x (without him) are worth SU1R_WIN_R of x or more (GP strength)."""
    GP, SU = _m("twai_gangpower"), _m("twai_support")
    cs = [c for c in own if c["id"] != g["id"] and SU._alive(c) and any(f["id"] == x["id"] for f in touch.get(c["id"]) or ())]
    if not cs:
        return False
    fv = sum(GP.strength(tac, c, x, [f for f in touch[c["id"]] if f["id"] != x["id"]]) for c in cs) * GP.flank_u(tac, cs, [x])
    return fv >= SU1R_WIN_R


def leave(tac, st, g, j, foes, own, touch, now):
    """Why the general leaves a reinforce job (text), or None. Hook in Support.general's end list. Never raises (None)."""
    if not on() or not j.get("rf"):
        return None
    try:
        SU, GS, GE, RG = _m("twai_support"), _m("twai_genstrike"), _m("twai_genescape"), _m("twai_genrider")
        x, c = st["by_id"].get(j["foe"]), st["by_id"].get(j["for"])
        if not SU._alive(c) or c.get("routing"):
            return "reinforce: %s routs or dies" % j["for"]
        if x is not None and line_wins(tac, g, x, own, touch):
            return "reinforce: the line wins on %s" % j["foe"]
        if GE.job(tac, now) is not None or GE.worn(tac, g):
            return "reinforce: GE1, he must escape or is worn"
        start = float(tac.init_men.get(g["id"]) or g["men"] or 1)
        lost = tac.losses(g["id"], now, 10)
        if lost > RG.SU1G_LOSS_10S * start:
            return "reinforce: he lost %d men in 10 s (limit %.0f)" % (lost, RG.SU1G_LOSS_10S * start)
        if x is not None:
            why = danger(tac, st, g, spot(x, c), foes, own, x)
            if why:
                return "reinforce: danger, " + why
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
    return None


def group(tac, st, g, j, own, foes):
    """The reinforce group of this tick (move to the spot behind c, then a straight attack on x) or None (ends the job)."""
    try:
        x, c = st["by_id"].get(j["foe"]), st["by_id"].get(j["for"])
        if x is None or c is None:
            return None
        p = spot(x, c)
        near = math.hypot(g["x"] - p[0], g["z"] - p[1]) <= SU1R_REACHED_M
        ahead = math.hypot(g["x"] - x["x"], g["z"] - x["z"]) <= math.hypot(p[0] - x["x"], p[1] - x["z"])
        if j.get("rfp") != "attack" and (near or ahead):
            j["rfp"] = "attack"
        if j.get("rfp") == "attack":
            tac.notes[g["id"]] = "General: SU1 reinforces %s against %s" % (j["for"], j["foe"])
            return {"name": "General SU1 reinforce", "units": [g["id"]], "task": "attack", "target": x["id"],
                    "run": True, "on_target_lost": "halt", "cycle": False}
        b = way_blocker(tac, g, p, x, foes)
        if b:
            _say(tac, st["tick"], ("way2", c["id"], b), "general %s ends the reinforce of %s: %s on his way" % (g["id"], c["id"], b))
            return None
        tac.notes[g["id"]] = "General: SU1 rides behind %s to reinforce it against %s" % (j["for"], j["foe"])
        return {"name": "General SU1 reinforce", "units": [g["id"]], "task": "move", "to": [p[0], p[1]],
                "shape": "free", "positions": [{"unit": g["id"], "x": p[0], "z": p[1]}], "run": True,
                "face": [x["x"], x["z"]]}
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return None
