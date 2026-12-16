"""twai_strength.py (package STR1): one combat value per unit from its stats, current men, fatigue and morale.

Owner 07.12.: every strength ratio TWAI computes must use current men, fatigue, morale and unit stats, not the
recruitment cost. Cost is only the fallback for a unit without stats. Staged (07.12.): STR1_ON makes the forecast
(twai_forecast.power, GN1, SU1 cover, F5, GEN3 and the users of FC.power) use unit_value(), with busy own units and the
GP flank factor (fc_own). STR1_GLOBAL_ON makes Tactician.power return unit_value(), so every user of Tactician.power
and twai_front2._power gets it unchanged; off until the scene tests are re-baselined (STR1b).
Off-scale types (SCALE_BAND) are clamped, elephants (COST_ROLES) keep their cost: one "STR1:" line per type.

Formula (all stat pieces are GP's, twai_gangpower.edge, the measure of gangup, farfoes, cavhold and support):
  q(type, fatigue)  = exp(edge / GP_MEN_SCALE) at equal men, edge = GP.edge against a neutral foot unit (weight
                      1 - REF_CAV_W) and a neutral shock rider (REF_CAV_W), both built from the db medians of the
                      melee_inf and shock_cav roles (no variant key). Equal men, so q is the per-man quality (hp,
                      attack, defence, weapon and its bonus on foot and riders, armour, shield, charge, base morale,
                      mass). A pure foot reference rated anti-foot lancers far above riders (cataphract vs Alani).
  fatigue           = DeI unit_fatigue_effects: melee attack, melee defence and charge x FAT_STAT[level] (applied to
                      the stats before GP.edge, level from tac.fatigue, None = fresh).
  morale            = GP._brk: H1 break score (memory morale blended by MOR1/MOR2), 1.0 steady .. 0.5 at score 100.
  unit_value        = K_role x q x current men x morale.
K_role keeps the value on the old cost scale and keeps shooters at their role level (GP and matchup score melee
only): K_role = median over the role's db units of cost / (q x db men). Inside a role only the stats decide.
Melee roles (MELEE_ROLES) share one K, so infantry, cavalry, generals, elephants and chariots compare by stats only.
Fallback (no melee_attack in the unit data): the old formula, cost x men share. One "STR1:" log line per battle and
fallback type. Nothing here raises: an error gives the old formula.
STR1 fix 09.12. (STR1_MODEL_ON): q from the game combat model instead of GP.edge (model_ratio): DeI kv hit chance
(base 30 + attack + bonus - defence - shield defence, clamped 5 .. 80), damage = expected base after an armour roll
1 .. armour + AP, over hp; charge on attack and damage for CHARGE_TIME / FIGHT_TIME; missiles over the ammunition
before the melee; Lanchester square: q = sqrt(ka / ke) x (1 - fe) / (1 - fa) against the same two references.
STR1 fix 09.12. (calibration): cycle charges of riders (CHARGE_CYCLES), mass on the charge extra (MASS_W), staying
power from base morale (MORALE_W); the weights are fitted once on all DeI units against the DeI price
(twai_dev/tools/twai_str1fit.py); each unit is then rated by its own stats, men, fatigue and morale only.
"""
import math

STR1_ON = True   # owner 07.12.: ratios from stats, men, fatigue and morale, not cost (twai_forecast.power)
STR1_GLOBAL_ON = True   # owner 09.12.: every strength ratio from unit stats, cost only as backup (STR1b)
STR1_FC_MELEE_ON = True   # STR1 fix 15.12. (session 20261215_083702): the melee forecast measures foot missiles and
                          # artillery by the melee role level (a ballista crew was 3949, 2.8 riders; off: old)
# A type whose fresh full value lies outside this share of its cost is clamped to the band edge (fatigue, morale and
# men still apply). Native DeI units lie at 0.4 .. 2 (p10 .. p90 per role); vanilla-scale leftovers in the same data
# reach 20 x and more, spears with a big bonus against riders 2 .. 6 x.
SCALE_BAND = (0.25, 4.0)
COST_ROLES = ("elephant",)   # owner question: stats put elephants at a median 0.57 of cost; kept at cost for now

