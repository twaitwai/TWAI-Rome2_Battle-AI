"""twai_gangpower.py - F3 fix 17.11.: gang strength from combat stats (owner: not cost, not men alone).
Used by twai_gangup, twai_farfoes, twai_cavhold, twai_cmdcav, twai_evadeodds, twai_stayin and twai_support. Base is
twai_tactics.matchup (attack, defence, weapon bonus, damage, armour, shield, hp x current men, spear and cavalry
penalty), plus charge for cavalry and morale. Pairwise, so the result is a ratio: exp(edge / MEN_SCALE) is how many
enemies of that kind one own unit is worth (matchup counts men as 6 x log of the men ratio, so 2.0 means "worth twice
its men at equal quality"). H1 break scores discount both sides (up to half).
GP2 (switch GP2_ON, 23.11.): the owner's DeI custom battles showed the stat part far too harsh. With GP2 the stat part
of matchup is swapped for a softer one: defence weighs like attack (GP_DEF_W 1.0, game hit chance 35 + attack -
defence), the stat difference counts one third (GP_STAT_W), a mounted general (json category cavalry) takes the
attacker's cavalry bonus, and charge counts a quarter (0.03). Men term, spear and cavalry rules, mass bonus, H1 and the
cap stay. flank(n_own, n_enemy) gives the side with more units up to 1.2 on summed group values (1.0 without GP2).
GP2b (23.11.): charge a quarter only when two cavalry units meet (cavalry against foot keeps 0.12). Matchup's spear
pair terms count 0 (the spear bonus is in v_cav), its other rock-paper-scissors terms a third (rps()). Flank counts
only units with a third of their start men (count(), flank_u(); start men = tac.init_men, the first seen men).
Tactician.power and twai_front2._power stay as they are (other modules use them). Never raises.
"""
import math

import twai_tactics as T
import twai_groundfx as GX   # TR1: ground effects and height in the GP strength (switch twai_terrainmap.TR1_ON)
import twai_terrainmap as TM
import twai_morx as MX   # MORX (f): the weight per morale point follows the morale values of the load order

GP2_ON = True             # GP2 23.11. + GP2b: softer stat part, charge, flank 1.2 by unit count (False = as before)
GP_CHARGE_W = 0.12        # Claude's number: one charge point of a cavalry unit is worth this many matchup points
GP2_CHARGE_W = 0.03       # GP2: owner, charge counts only for a share (a quarter) when two cavalry units meet
GP_DEF_W = 1.0            # GP2: defence and shield weigh like attack (matchup: 0.6)
GP_STAT_W = 1.0 / 3       # GP2: share of the stat difference in the edge
GP_FLANK = 0.2            # GP2: owner, flank bonus 1.2 for the side with more units (by unit count, not men)
GP_FLANK_MIN_SHARE = 1.0 / 3   # GP2b: owner, a unit counts for flank only with a third of its start men
GP_MORALE_W = 0.1         # Claude's number: one morale point difference is worth this many matchup points
GP_MEN_SCALE = 6.0        # matchup's men term (6 x log men ratio): exp(edge / this) is the strength ratio
GP_EDGE_CAP = 40.0        # edges beyond this are clamped (the ratio stays finite)


def _role(tac, u):
    try:
        return tac.eff_role(u)
    except Exception:  # noqa
        return tac.db.role_of(u)


def _brk(tac, uid):
    """H1 break discount: 1.0 fresh, 0.5 at break score 100."""
    f = getattr(getattr(tac, "h1", None), "score", None)
    try:
        sc = f(uid) if f else None
    except Exception:  # noqa
        sc = None
    return 1.0 - min(100, max(0, sc or 0)) / 200.0


def stat(db, a, ra, e, re_, gp2=False):
    """Stat part of a against e. gp2=False reproduces twai_tactics.matchup's pa - pe exactly; gp2=True uses GP_DEF_W
    and gives the attacker its cavalry bonus against a mounted general (json category cavalry)."""
    da, de = db.get(a["type"]), db.get(e["type"])
    ma, md = da.get("melee_attack", 8), da.get("melee_defence", 8)
    ea, ed = de.get("melee_attack", 8), de.get("melee_defence", 8)
    wa, we = da.get("weapon") or {}, de.get("weapon") or {}
    dw = GP_DEF_W if gp2 else 0.6

    def bonus(w, target_role, td):
        if T.is_cav(target_role) and (target_role != "general" or (gp2 and td.get("category") == "cavalry")):
            return w.get("v_cav") or 0
        if target_role in ("elephant", "chariot"):
            return w.get("v_large") or 0
        return w.get("v_inf") or 0

    def hit(att, w, b, deff, arm, sh, ref=None):
        dmg = ref if ref is not None else (w.get("damage") or 20) + (w.get("ap") or 0)
        return (att + b) - dw * (deff + (sh or 0)) + 0.15 * dmg - 0.08 * (arm or 0)

    pa = hit(ma, wa, bonus(wa, re_, de), ed, T.UnitDB.armour_ref(de, None), de.get("shield_def"), da.get("melee_ref"))
    pe = hit(ea, we, bonus(we, ra, da), md, T.UnitDB.armour_ref(da, None), da.get("shield_def"), de.get("melee_ref"))
    return pa - pe


