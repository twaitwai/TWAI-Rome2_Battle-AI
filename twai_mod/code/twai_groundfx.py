"""twai_groundfx.py - TR1b (Plan_TR.md section 5, owner 25.11.): ground effects and height in the power and forecast sums.

A unit standing or fighting on a ground type gets the effects of the active load order (twai_terrainmap.effects: the
db tables ground_type_to_stat_effects and unit_ground_type_movement_modifiers, read at every start, so a new mod
brings its values; vanilla forest speed 0.7, "Terrain effects.pack" adds melee, charge, bonus vs cavalry, morale).
Height: the kv rules of the load order (melee_height_damage_modifier_max_coefficient, ..._max_difference,
relative_melee_height_delta_divisor, missile_height_damage_modifier_*; DeI 0.1, vanilla 0.3). Assumption (owner
question O3): the damage modifier is coefficient x clamp(dh x divisor, -max_difference, max_difference) /
max_difference for melee and coefficient x clamp(dh / max_difference, -1, 1) for missiles, dh = own minus his height
from the bridge (u["alt"]); the higher unit deals that much more damage, the lower that much less.
  delta(tac, a, e)        matchup points of own a against e from both grounds and the height (twai_tactics.matchup
                          with the multiplied stats minus without, plus 6 x ln of the damage ratio). START PLAN DATA
                          MATCHUP and LV1 through twai_startplan.verdict.
  pair_factor(tac, a, e)  exp(delta / 6): GP strength (twai_gangpower.ratio).
  unit_factor(tac, u)     the unit on its ground against itself on neutral ground: twai_forecast.power.
  height_ratio(tac, a, e) melee damage ratio of a over e by height: twai_forecast._decide.
  path_speed(tac, u, p)   mean speed factor along the straight way, sampled every PATH_STEP_M: twai_forecast.eta.
                          One factor until owner test T4: the movement modifier of the unit category (fallback stat_speed).
  posture_factor(tac, st) own over his ground factor, times the height factor only when his army stands higher
                          (attacking uphill is weaker; the higher side gets no bonus to leave its hill): PS1.
  favoured(tac, u, g)     the effects of ground g make u stronger (combat factor over 1 + FAVOUR_EPS).
GRD2: every other ground stat of the load order too (twai_groundall: stat groups, immune attributes, bonus vs infantry
and elephants, armour, health, and the missile side: accuracy, missile damage, reloading, missile block chance).
Every factor is exactly 1.0 (delta 0.0) when the ground and the heights are unknown, without a game folder, or with
the switch twai_terrainmap.TR1_ON off. Never raises. No import of twai_tactics (its module via type(tac)).
"""
import math
import sys

import twai_groundall as GA   # GRD2: every ground stat of the load order (switch GA.GRD2_ON)
import twai_mapfiles as M
import twai_morx as MX   # MORX (f): the weight per morale point follows the morale values of the load order
import twai_terrainmap as TM

MEN_SCALE = 6.0        # twai_tactics.matchup: 6 x ln(men ratio); the same scale turns a damage ratio into points
PATH_STEP_M = 20.0     # Plan_TR: speed factor sampled every 20 m along the way
FAVOUR_EPS = 0.02      # a ground favours a unit when its combat factor there is above 1 + this
DELTA_CAP = 30.0       # matchup points at most from ground and height
CHARGE_W = 0.12        # points per charge bonus point of a rider (twai_gangpower.GP_CHARGE_W)
MORALE_W = 0.1         # points per morale point (twai_gangpower.GP_MORALE_W)
STATS = {"stat_melee_attack": ("melee_attack",), "stat_melee_defence": ("melee_defence",),
         "stat_charge_bonus": ("charge",), "stat_morale": ("morale",), "stat_shield_defence": ("shield_def",)}
WEAPON = {"stat_melee_damage_base": "damage", "stat_melee_damage_ap": "ap", "stat_bonus_vs_cavalry": "v_cav"}
CAV_ROLES = ("shock_cav", "melee_cav", "missile_cav", "general", "chariot")


from twai_unitq import module_of_tac as _T


def category(tac, u):
    """Category of unit_ground_type_movement_modifiers: inf_melee, inf_ranged, cavalry, elephants, artillery."""
    try:
        r = tac.db.role_of(u)
    except Exception:  # noqa
        r = None
    if r in CAV_ROLES:
        return "cavalry"
    if r == "elephant":
        return "elephants"
    if r == "artillery":
        return "artillery"
    if r in ("missile_inf", "javelin_inf"):
        return "inf_ranged"
    return "inf_melee"


def ground_of(tac, u):
    bt = TM.terrain(tac)
    if bt is None or not bt.features():
        return None
    try:
        return bt.ground(u["x"], u["z"])
    except Exception:  # noqa
        return None