# DeI unit_fatigue_effects (___divide_et_impera_010_part1.pack, db/unit_fatigue_effects_tables; vanilla has the same
# six steps): melee attack, melee defence and charge bonus x this factor per fatigue level 0 fresh .. 5 exhausted.
# The packdump is not shipped, so the values are copied here (owner question: read them from the variant json).
FAT_STAT = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5)
REF_MEN = 100            # men of both sides when q is measured (q is per man; any equal number gives the same q)
MELEE_ROLES = ("melee_inf", "spear_inf", "pike_inf", "shock_cav", "melee_cav", "missile_cav", "general", "elephant",
               "chariot")   # cavalry fights in melee: missile cavalry by its stats, not by its role level
REF_TYPE, REF_CAV = "__str1_ref__", "__str1_refcav__"
REF_CAV_W = 0.5          # fallback when no army is known (db-only callers, K_role, off_scale, stubs): weight of the rider reference
# STR1 fix 09.12.: with an army (tac._str1_riders from update) the weight is the rider share of the real opponents.
STR1_REAL_REF_ON = False   # off 09.12.: did not close the stats/cost gap (both armies rose); the combat model rework of q comes next

# STR1 fix 09.12. (owner 09.12.): q from the game combat model (hit chance, armour roll, AP, hp, charge, missiles)
# instead of GP.edge's linear stat guess. Off: the old exp(GP.edge / 6) path, unchanged.
STR1_MODEL_ON = True    # on 09.12. after the fit below (spread of log value / cost 0.65 -> 0.54, every melee role median 0.84 .. 1.2)
# DeI _kv_rules (___divide_et_impera_010_part1.pack, db/_kv_rules_tables/DeI_kv_rules; vanilla data.pack: 40, 15, 75
# and 10 s): melee_hit_chance_base, _min, _max (percent) and charge_cool_down_time (s).
HIT_BASE, HIT_MIN, HIT_MAX = 30.0, 5.0, 80.0
CHARGE_TIME = 7.0
# Fitted 09.12. on twai_units_auto_ce2e1cc9.json (twai_dev/tools/twai_str1fit.py; n 4355 DeI units after dedup, vanilla
# scale and elephants left out; train 2840 / holdout 1515): spread (std of log value / cost) old GP q 0.652, unfitted
# model 0.612, fitted 0.537 (train 0.545, holdout 0.523). Cost is only the fit target, never a per-unit input.
FIGHT_TIME = 20.0        # fitted (on its lower bound 20): the charge part of foot weighs CHARGE_TIME / FIGHT_TIME = 0.35
MISSILE_HIT = 0.35       # fitted: share of shots that hit a man of a formed target, x (100 + accuracy) / 100
MISSILE_KILL_CAP = 0.7   # fitted: missiles kill at most this share of the opponent before the melee
Q_BAND = (0.05, 20.0)    # chosen: guard against a zero kill rate (no damage through armour)
# STR1 fix 09.12. (calibration, owner 09.12.): extra terms, each with one weight (neutral: 1, 0, 0; fitted above).
CHARGE_CYCLES = 6.0      # fitted: charges per fight of riders, chariots, elephants (cycle charges; share capped at 0.9)
CHARGE_SHARE_MAX = 0.9   # the charge part never covers the whole fight
MASS_W = 0.3             # fitted: charge extra x (mass a / mass e) ^ MASS_W, clamped to 1 / MASS_CAP .. MASS_CAP
MASS_CAP = 4.0
# STR1 fix 09.12. (owner 09.12.): bracing (frontal, the unit stands) reflects the charger's charge bonus back onto the
# charger; the json attribute "charge_reflector" marks the units. Applied against the RIDER reference only, on the charge
# part of the fight; the rider's charge benefit is removed from the rider and added to the reflector.
STR1_BRACE_ON = True
BRACE_FRONT = 0.6        # chosen (owner 09.12.): share of rider charges that meet the braced front (not flank or rear)
MORALE_W = 1.0           # fitted: staying power: q x (morale a / morale e) ^ MORALE_W (a steadier unit fights longer)

_cache = {}   # id(db) -> {"ref": dict, "k": {role: K}, "q": {(type, lvl, weight): q}}


