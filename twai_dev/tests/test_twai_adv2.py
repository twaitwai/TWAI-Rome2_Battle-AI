"""test_twai_adv2.py - ADV2: Claude's plan locks become hints (twai_advlock.py, switch ADV2_ON). The opposite pairing of
line units and a task refused at intake no longer lock the unit against engine jobs (H2, PR2, ...); the explicit tasks
and the escort lock stay. Audit: session 20261201_000321, 51 "PT1 -> X refused" lines. Synthetic scenes (positions in
metres, types from twai_units.json), full Tactician.step with the switch off (old lock) and on, H1 is a stub.
Start: python twai_dev\\tests\\test_twai_adv2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_grouporder as _GO   # ADV7b/c/p: this test checks the per-unit Claude interface
_GO.ADV7_ON = False
import os

import twai_advlock as AL
import twai_arbclaim as ACL
import twai_pairside as PS
import twai_plancheck as PTC
import twai_plantask as PT
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULT = AL.ADV2_ON
SAVE = (PT.PT1_ON, ACL.ARB1_ON, PS.PR2_ON, T.H1_ON)
PT.PT1_ON = ACL.ARB1_ON = PS.PR2_ON = True   # the regression may run this file with switches off
T.H1_ON = False   # the stub below stands in for tac.h1
fails = []
N = [0]
FOOT, FOOT2, LEVY, PIKE = ("Rom_Hastati_Early_Allied", "Rom_Principes_Early_Allied", "Syr_Greek_Levies",
                           "Gre_Bronze_Shield_Pike")
TYPES = {"A1.1": "Rom_General", "A1.2": "Rom_Pedites_Extraordinarii_Early_Allied", "A1.3": FOOT2, "A1.4": FOOT,
         "A1.5": FOOT, "A1.6": FOOT, "E1.1": "Gre_Royal_Cav", "E1.2": LEVY, "E1.3": LEVY,
         "E1.4": "AOR_10_Sicily_Lucanian_Light_Infantry", "E1.5": PIKE}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "line1", "A1.6": "reserve"}
# scene of test_twai_arb1a A (20261111_005834): A1.2 fights E1.2, E1.3 unfaced beside the fight
BASE = {"A1.1": (0, -150, 75), "A1.2": (24, 22, 150), "A1.3": (22, 0, 132), "A1.4": (-11, -28, 150),
        "A1.6": (0, -60, 150), "E1.1": (0, 400, 75), "E1.2": (30, 33, 189), "E1.3": (52, 62, 225),
        "E1.4": (22, 52, 117)}


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, x, z, men, typ=None):
    typ = typ or TYPES[uid]
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid in ("A1.1", "E1.1"), "width": None, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, types=None, routing=()):
    us = [unit(k, *v, typ=(types or {}).get(k)) for k, v in pos.items()]
    for u in us:
        u["routing"] = u["id"] in routing
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs, opp, escort=None, battle=None, roles=None, reserve=1):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": reserve}
    t.roles = dict(roles or ROLES)
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    if battle:
        t.battle = battle
    t.sp = {"opposite": dict(opp), "escort": escort, "focus": [], "hunt": "none", "order": None, "told": set()}
    return t


def run(adv, opp, pos, tasks=(), types=None, melee=("A1.2",), ticks=3, roles=None, reserve=1):
    """Full Tactician.step: plan intake at the first tick, then `ticks` steps; last groups by unit and the logs."""
    AL.ADV2_ON = adv
    logs = []
    t = tactician(logs, opp, roles=roles, reserve=reserve)
    for k in range(ticks):
        st = scene(100 + k, pos, types)
        if k == 0:
            PTC.take(t, {"tasks": list(tasks)}, st)
        for uid in melee:
            m = st["by_id"][uid]["men"]
            t.hist[uid] = [(st["tick"] - 10, m + 4), (st["tick"], m)]
        t.step(st)
    return t, {u: g for g in t.last_groups for u in g["units"]}, logs


def refused(logs, uid, src):
    return [x for x in logs if x.startswith("ARB1: %s PT1 -> %s refused" % (uid, src))]


def claim_src(t, uid):
    return ((t.__dict__.get("arb") or {}).get(uid) or {}).get("src")


def lk(t, st, adv):
    AL.ADV2_ON = adv
    PT.state(t)["lock"] = (None, set())
    return set(PT.locked(t, st))


print("--- 1. the switch and the hint rule")
check("ADV2_ON default True (owner rule 01.12.)", DEFAULT is True, DEFAULT)
logs = []
t = tactician(logs, {"A1.2": "E1.2"}, escort="A1.6")
st = scene(10, BASE)
PTC.take(t, {"tasks": [{"unit": "A1.4", "action": "attack", "target": "E1.3"}]}, st)
tk = PT.state(t)["tasks"]
AL.ADV2_ON = True
check("hint(): the opposite entry is a hint; escort and the explicit task are not",
      AL.hint(t, tk["A1.2"]) and not AL.hint(t, tk["A1.6"]) and not AL.hint(t, tk["A1.4"]),
      {k: (v["kind"], AL.hint(t, v)) for k, v in tk.items()})
AL.ADV2_ON = False
check("hint(): switch off, nothing is a hint", not any(AL.hint(t, v) for v in tk.values()))

print("--- 2. locked(): opposite and refused advise, escort and explicit tasks lock")
near = dict(BASE, **{"E1.1": (0, -100, 75)})   # free enemy cavalry 50 m from the general: the escort is bound
on, off = lk(t, scene(11, near), True), lk(t, scene(12, near), False)
check("switch off: opposite A1.2, escort A1.6 and the explicit task A1.4 are locked (18.11.)",
      {"A1.2", "A1.4", "A1.6"} <= off, off)
check("switch on: opposite A1.2 not locked, escort A1.6 and explicit task A1.4 still locked",
      "A1.2" not in on and {"A1.4", "A1.6"} <= on, on)
check("log 'ADV2: A1.2 opposite E1.2 is a hint, not a lock' once (not every tick)",
      [x for x in logs if x.startswith("ADV2:")] == ["ADV2: A1.2 opposite E1.2 is a hint, not a lock"], logs)
lk(t, scene(13, near), True)
check("the log line stays one after a further tick", len([x for x in logs if x.startswith("ADV2:")]) == 1, logs)
ts = tactician([], {"A1.2": "E1.2"}, battle={"kind": "siege"})
PTC.take(ts, {"tasks": []}, scene(10, BASE))
check("siege: the opposite entry still locks with the switch on (field only, as every PT1 release)",
      "A1.2" in lk(ts, scene(11, BASE), True))
rl = []
tr = tactician(rl, {})
PIK = dict(BASE, **{"E1.5": (-80, 110, 190)})   # a pike block out of contact: a frontal foot attack loses
TASK = {"unit": "A1.3", "action": "attack", "target": "E1.5"}
PTC.take(tr, {"tasks": [TASK]}, scene(10, PIK))
kr = PT.state(tr)["tasks"].get("A1.3") or {}
check("a foot attack into the pike front is refused at intake (lock-only entry 'refused')",
      kr.get("kind") == "refused" and not kr.get("group"), kr)
check("refused entry: locked with the switch off, never with it on",
      "A1.3" in lk(tr, scene(11, PIK), False)
      and "A1.3" not in lk(tr, scene(12, PIK), True))
tsr = tactician([], {}, battle={"kind": "siege"})
PTC.take(tsr, {"tasks": [TASK]}, scene(10, PIK))
ksr = PT.state(tsr)["tasks"].get("A1.3") or {}
check("siege: a refused entry (never freed there) is locked with the switch off, not with it on",
      ksr.get("kind") == "refused" and "A1.3" in lk(tsr, scene(11, PIK), False)
      and "A1.3" not in lk(tsr, scene(12, PIK), True), ksr)
AL.ADV2_ON = True
on_k = (PT.keeps_target(tr, "A1.3", "E1.5"), PT.keeps_target(t, "A1.2", "E1.2"))
AL.ADV2_ON = False
off_k = PT.keeps_target(tr, "A1.3", "E1.5")
check("keeps_target: H2 keeps the opposite pair's enemy (preference), not the refused target; switch off: both",
      on_k == (False, True) and off_k, (on_k, off_k))

print("--- 3. life cycle and briefing")
AL.ADV2_ON = True
rt = tactician(logs, {"A1.2": "E1.2"})
PTC.take(rt, {"tasks": []}, scene(10, BASE))
lk(rt, scene(11, BASE, routing=("E1.2",)), True)
t2 = PT.state(rt)["tasks"]["A1.2"]
check("the opposite entry still ends when its enemy routs (freed runs first: status done, release log)",
      t2["status"] == "done" and any("A1.2 opposite lock released" in x for x in logs), t2)
AL.ADV2_ON = True
b_on = [x for x in PTC.brief_lines(t, scene(14, near)) if x.startswith("  A1.")]
AL.ADV2_ON = False
PT.state(t)["lock"] = (None, set())
b_off = [x for x in PTC.brief_lines(t, scene(15, near)) if x.startswith("  A1.")]
check("briefing: 'A1.2: opposite E1.2 | hint, not a lock ...' with the switch on, '| locked' off; escort locked",
      any(x.startswith("  A1.2: opposite E1.2 | hint, not a lock") for x in b_on)
      and "  A1.2: opposite E1.2 | locked" in b_off and "  A1.6: escort | locked" in b_on, (b_on, b_off))

print("--- 4. full step: H2 (scene of test_twai_arb1a A, A1.3 opposite E1.2)")
OPP = {"A1.3": "E1.2"}
t0, g0, l0 = run(False, OPP, BASE)
t1, g1, l1 = run(True, OPP, BASE)
check("switch off: H2 is refused A1.3 ('ARB1: A1.3 PT1 -> H2 refused'), PT1 claim on A1.3 (old)",
      refused(l0, "A1.3", "H2") and claim_src(t0, "A1.3") == "PT1", (refused(l0, "A1.3", "H2"), claim_src(t0, "A1.3")))
check("switch on: no PT1 refusal of A1.3 at all, no PT1 claim on it: H2 judges it with its own rules",
      not [x for x in l1 if x.startswith("ARB1: A1.3 PT1")] and claim_src(t1, "A1.3") != "PT1",
      ([x for x in l1 if x.startswith("ARB1:")], claim_src(t1, "A1.3")))
check("switch on: the rest of the scene is unchanged (H2 A1.4 fills the unfaced E1.3, A1.2 fights E1.2)",
      g1["A1.4"]["name"] == "H2 A1.4" and g1["A1.4"].get("target") == "E1.3" and g1["A1.2"].get("target") == "E1.2",
      (g1["A1.4"], g1["A1.2"]))

print("--- 5. full step: PR2 needs the paired unit (A1.5 holds E1.2's front, A1.3 opposite E1.2 idle behind)")
PR = dict(BASE, **{"A1.5": (24, 40, 150)})
PR.pop("A1.4")
t0, g0, l0 = run(False, OPP, PR, melee=("A1.2", "A1.5"))
t1, g1, l1 = run(True, OPP, PR, melee=("A1.2", "A1.5"))
check("switch off: PR2 is refused A1.3, which idles in 'Line 1' without a target (old)",
      refused(l0, "A1.3", "PR2") and g0["A1.3"]["name"] == "Line 1" and not g0["A1.3"].get("target"),
      (refused(l0, "A1.3", "PR2"), g0["A1.3"]))
check("switch on: PR2 takes A1.3 ('PR2: A1.3 attacks E1.2 ...'), it fights its paired enemy E1.2",
      any(x.startswith("PR2: A1.3 attacks E1.2") for x in l1) and g1["A1.3"].get("target") == "E1.2"
      and not refused(l1, "A1.3", "PR2"), (g1["A1.3"], [x for x in l1 if "A1.3" in x][:6]))

print("--- 6. full step: the pairing stays a preference (pair_bonus) when nothing else needs the unit")
PB = {"A1.1": (0, -150, 75), "A1.2": (0, 0, 150), "A1.3": (70, 0, 150), "E1.1": (0, 400, 75),
      "E1.2": (-15, 120, 200), "E1.3": (25, 120, 200)}
RB = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1"}
PBT = {"A1.2": FOOT}
res = {}
for opp, adv in (({}, True), ({"A1.2": "E1.3"}, False), ({"A1.2": "E1.3"}, True)):
    _t, g, _l = run(adv, opp, PB, types=PBT, melee=(), roles=RB, reserve=0)
    res[(len(opp), adv)] = g["A1.2"].get("target")
check("no pair: A1.2 takes the nearer E1.2; Claude's pair A1.2-E1.3 wins with the switch off and on (pair bonus)",
      res == {(0, True): "E1.2", (1, False): "E1.3", (1, True): "E1.3"}, res)

print("--- 7. full step: a task refused at intake does not lock its unit")
t0, g0, l0 = run(False, {}, PIK, tasks=[TASK])
t1, g1, l1 = run(True, {}, PIK, tasks=[TASK])
check("refused task (pike front): switch off a PT1 claim holds A1.3; on no PT1 claim, the engine may use it",
      claim_src(t0, "A1.3") == "PT1" and claim_src(t1, "A1.3") != "PT1"
      and any("task A1.3 on E1.5 refused" in x for x in l1), (claim_src(t0, "A1.3"), claim_src(t1, "A1.3"), g1["A1.3"]))

AL.ADV2_ON = DEFAULT
PT.PT1_ON, ACL.ARB1_ON, PS.PR2_ON, T.H1_ON = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
