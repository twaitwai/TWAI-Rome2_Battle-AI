"""test_twai_gt2c.py - GT2 fix 3 (game test 20261129_172557 battle 2): the army withdrew at 17:49:03 ("CMD5c: battle
lost (signs: balance 40 falling, losses 4.4x his, routing and gone 60 %, his free power above all own fighting power,
own general routing, his free riders (E1.1, E1.2, E1.3) can hunt ...): withdraw all") while its pike and hoplite block
(A1.2 180, A1.3 149, A1.6 77 men, never in melee) stood fresh against his three foot units. LOST1b
(twai_lostcheck.LOST1B_ON): the signs path is vetoed while the fresh own units hold 0.8 of his power that can fight
them (his riders do not count against a mostly phalanx fresh force). The 75 % rule and the GU1 profile stay.
Unit men and battle state numbers from the session (twai_state.txt at the end, "Battle state" 17:49:05).
Start: python twai_dev\\tests\\test_twai_gt2c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_giveup as _GU2_PIN   # noqa: E402  GU2 (13.12.2026) pinned off: this file checks the rules at the 09.12. values;
_GU2_PIN.GU2_CONTACT_ON = _GU2_PIN.GU2_LOSS_ON = False   # GU2 itself: test_twai_w1_1312.py
import os

import twai_cmdbig as CB
import twai_cmdhelp as H
import twai_command as CMD
import twai_lostcheck as LC
import twai_support as SU
import twai_tactics as T
import twai_giveup as _GU_PIN   # noqa: E402
# owner 08.12.: this test was written for the old field values (hold 20 s, field loss_min 30); pinned here, the new ones
# are tested in test_twai_lost1_fix.py
LC.LOST1_HOLD_S = 20
LC.LOST1B_RATIO = 0.8   # owner 08.12.: now 0.7, pinned for this test
LC.LOST1_OWN_BAL = 100.0   # no own-balance gate and no general veto here
for _k in (("field", "attack"), ("field", "defend")):
    _GU_PIN.PROFILES[_k] = (_GU_PIN.PROFILES[_k][0], 30.0, _GU_PIN.PROFILES[_k][2])

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (H.CMD5A_ON, CB.CMD5C_ON, LC.LOST1_ON, T.H1_ON)
H.CMD5A_ON = CB.CMD5C_ON = LC.LOST1_ON = True
T.H1_ON = False
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


# id: (type, x, z, men now, men at the start)  - battle 2, end of the session (twai_state.txt) and the first sightings
UNITS = {"A1.1": ("Gre_Royal_Cav", -57, 500, 1, 28), "A1.2": ("Gre_Bronze_Shield_Pike", 63, 380, 180, 180),
         "A1.3": ("AOR_9_lucanian_hoplites", 70, 420, 149, 149), "A1.6": ("AOR_9_Campanian_Hoplites", 66, 403, 77, 77),
         "A1.5": ("AOR_9_Campanian_Cav", 20, 250, 15, 59), "A1.7": ("AOR_9_Italy_Taurisci_Axemen", -47, 300, 81, 225),
         "A1.8": ("AOR_10_Greek_Colonist_Levies", -30, 320, 74, 225),
         "A1.9": ("AOR_10_Sicily_Lucanian_Light_Infantry", -60, 340, 79, 175),
         "E1.1": ("Rom_General", 72, 260, 15, 29), "E1.2": ("AOR_9_Campanian_Cav", 36, 250, 17, 77),
         "E1.3": ("Rom_General", 298, 383, 25, 25), "E1.4": ("Rom_Triarii", 86, 300, 131, 160),
         "E1.5": ("Rom_Hastati", 17, 300, 128, 160), "E1.6": ("Rom_Principes", 54, 300, 144, 160)}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.7": "line2", "A1.8": "line2",
         "A1.9": "missile", "A1.5": "hammer_left"}
GOAL = {"army": "hold", "main": "right", "why": "x", "sectors": {"left": "hold", "centre": "hold", "right": "hold"},
        "formations": {"line2": "support", "cavalry": "wait", "reserve": "wait", "line1": "hold"}}


def unit(uid, typ=None, men=None, routing=False):
    u0 = UNITS[uid]
    typ = typ or u0[0]
    cav = typ in ("Gre_Royal_Cav", "AOR_9_Campanian_Cav", "Rom_General")
    return {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if cav else "inf", "x": float(u0[1]),
            "z": float(u0[2]), "bearing": 180.0, "men": u0[3] if men is None else men, "routing": routing,
            "moving": False, "visible": True, "ammo": None, "general": uid in ("A1.1", "E1.1", "E1.3"), "width": None,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, change=None):
    change = change or {}
    us = [unit(k, **change.get(k, {})) for k in UNITS if k != "A1.1"] + [unit("A1.1", routing=True)]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (66.0, 400.0), (66.0, 100.0)
    t.plan = {"intent": "x", "posture": "defend", "min_reserve": 1}
    t.roles = dict(ROLES)
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "defender"}
    t.init_men = {k: v[4] for k, v in UNITS.items()}
    t.su1 = SU.Support()
    return t


def tick(t, st):
    t.tick = st["tick"]
    b = CMD.build(t, st)
    b["goal"] = dict(GOAL)
    b["msgs"] = {"requests": [], "offers": []}
    t.board = b
    H.update(t, st, b)
    CB.update(t, st, b)


# 17:49:05 "Battle state CRITICAL ... balance of power 40:60; fighting 40 / 67; routing 16 / 0; dead or gone 44 / 33;
# lost per minute 12.2 / 3.3; ... free (not in contact) 40 / 67"; 30 s earlier the balance was 53
IND = {"balance": 40.0, "rate_own": 12.2, "rate_foe": 3.3, "trend": 0.0,
       "own": {"fight": 40.0, "rout": 16.0, "dead": 44.0, "free": 40.0, "power": 40.0, "general": True,
               "general_had": True},
       "foe": {"fight": 67.0, "rout": 0.0, "dead": 33.0, "free": 67.0, "power": 60.0, "general": True,
               "general_had": True}}


def run(ticks=40, change=None, ind=None):
    logs = []
    t = tactician(logs)
    t.verdict.ind, t.verdict.hist = dict(ind or IND), [(60, 0, 0, 53.0)]
    tick(t, scene(99, change))
    first = None
    for k in range(100, 100 + ticks):
        tick(t, scene(k, change))
        if first is None and getattr(t, "hopeless", False):
            first = k
    return t, first, logs


print("--- 1. the session moment (17:49:03): six signs, fresh block")
check("1a: switch on, values: fresh at 0.8 of the start men, ratio 0.8, riders out at 50 % phalanx power",
      LC.LOST1B_ON is True and (LC.LOST1B_FRESH, LC.LOST1B_RATIO, LC.LOST1B_PHALANX) == (0.8, 0.8, 0.5))
LC.LOST1B_ON = False
t, first, logs = run()
LC.LOST1B_ON = True
lost = [x for x in logs if x.startswith("LOST1: lost (signs:")]
check("1b: switch off reproduces the session: lost after 20 s by signs (balance 40 falling, routing and gone 60 %, own "
      "general routing, ...), 'CMD5c: battle lost (...): withdraw all'", first == 119 and len(lost) == 1
      and "balance 40 falling" in lost[0] and "routing and gone 60 %" in lost[0] and "own general routing" in lost[0]
      and any(x.startswith("CMD5c: battle lost") for x in logs), (first, lost))
t, first, logs = run()
nl = [x for x in logs if x.startswith("LOST1: not lost (") and "; but fresh" in x]
check("1c: with LOST1b not lost in 40 s", first is None and not getattr(t, "hopeless", False), logs[-3:])
# STR1b 09.12.: stats measure (owner): fresh foot against his foot 0.83 on stats (cost said 0.86), the veto holds
check("1d: logged 'LOST1: not lost (N signs: ...; but fresh A1.2, A1.3, A1.6 (power ...) against his foot E1.4, E1.5, "
      "E1.6 (...), ratio 0.83, needs 0.8)', at most once per 30 s", 1 <= len(nl) <= 2
      and "fresh A1.2, A1.3, A1.6 (power" in nl[0] and "against his foot E1.4, E1.5, E1.6" in nl[0]
      and "ratio 0.83" in nl[0], nl)
v = LC.fresh_veto(t, scene(140))
check("1e: fresh = the three phalanx units only (A1.7 81 of 225, A1.8 74 of 225, A1.5 15 of 59 men are worn; the "
      "general routing)", v is not None and "fresh A1.2, A1.3, A1.6 (" in v, v)
st = scene(141)
fp = sum(t.power(st["by_id"][x]) for x in ("A1.2", "A1.3", "A1.6"))
hf = sum(t.power(st["by_id"][x]) for x in ("E1.4", "E1.5", "E1.6"))
ha = hf + sum(t.power(st["by_id"][x]) for x in ("E1.1", "E1.2", "E1.3"))
check("1f: his riders do not count against the phalanx block: %.0f / %.0f = %.2f (with riders %.2f)" % (
      fp, hf, fp / hf, fp / ha), abs(fp / hf - 0.83) < 0.01 and fp / ha < LC.LOST1B_RATIO, (fp, hf, ha))

print("--- 2. no veto")
swords = {k: {"typ": "Gal_Shortswordsmen"} for k in ("A1.2", "A1.3", "A1.6")}
t, first, logs = run(change=swords)
check("2a: the same men as swordsmen (no phalanx): his riders count, ratio below 0.8: lost after 20 s",
      first == 119, (first, LC.fresh_veto(t, scene(1, swords))))
hurt = {"A1.2": {"men": 120}}   # the pike unit lost a third: not fresh any more
t, first, logs = run(change=hurt)
check("2b: the pike unit at 120 of 180 men is not fresh: hoplites alone 0.49 of his foot: lost after 20 s",
      first == 119, (first, LC.fresh_veto(t, scene(1, hurt))))
i75 = dict(IND, own=dict(IND["own"], fight=20.0, rout=20.0, dead=60.0))
t, first, logs = run(ind=i75)
check("2c: own losses 80 % (the 75 % rule) are lost at once, the veto does not apply", first == 100
      and any(x.startswith("LOST1: lost (losses 80 %") for x in logs), (first, [x for x in logs if "LOST1" in x]))
LC.LOST1B_ON = False
t2, first, logs = run(ticks=5)
LC.LOST1B_ON = True
check("2d: switch off: no veto line", not any("; but fresh" in x for x in logs), logs)


class _H1:
    def level(self, uid):
        return 4 if uid == "A1.2" else 0

    def score(self, uid):
        return 0


t, first, logs = run(ticks=1)
t.h1 = _H1()
v = LC.fresh_veto(t, scene(2))
check("2e: a wavering pike unit (H1 level 4) is not fresh: no veto (hoplites alone too weak)", v is None, v)

def later(k):
    return {"A1.2": {"men": 120}} if k >= 110 else None


logs = []
t = tactician(logs)
t.verdict.ind, t.verdict.hist = dict(IND), [(60, 0, 0, 53.0)]
first = None
for k in range(99, 150):
    tick(t, scene(k, later(k)))
    if first is None and getattr(t, "hopeless", False):
        first = k
check("2g: the veto holds while the block is fresh and ends when the pike unit is worn (tick 110): lost 20 s later "
      "(tick %s), the 20 s count starts again" % first, first == 130, first)
rout = {"A1.2": {"routing": True}}
check("2h: a routing pike unit is not fresh (no veto)", LC.fresh_veto(t, scene(3, rout)) is None)
his_rout = {"E1.4": {"routing": True}, "E1.6": {"routing": True}}
v = LC.fresh_veto(t, scene(4, dict(his_rout, **{"A1.2": {"men": 120}})))
check("2i: his routing units do not count (Triarii and Principes routing: the hoplites alone hold the Hastati)",
      v is not None and "against his foot E1.5 (" in v, v)
try:
    ok = LC.fresh_veto(T.Tactician(DB), {"tick": 1, "units": [{"id": "A1.2", "side": "A"}]}) is None
except Exception as e:  # noqa
    ok = e
check("2f: broken input never raises (None)", ok is True, ok)

H.CMD5A_ON, CB.CMD5C_ON, LC.LOST1_ON, T.H1_ON = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
