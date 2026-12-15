"""test_twai_sysmap_1212b.py - guards for the owner answers of 12.12. part 2 (SYSMAP fix): a village is a village, a
phalanx does not flee when the army gives up, a landing counts as the battle it is, GE4 owns the general's slot,
the sally strength is the STR1 strength. Synthetic stubs, no game folder. Start: python twai_dev\\tests\\test_twai_sysmap_1212b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import os
import types

import twai_engineposture as EP
import twai_genpos as GP
import twai_giveup as GU
import twai_sally as SA
import twai_spearwait as SW
import twai_startplan as SP
import twai_tactics as T
import twai_village as V
import twai_vilcmd as VC

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def tac_with(kind, bt, ai="defender", sally=False, **kw):
    b = {"kind": kind, "battle_type": bt, "ai": ai}
    if sally:
        b["sally"] = True
    t = types.SimpleNamespace(battle=b, city=None, siege_def=lambda: False, siege_att=lambda: False,
                              siege_known_def=lambda: False, siege_known_att=lambda: False, log=lambda *a: None)
    t.__dict__.update(kw)
    return t


# ---- answer 4: a village is a village, whichever kind the campaign wrote
VC_ON = VC.VIL3_ON
VC.VIL3_ON = True
vs = tac_with("siege", "settlement_unfortified")
vt = tac_with("settlement", "settlement_unfortified")
vt2 = tac_with("settlement", "settlement_unfortified", ai="attacker")
fld = tac_with("field", "land_normal")
amb = tac_with("ambush", "land_ambush")
sally = tac_with("settlement", "settlement_unfortified", sally=True)
nav = tac_with("naval", "naval")
check("A4: engineposture.is_field: kind siege village False, kind settlement village False (attacker too)",
      EP.is_field(vs) is False and EP.is_field(vt) is False and EP.is_field(vt2) is False)
check("A4: startplan.is_field: both village kinds False", SP.is_field(vs) is False and SP.is_field(vt) is False)
check("A4: field and ambush stay field in both gates", EP.is_field(fld) and EP.is_field(amb) and SP.is_field(fld) and SP.is_field(amb))
check("A4: naval is no field", not EP.is_field(nav) and not SP.is_field(nav))
check("A4: a sally (village rule does not apply) is judged as before: kind settlement stays field",
      EP.is_field(sally) is True and SP.is_field(sally) is True)
lk = SW.LK.gate
SW.LK.gate = lambda tac, st: True
try:
    check("A4: spearwait.field: kind settlement village False like kind siege, field True",
          SW.field(vt, {}) is False and SW.field(vs, {}) is False and SW.field(fld, {}) is True)
finally:
    SW.LK.gate = lk
check("A4: VIL3 gate on() true for both village kinds (the command chain stays), false for field",
      VC.on(vs) is True and VC.on(vt) is True and VC.on(fld) is False and VC.field(vt) is True)
VC.VIL3_ON = VC_ON
check("A4: the prompt files are untouched: a village gets strategy_field + strategy_settlement by kind",
      SP.strategy_files(V.prompt_kind(vs.battle), "defender") == ["strategy_field.md", "strategy_settlement.md"]
      and SP.strategy_files(V.prompt_kind(vt.battle), "defender") == ["strategy_field.md", "strategy_settlement.md"])

# ---- answer 7: when the army gives up, a phalanx does not flee (encircled units make the last stand already)
HOPL, SWORD, GEN = "Gre_Hoplites", "Rom_Hastati", "Rom_General"


def hop_unit(uid, typ):
    return {"id": uid, "side": "A", "type": typ, "kind": "inf", "x": 0.0, "z": 0.0, "men": 100, "bearing": 0.0}


def gu_tac(surrounded=False):
    return types.SimpleNamespace(db=DB, withdrawn=set(), notes={}, log=lambda *a: None,
                                 is_general=lambda u: u["type"] == GEN, surrounded=lambda u, c: surrounded,
                                 wd_group=lambda st, u, foes, why: {"name": "Withdraw " + u["id"], "units": [u["id"]],
                                                                   "task": "withdraw"})


def run_gu(typ, contact, surrounded=False, sticky=True):
    t, used, u = gu_tac(surrounded), set(), hop_unit("A1.3", typ)
    c = [{"id": "E1.1", "x": 10.0, "z": 0.0}] if contact else []
    g = GU.unit_group(t, {}, u, c, used, c, "battle hopeless", lambda uid, u, c: "wd", lambda f: f["x"], "last stand %s",
                      sticky)
    return g, used


check("A7: phalanx_stays: hoplites yes, swords no, the general no",
      GU.phalanx_stays(gu_tac(), hop_unit("A1.3", HOPL)) and not GU.phalanx_stays(gu_tac(), hop_unit("A1.4", SWORD))
      and not GU.phalanx_stays(gu_tac(), hop_unit("A1.1", GEN)))
g, used = run_gu(HOPL, True)
check("A7: phalanx in contact, not surrounded: last stand (attack), not a withdraw", g and g["task"] == "attack" and "A1.3" in used, g)
g, used = run_gu(HOPL, False)
check("A7: phalanx without contact: no group (normal tactics), not used", g is None and not used, (g, used))
g, used = run_gu(SWORD, False)
check("A7: swords without contact withdraw", g and g["task"] == "withdraw", g)
g, used = run_gu(SWORD, True)
check("A7: swords in contact, not surrounded, withdraw (as before)", g and g["task"] == "withdraw", g)
g, used = run_gu(SWORD, True, surrounded=True)
check("A7: swords surrounded: last stand (as before)", g and g["task"] == "attack", g)
GU.GIVEUP_PHALANX_STAY_ON = False
g, used = run_gu(HOPL, False)
check("A7: switch off: hoplites without contact withdraw as before", g and g["task"] == "withdraw", g)
GU.GIVEUP_PHALANX_STAY_ON = True
t = gu_tac()
t.withdrawn.add("A1.3")
g = GU.unit_group(t, {}, hop_unit("A1.3", HOPL), [], set(), [], "w", lambda *a: "wd", lambda f: 0, "n")
check("A7: a phalanx unit that already withdrew goes on withdrawing", g and g["task"] == "withdraw", g)

# ---- answer 4b: a landing at a port counts as the settlement or city battle it is
base = {"pb.naval_battle": "true", "pb.battle_type": "settlement_standard", "pb.seige_battle": "true",
        "player_faction": "a", "attacker.faction": "a", "defender.faction": "b"}
check("A4b (SEA fix 12.12., port mode): naval flag plus siege flag plus settlement type is a siege (a city battle)",
      T.battle_kind(kv=base)["kind"] == "siege")
check("A4b (SEA fix 12.12., port mode): naval flag plus village type is a settlement",
      T.battle_kind(kv=dict(base, **{"pb.battle_type": "settlement_unfortified", "pb.seige_battle": "false"}))["kind"]
      == "settlement")
import twai_seaport as _SPT
_SPT.SEA_PORT_ON = False
check("A4b: SEA_PORT_ON off: the naval flag keeps kind naval as before",
      T.battle_kind(kv=base)["kind"] == "naval")
_SPT.SEA_PORT_ON = True
check("A4b: naval flag only (sea battle): naval", T.battle_kind(kv={"pb.naval_battle": "true", "pb.battle_type": "land_normal"})["kind"] == "naval")
check("A4b: battle type naval_*: naval, also with a siege flag",
      T.battle_kind(kv={"pb.battle_type": "naval_x"})["kind"] == "naval"
      and T.battle_kind(kv=dict(base, **{"pb.battle_type": "naval_x"}))["kind"] == "naval")
check("A4b: no naval flag: village, city, field as before",
      T.battle_kind(kv={"pb.battle_type": "settlement_unfortified"})["kind"] == "settlement"
      and T.battle_kind(kv={"pb.battle_type": "land_normal"})["kind"] == "field")

# ---- B-T04-1: GE4 owns the general's slot, the old front or escort slot is not written first
on0, l0 = GP.on, GP._line1
GP.on, GP._line1 = (lambda tac: True), (lambda tac, st: [{"id": "A1.2"}])
check("B-T04-1: owns_slot True with GE4 on and line 1 present", GP.owns_slot(object(), {}) is True)
GP._line1 = lambda tac, st: []
check("B-T04-1: owns_slot False without line 1 (the old slot stays)", GP.owns_slot(object(), {}) is False)
GP._line1 = lambda tac, st: [{"id": "A1.2"}]
GP.GE4_OWN_SLOT_ON = False
check("B-T04-1: owns_slot False with its switch off", GP.owns_slot(object(), {}) is False)
GP.GE4_OWN_SLOT_ON = True
GP.on = lambda tac: False
check("B-T04-1: owns_slot False when GE4 is off in this battle (hopeless, siege)", GP.owns_slot(object(), {}) is False)
GP.on, GP._line1 = on0, l0
src = inspect.getsource(T.Tactician.general_groups)
check("B-T04-1: general_groups skips FRONT_FOLLOW slot and the escort spot when GE4 owns the slot",
      "ge4_slot = GP.owns_slot(self, st)" in src and "and not ge4_slot:" in src and "STARTPLAN_ON and not ge4_slot" in src)

# ---- B-T06-2: the sally strength is the STR1 strength
SM = __import__("twai_strength")
st_on, st_g = SA.SALLY_STR1_ON, SM.STR1_GLOBAL_ON
SM.STR1_GLOBAL_ON = True
pw = {"A1.2": 321.0, "E1.2": 150.0}
t = types.SimpleNamespace(power=lambda u: pw[u["id"]], db=DB, fatigue=None)
own = {"id": "A1.2", "type": "Gre_Skirm_Cav", "men": 80, "kind": "cav"}
foe = {"id": "E1.2", "type": SWORD, "men": 80, "kind": "inf"}
ca_sp, ca_cav = SA.CA.is_spear, SA.is_cav
SA.CA.is_spear = lambda tac, e: e.get("id") == "E1.2" and foe.get("spear", False)
check("B-T06-2: own value is tac.power (STR1), not the old formula", SA.str1_on(t) and SA.value(t, own, True) == 321.0, SA.value(t, own, True))
check("B-T06-2: enemy value is tac.power", SA.value(t, foe) == 150.0, SA.value(t, foe))
foe["spear"] = True
check("B-T06-2: an enemy spear keeps its SPEAR_K against the sortie", SA.value(t, foe) == 150.0 * SA.SPEAR_K, SA.value(t, foe))
SA.SALLY_STR1_ON = False
check("B-T06-2: switch off: the old formula with TIRED_K again", SA.value(t, own, True) != 321.0 and not SA.str1_on(t))
SA.SALLY_STR1_ON = True
SM.STR1_GLOBAL_ON = False
check("B-T06-2: STR1 global off: the old formula (cost model as before)", not SA.str1_on(t))
SM.STR1_GLOBAL_ON = st_g
check("B-T06-2: a stub without power falls back to the old formula", not SA.str1_on(types.SimpleNamespace(db=DB)))
SA.CA.is_spear, SA.SALLY_STR1_ON = ca_sp, st_on

if fails:
    print("RESULT sysmap_1212b: %d of %d FAILED: %s" % (len(fails), N[0], "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT sysmap_1212b: OK (%d checks)" % N[0])