def _mults(eff, ground, d=None):
    """Combat multipliers of a ground type (stat_speed left out); {} when none. d: the unit's json dict (GRD2)."""
    if GA.GRD2_ON and d is not None:   # GRD2: its stat group's rows and its immunity count too
        return GA.unit_mults(eff, ground, d)
    if not eff or not ground:
        return {}
    return {k: v for k, v in ((eff.get("stat") or {}).get(ground) or {}).items()
            if k != "stat_speed" and v is not None and abs(float(v) - 1.0) > 1e-9}


def _modded(d, mults):
    """Copy of a unit's json dict with the ground multipliers applied (melee_ref scales with the base damage)."""
    d2 = dict(d or {})
    for k, keys in STATS.items():
        if k in mults:
            for key in keys:
                if d2.get(key) is not None:
                    d2[key] = d2[key] * mults[k]
    w = dict(d2.get("weapon") or {})
    for k, key in WEAPON.items():
        if k in mults and w.get(key) is not None:
            w[key] = w[key] * mults[k]
    d2["weapon"] = w
    if "stat_melee_damage_base" in mults and d2.get("melee_ref") is not None:
        d2["melee_ref"] = d2["melee_ref"] * mults["stat_melee_damage_base"]
    if GA.GRD2_ON:   # GRD2: bonus vs infantry and elephants, armour, health, shield armour
        GA.modded(d2, mults)
    return d2


class _ProxyDB:
    """twai_tactics.matchup reads only db.get: two fake type keys carry the modified dicts."""

    def __init__(self, a, b):
        self.d = {"__tr1_a": a, "__tr1_b": b}

    def get(self, typ):
        return self.d.get(typ) or {}


def melee_height(eff, dh):
    """Melee damage modifier (fraction, + for the higher unit) for a height difference dh in metres (assumption O3)."""
    h = (eff or {}).get("height") or {}
    c = h.get("melee_height_damage_modifier_max_coefficient")
    md = h.get("melee_height_damage_modifier_max_difference")
    dv = h.get("relative_melee_height_delta_divisor")
    if not c or not md or not dv or not dh:
        return 0.0
    return float(c) * max(-md, min(md, dh * dv)) / float(md)


def missile_height(eff, dh):
    """Missile damage modifier (fraction) for a shooter dh metres above (+) or below (-) its target (assumption O3)."""
    h = (eff or {}).get("height") or {}
    c = h.get("missile_height_damage_modifier_max_coefficient")
    md = h.get("missile_height_damage_modifier_max_difference")
    if not c or not md or not dh:
        return 0.0
    return float(c) * max(-1.0, min(1.0, dh / float(md)))


def _alt(u):
    a = u.get("alt")
    return None if a is None else float(a)


def _stat_points(tac, a, ma, e, me):
    """matchup points of a against e with the ground multipliers minus without (0.0 without multipliers)."""
    if not ma and not me:
        return 0.0
    T = _T(tac)
    ra, re_ = tac.db.role_of(a), tac.db.role_of(e)
    da, de = tac.db.get(a["type"]) or {}, tac.db.get(e["type"]) or {}
    ma2, me2 = _modded(da, ma), _modded(de, me)
    px = _ProxyDB(ma2, me2)
    a2, e2 = dict(a, type="__tr1_a"), dict(e, type="__tr1_b")
    pts = T.matchup(px, a2, ra, e2, re_) - T.matchup(_ProxyDB(da, de), a2, ra, e2, re_)
    # charge and morale are not in matchup: the twai_gangpower.edge weights (GP_CHARGE_W, GP_MORALE_W)
    if T.is_cav(ra):
        pts += CHARGE_W * ((ma2.get("charge") or 0) - (da.get("charge") or 0))
    if T.is_cav(re_):
        pts -= CHARGE_W * ((me2.get("charge") or 0) - (de.get("charge") or 0))
    pts += MORALE_W * MX.w_factor(tac.db) * (((ma2.get("morale") or 0) - (da.get("morale") or 0)) - ((me2.get("morale") or 0)
                                                                              - (de.get("morale") or 0)))
    if GA.GRD2_ON:   # GRD2: missile side (accuracy, missile damage, reloading of shooters, block chance of targets)
        pts += GA.missile_points(ra, da, ma, re_, de, me)
    return pts


def delta(tac, a, e):
    """Matchup points of own a against e from the ground under both and their height difference (see module text)."""
    if not TM.TR1_ON:
        return 0.0
    try:
        eff = TM.effects(tac)
        if not eff:
            return 0.0
        pts = _stat_points(tac, a, _mults(eff, ground_of(tac, a), tac.db.get(a["type"])), e,
                           _mults(eff, ground_of(tac, e), tac.db.get(e["type"])))
        ha, he = _alt(a), _alt(e)
        if ha is not None and he is not None:
            h = melee_height(eff, ha - he)
            if h:
                pts += MEN_SCALE * math.log((1.0 + h) / max(1e-6, 1.0 - h))
        return max(-DELTA_CAP, min(DELTA_CAP, pts))
    except Exception as ex:  # noqa
        TM._err(tac, ex)
        return 0.0


