"""test_twai_vilgap_1412.py - VIL4d fix 14.12. (owner game test 20261214_005304, battle 3, Beneventum roman_minor_city_c): the mass
attack ranked the gaps by the way to his foot and counted his holders at most 60 m (twai_streets.vil_hold_m), so the army went
to the NORTH gap where his spears stood and the EAST gap, held by missile units only, got its group late. Fixes:
  1. twai_vilattr.weak_cost (VIL4D_WEAK_ON): melee holders by stats power on the scale of the way, missile holders at a quarter.
  2. twai_vilattr.rider_gap (VIL4D_WEAK_RIDER_ON) and twai_siegecav._wait_entry (SCV1_WEAK_ON): riders go to the weakest held gap.
  3. twai_siegecav.vil_spear_no (SCV1_SPEAR_GATE_ON) and twai_idlerider (IR1_VIL_ON): IR1 sent a rider at the Town Guard spears
     although twai_cavapproach said "not a cavalry target yet" (the last writer won): now IR1 asks SCV1's spear gate too.
Synthetic scenes on the real map, types from twai_units.json. Start: python twai_dev\\tests\\test_twai_vilgap_1412.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import inspect
import os

import twai_idlerider as IR
import twai_paths as P
import twai_siegecav as SC
import twai_streets as ST
import twai_tactics as T
import twai_village as V
import twai_vilattr as VA

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
KARTEN = P.data_path(P.game_dir(), "twai_karten")
MAP = [x for x in V.minor_maps(KARTEN) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(KARTEN, *MAP)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, x, z, typ, kind, men, **kw):
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0, "men": men,
         "routing": False, "moving": False, "visible": True, "ammo": 100 if kind == "ranged" else None,
         "general": False, "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False,
         "ctl": True, "spear": False}
    u.update(kw)
    return u


def tactician(logs, men=(1000, 1200)):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (237.0, -61.0), (-124.0, -178.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {}
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    s = V.state(t)
    s["model"] = VM
    s.update({"amode": "mass", "go": False, "t0": None, "men": men, "cpm": 3.0})
    return t, s


GUARD, VIG, CIT, PLEB = "GAR_Ita_Town_Guard", "Rom_Vigiles", "GAR_Ita_Armed_Citizens", "Rom_Plebs"
JAV, ARCH = "GAR_Ita_Citizen_Javelinmen", "GAR_Gre_Local_Archers_Roman"
GAP = {g["name"]: g for g in VM.gaps}
N_PT, E_PT = GAP["North gap"]["pt"], GAP["East gap"]["pt"]
near = lambda p, k: (p[0] + 6.0 * k, p[1] - 6.0 * k)   # noqa: E731  (a few units beside a gap point)

# his garrison as the owner played it: spears at the north gap, javelins and archers alone at the east gap, the rest at the plaza
HIS = [unit("E1.%d" % k, near(N_PT, k)[0], near(N_PT, k)[1], t, "inf", 150) for k, t in ((1, GUARD), (2, GUARD), (3, VIG), (4, GUARD))]
HIS += [unit("E1.5", near(E_PT, 1)[0], near(E_PT, 1)[1], JAV, "ranged", 131),
        unit("E1.6", near(E_PT, 2)[0], near(E_PT, 2)[1], JAV, "ranged", 131),
        unit("E1.7", near(E_PT, 3)[0], near(E_PT, 3)[1], ARCH, "ranged", 131)]
HIS += [unit("E1.%d" % (8 + k), -96.0, -131.0 - 12.0 * k, PLEB, "inf", 150) for k in range(3)]
FOOT = [unit("A1.%d" % (2 + k), 425.0 - k, 20.0 + 17.0 * k, "Gre_Hoplites_Epirus", "inf", 150) for k in range(7)]
WAYS = {"North gap": 137.0, "East gap": 278.0}   # the owner's log: North gap way 137 m, East gap way 278 m (all others far)

# ---------------------------------------------------------------- A. the holder numbers
t, s = tactician([])
gN, gE = GAP["North gap"], GAP["East gap"]
VIL = V.VIL1_QUIET_M
mN, sN = VA.holders(t, HIS, gN, VIL)
mE, sE = VA.holders(t, HIS, gE, VIL)
check("A1 holders: the north gap has melee power and no missile power", mN > 0 and sN == 0.0, (mN, sN))
check("A2 holders: the east gap has missile power and no melee power", mE == 0.0 and sE > 0, (mE, sE))
shN, shE = VA.weak_share(t, HIS, gN, VIL), VA.weak_share(t, HIS, gE, VIL)
check("A3 weak share: the spear-held gap holds far more than the missile-held gap", shN > 4 * shE > 0, (shN, shE))
check("A4 weak share is 0 without any known foot (an unseen gap costs nothing extra)", VA.weak_share(t, [], gN, VIL) == 0.0)
cost = VA.weak_cost(t, s, HIS, gN, VIL)
check("A5 weak cost = VIL4D_WEAK_M x share (all his men known)", abs(cost - VA.VIL4D_WEAK_M * shN) < 1e-6, (cost, shN))
s2 = {"men": (1000, 4000)}
cost2 = VA.weak_cost(t, s2, HIS, gN, VIL)
check("A6 weak cost is scaled down when only a part of his garrison is known", 0 < cost2 < cost * 0.5, (cost2, cost))
check("A7 the shares are kept for the riders (s['va']['hold'], tac._vil_hold)",
      abs(s["va"]["hold"]["North gap"] - shN) < 1e-9 and abs(t.__dict__["_vil_hold"]["North gap"] - shN) < 1e-9)
check("A8 never raises on bad input", VA.weak_cost(t, {}, None, gN, VIL) == 0.0 and VA.weak_share(t, None, gN, VIL) == 0.0)

# ---------------------------------------------------------------- B. the mass ranking
V_way = V._way_m
V._way_m = lambda m, hc: {g["name"]: WAYS.get(g["name"], 900.0) for g in m.gaps}
VAR = __import__("twai_vilarrive")
old_arr = VAR.VIL4D_ARRIVE_ON
VAR.VIL4D_ARRIVE_ON = False   # the ranking only: the arrival prune is another rule (test_twai_vilmass_fix)
res = {}
for on in (False, True):
    VA.VIL4D_WEAK_ON = on
    t, s = tactician([])
    gs, want = V._mass_plan(t, s, VM, HIS, FOOT, (425.0, 80.0))
    res[on] = [g["name"] for g in gs]
VA.VIL4D_WEAK_ON = True
check("B1 off (old): the way to his foot decides, the spear-held North gap is the main gap", res[False][0] == "North gap", res)
check("B2 on: the missile-held East gap is the main gap, the spear-held North gap is not", res[True][0] == "East gap", res)
t, s = tactician([])
gs3 = [g["name"] for g in V._mass_plan(t, s, VM, [u for u in HIS if u["id"] not in ("E1.1", "E1.2", "E1.3", "E1.4")],
                                         FOOT, (425.0, 80.0))[0]]
check("B3 no spear holders at the north gap: the old ranking stays (North gap main)", gs3[0] == "North gap", gs3)
t, s = tactician([])
V._mass_plan(t, s, VM, [], FOOT, (425.0, 80.0))
check("B4 nothing known of his foot: no share above 0 is kept, the riders keep the old gap",
      not any(((s.get("va") or {}).get("hold") or {}).values())
      and VA.rider_gap(s, [GAP["North gap"], GAP["East gap"]], [GAP["East gap"]], GAP["North gap"])["name"] == "East gap")
ST.SN_VIL_ON = False
t, s = tactician([])
gs5 = [g["name"] for g in V._mass_plan(t, s, VM, HIS, FOOT, (425.0, 80.0))[0]]
ST.SN_VIL_ON = True
check("B5 SN_VIL_ON off: no holder term at all (as vil_hold_m), North gap main", gs5[0] == "North gap", gs5)
VAR.VIL4D_ARRIVE_ON = True
try:
    t, s = tactician([])
    gs6 = [g["name"] for g in V._mass_plan(t, s, VM, HIS, FOOT, (425.0, 80.0))[0]]
finally:
    V._way_m = V_way
    VAR.VIL4D_ARRIVE_ON = old_arr
check("B6 the arrival prune on (VIL4D_ARRIVE_ON): the missile-held East gap is still the main gap", gs6[:1] == ["East gap"], gs6)

# ---------------------------------------------------------------- C. the riders' gap
t, s = tactician([])
V._way_m = lambda m, hc: {g["name"]: WAYS.get(g["name"], 900.0) for g in m.gaps}
VA.VIL4D_WEAK_ON = True
V._mass_plan(t, s, VM, HIS, FOOT, (425.0, 80.0))
V._way_m = V_way
pl = [GAP["North gap"], GAP["East gap"]]
check("C1 rider_gap: the weakest held gap of the plan (East gap) before the nearer North gap",
      VA.rider_gap(s, pl, [GAP["North gap"]], pl[0])["name"] == "East gap")
VA.VIL4D_WEAK_RIDER_ON = False
check("C2 VIL4D_WEAK_RIDER_ON off: the old pick (the nearest other gap, others[0])",
      VA.rider_gap(s, pl, [GAP["North gap"]], pl[0])["name"] == "North gap")
VA.VIL4D_WEAK_RIDER_ON = True
check("C3 no shares kept: the old pick", VA.rider_gap({}, pl, [pl[1]], pl[0])["name"] == "East gap"
      and VA.rider_gap({}, pl, [pl[0]], pl[1])["name"] == "North gap")
check("C4 the village attack calls rider_gap for the lurk gap", "VA.rider_gap(" in inspect.getsource(V._attack))


class _Sa:
    def __init__(self, tac):
        self.tac = tac


ents = [{"name": "North gap", "pos": tuple(N_PT)}, {"name": "East gap", "pos": tuple(E_PT)}]
at = ((N_PT[0] + E_PT[0]) / 2.0, (N_PT[1] + E_PT[1]) / 2.0)   # the riders stand between the two gaps
SC.SCV1_WEAK_ON = False
off = SC._wait_entry(_Sa(t), 100, ents, at)["name"]
SC.SCV1_WEAK_ON = True
on = SC._wait_entry(_Sa(t), 100, ents, at)["name"]
check("C5 SCV1 wait gap: nearest without the shares (North), the weakly held East gap with them", (off, on) == ("North gap", "East gap"),
      (off, on))
t.__dict__.pop("_vil_hold", None)
check("C6 SCV1 wait gap without kept shares: the nearest gap as before", SC._wait_entry(_Sa(t), 100, ents, at)["name"] == "North gap")

# ---------------------------------------------------------------- D. IR1 and SCV1's spear gate in a village attack
t, s = tactician([])
spear = unit("E1.1", N_PT[0], N_PT[1], GUARD, "inf", 150, spear=True)
own = [unit("A1.2", N_PT[0] + 20.0, N_PT[1] + 20.0, "Gre_Hoplites_Epirus", "inf", 150)]
st = {"tick": 200, "phase": "battle", "units": own + [spear], "vil1": True}
st["by_id"] = {u["id"]: u for u in st["units"]}
check("D1 no village attack state (no _vilsa): no gate", SC.vil_spear_no(t, st, spear) is None)
t.__dict__["_vilsa"] = ST.vil_adapter(t, VM)
why = SC.vil_spear_no(t, st, spear)
check("D2 village attack, spear unit, no own foot in contact: the gate refuses (cavapproach.unfit)", bool(why), why)
st_nov = dict(st)
st_nov.pop("vil1")
check("D3 not a village step (no st['vil1']): no gate", SC.vil_spear_no(t, st_nov, spear) is None)
SC.SCV1_SPEAR_GATE_ON = False
check("D4 SCV1_SPEAR_GATE_ON off: no gate", SC.vil_spear_no(t, st, spear) is None)
SC.SCV1_SPEAR_GATE_ON = True
nosp = unit("E1.9", N_PT[0], N_PT[1], JAV, "ranged", 131)
check("D5 a missile target is no spear: no gate", SC.vil_spear_no(t, st, nosp) is None)
rout = dict(spear, routing=True)
check("D6 a routing spear unit: no gate (the chase is allowed)", SC.vil_spear_no(t, st, rout) is None)
m0 = copy.deepcopy(SC.CA._mem(t._vilsa.spread)["pin"])
SC.vil_spear_no(t, st, spear)
check("D7 asking does not move the pin clock the Spread keeps", SC.CA._mem(t._vilsa.spread)["pin"] == m0)
check("D8 IR1 asks the gate before a hammer target is taken (hammer_pick)", "_vil_no(" in inspect.getsource(IR.hammer_pick)
      and IR.IR1_VIL_ON is True)
check("D9 IR1_VIL_ON off: the gate is not asked (the call sits behind the switch)",
      "if IR1_VIL_ON else None" in inspect.getsource(IR.hammer_pick))
check("D10 never raises: a broken tac gives None", SC.vil_spear_no(None, st, spear) is None and IR._vil_no(None, st, spear) is None)

# the real hammer_pick: a rider idle 100 m off, a hoplite (spear) unit in melee with own foot
import twai_cavhold as CH   # noqa: E402
t, s = tactician([])
t.roles = {"A1.4": "reserve"}
t.__dict__["_vilsa"] = ST.vil_adapter(t, VM)
sp2 = unit("E1.7", 0, 15, "Gre_Hoplites", "inf", 150, spear=True, bearing=180.0)
own2 = [unit("A1.2", 0, 0, "Rom_Principes_Early_Allied", "inf", 150), unit("A1.4", -100, -40, "Rom_Equites", "cav", 100)]
st2 = {"tick": 300, "phase": "battle", "units": own2 + [sp2], "vil1": True}
st2["by_id"] = {u["id"]: u for u in st2["units"]}
pick = {}
for gate in (True, False):
    IR.IR1_VIL_ON = gate
    pick[gate] = IR.hammer_pick(CH.Ctx(t, st2, t.__dict__.get("_ch1")), own2[1], {}, [], 300)
IR.IR1_VIL_ON = True
check("D11 hammer_pick in a village attack: no hammer on the bound spear unit while SCV1's gate refuses it", pick[True] is None, pick[True])
check("D12 IR1_VIL_ON off: the same rider takes the hammer on that spear unit (the old behaviour)",
      pick[False] is not None and pick[False][0]["id"] == "E1.7", pick[False])

# ---------------------------------------------------------------- E. names and switches
check("E1 switches exist and are on", VA.VIL4D_WEAK_ON and VA.VIL4D_WEAK_RIDER_ON and SC.SCV1_WEAK_ON
      and SC.SCV1_SPEAR_GATE_ON and IR.IR1_VIL_ON)

print("checks done")
if fails:
    print("RESULT vilgap_1412: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vilgap_1412: OK (0 errors)")