def rps(da, ra, de, re_):
    """twai_tactics.matchup's rock-paper-scissors terms, reproduced: (spear pair, other terms)."""
    sp = (-15 if T.is_cav(ra) and T.is_spear(de, re_) else 0) + (10 if T.is_spear(da, ra) and T.is_cav(re_) else 0)
    ot = (12 if T.is_cav(ra) and T.is_missile(re_) else 0) + (4 if T.is_missile(re_) and not T.is_cav(ra) else 0)
    return sp, ot + (3 if re_ == "general" else 0)


def _mounted(role, d):
    """GP2b: cavalry for the charge weight; a general only when mounted (json category cavalry)."""
    return T.is_cav(role) and (role != "general" or (d or {}).get("category") == "cavalry")


def edge(tac, a, e):
    """Melee edge of a over e in matchup points, plus cavalry charge and morale."""
    ra, re_ = _role(tac, a), _role(tac, e)
    da, de = tac.db.get(a["type"]) or {}, tac.db.get(e["type"]) or {}
    s = T.matchup(tac.db, a, ra, e, re_)
    cw = GP_CHARGE_W
    if GP2_ON:
        sp, ot = rps(da, ra, de, re_)
        s += GP_STAT_W * stat(tac.db, a, ra, e, re_, True) - stat(tac.db, a, ra, e, re_, False)
        s += -sp + (GP_STAT_W - 1.0) * ot   # GP2b: spear pair 0 (bonus in v_cav), other terms a third like the stats
        if _mounted(ra, da) and _mounted(re_, de):
            cw = GP2_CHARGE_W   # GP2b: charge a quarter only when two cavalry units meet
    if T.is_cav(ra):
        s += cw * (da.get("charge") or 0)
    if T.is_cav(re_):
        s -= cw * (de.get("charge") or 0)
    s += GP_MORALE_W * MX.w_factor(tac.db) * ((da.get("morale") or 0) - (de.get("morale") or 0))
    return max(-GP_EDGE_CAP, min(GP_EDGE_CAP, s))


def flank(n_own, n_enemy):
    """GP2: factor on a summed group value for n_own own units against n_enemy enemy units (by count, not men).
    Equal 1.0; more own units up to 1 + GP_FLANK (2v1 1.2, 3v2 1.1); more enemy units the inverse. 1.0 without GP2."""
    try:
        n, m = int(n_own), int(n_enemy)
        if not GP2_ON or n <= 0 or m <= 0 or n == m:
            return 1.0
        if n > m:
            return 1.0 + GP_FLANK * min(1.0, (n - m) / float(m))
        return 1.0 / (1.0 + GP_FLANK * min(1.0, (m - n) / float(n)))
    except Exception:  # noqa
        return 1.0


def count(tac, units):
    """GP2b: units that count for flank(): at least GP_FLANK_MIN_SHARE of their start men (tac.init_men, the
    tactician's first seen men). A non-empty group counts at least 1. Without GP2 or start men: len(units)."""
    us = list(units or ())
    if not GP2_ON or not us:
        return len(us)
    im = getattr(tac, "init_men", None)
    n = 0
    for u in us:
        try:
            m0 = im.get(u["id"]) if isinstance(im, dict) else None
            n += 1 if not m0 or (u.get("men") or 0) >= GP_FLANK_MIN_SHARE * m0 else 0
        except Exception:  # noqa
            n += 1
    return max(1, n)


def flank_u(tac, own, enemies):
    """GP2b: flank() on unit lists, each side counted by count()."""
    return flank(count(tac, own), count(tac, enemies))


def ratio(tac, a, e, static=False):
    """How many units e (as they are now) own unit a is worth, H1 break scores included.
    static=True (CS1 fix 15.12.): the standing strength for ending a running commitment: no TR1 ground and
    height pair factor and no own H1 break discount (own charge fatigue and contact points), the enemy
    break discount stays (he is worn when he is worn)."""
    try:
        if static:
            return math.exp(edge(tac, a, e) / GP_MEN_SCALE) / max(0.01, _brk(tac, e["id"]))
        r = math.exp(edge(tac, a, e) / GP_MEN_SCALE) * _brk(tac, a["id"]) / max(0.01, _brk(tac, e["id"]))
        if TM.TR1_ON:   # TR1: ground under both units and their height difference (1.0 when unknown)
            r *= GX.pair_factor(tac, a, e)
        return r
    except Exception:  # noqa
        return max(1, a.get("men") or 0) / float(max(1, e.get("men") or 0))


def strength(tac, u, e, helpers=()):
    """Own rider u against target e plus e's free helpers, in units of that enemy group (1.0 = even).
    Each enemy is measured against u itself, so allies are never paired with each other."""
    load = sum(1.0 / max(1e-6, ratio(tac, u, f)) for f in [e] + list(helpers))
    return 1.0 / max(1e-6, load)
