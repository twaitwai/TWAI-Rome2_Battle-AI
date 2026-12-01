"""test_twai_gt2e.py - GT2 fix 5 (game test 20261129_172557, owner: "a lot of chaos in both battles"). Churn before the
fix (twai_dev/tools/twai_churn.py on the session): battle 1 28 DG1 leaves (19 with 0 men lost, 26 undone by a new order
within 12 s), 24 PKW1 waits; battle 2 10 leaves (8, 9), 13 waits. MK1 (twai_meleekeep.py, gate after NR1): a foot unit
in a won or even melee that is not losing stays in it, kept for 8 s; PKW1_REWAIT_S (twai_pikewall.py): after a wait a
wall member walks 6 s before it waits again unless it is more than 10 m ahead. GT2b: PKW1_REWAIT_S is 0 (off): the
session waits were line cohesion (faster pikes waited for slower hoplites), which the owner keeps.
Synthetic scenes in metres, types from twai_units.json. Start: python twai_dev\\tests\\test_twai_gt2e.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_churn as CHURN
import twai_meleekeep as MK
import twai_pikewall as PKW
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
HERE = os.path.dirname(os.path.abspath(__file__))
SESSION = os.path.join(os.path.dirname(HERE), "sitzungen", "20261129_172557")
fails = []
N = [0]
LEVY, HAS, TRI, CAV, GEN = ("AOR_10_Greek_Colonist_Levies", "Rom_Hastati", "Rom_Triarii", "AOR_9_Campanian_Cav",
                            "Gre_Royal_Cav")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150):
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": 30.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False, "alt": None, "ability": None}


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class Ex:
    def __init__(self, groups=()):
        self.status, self.groups = {}, list(groups)


def tactician(logs, lost=0, his_lost=0):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.8": "line2", "A1.4": "hammer_left", "A1.1": "general"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "defender"}
    t.notes = {}
    t.hist = {"A1.8": [(90, 150), (100, 150 - lost)], "E1.5": [(90, 40), (100, 40 - his_lost)],
              "E1.4": [(90, 160), (100, 160)]}
    return t


LEAVE = ("move", 0.0, -60.0)   # a Line 2 slot 60 m behind: out of the melee


def gate(t, tick, us, orders, ex=None):
    return MK.gate(t, ex or Ex(), scene(tick, us), dict(orders))


WEAK = [unit("A1.8", LEVY, 0, 0), unit("E1.5", HAS, 0, 6, men=40)]   # the levies win against a worn Hastati unit
STRONG = [unit("A1.8", LEVY, 0, 0, men=74), unit("E1.4", TRI, 0, 6, men=160)]

print("--- 1. a foot unit in a won or even melee stays")
check("1a: switches on, values: ratio 1.0, 6 s, 3 men, hold 8 s; PKW1_REWAIT_S 0 (GT2b: cohesion waits stay)",
      MK.MK1_ON is True and (MK.MK1_RATIO, MK.MK1_LOSS_S, MK.MK1_LOSS_MEN, MK.MK1_HOLD_S) == (1.0, 6, 3, 8)
      and PKW.PKW1_REWAIT_S == 0)
logs = []
t = tactician(logs)
o = gate(t, 100, WEAK, {"A1.8": LEAVE})
r = MK.value(t, WEAK[0], [WEAK[1]])
check("1b: A1.8 (levies, ratio %.2f, 0 men lost) ordered to its Line 2 slot: attacks E1.5 instead" % r,
      r >= 1.0 and o["A1.8"] == ("attack", "E1.5", "melee"), (o, r))
line = [x for x in logs if x.startswith("MK1: A1.8 stays in the melee with E1.5 (not losing: 0 men in 6 s, ratio")]
o = gate(t, 101, WEAK, {"A1.8": LEAVE})
check("1c: logged once per melee episode", len(line) == 1 and sum(1 for x in logs if x.startswith("MK1:")) == 1, logs)
o = gate(t, 101, WEAK, {"A1.8": ("attack", "E1.5", "melee")})
check("1d: an order that stays in the melee is untouched", o["A1.8"] == ("attack", "E1.5", "melee"), o)
o = gate(t, 101, WEAK, {"A1.8": ("withdraw",)})
check("1e: withdraw (and rout, keep, release) is never touched", o["A1.8"] == ("withdraw",), o)

print("--- 2. a real reason: the leave goes out")
logs = []
t = tactician(logs)
o = gate(t, 100, STRONG, {"A1.8": LEAVE})
check("2a: a bad ratio (74 levies against 160 Triarii, %.2f): the leave goes out" % MK.value(t, STRONG[0], [STRONG[1]]),
      o["A1.8"] == LEAVE, o)
logs = []
t = tactician(logs, lost=10, his_lost=2)
check("2b: 10 men lost in 6 s (his 2): the leave goes out", gate(t, 100, WEAK, {"A1.8": LEAVE})["A1.8"] == LEAVE)


class H1:
    def level(self, uid):
        return 4

    def score(self, uid):
        return 0


logs = []
t = tactician(logs)
t.h1 = H1()
check("2c: a wavering unit (H1 level 4): the leave goes out", gate(t, 100, WEAK, {"A1.8": LEAVE})["A1.8"] == LEAVE)
logs = []
t = tactician(logs)
cav = [unit("A1.4", CAV, 0, 0), unit("E1.5", HAS, 0, 6, men=40)]
gen = [unit("A1.1", GEN, 0, 0), unit("E1.5", HAS, 0, 6, men=40)]
check("2d: riders and the general keep their own rules (F5, CYC1, MCAV1, GE1/GE2): their leave goes out",
      gate(t, 100, cav, {"A1.4": LEAVE})["A1.4"] == LEAVE and gate(t, 100, gen, {"A1.1": LEAVE})["A1.1"] == LEAVE)
ex = Ex([{"name": "Relief A1.8", "units": ["A1.8"], "task": "move"}])
ex2 = Ex([{"name": "Withdraw A1.8", "units": ["A1.8"], "task": "move"}])
check("2e: an H4 relief or an exit group (twai_arbiter class exit) takes it out",
      gate(t, 100, WEAK, {"A1.8": LEAVE}, ex)["A1.8"] == LEAVE and gate(t, 100, WEAK, {"A1.8": LEAVE}, ex2)["A1.8"]
      == LEAVE)
t.withdrawn = {"A1.8"}
check("2f: NR1's own exceptions (a withdrawn unit) stay free", gate(t, 100, WEAK, {"A1.8": LEAVE})["A1.8"] == LEAVE)
logs = []
t = tactician(logs)
far = [unit("A1.8", LEVY, 0, 0), unit("E1.5", HAS, 0, 40, men=40)]
check("2g: not in melee (his unit 40 m away): untouched", gate(t, 100, far, {"A1.8": LEAVE})["A1.8"] == LEAVE)
t.hopeless = True
check("2h: the hopeless battle has its own rules: untouched", gate(t, 100, WEAK, {"A1.8": LEAVE})["A1.8"] == LEAVE)

print("--- 3. a kept unit stays kept 8 s (no undo within seconds)")
logs = []
t = tactician(logs)
gate(t, 100, WEAK, {"A1.8": LEAVE})
dip = [unit("A1.8", LEVY, 0, 0, men=74), unit("E1.5", TRI, 0, 6, men=160)]   # the ratio dips under 1.0
o1 = gate(t, 104, dip, {"A1.8": LEAVE})
o2 = gate(t, 109, dip, {"A1.8": LEAVE})
check("3a: kept at tick 100; the ratio dips at tick 104: still kept (held); tick 109 (9 s): the leave goes out",
      o1["A1.8"][0] == "attack" and o2["A1.8"] == LEAVE, (o1, o2))
logs = []
t = tactician(logs)
gate(t, 100, WEAK, {"A1.8": LEAVE})
t.hist["A1.8"] = [(98, 150), (104, 140)]
check("3b: losses end the hold at once (10 men in 6 s)", gate(t, 104, dip, {"A1.8": LEAVE})["A1.8"] == LEAVE)
MK.MK1_ON = False
logs = []
t = tactician(logs)
o = gate(t, 100, WEAK, {"A1.8": LEAVE})
MK.MK1_ON = True
check("3c: switch off: the orders unchanged", o["A1.8"] == LEAVE and not logs, o)
try:
    ok = MK.gate(T.Tactician(DB), None, {"tick": 1, "units": [{"id": "A1.8"}]}, {"A1.8": LEAVE}) == {"A1.8": LEAVE}
except Exception as e:  # noqa
    ok = e
check("3d: broken input never raises (orders unchanged)", ok is True, ok)

print("--- 4. PKW1: re-wait off by default (cohesion), the 6 s re-wait when switched on")
m = {"wait": {"A1.2"}, "said": {}}
t = tactician([])
t.phase = "advance"
w = PKW._waits(t, m, [unit("A1.2", LEVY, 0, 0)], {"A1.2": 50.0}, 0.0, 100)
w2 = PKW._waits(t, m, [unit("A1.2", LEVY, 0, 7)], {"A1.2": 50.0}, 0.0, 103)
check("4a: default (re-wait off): the wait ends at the wall line; 7 m ahead 3 s later it waits again for the slower "
      "members (line cohesion)", w == set() and w2 == {"A1.2"}, (w, w2))
PKW.PKW1_REWAIT_S = 6
m = {"wait": {"A1.2"}, "said": {}}
w = PKW._waits(t, m, [unit("A1.2", LEVY, 0, 0)], {"A1.2": 50.0}, 0.0, 100)
w2 = PKW._waits(t, m, [unit("A1.2", LEVY, 0, 7)], {"A1.2": 50.0}, 0.0, 103)
w3 = PKW._waits(t, m, [unit("A1.2", LEVY, 0, 11)], {"A1.2": 50.0}, 0.0, 104)
w4 = PKW._waits(t, {"wait": set(), "said": {}, "rewait": {"A1.2": 106}}, [unit("A1.2", LEVY, 0, 7)], {"A1.2": 50.0},
                0.0, 107)
PKW.PKW1_REWAIT_S = 0
check("4b: re-wait 6 s switched on: the wait ends at the wall line (tick 100); 7 m ahead 3 s later: it walks on (no new wait); 11 m ahead: it "
      "waits; after 6 s a member 7 m ahead waits again", w == set() and w2 == set() and w3 == {"A1.2"}
      and w4 == {"A1.2"}, (w, w2, w3, w4))

print("--- 5. the churn measure of the session (before the fix)")
if os.path.isdir(SESSION):
    r = CHURN.measure(SESSION)
    check("5a: battle 1: 28 DG1 leaves, 19 with 0 men lost, 26 undone within 12 s, 24 PKW1 waits; battle 2: 10, 8, 9, "
          "13", [(x["dg1"], x["dg1_no_loss"], x["dg1_undone"], x["pkw1_waits"]) for x in r]
          == [(28, 19, 26, 24), (10, 8, 9, 13)], [(x["dg1"], x["dg1_no_loss"], x["dg1_undone"], x["pkw1_waits"])
                                                    for x in r])
else:
    check("5a: session folder present (twai_dev/sitzungen is not in every copy): skipped", True)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
