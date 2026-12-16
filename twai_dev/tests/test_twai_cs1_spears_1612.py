"""test_twai_cs1_spears_1612.py - CS1 fix 16.12. i (twai_cavspears, switch CS1_SPEARS_ON): free spear foot supports the rider fight
when the rider ratio is under 1.5 or his spears would turn it (owner 16.12.).
Start: python twai_dev\\tests\\test_twai_cs1_spears_1612.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import sys

import cs1sim as S
import twai_cavspears as SP
import twai_genescape as GE
import twai_linekeep as LK

fails, done = [], []


def check(name, ok, got=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  %s" % (got,)))
    if not ok:
        fails.append(name)


role = lambda k: (S.DB.get(k) or {}).get("role")   # noqa: E731
SPEAR = next(((k, "inf") for k in ("Cel_Gaeroas", "Gal_Spear_Warband", "Cel_Spear_Warriors", "GAR_Ita_Town_Guard", "Rom_Triarii",
                                   "Ger_Spear_Band") if role(k) == "spear_inf"), None)
print("      spear type", SPEAR)
SWORD = ("Cel_Sword_Followers", "inf")


def scene(own, his, foot, hisfoot=(), own_men=100, his_men=100, pk=None):
    """A standing scene: riders own / his {id: (x, z)}, foot {id: (type, x, z)}, his foot [(id, type, x, z, moving)]."""
    logs = []
    t = S.tactician(logs, list(own))
    t.roles.update({k: "reserve2" for k in foot})
    us = [S.unit("A1.1", 0, -400, *S.GEN, 100, 0.0, general=True)]
    us += [S.unit(k, v[0], v[1], *S.EQ, own_men, 0.0) for k, v in own.items()]
    us += [S.unit(k, v[0], v[1], *S.EQ, his_men, 180.0) for k, v in his.items()]
    us += [S.unit(k, v[1], v[2], v[0][0], v[0][1], 150, 0.0) for k, v in foot.items()]
    us += [S.unit(k, x, z, ty[0], ty[1], 150, 180.0, moving=mv) for k, ty, x, z, mv in hisfoot]
    st = {"tick": 400, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    t.tick, t.notes = 400, {}
    t.observe(st)
    if pk is not None:
        t.__dict__["_cs1"] = {"pk": dict(pk, t=400)}
    return t, st, logs


def run(t, st, used=None):
    return SP.groups(t, st, t.foes(st), set() if used is None else used, st["tick"])


ids = lambda gs: sorted(g["units"][0] for g in gs)   # noqa: E731
EVEN = ({"A1.4": (0, 0), "A1.6": (40, 0)}, {"E1.3": (0, 15), "E1.4": (40, 15)})
FOOT = {"A1.2": (SPEAR, 60, -110), "A1.3": (SWORD, -60, -100)}
print("--- A. the ratio")
t, st, lg = scene(*EVEN, FOOT)
gs = run(t, st)
check("A1 an even rider melee (under 1.5): the free spears near by come, the swords do not", ids(gs) == ["A1.2"], gs)
check("A2 they attack a rider of his that is in the melee", gs and gs[0]["task"] == "attack" and gs[0]["target"] in ("E1.3", "E1.4"), gs)
check("A3 one log line with the ratio and the march time", any("CS1 spears: support the riders (melee, ratio" in x and "A1.2" in x for x in lg), lg)
t, st, lg = scene({"A1.%d" % i: (20 * k, 0) for k, i in enumerate((4, 6, 7, 30, 34))}, {"E1.3": (0, 15), "E1.4": (40, 15)}, FOOT)
check("A4 a clearly won rider fight (5 against 2): the spears stay", run(t, st) == [], SP._mem(t, 400))
t, st, lg = scene(*EVEN, {"A1.2": (SPEAR, 0, -900)})
check("A5 too far to come in time: they stay", run(t, st) == [])
t, st, lg = scene(*EVEN, FOOT)
check("A6 a unit another writer used this tick is not taken", run(t, st, {"A1.2"}) == [])
t, st, lg = scene(*EVEN, dict(FOOT), [("E1.9", SWORD, 60, -95, False)])
check("A7 spears in contact are not free", run(t, st) == [])
t, st, lg = scene(*EVEN, {"A1.%d" % (10 + i): (SPEAR, 30 * i, -90) for i in range(6)})
check("A8 at most SPEARS_MAX (%d) leave" % SP.SPEARS_MAX, 1 <= len(run(t, st)) <= SP.SPEARS_MAX)
t, st, lg = scene({"A1.4": (0, 0)}, {"E1.3": (0, 600)}, FOOT)
check("A9 no rider fight and no pack: nothing", run(t, st) == [])
print("--- B. his spears")
BIG = {"A1.%d" % i: (20 * k, 0) for k, i in enumerate((4, 6, 7, 30))}
t, st, lg = scene(BIG, {"E1.3": (0, 15), "E1.4": (40, 15)}, FOOT, [("E1.9", SPEAR, 20, 120, True)])
r0 = run(t, st)
check("B1 4 against 2 is clear, but his free spears 120 m away would turn it: our spears take them on",
      ids(r0) == ["A1.2"] and r0[0]["target"] == "E1.9", r0)
check("B2 the log names his spears", any("his spears near: E1.9" in x for x in lg), lg)
t, st, lg = scene(BIG, {"E1.3": (0, 15), "E1.4": (40, 15)}, FOOT, [("E1.9", SPEAR, 20, 1500, True)])
check("B3 his spears far away: nothing", run(t, st) == [])
print("--- C. the pack")
PK = {"dec": "gather", "ids": ["A1.4", "A1.6"], "g": (0.0, 0.0)}
t, st, lg = scene({"A1.4": (0, -20), "A1.6": (40, -20)}, {"E1.3": (0, 500), "E1.4": (40, 500)}, FOOT, pk=PK)
gs = run(t, st)
check("C1 a gathering pack under 1.5: the spears march behind the gather line (on our side of it)",
      ids(gs) == ["A1.2"] and gs[0]["task"] == "move" and gs[0]["to"][1] < -30, gs)
t, st, lg = scene({"A1.4": (0, -20), "A1.6": (40, -20)}, {"E1.3": (0, 500), "E1.4": (40, 500)}, FOOT, pk=dict(PK, dec="withdraw"))
check("C2 a pack that withdraws calls nobody forward", run(t, st) == [])
print("--- D. kept, switch, hook")
t, st, lg = scene(*EVEN, FOOT)
run(t, st)
st["tick"] = 401
n = len([x for x in lg if "CS1 spears:" in x])
gs = run(t, st)
check("D1 the helper stays the next tick, no second log line", ids(gs) == ["A1.2"] and len([x for x in lg if "CS1 spears:" in x]) == n)
SP.CS1_SPEARS_ON = False
t, st, lg = scene(*EVEN, FOOT)
check("D2 switch off: nothing", run(t, st) == [])
SP.CS1_SPEARS_ON = True
t, st, lg = scene(*EVEN, FOOT)
used = set()
gs = [g for g in GE.help_groups(t, st, t.foes(st), used) if str(g.get("name")).startswith("Help riders CS1")]
check("D3 through the help hook of the tactician (twai_genescape.help_groups): the group is there and its unit is used",
      ids(gs) == ["A1.2"] and "A1.2" in used, (gs, used, lg[-3:]))
t, st, lg = scene(*EVEN, FOOT)
t.step(st)
fin = next((g for g in t.last_groups if "A1.2" in g["units"]), {})
check("D4 full Tactician.step: the spears' final group is the help group, no error line", str(fin.get("name")).startswith("Help riders CS1")
      and not [x for x in lg if "error" in x.lower()], (fin.get("name"), [x for x in lg if "error" in x.lower()]))

print("--- E. CS1 fix k: held helpers, up to SPEARS_MAX, foot scene, refusal log, no chase")
import twai_arbclaim as ACL
import twai_spearwait as SW1
t, st, lg = scene(*EVEN, FOOT)
kept = []
for tk in (400, 401, 402):
    st["tick"] = t.tick = tk
    t.observe(st)
    t.step(st)
    kept.append(str(next((g for g in t.last_groups if "A1.2" in g["units"]), {}).get("name")))
check("E1 full steps over 3 ticks: the helper group is the final group every tick", all(k.startswith("Help riders CS1") for k in kept), kept)
c = ACL.claim_of(t, "A1.2", 402)
check("E2 the helper has an ARB1 claim (src CS1sp, class task)", c is not None and c.get("src") == "CS1sp" and c.get("cls") == "task", c)
check("E3 LF2, SP3b, ESC1 and ML1-style shape writers may not take it", not any(ACL.may_take(t, "A1.2", w, 402) for w in ("LF2", "SP3b", "ESC1", "H2b", "F5")),
      [(w, ACL.may_take(t, "A1.2", w, 402)) for w in ("LF2", "SP3b", "ESC1", "H2b", "F5")])
check("E4 an emergency (GE3) and an exit (WF1) still may", ACL.may_take(t, "A1.2", "GE3", 402) and ACL.may_take(t, "A1.2", "exit", 402))
t, st, lg = scene(*EVEN, {"A1.%d" % (10 + i): (SPEAR, 30 * i, -90) for i in range(6)})
check("E5 rider melee under the bar: exactly SPEARS_MAX (%d) spears come, not stopped by the paper ratio" % SP.SPEARS_MAX, len(run(t, st)) == SP.SPEARS_MAX)
t, st, lg = scene(*EVEN, FOOT)
ACL.write(t, "A1.2", "GE3", "guards the general", 400, 410)
check("E6 a unit of an emergency claim is not taken, and says why once", run(t, st) == [] and sum("A1.2 stays (held by GE3 (emergency))" in x for x in lg) == 1, lg)
run(t, st)
check("E7 the same refusal is not logged twice", sum("A1.2 stays" in x for x in lg) == 1, lg)
t, st, lg = scene(*EVEN, {"A1.2": (SPEAR, 60, -110)}, [("E1.9", SWORD, 60, -95, False)])
run(t, st)
check("E8 a spear unit in contact says so", any("A1.2 stays (in contact)" in x for x in lg), lg)
t, st, lg = scene(*EVEN, {"A1.2": (SPEAR, 60, -280)})
run(t, st)
check("E9 a spear unit too far to come in time says so", any("A1.2 stays (too late" in x for x in lg), lg)
# foot scene: his riders at our foot, no own rider in contact (the general fell, our riders scattered)
FS = ({"A1.4": (900, 900)}, {"E1.3": (60, -85)})
t, st, lg = scene(*FS, {"A1.2": (SPEAR, 60, -125), "A1.3": (SWORD, -60, -100)})
t.foes(st)
gs = run(t, st)
check("E10 his rider within reach of our foot with no own rider near: the free spears attack him", ids(gs) == ["A1.2"] and gs[0]["task"] == "attack"
      and gs[0]["target"] == "E1.3", gs)
check("E11 the log names the foot scene", any("support the riders (foot" in x for x in lg), lg)
t, st, lg = scene(*FS, {"A1.2": (SPEAR, 60, -140)})
st["by_id"]["E1.3"]["x"] = 600.0
check("E12 his rider far from every own unit: no scene", run(t, st) == [])
# no chase: his rider rides away from the helper; SW1 (the last field writer) halts the helper, it never follows
t, st, lg = scene(*FS, {"A1.2": (SPEAR, 60, -125)})
halts, start = [], (st["by_id"]["A1.2"]["x"], st["by_id"]["A1.2"]["z"])
for k in range(6):
    st["tick"] = t.tick = 400 + k
    st["by_id"]["E1.3"]["z"] = -85 + 12.0 * k   # rides away from the spears, 12 m a tick
    st["by_id"]["E1.3"]["x"] = 60.0 + 12.0 * k
    t.observe(st)
    foes = t.foes(st)
    groups = run(t, st)
    SW1.apply(t, st, groups, foes)
    halts.append(next((g for g in groups if "A1.2" in g["units"]), None))
check("E13 a rider that rides away: SW1 turns the helper's attack into a halt facing it",
      halts[0] is not None and halts[0].get("task") == "halt" and str(halts[0].get("name")).startswith("SW1 "), halts[0])
check("E14 no later tick gives the helper an attack or a march after the rider (it never follows, 0 m)",
      not any(h is not None and h.get("task") in ("attack", "move") for h in halts), [(h or {}).get("task") for h in halts])
SP.CS1_SPEARS_ON = True
print("\nRESULT cs1_spears_1612: %d checks, %d FAIL" % (len(done), len(fails)))
sys.exit(len(fails))