def words():
    """STR1b: what Tactician.power is, for the briefings to Claude."""
    return ("unit stats times the men left, fatigue and morale" if STR1_ON and STR1_GLOBAL_ON
            else "recruitment cost times the share of men left")


def _gp():
    import twai_gangpower as GP   # lazy: twai_gangpower imports twai_tactics
    return GP


def _median(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else 0.5 * (xs[n // 2 - 1] + xs[n // 2])


def _ref(db, role="melee_inf"):
    """Neutral reference unit from the db medians of a role (melee_inf or shock_cav; falls back to all units)."""
    rows = [d for d in db.data.values() if d.get("role") == role and "melee_attack" in d] or \
        [d for d in db.data.values() if "melee_attack" in d]

    def med(f, default):
        v = _median([f(d) for d in rows])
        return default if v is None else v
    ws = [d.get("weapon") or {} for d in rows]
    ref = {"role": role, "category": "cavalry" if role == "shock_cav" else "infantry", "men": REF_MEN,
           "melee_attack": med(lambda d: d.get("melee_attack"), 8),
           "melee_defence": med(lambda d: d.get("melee_defence"), 8),
           "charge": med(lambda d: d.get("charge"), 10), "morale": med(lambda d: d.get("morale"), 40),
           "hp": med(lambda d: d.get("hp"), 60), "shield_def": med(lambda d: d.get("shield_def") or 0, 0),
           "armour": med(lambda d: d.get("armour_ref", d.get("armour")), 0), "mass": med(lambda d: d.get("mass"), 60),
           "weapon": {"damage": _median([w.get("damage") for w in ws]) or 20,
                      "ap": _median([w.get("ap") for w in ws]) or 0,
                      "v_cav": 0, "v_inf": 0, "v_large": 0}, "spear": False}
    if any(d.get("melee_ref") is not None for d in rows):
        ref["melee_ref"] = med(lambda d: d.get("melee_ref"), 20)
    # STR1 fix 09.12.: raw values for the combat model (the keys above stay as GP.edge reads them)
    ref["armour_raw"] = med(lambda d: d.get("armour"), 0)
    ref["shield_block"] = med(lambda d: d.get("shield_block") or 0, 0)
    return ref


class _DB(object):
    """The db as GP.edge reads it, plus the reference type and fatigued copies (type key "<lvl>|<type>")."""

    def __init__(self, db, ref, refcav):
        self.db, self.ref, self.refcav = db, ref, refcav

    def get(self, typ):
        if typ == REF_TYPE:
            return self.ref
        if typ == REF_CAV:
            return self.refcav
        if "|" in typ:
            lv, t = typ.split("|", 1)
            d = dict(self.db.get(t) or {})
            f = FAT_STAT[int(lv)]
            for k in ("melee_attack", "melee_defence", "charge"):
                if d.get(k) is not None:
                    d[k] = d[k] * f
            return d
        return self.db.get(typ)

    def role_of(self, u):
        if u["type"] in (REF_TYPE, REF_CAV):
            return self.get(u["type"])["role"]
        t = u["type"].split("|", 1)[-1]
        return self.db.role_of(dict(u, type=t))


class _Tac(object):
    """Minimal tactician for GP.edge: db only (role_of, never eff_role: a general's bodyguard keeps its own stats)."""

    def __init__(self, db):
        self.db = db


# ---------------------------------------------------------------------------------------------------------------
# STR1 fix 09.12.: the game combat model (owner 09.12.). All stats raw from the unit json (no reference-set scale).
def _hit(att, deff):
    """Melee hit chance: (base + attack - defence) clamped to [min, max] percent (DeI kv rules)."""
    return min(HIT_MAX, max(HIT_MIN, HIT_BASE + att - deff)) / 100.0


def _after_armour(base, arm):
    """Expected max(0, base - roll), roll uniform between 1 and the full armour (DeI, owner 09.12.; vanilla 50..100 %)."""
    base, arm = max(0.0, float(base or 0)), max(0.0, float(arm or 0))
    lo, hi = min(1.0, arm), arm
    if hi <= lo:
        return max(0.0, base - hi)
    if base >= hi:
        return base - 0.5 * (lo + hi)
    if base <= lo:
        return 0.0
    return (base - lo) ** 2 / (2.0 * (hi - lo))


def _armour(d):
    return d.get("armour_raw", d.get("armour")) or 0


def _rider(d, role):
    return role in ("shock_cav", "melee_cav", "missile_cav") or (role == "general" and d.get("category") == "cavalry")


def _bonus(w, de, re_):
    """Weapon bonus on melee attack when the target fits: riders v_cav, elephants and chariots v_large, else v_inf."""
    if re_ in ("elephant", "chariot"):
        return w.get("v_large") or 0
    return (w.get("v_cav") if _rider(de, re_) else w.get("v_inf")) or 0


def _charger(d, role):
    """Riders, chariots and elephants charge again and again in one fight (cycle charges)."""
    return _rider(d, role) or role in ("chariot", "elephant")


def _mass_factor(da, de):
    ma, me = da.get("mass"), de.get("mass")
    if not MASS_W or not ma or not me:
        return 1.0
    return min(MASS_CAP, max(1.0 / MASS_CAP, (float(ma) / float(me)) ** MASS_W))


def melee_rate(da, de, re_, ra=None, refl=0.0, keep=1.0):
    """Men of e killed per man of a and per swing (the swing rate is the same for all and cancels in q).
    Hit chance from attack (+ bonus) against defence + shield defence (front); damage = expected base after the armour
    roll + AP (DeI shields add no armour in the damage step, owner 09.12.), over e's hp per man. Charge (chosen form):
    added to melee attack, and added to the damage split in the base/AP ratio (base and AP x (1 + charge / (base + AP)))
    for CHARGE_TIME / FIGHT_TIME of the fight; riders, chariots and elephants (role ra) for CHARGE_CYCLES of it. The
    charge extra over the plain rate is scaled by the mass ratio (MASS_W), so a charge never falls below the plain rate.
    Bracing (STR1_BRACE_ON): keep scales the charge share of a (a rider facing a reflector keeps 1 - BRACE_FRONT of it);
    refl = (charge value of the charger, its charge share) is added to a (the reflector) for that share of the fight."""
    w = da.get("weapon") or {}
    att = (da.get("melee_attack") or 0) + _bonus(w, de, re_)
    deff = (de.get("melee_defence") or 0) + (de.get("shield_def") or 0)
    base, ap, arm = w.get("damage") or 0, w.get("ap") or 0, _armour(de)
    hp = max(1.0, float(de.get("hp") or 60))
    plain = _hit(att, deff) * (_after_armour(base, arm) + ap)
    c = da.get("charge") or 0
    charge = plain
    if c > 0 and base + ap > 0:
        m = 1.0 + float(c) / (base + ap)
        charge = _hit(att + c, deff) * (_after_armour(base * m, arm) + ap * m)
        charge = plain + (charge - plain) * _mass_factor(da, de)
    s = CHARGE_TIME / FIGHT_TIME
    if ra is not None and _charger(da, ra):
        s = min(CHARGE_SHARE_MAX, max(s, s * CHARGE_CYCLES))
    s *= keep
    rate = (1.0 - s) * plain + s * charge
    if refl:
        rc, rs = refl
        m = 1.0 + float(rc) / (base + ap) if base + ap > 0 else 1.0
        rch = _hit(att + rc, deff) * (_after_armour(base * m, arm) + ap * m)
        rch = plain + (rch - plain) * _mass_factor(da, de)
        rate = (1.0 - rs) * rate + rs * max(rch, plain)
    return rate / hp


def missile_share(da, de):
    """Share of e's men that a's missiles kill per man of a over all its ammunition before the melee (front: e's
    shield blocks shield_block percent). Hit share MISSILE_HIT x (100 + accuracy) / 100 (chosen); damage = expected
    base after the armour roll + AP, over e's hp. No missile or no ammunition: 0. Reload time only sets how long this
    takes (the ammunition is shot out before contact), not the total."""
    m = da.get("missile") or {}
    ammo = m.get("ammo") or 0
    if not m or ammo <= 0:
        return 0.0
    p = MISSILE_HIT * (100.0 + (da.get("accuracy") or 0)) / 100.0
    blk = min(1.0, max(0.0, (de.get("shield_block") or 0) / 100.0))
    dmg = _after_armour(m.get("damage") or 0, _armour(de)) + (m.get("ap") or 0)
    hp = max(1.0, float(de.get("hp") or 60))
    return min(MISSILE_KILL_CAP, ammo * min(1.0, p) * (1.0 - blk) * dmg / hp)


def _reflector(d):
    return "charge_reflector" in (d.get("attributes") or ())


def _rider_share(d, role):
    s = CHARGE_TIME / FIGHT_TIME
    return min(CHARGE_SHARE_MAX, max(s, s * CHARGE_CYCLES)) if _charger(d, role) else s


def model_ratio(da, ra, de, re_, brace=False):
    """Per-man worth of a against e (Lanchester square law at equal men N): missiles first kill fa x N of e and fe x N
    of a, then the melee runs with kill rates ka (a kills e per man) and ke. Fighting strength = rate x men squared,
    so one man of a is worth q men of e with q = sqrt(ka / ke) x (1 - fe) / (1 - fa). Equal units give 1.0."""
    ka, ke = None, None
    if brace and STR1_BRACE_ON and BRACE_FRONT and _charger(de, re_) and not _charger(da, ra):
        # a reflector a (owner 09.12.; e is the rider reference) reflects the rider's charge bonus back (a gets it, e loses it) on BRACE_FRONT
        if _reflector(da):
            ka = melee_rate(da, de, re_, ra, (de.get("charge") or 0, BRACE_FRONT * _rider_share(de, re_)))
            ke = melee_rate(de, da, ra, re_, 0.0, 1.0 - BRACE_FRONT)
    if ka is None:
        ka, ke = melee_rate(da, de, re_, ra), melee_rate(de, da, ra, re_)
    fa, fe = missile_share(da, de), missile_share(de, da)
    if ke <= 0:
        return Q_BAND[1]
    v = math.sqrt(ka / ke) * (1.0 - fe) / (1.0 - fa)
    if MORALE_W:   # staying power (STR1 fix 09.12.): the steadier unit fights longer before it breaks
        v *= (max(1.0, float(da.get("morale") or 1)) / max(1.0, float(de.get("morale") or 1))) ** MORALE_W
    return min(Q_BAND[1], max(Q_BAND[0], v))


def _q_model(c, db, typ, lv, w):
    dbx = _DB(db, c["ref"], c["refcav"])
    t = "%d|%s" % (lv, typ) if lv else typ
    d, ra = dbx.get(t), db.role_of({"id": "S", "type": typ, "men": REF_MEN, "kind": None})
    qf = model_ratio(d, ra, c["ref"], "melee_inf")
    qc = model_ratio(d, ra, c["refcav"], "shock_cav", True)
    return qf ** (1.0 - w) * qc ** w


def _q_raw(c, db, typ, lv, w=REF_CAV_W):
    if STR1_MODEL_ON:
        return _q_model(c, db, typ, lv, w)
    GP = _gp()
    tw = _Tac(_DB(db, c["ref"], c["refcav"]))
    a = {"id": "S", "type": "%d|%s" % (lv, typ) if lv else typ, "men": REF_MEN, "kind": None}
    ei = {"id": "R", "type": REF_TYPE, "men": REF_MEN, "kind": None}
    ec = {"id": "RC", "type": REF_CAV, "men": REF_MEN, "kind": None}
    s = (1.0 - w) * GP.edge(tw, a, ei) + w * GP.edge(tw, a, ec)
    return math.exp(s / GP.GP_MEN_SCALE)


def _state(db):
    c = _cache.get(id(db))
    if c is not None and c.get("db") is db and c.get("mode") == (STR1_MODEL_ON, STR1_BRACE_ON):
        return c
    c = {"db": db, "ref": _ref(db), "refcav": _ref(db, "shock_cav"), "q": {}, "k": {}, "mode": (STR1_MODEL_ON, STR1_BRACE_ON)}
    _cache[id(db)] = c
    per = {}
    for typ, d in db.data.items():
        if "melee_attack" not in d or not d.get("cost") or not d.get("men"):
            continue
        role = d.get("role") or "melee_inf"
        key = "melee" if role in MELEE_ROLES else role
        try:
            per.setdefault(key, []).append(d["cost"] / (q(db, typ, 0) * d["men"]))
        except Exception:  # noqa
            pass
    allk = _median([x for v in per.values() for x in v]) or 1.0
    c["k"] = {r: (_median(v) or allk) for r, v in per.items()}
    c["kall"] = allk
    return c


def q(db, typ, lv=0, w=None):
    """Per-man quality of a type at fatigue level lv (0..5) against a reference with rider weight w (default: the
    fallback REF_CAV_W), cached per (type, level, weight)."""
    c = _cache.get(id(db))
    if c is None or c.get("db") is not db or c.get("mode") != (STR1_MODEL_ON, STR1_BRACE_ON):
        c = _state(db)
    w = REF_CAV_W if w is None else round(min(1.0, max(0.0, w)), 1)
    key = (typ, lv, w)
    v = c["q"].get(key)
    if v is None:
        v = c["q"][key] = _q_raw(c, db, typ, lv, w)
    return v


def k_role(db, role):
    c = _state(db)
    return c["k"].get("melee" if role in MELEE_ROLES else role, c["kall"])


def old_power(tac, u):
    """The pre-STR1 Tactician.power: cost x men share, without cost from attack, defence and charge."""
    d = tac.db.get(u["type"])
    full = max(1, tac.init_men.get(u["id"], 0), d.get("men") or 0)
    share = min(1.0, u["men"] / float(full))
    if d.get("cost"):
        return d["cost"] * share
    return 10.0 * (d.get("melee_attack", 10) + d.get("melee_defence", 10) + 0.5 * d.get("charge", 10)) * share


def ratio_power(tac, u):
    """STR1 fix 09.12.: the measure of a men-only strength ratio. Stats value (tac.power) with the global switch, else
    the head count that the place used before."""
    fn = getattr(tac, "power", None)
    if STR1_ON and STR1_GLOBAL_ON and fn is not None:   # a test stub without power: head count
        return fn(u)
    return u.get("men") or 0


def update(tac, st):
    """STR1 fix 09.12.: once per tick, the rider share (by current men; cavalry, chariots, elephants) of each side in
    tac._str1_riders = {"A": share, "E": share}. A side without men has no entry (fallback weight)."""
    men, rid = {"A": 0.0, "E": 0.0}, {"A": 0.0, "E": 0.0}
    for u in st.get("units") or ():
        sd = u.get("side")
        if sd not in men or u.get("kind") == "ship" or u.get("routing") or (u.get("men") or 0) <= 0:
            continue
        men[sd] += u["men"]
        try:
            if tac.is_cav_unit(u):
                rid[sd] += u["men"]
        except Exception:  # noqa
            pass
    tac.__dict__["_str1_riders"] = {s: rid[s] / men[s] for s in men if men[s] > 0}


def ref_weight(tac, u):
    """Rider weight of the reference for u: the rider share of the side u fights against, in steps of 0.1. Without a
    known army the fallback REF_CAV_W."""
    if not STR1_REAL_REF_ON:
        return REF_CAV_W
    sh = getattr(tac, "__dict__", {}).get("_str1_riders") or {}
    v = sh.get({"A": "E", "E": "A"}.get(u.get("side")))
    return REF_CAV_W if v is None else round(min(1.0, max(0.0, v)), 1)


def fat_level(tac, u):
    fat = getattr(tac, "fatigue", None)
    try:
        lv = fat.level(u["id"], 0.0) if fat is not None else 0.0
    except Exception:  # noqa
        lv = 0.0
    return max(0, min(5, int(lv or 0)))


def _once(tac, u, what):
    said = tac.__dict__.setdefault("_str1_said", set())
    if u.get("type") not in said:
        said.add(u.get("type"))
        tac.log("STR1: %s %s: %s" % (u.get("id"), u.get("type"), what))


def _fallback(tac, u, why):
    _once(tac, u, "%s, cost x men share is used" % why)
    return old_power(tac, u)


def off_scale(db, typ):
    """Fresh full value / cost of a type when it lies outside SCALE_BAND (stats on another scale, for example vanilla
    leftovers in the DeI data: up to 20 x cost), else None."""
    d = db.get(typ) or {}
    if not d.get("cost") or not d.get("men"):
        return None
    r = k_role(db, d.get("role") or "melee_inf") * q(db, typ, 0) * d["men"] / float(d["cost"])
    return r if not SCALE_BAND[0] <= r <= SCALE_BAND[1] else None


def fc_power(tac, u, F2):
    """The unit measure of twai_forecast: unit_value with STR1_ON, else F2._power (tac.power). STR1 fix 15.12.: the
    forecast is a melee contest, so a unit outside MELEE_ROLES (foot missiles, javelins, artillery) is measured by the
    melee role level: its role level prices its shooting (artillery 148 against melee 8), not its melee stats."""
    if not STR1_ON:
        return F2._power(tac, u)
    v = unit_value(tac, u)
    try:
        if STR1_FC_MELEE_ON:
            d = tac.db.get(u["type"]) or {}
            role = d.get("role") or tac.db.role_of(u)
            if "melee_attack" in d and role not in MELEE_ROLES and role not in COST_ROLES:
                v *= k_role(tac.db, "melee") / k_role(tac.db, role)
    except Exception:  # noqa
        pass
    return v


def unit_value(tac, u):
    """Combat value of u now: K_role x per-man quality (stats, fatigue) x current men x morale. Never raises."""
    try:
        d = tac.db.get(u["type"]) or {}
        if "melee_attack" not in d:
            return _fallback(tac, u, "no unit stats")
        role = d.get("role") or tac.db.role_of(u)
        if role in COST_ROLES:
            return _fallback(tac, u, "elephant (owner question)")
        v = k_role(tac.db, role) * q(tac.db, u["type"], fat_level(tac, u), ref_weight(tac, u)) * max(0, u.get("men") or 0)
        r = off_scale(tac.db, u["type"])
        if r is not None:   # another stat scale: clamp the type's level to the band edge
            c = min(max(r, SCALE_BAND[0]), SCALE_BAND[1])
            _once(tac, u, "stats off the scale (%.2f x cost), clamped to %.2f x cost" % (r, c))
            v *= c / r
        return v * _gp()._brk(tac, u["id"])
    except Exception as ex:  # noqa
        try:
            return _fallback(tac, u, "error %s" % type(ex).__name__)
        except Exception:  # noqa
            return float(u.get("men") or 0)


def fc_own(tac, u, x, here, join, enemies, fighting, power, busy_w):
    """STR1 in twai_forecast._decide: the own side of the ratio.
    Each own unit in here (the rider u aside) is measured by the nearest enemy it touches (its opponent): 1.0 when
    that is the target x or it touches no enemy (a mate on the way), busy_w (the forecast's FC_BUSY_W, as for busy
    enemies) when it is a helper of x, and 0 when it is an enemy outside the forecast. Returns (here kept, own value,
    GP flank factor on the unit counts of both sides, [(id, why)] of the units weighted down)."""
    GP = _gp()
    keep, val, busy = [u], power(tac, [u]), []
    eid = {f["id"] for f in enemies}
    for m in here:
        if m["id"] == u["id"]:
            continue
        touch = tac.contacts(m, fighting)
        f = min(touch, key=lambda f: (f["x"] - m["x"]) ** 2 + (f["z"] - m["z"]) ** 2) if touch else None
        if f is None or f["id"] == x["id"]:
            w = 1.0
        elif f["id"] in eid:
            w, why = busy_w, "fights helper %s" % f["id"]
        else:
            w, why = 0.0, "fights %s" % f["id"]
        if w < 1.0:
            busy.append((m["id"], "%s, weight %.1f" % (why, w)))
        if w > 0:
            keep.append(m)
            val += w * power(tac, [m])
    val += power(tac, list(join))
    return keep, val, GP.flank(GP.count(tac, keep + list(join)), GP.count(tac, enemies)), busy


def fc_log(tac, u, x, fl, busy):
    tac.log("STR1: forecast %s vs %s: flank %.2f%s" % (u["id"], x["id"], fl, "".join(", %s %s" % d for d in busy)))