def pair_factor(tac, a, e):
    d = delta(tac, a, e)
    return math.exp(d / MEN_SCALE) if d else 1.0


def _unit_ground_factor(tac, u, ground):
    eff = TM.effects(tac)
    m = _mults(eff, ground, tac.db.get(u["type"]))
    if not m:
        return 1.0
    return math.exp(max(-DELTA_CAP, min(DELTA_CAP, _stat_points(tac, u, m, u, {}))) / MEN_SCALE)


def unit_factor(tac, u):
    """u on the ground under it against itself on neutral ground (1.0 without combat effects there)."""
    if not TM.TR1_ON:
        return 1.0
    try:
        return _unit_ground_factor(tac, u, ground_of(tac, u))
    except Exception as ex:  # noqa
        TM._err(tac, ex)
        return 1.0


def favoured(tac, u, ground):
    """True when the effects of `ground` make u stronger in melee (e.g. a mod's bonus for foot in forest)."""
    try:
        return _unit_ground_factor(tac, u, ground) > 1.0 + FAVOUR_EPS
    except Exception:  # noqa
        return False


def height_ratio(tac, a, e):
    """Melee damage ratio (1 + h) / (1 - h) of a over e by their bridge heights (1.0 when unknown)."""
    if not TM.TR1_ON:
        return 1.0
    try:
        ha, he = _alt(a), _alt(e)
        if ha is None or he is None:
            return 1.0
        h = melee_height(TM.effects(tac), ha - he)
        return (1.0 + h) / max(1e-6, 1.0 - h) if h else 1.0
    except Exception as ex:  # noqa
        TM._err(tac, ex)
        return 1.0


def speed(eff, cat, ground):
    """Speed factor of a category on a ground: the movement modifier (fallback stat_speed; T4 decides the rule)."""
    if not ground:
        return 1.0
    mv = ((eff or {}).get("move", {}).get(cat) or {}).get(ground)
    return float(mv) if mv is not None else float(M.ground_factor(eff, ground))


def path_speed(tac, u, p):
    """Mean speed factor on the straight way from u to point p (harmonic mean of samples every PATH_STEP_M)."""
    if not TM.TR1_ON:
        return 1.0
    try:
        bt, eff = TM.terrain(tac), TM.effects(tac)
        if bt is None or not eff or not bt.features():
            return 1.0
        cat = category(tac, u)
        du = tac.db.get(u["type"]) if GA.GRD2_ON else None   # GRD2: a unit immune to the ground's penalty
        L = math.hypot(p[0] - u["x"], p[1] - u["z"])
        n = max(1, int(L / PATH_STEP_M))
        inv, known = 0.0, False
        for i in range(n):
            t = (i + 0.5) / n
            g = bt.ground(u["x"] + t * (p[0] - u["x"]), u["z"] + t * (p[1] - u["z"]))
            known = known or g is not None
            f = speed(eff, cat, g)
            inv += 1.0 / max(0.05, GA.speed_ok(eff, g, du, f) if du is not None else f)
        return n / inv if known else 1.0
    except Exception as ex:  # noqa
        TM._err(tac, ex)
        return 1.0


def _mean_alt(units):
    hs = [float(u["alt"]) for u in units if u.get("alt") is not None]
    return sum(hs) / len(hs) if hs else None


def _side_factor(tac, units):
    w = [(max(1e-6, float(tac.power(u))), unit_factor(tac, u)) for u in units]
    s = sum(p for p, _f in w)
    return sum(p * f for p, f in w) / s if s > 0 else 1.0


def posture_factor(tac, st, own=None, his=None):
    """PS1 power ratio factor: own over his ground factor, times the height factor when his foot stands higher."""
    if not TM.TR1_ON:
        return 1.0
    try:
        own = own if own is not None else tac.own(st)
        his = his if his is not None else tac.foes(st)
        if not own or not his or not TM.effects(tac):
            return 1.0
        f = _side_factor(tac, own) / max(1e-6, _side_factor(tac, his))
        T = _T(tac)
        foot_o = [u for u in own if not T.is_cav(tac.db.role_of(u))] or own
        foot_h = [e for e in his if not T.is_cav(tac.db.role_of(e))] or his
        ho, hh = _mean_alt(foot_o), _mean_alt(foot_h)
        if ho is not None and hh is not None and hh > ho:
            h = melee_height(TM.effects(tac), ho - hh)
            f *= (1.0 + h) / max(1e-6, 1.0 - h)
        return f
    except Exception as ex:  # noqa
        TM._err(tac, ex)
        return 1.0
