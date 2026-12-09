"""test_twai_str1e.py - STR1 fix 09.12.: per-man quality q from the game combat model (twai_strength.STR1_MODEL_ON):
DeI hit chance rules, armour roll, AP, charge, missiles, Lanchester square ratio. Start: python test_twai_str1e.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_strength as S
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def role(t):
    return DB.role_of({"id": "X", "type": t, "men": 100, "kind": None})


def mr(a, b):
    return S.model_ratio(DB.get(a), role(a), DB.get(b), role(b))


SP, HA, GEN, TRI = "Ven_Spearmen", "Rom_Hastati", "Rom_General", "Rom_Triarii"
CAT, ARC = "3c_Rom_Equites_Catafractarii", "3c_Ala_Alani_Amazonian_Archers"
SAVE = S.STR1_MODEL_ON
S.STR1_MODEL_ON = True

# 1 the DeI kv rules and the hit chance clamp
check("DeI kv hit chance rules 30 / 5 / 80", (S.HIT_BASE, S.HIT_MIN, S.HIT_MAX) == (30.0, 5.0, 80.0))
check("hit chance clamps at the floor and the cap", S._hit(0, 90) == 0.05 and S._hit(90, 0) == 0.80 and
      abs(S._hit(10, 15) - 0.25) < 1e-9)

# 2 armour roll: expected max(0, base - roll), roll 1 .. armour
check("no armour: full base damage", S._after_armour(20, 0) == 20)
check("armour 21, base 30: base minus the mean roll 11", abs(S._after_armour(30, 21) - 19.0) < 1e-9)
check("armour above base: partial damage, never negative", 0 < S._after_armour(10, 40) < 10 and
      S._after_armour(0, 40) == 0)
vals = [S._after_armour(25, a) for a in range(0, 80, 5)]
check("more armour never raises the damage taken", all(x >= y for x, y in zip(vals, vals[1:])), vals)

# 3 sanity: equal unit against itself
for t in (SP, GEN, ARC):
    check("model ratio of %s against itself = 1.0" % t, abs(mr(t, t) - 1.0) < 1e-9, mr(t, t))
check("pairwise ratio is reciprocal (a vs b x b vs a = 1)", abs(mr(TRI, HA) * mr(HA, TRI) - 1.0) < 1e-9)

# 4 more armour or AP never lowers q (raw json changed on a copy of the db)
db2 = T.UnitDB(data=copy.deepcopy(DB.data))
ups = []
for t in (SP, HA, GEN, CAT, ARC):
    base = S.q(db2, t)
    db2.data[t]["armour"] += 10
    S._cache.pop(id(db2), None)
    arm = S.q(db2, t)
    db2.data[t]["weapon"]["ap"] += 2
    S._cache.pop(id(db2), None)
    ap = S.q(db2, t)
    ups.append((t, round(base, 3), round(arm, 3), round(ap, 3)))
check("armour +10 never lowers q (5 types)", all(b <= a + 1e-12 for _, b, a, _p in ups), ups)
check("AP +2 never lowers q (5 types)", all(a <= p + 1e-12 for _, _b, a, p in ups), ups)
cap = {"melee_attack": 120, "melee_defence": 10, "charge": 0, "hp": 70, "armour": 10, "shield_def": 0,
       "weapon": {"damage": 20, "ap": 2}}
foe = {"melee_attack": 5, "melee_defence": 5, "charge": 0, "hp": 70, "armour": 10, "shield_def": 0,
       "weapon": {"damage": 20, "ap": 2}}
r0 = S.model_ratio(cap, "melee_inf", foe, "melee_inf")
cap2 = dict(cap, melee_attack=150)
check("hit chance at the cap: more attack gives the same, never less", S.model_ratio(cap2, "melee_inf", foe,
                                                                                     "melee_inf") == r0)

# 5 fatigue: fresh beats exhausted (hit chance not clamped for these)
for t in (SP, GEN):
    check("%s fresh q > exhausted q" % t, S.q(DB, t, 0) > S.q(DB, t, 5) > 0, (S.q(DB, t, 0), S.q(DB, t, 5)))

# 6 weapon bonus and missiles
check("spear bonus vs riders: Ven_Spearmen rate higher vs the rider ref than vs a rider-like foot copy",
      S.melee_rate(DB.get(SP), S._state(DB)["refcav"], "shock_cav") >
      S.melee_rate(DB.get(SP), dict(S._state(DB)["refcav"], category="infantry"), "melee_inf"))
check("no ammunition: no missile share", S.missile_share({"missile": {"ammo": 0, "damage": 13}}, foe) == 0.0)
arc = DB.get(ARC)
check("archer missile share is positive and capped", 0 < S.missile_share(arc, foe) <= S.MISSILE_KILL_CAP)
blk = dict(foe, shield_block=75)
check("a shield block lowers the missile share", S.missile_share(arc, blk) < S.missile_share(arc, foe))

# 7 switch and cache: off gives the old GP path, the cache follows the switch
S.STR1_MODEL_ON = False
q_off = S.q(DB, GEN)
GP = S._gp()
old = math.exp((0.5 * GP.edge(S._Tac(S._DB(DB, S._state(DB)["ref"], S._state(DB)["refcav"])),
                              {"id": "S", "type": GEN, "men": 100, "kind": None},
                              {"id": "R", "type": S.REF_TYPE, "men": 100, "kind": None}) +
                0.5 * GP.edge(S._Tac(S._DB(DB, S._state(DB)["ref"], S._state(DB)["refcav"])),
                              {"id": "S", "type": GEN, "men": 100, "kind": None},
                              {"id": "RC", "type": S.REF_CAV, "men": 100, "kind": None})) / GP.GP_MEN_SCALE)
check("STR1_MODEL_ON off: q is the old exp(GP.edge / 6)", abs(q_off - old) < 1e-9, (q_off, old))
S.STR1_MODEL_ON = True
q_on = S.q(DB, GEN)
check("switch flip rebuilds the cache (q differs on and off)", abs(q_on - q_off) > 1e-6 and
      S._state(DB)["mode"] == (True, S.STR1_BRACE_ON), (q_on, q_off))

# 9 STR1 fix 09.12. (calibration): fitted weights, the new terms and the sanity rules
import twai_str1fit as FIT  # noqa: E402  (twai_dev/tools)
fitted = (S.CHARGE_CYCLES, S.MASS_W, S.MORALE_W, S.MISSILE_HIT, S.FIGHT_TIME, S.MISSILE_KILL_CAP)
tr_, ho_, _off = FIT.unit_set(DB)
FIT.set_params({k: getattr(S, k) for k in FIT.PARAMS})
_sd, roles_, _pen = FIT.measure(DB, tr_ + ho_)
S._cache.clear()
bad = {r: round(v[2], 2) for r, v in roles_.items() if r in S.MELEE_ROLES and not 0.8 <= v[2] <= 1.25}
check("fitted weights 09.12. (6, 0.3, 1, 0.35, 20 s, 0.7), model on by default, every melee role median of value / "
      "cost in 0.8 .. 1.25 on the runtime units file", fitted == (6.0, 0.3, 1.0, 0.35, 20.0, 0.7) and SAVE is True
      and not bad and _sd < 0.6, (fitted, SAVE, bad, _sd))
db3 = T.UnitDB(data=copy.deepcopy(DB.data))
ups3 = []
for t in (SP, HA, GEN, CAT, ARC):
    b0 = S.q(db3, t)
    db3.data[t]["morale"] += 10
    S._cache.pop(id(db3), None)
    b1 = S.q(db3, t)
    db3.data[t]["charge"] += 10
    S._cache.pop(id(db3), None)
    b2 = S.q(db3, t)
    ups3.append((t, round(b0, 3), round(b1, 3), round(b2, 3)))
rid, hv = DB.get(CAT), dict(DB.get(CAT), mass=200.0)
foot = DB.get(HA)
check("more morale or charge never lowers q (5 types); a rider charges more often than foot; more mass, more charge",
      all(x <= y + 1e-12 <= z + 2e-12 for _, x, y, z in ups3) and
      S.melee_rate(rid, foot, "spear_inf", "shock_cav") > S.melee_rate(rid, foot, "spear_inf", "melee_inf") and
      S.melee_rate(hv, foot, "spear_inf", "shock_cav") > S.melee_rate(rid, foot, "spear_inf", "shock_cav"), ups3)


class _H1(object):
    def __init__(self, sc):
        self.sc = sc

    def score(self, uid):
        return self.sc


tv = T.Tactician(DB, log=lambda *a: None)
uv = {"id": "A1.5", "side": "A", "type": SP, "kind": "inf", "men": 120}
fresh = S.unit_value(tv, uv)
tv.h1 = _H1(80)
shaken = S.unit_value(tv, uv)
check("a shaken unit is worth less than the same unit steady", 0 < shaken < fresh, (fresh, shaken))

# 8 full step guard (model on, forecast on): Tactician.step runs, no STR1 or forecast error
TY = {"A1.1": (CAT, "cav"), "A1.5": (SP, "inf"), "A1.6": (GEN, "cav"), "E1.1": (GEN, "cav"), "E1.7": (HA, "inf"),
      "E1.10": (CAT, "cav")}
POS = {"A1.1": (200, 80, 75), "A1.5": (150, 60, 225), "A1.6": (120, 30, 75), "E1.7": (150, 72, 200),
       "E1.1": (200, 100, 75), "E1.10": (215, 100, 75)}


def scene(tick):
    us = [{"id": k, "side": k[0], "type": TY[k][0], "kind": TY[k][1], "x": float(x), "z": float(z),
           "bearing": 0.0 if k[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
           "ammo": None, "general": k in ("A1.1", "E1.1"), "width": None, "hidden": False, "under_fire": False,
           "range": None, "idle": False, "ctl": True, "spear": False} for k, (x, z, men) in POS.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


lg = []
tt = T.Tactician(DB, log=lg.append)
tt.anchor, tt.face = (0.0, -40.0), (0.0, 300.0)
tt.plan = {"intent": "x", "posture": "attack"}
tt.roles = {"A1.1": "general", "A1.5": "line1", "A1.6": "hammer_left"}
tt.phase, tt.phase_since = "engage", 0
err = ""
try:
    for k in range(6):
        tt.step(scene(400 + k), {})
except Exception as e:  # noqa
    err = "%s: %s" % (type(e).__name__, e)
check("Tactician.step 6 ticks, model on: no exception, no STR1 or forecast error",
      not err and not any("STR1:" in x and "error" in x or "forecast error" in x for x in lg),
      (err, [x for x in lg if "error" in x][:3]))
# 10 STR1 fix 09.12.: charge reflection (owner 09.12.): braced front reflects the rider's charge bonus
rf = [t for t, d in DB.data.items() if "charge_reflector" in (d.get("attributes") or ()) and d.get("role") == "spear_inf"
      and d.get("melee_attack") is not None]
check("db has reflector spear units", len(rf) >= 3, len(rf))
RT = rf[0]
dr = copy.deepcopy(DB.get(RT))
dn = dict(dr, attributes=[a for a in (dr.get("attributes") or []) if a != "charge_reflector"])
cav, inf = DB.get(CAT), DB.get(HA)
rr, ri = role(CAT), role(HA)
S.STR1_BRACE_ON = True
qr = S.model_ratio(dr, role(RT), cav, rr, True)
qn = S.model_ratio(dn, role(RT), cav, rr, True)
check("reflector beats the same unit without the attribute against riders", qr > qn * 1.02, (qr, qn))
check("no effect against the foot reference", abs(S.model_ratio(dr, role(RT), inf, ri, True)
                                                   - S.model_ratio(dn, role(RT), inf, ri, True)) < 1e-12)
kr = S.melee_rate(cav, dr, rr, rr, 0.0, 1.0 - S.BRACE_FRONT)
check("the rider keeps only 1 - BRACE_FRONT of its charge share (rate falls)", kr < S.melee_rate(cav, dr, rr, rr), kr)
S.STR1_BRACE_ON = False
check("STR1_BRACE_ON off: attribute has no effect (old value)", abs(S.model_ratio(dr, role(RT), cav, rr, True)
                                                                     - S.model_ratio(dn, role(RT), cav, rr, True)) < 1e-12)
S._cache.clear()
q_off2 = S.q(DB, RT)
S.STR1_BRACE_ON = True
check("brace switch flip rebuilds the cache (reflector q rises)", S.q(DB, RT) > q_off2 * 1.02, (S.q(DB, RT), q_off2))

S.STR1_MODEL_ON = SAVE

if fails:
    print("RESULT str1e: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(1)
print("RESULT str1e: OK (0 errors)")
