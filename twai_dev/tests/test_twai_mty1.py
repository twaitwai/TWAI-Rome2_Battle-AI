"""test_twai_mty1.py - MTY1 (owner 07.12., twai_missiletype.py): javelins prefer armoured foot and shock or melee
cavalry, slings missile foot, pikes and armoured troops, bows light and missile foot plus a little for no shield; his
general in range stays number 1. Real db types picked by role, missile type, armour and shield in code (no unit keys).
Positions in metres. Start: python twai_dev\\tests\\test_twai_mty1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os

import twai_missiletarget as MT
import twai_missiletype as MTY
import twai_shieldside as MSH
import twai_startplan as SP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (MTY.MTY1_ON, MT.MTP1_ON, MSH.MSH1_ON, T.H1_ON)
MTY.MTY1_ON = MT.MTP1_ON = True
T.H1_ON = False
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def arm(d):
    return T.UnitDB.armour_ref(d)


def shield(d):
    return float(d.get("shield_block") or 0.0)


def pick(cond):
    """First db type (sorted keys, stable) whose data fits cond."""
    for k in sorted(DB.data):
        d = DB.data[k]
        if cond(d):
            return k
    raise SystemExit("no db type fits")


def mis(d, role, mt):
    m = d.get("missile") or {}
    return d.get("role") == role and m.get("type") == mt and (m.get("range") or 0) >= 100


SLING = pick(lambda d: mis(d, "missile_inf", "sling"))
JAV = pick(lambda d: mis(d, "javelin_inf", "javelin"))
BOW = pick(lambda d: mis(d, "missile_inf", "arrow") and (d["missile"].get("range") or 0) >= 140)
HEAVY = pick(lambda d: d.get("role") == "melee_inf" and arm(d) >= 45 and shield(d) >= 40)
LIGHT = pick(lambda d: d.get("role") == "melee_inf" and arm(d) < 20 and shield(d) >= 40)
LIGHT_OPEN = pick(lambda d: d.get("role") == "melee_inf" and arm(d) < 20 and shield(d) == 0)
PIKE = pick(lambda d: d.get("role") == "pike_inf" and arm(d) < MTY.MTY1_ARMOUR_REF)
SKIRM = pick(lambda d: d.get("role") == "javelin_inf" and arm(d) < 20)
SHOCK = pick(lambda d: d.get("role") == "shock_cav" and arm(d) < MTY.MTY1_ARMOUR_REF)
GEN = pick(lambda d: d.get("role") == "general")
MCAV = pick(lambda d: mis(d, "missile_cav", "javelin"))
print("types:", SLING, JAV, BOW, HEAVY, LIGHT, LIGHT_OPEN, PIKE, SKIRM, SHOCK, GEN, MCAV)


def unit(uid, typ, x, z, **kw):
    r = DB.role_of({"type": typ})
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(r) else "ranged" if T.is_missile(r)
         else "inf", "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 100,
         "routing": False, "visible": True, "general": uid.endswith(".1"),
         "ammo": 10 if r in ("missile_inf", "javelin_inf", "missile_cav") else None}
    u.update(kw)
    return u


logs = []
tg = T.Tactician(DB, log=logs.append)
SP.state(tg)["hunt"] = "none"


def fm(u, e, foes=None):
    return SP.missile_focus_m(tg, u, e, foes or [e])


def best(u, es):
    """The engine rule: smallest distance minus missile_focus_m."""
    return min(es, key=lambda e: MT._d(MT._p(u), MT._p(e)) - fm(u, e, es))["id"]


def rng(typ):
    return float(DB.get(typ)["missile"]["range"])


print("--- 1 each shooter prefers its classes (MSH1 off so shields facing the shooter do not tip the pick)")
MSH.MSH1_ON = False
sl, jv, bw = unit("A1.5", SLING, 0, 0), unit("A1.6", JAV, 0, 0), unit("A1.7", BOW, 0, 0)
hv, lt = unit("E1.2", HEAVY, -20, 60), unit("E1.3", LIGHT, 20, 60)
check("1 javelin: armoured foot over light foot at the same distance", best(jv, [lt, hv]) == "E1.2")
check("2 javelin: shock cavalry over light foot", best(jv, [lt, unit("E1.4", SHOCK, -20, 60)]) == "E1.4")
check("3 sling: pike over light foot", best(sl, [lt, unit("E1.4", PIKE, -20, 60)]) == "E1.4")
check("4 sling: skirmishers over light foot", best(sl, [lt, unit("E1.4", SKIRM, -20, 60)]) == "E1.4")
check("5 sling: armoured foot over light foot", best(sl, [lt, hv]) == "E1.2")
check("6 bow: light foot over armoured foot", best(bw, [hv, lt]) == "E1.3")
check("7 bow: skirmishers over armoured foot", best(bw, [hv, unit("E1.4", SKIRM, 20, 60)]) == "E1.4")
lo = unit("E1.4", LIGHT_OPEN, -20, 60)
check("8 bow: an unshielded light unit over a shielded light unit (+10 m)",
      best(bw, [lt, lo]) == "E1.4" and MTY.type_m(tg, bw, lo) - MTY.type_m(tg, bw, lt) == MTY.MTY1_BOW_OPEN_M,
      (MTY.type_m(tg, bw, lo), MTY.type_m(tg, bw, lt)))
check("9 one class gives PREF once: sling on armoured foot 30, bow on open light 40, javelin on light foot 0",
      (MTY.type_m(tg, sl, hv), MTY.type_m(tg, bw, lo), MTY.type_m(tg, jv, lt)) == (30.0, 40.0, 0.0),
      (MTY.type_m(tg, sl, hv), MTY.type_m(tg, bw, lo), MTY.type_m(tg, jv, lt)))
mc = unit("A1.8", MCAV, 0, 0)
check("10 riders, routing and dead targets get 0", MTY.type_m(tg, mc, hv) == 0.0
      and MTY.type_m(tg, sl, dict(hv, routing=True)) == 0.0 and MTY.type_m(tg, sl, dict(hv, men=0)) == 0.0)

print("--- 2 his general stays number 1")
g = unit("E1.1", GEN, 0, rng(BOW) - 5)
check("11 his general gets no type_m and 40 + 30 + 10 = 80 from general_m for a foot shooter, 40 for a rider",
      MTY.type_m(tg, bw, g) == 0.0 and MT.general_m(tg, bw, g) == 80.0
      and MT.general_m(tg, unit("A1.8", MCAV, 0, rng(MCAV) - 20), g) == 40.0,
      (MTY.type_m(tg, bw, g), MT.general_m(tg, bw, g)))
MSH.MSH1_ON = True
far = rng(BOW) - 5
g = unit("E1.1", GEN, 0, far, bearing=0.0)   # he faces away: the shooter is outside his shield arc
near_same = unit("E1.4", LIGHT_OPEN, 10, far)
near35 = unit("E1.4", LIGHT_OPEN, 0, far - 35)
check("12 the general's own pick_pen is 0 (shooter outside his shield arc), so MTY1 alone decides", MSH.pick_pen(tg, bw, g) == 0.0)
check("13 bow: his general in range beats an unshielded light unit at the same distance", best(bw, [near_same, g]) == "E1.1")
check("14 bow: ... and one 35 m nearer", best(bw, [near35, g]) == "E1.1",
      (fm(bw, g), fm(bw, near35)))
gs = unit("E1.1", GEN, 0, rng(SLING) - 5, bearing=0.0)
check("15 sling: his general beats skirmishers 35 m nearer",
      best(sl, [unit("E1.4", SKIRM, 0, rng(SLING) - 40), gs]) == "E1.1")
SP.state(tg)["hunt"] = "missiles"
check("16 general_hunt missiles: general_m 0, HUNT_MISSILE_M 90 keeps him first over a type target 35 m nearer",
      MT.general_m(tg, bw, g, "missiles") == 0.0 and best(bw, [near35, g]) == "E1.1")
SP.state(tg)["hunt"] = "none"

print("--- 3 switch off")
f_on = fm(sl, hv)
MTY.MTY1_ON = False
f_off = fm(sl, hv)
check("17 off: missile_focus_m drops type_m (on - off = 30) and general_m is 40 again",
      f_on - f_off == 30.0 and MT.general_m(tg, bw, g) == 40.0 and MTY.type_m(tg, sl, hv) == 0.0, (f_on, f_off))
MTY.MTY1_ON = True
print("MTY1 lines:", [x for x in logs if x.startswith("MTY1")][:3])
check("18 log: MTY1 lines name shooter, type and class, no error line",
      any(x.startswith("MTY1: A1.5 (sling) prefers") for x in logs) and not any("MTY1 error" in x for x in logs))
n0 = len([x for x in logs if x.startswith("MTY1: A1.5")])
fm(sl, unit("E1.9", PIKE, 0, 50))
check("19 log: a new target for the same shooter within 30 s gives no new line",
      len([x for x in logs if x.startswith("MTY1: A1.5")]) == n0)
print("--- 4 only in range (fix 07.12.)")
pk_in = unit("E1.6", PIKE, 0, rng(SLING) - 5)
pk_out = unit("E1.7", PIKE, 0, rng(SLING) + 40)
check("23 range: a preferred target in range gets 30 m, out of range 0 m",
      MTY.type_m(tg, sl, pk_in) == 30.0 and MTY.type_m(tg, sl, pk_out) == 0.0,
      (MTY.type_m(tg, sl, pk_in), MTY.type_m(tg, sl, pk_out)))
lt_near = unit("E1.8", LIGHT, 0, rng(SLING) - 10)
pk_far = unit("E1.9", PIKE, 0, rng(SLING) + 20)
check("24 range: a nearer target in range beats a preferred one out of range",
      best(sl, [lt_near, pk_far]) == "E1.8", best(sl, [lt_near, pk_far]))


print("--- 4 full step: pref() (phase form) on and off")
class H1:
    def score(self, uid):
        return None

    level = score

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


TYPES = {"A1.1": GEN, "A1.2": HEAVY, "A1.3": HEAVY, "A1.5": SLING, "E1.2": LIGHT, "E1.3": HEAVY, "E1.4": HEAVY}
POS = {"A1.1": (0, -80), "A1.2": (-40, 0), "A1.3": (40, 0), "A1.5": (0, -20),
       "E1.2": (-60, 150), "E1.3": (60, 150), "E1.4": (0, 400)}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "missile"}


def run(ticks=4):
    lg = []
    tt = T.Tactician(DB, log=lg.append)
    tt.anchor, tt.face, tt.front_ref = (0.0, 0.0), (0.0, 300.0), None
    tt.plan, tt.roles = {"intent": "x", "posture": "defend"}, dict(ROLES)
    tt.phase, tt.phase_since, tt.battle = "form", 0, {"kind": "field", "ai": "attacker"}
    tt.init_men = {k: 100 for k in POS}
    tt.gabil.avail, tt.gabil.known, tt.h1 = {}, True, H1()
    out = []
    for k in range(ticks):
        us = [unit(uid, TYPES[uid], x, z, moving=False, width=None, hidden=False, under_fire=False, range=None,
                   idle=False, ctl=True, spear=False) for uid, (x, z) in POS.items()]
        tt.step({"tick": 300 + k, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}})
        out.append(json.dumps(tt.last_groups, sort_keys=True, default=str))
    g5 = next((x for x in tt.last_groups if "A1.5" in x["units"]), None)
    return tt, out, lg, g5


MSH.MSH1_ON = False
t_on, o_on, lg_on, g_on = run()
MTY.MTY1_ON = False
t_off, o_off, lg_off, g_off = run()
MTY.MTY1_ON = True
print("on:", g_on and (g_on.get("name"), g_on.get("target")), "off:", g_off and (g_off.get("name"), g_off.get("target")))
check("20 off: pref() keeps the old sling-light -40, the sling shoots the light foot E1.2",
      g_off is not None and g_off.get("target") == "E1.2", g_off)
check("21 on: the old line is skipped, the sling shoots the armoured foot E1.3", g_on is not None
      and g_on.get("target") == "E1.3", g_on)
check("22 full step on and off: groups every tick, no error line, state in tac._mty1 only when on",
      all(o != "[]" for o in o_on + o_off) and not any("error" in x for x in lg_on + lg_off)
      and "_mty1" in vars(t_on) and "_mty1" not in vars(t_off), [x for x in lg_on + lg_off if "error" in x][:3])

MTY.MTY1_ON, MT.MTP1_ON, MSH.MSH1_ON, T.H1_ON = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
print("RESULT mty1: %s" % ("OK" if not fails else "%d FAILED" % len(fails)))
raise SystemExit(len(fails))
