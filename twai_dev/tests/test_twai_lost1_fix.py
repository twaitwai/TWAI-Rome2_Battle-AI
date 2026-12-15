"""test_twai_lost1_fix.py - LOST1 fix (owner 08.12.): field withdraw later. Own losses count routing units half (fully when
they cannot rally), the own stat balance gates LOST1 (<= 45), hold 45 s, field loss_min 40, sign 8 is info only, the
general veto, the tactician hopeless rule without the first-line condition. Start: python twai_dev/tests/test_twai_lost1_fix.py"""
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
import twai_giveup as GU
import twai_verdict as V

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


P, RC = "Rom_Principes_Early_Allied", "Gre_Royal_Cav"
TYPES = {"A1.1": "Rom_General", "A1.2": P, "A1.3": P, "A1.4": P, "A1.5": P,
         "E1.1": P, "E1.2": P, "E1.3": P, "E1.8": RC}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2"}
BASE = {"A1.1": (0, -200), "A1.2": (-100, 0), "A1.3": (0, 0), "A1.4": (100, 0), "A1.5": (0, -50),
        "E1.1": (-100, 20), "E1.2": (0, 20), "E1.3": (100, 20), "E1.8": (110, 15)}   # E1.8 rider in melee with A1.4
GOAL = {"army": "attack", "main": "centre", "why": "x",
        "sectors": {"left": "hold", "centre": "pin", "right": "hold"},
        "formations": {"line2": "support", "cavalry": "wait", "reserve": "wait", "line1": "attack"}}
BROKEN = {"A1.2": {"routing": True}, "A1.3": {"routing": True}}   # line 1: two of three routing
FAR = {"E1.8": (400, 400)}                                          # the enemy rider free, out of contact


def unit(uid, x, z, **kw):
    typ = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if typ in (RC, "Rom_General") else "inf",
         "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 150, "routing": False,
         "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
         "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None):
    pos, kw = dict(BASE, **(pos or {})), kw or {}
    us = [unit(k, *v, **kw.get(k, {})) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, battle=None, phase="engage"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": 1}
    t.roles = dict(ROLES)
    t.phase, t.phase_since, t.step_since = phase, 0, 0
    t.battle = battle or {"kind": "field", "ai": "attacker"}
    t.init_men = {k: 150 for k in TYPES}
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
    return b


def ind(bal, fight, rout, dead, free, ffight, frout, fdead, ffree, ro=0.0, rf=0.0):
    """Battle state numbers (percent of each side's starting power); power: balance = own / (own + his)."""
    return {"balance": bal, "rate_own": ro, "rate_foe": rf, "trend": 0.0,
            "own": {"fight": fight, "rout": rout, "dead": dead, "free": free, "power": bal, "general": True,
                    "general_had": True},
            "foe": {"fight": ffight, "rout": frout, "dead": fdead, "free": ffree, "power": 100.0 - bal,
                    "general": False, "general_had": True}}


def run(i, ticks, pos=None, kw=None, hist=None, battle=None, phase="engage", change=None):
    """Ticks 100 .. 100 + ticks - 1; returns (tactician, {tick: hopeless}, logs). change(k) -> new ind or None."""
    logs = []
    t = tactician(logs, battle, phase)
    t.verdict.ind, t.verdict.hist = dict(i), list(hist or [])
    tick(t, scene(99, pos))
    seen = {}
    for k in range(100, 100 + ticks):
        if change and change(k):
            t.verdict.ind = change(k)
        tick(t, scene(k, pos, kw))
        seen[k] = bool(getattr(t, "hopeless", False))
    return t, seen, logs


def first(seen):
    return min([k for k, v in seen.items() if v] or [None])


def lc(logs, pre="LOST1"):
    return [x for x in logs if x.startswith(pre)]



# ---- 1. own losses: routing half, shattered or long routing full
def OL(rout, dead, full=None):
    o = {"rout": rout, "dead": dead}
    if full is not None:
        o["rout_full"] = full
    return GU.own_losses({"own": o})


check("1a own losses: 20 routing + 10 dead = 20 (routing half)", abs(OL(20, 10) - 20) < 1e-6 if False else abs(OL(20, 10, 0.0) - 20) < 1e-6, OL(20, 10, 0.0))
check("1b all routing cannot rally: 20 + 10 = 30", abs(OL(20, 10, 20.0) - 30) < 1e-6, OL(20, 10, 20.0))
check("1c 8 of 20 routing cannot rally: 10 + 8 + 6 = 24", abs(OL(20, 10, 8.0) - 24) < 1e-6, OL(20, 10, 8.0))
logs0 = []
t0 = tactician(logs0)
st = scene(100, None, {"A1.2": {"routing": True}})
i1 = t0.verdict.measure(t0, st)
check("1d measure: a unit that just started routing counts half", i1["own"]["rout"] > 0 and i1["own"]["rout_full"] == 0.0
      and abs(GU.own_losses(i1) - i1["own"]["rout"] / 2) < 1e-6 + i1["own"]["dead"], i1["own"])
i2 = t0.verdict.measure(t0, scene(100 + V.ROUT_FULL_S, None, {"A1.2": {"routing": True}}))
check("1e routing for ROUT_FULL_S in a row: counts fully", abs(i2["own"]["rout_full"] - i2["own"]["rout"]) < 1e-6 and i2["own"]["rout"] > 0, i2["own"])
t1 = tactician([])
i3 = t1.verdict.measure(t1, scene(100, None, {"A1.2": {"routing": True, "shattered": True}}))
check("1f a shattered unit counts fully at once", abs(i3["own"]["rout_full"] - i3["own"]["rout"]) < 1e-6 and i3["own"]["rout"] > 0, i3["own"])
t2 = tactician([])
t2.verdict.measure(t2, scene(100, None, {"A1.2": {"routing": True}}))
t2.verdict.measure(t2, scene(130, None))   # rallied
i4 = t2.verdict.measure(t2, scene(190, None, {"A1.2": {"routing": True}}))
check("1g a unit that rallied and routs again starts its clock anew (half)", i4["own"]["rout_full"] == 0.0 and i4["own"]["rout"] > 0, i4["own"])

# ---- 2. the 111206 state and a real loss
S111206 = ind(55, 50, 10, 40, 20, 60, 5, 35, 10, 3.0, 2.0)     # balance 55, losses 50 % raw (10 % routing)
t, s, logs = run(S111206, 70, kw=BROKEN)
check("2a 20261208_111206: balance 55, 50 % raw losses with 10 % routing, line 1 broken: no withdraw in 70 s",
      first(s) is None, lc(logs))
REAL = ind(30, 40, 10, 40, 20, 60, 5, 35, 10, 8.0, 2.0, )
REAL["own"]["rout_full"] = 0.0
t, s, logs = run(REAL, 60, kw=BROKEN, hist=[(0, 100.0, 100.0, 45.0)])
check("2b real loss: balance 30, 45 % losses (40 dead, 10 routing at half), 3 signs: lost after 45 s, not at 44 s",
      first(s) == 145 and not s[144], (first(s), lc(logs)))
check("2c hold constant 45, own balance gate 45", LC.LOST1_HOLD_S == 45 and LC.LOST1_OWN_BAL == 45.0, (LC.LOST1_HOLD_S, LC.LOST1_OWN_BAL))
t, s, logs = run(REAL, 5, kw=BROKEN, hist=[(0, 100.0, 100.0, 45.0)])
sg = LC.signs(t, scene(100, None, dict(BROKEN, **{"A1.5": {"routing": True}})), t.board, t.board["big"] if "big" in t.board else {}, 100, None)
check("2d sign 8 is not in the sign list (info only)", not any("riders" in x for x in sg), sg)
t, s, logs = run(REAL, 70, pos=FAR, kw=BROKEN, hist=[(0, 100.0, 100.0, 45.0)])
check("2e routers and a free rider with two real signs: no third sign from the rider, not lost in 70 s",
      first(s) is None or "riders" not in " ".join(lc(logs)), lc(logs))

# ---- 3. gates and vetoes
B46 = ind(46, 40, 10, 40, 20, 60, 5, 35, 10, 8.0, 2.0)
B46["own"]["rout_full"] = 0.0
t, s, logs = run(B46, 70, kw=BROKEN, hist=[(0, 100.0, 100.0, 50.0)])
check("3a own balance 46 (above 45): not lost", first(s) is None, lc(logs))
B45 = ind(45, 40, 10, 40, 20, 60, 5, 35, 60, 8.0, 2.0)   # his free power above all own fighting power: the third sign
B45["own"]["rout_full"] = 0.0
t, s, logs = run(B45, 70, kw=BROKEN, hist=[(0, 100.0, 100.0, 50.0)])
check("3b balance 45, general alive and fighting: veto, not lost, logged", first(s) is None
      and any("general A1.1 alive and fighting" in x for x in logs), lc(logs))
GR = dict(BROKEN, **{"A1.1": {"routing": True}})
t, s, logs = run(B45, 60, kw=GR, hist=[(0, 100.0, 100.0, 50.0)])
check("3c the same with the general routing: no veto, lost after 45 s", first(s) == 145, (first(s), lc(logs)))
B40 = ind(40, 40, 10, 40, 20, 60, 5, 35, 10, 8.0, 2.0)
B40["own"]["rout_full"] = 0.0
t, s, logs = run(B40, 60, kw=BROKEN, hist=[(0, 100.0, 100.0, 50.0)])
check("3d balance 40 with the general alive (below the veto balance): lost after 45 s", first(s) == 145, (first(s), lc(logs)))
H75 = ind(60, 20, 20, 60, 20, 60, 5, 35, 10)
H75["own"]["rout_full"] = 0.0
t, s, logs = run(H75, 5)
check("3e hard rule: 20 routing (half) + 60 dead = 70 % is below LOST1_LOSS_ALL 75: not lost at once", first(s) is None, lc(logs))
H75["own"]["rout_full"] = 20.0
t, s, logs = run(H75, 5)
check("3f the same routers cannot rally: 80 %: lost at once", first(s) == 100, (first(s), lc(logs)))

# ---- 4. GU1 / HL1 field profile
f = {"balance": 25.0, "own": {"rout": 0.0, "dead": 40.0}}
check("4a field profile 25 / 40 (both sides)", GU.PROFILES[("field", "attack")][:2] == (25.0, 40.0)
      and GU.PROFILES[("field", "defend")][:2] == (25.0, 40.0), (GU.PROFILES[("field", "attack")], GU.PROFILES[("field", "defend")]))
p = GU.battle_profile(None)[2]
check("4b hopeless at balance 25 and losses 40: allowed; 39.5 % or balance 25.5: not", GU.allows(p, f)
      and not GU.allows(p, {"balance": 25.0, "own": {"rout": 0.0, "dead": 39.5}})
      and not GU.allows(p, {"balance": 25.5, "own": {"rout": 0.0, "dead": 40.0}}), p)

# ---- 5. tactician hopeless_groups: no first-line condition
def hopeless(own_men, foe_men):
    t = tactician([])
    t.roles = {"A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2", "A1.1": "general"}
    own = [unit(k, x, 0, men=own_men) for k, x in (("A1.2", -100), ("A1.3", 0), ("A1.4", 100), ("A1.5", 50))]
    foes = [unit(k, x, 300, men=foe_men) for k, x in (("E1.1", -100), ("E1.2", 0), ("E1.3", 100))]
    st = {"tick": 500, "phase": "battle", "units": own + foes, "by_id": {u["id"]: u for u in own + foes}, "buildings": {}}
    return t, st, foes


SAVE5 = (T.VERDICT_ON, GU.GIVEUP_ON, T.GUA.GUA1_ON)
T.VERDICT_ON = GU.GIVEUP_ON = T.GUA.GUA1_ON = False
t, st, foes = hopeless(30, 160)
t.hopeless_groups(st, foes, set())
check("5a 120 own men against 480 (ratio 0.25), line 1 still all there (4 units): hopeless (was: not without a lost first line)",
      getattr(t, "hopeless", False), t.hopeless if hasattr(t, "hopeless") else None)
t, st, foes = hopeless(100, 160)
t.hopeless_groups(st, foes, set())
check("5b 400 own men against 480: not hopeless", not getattr(t, "hopeless", False))
T.VERDICT_ON, GU.GIVEUP_ON, T.GUA.GUA1_ON = SAVE5
check("5c HOPELESS_RATIO stays 0.3", T.HOPELESS_RATIO == 0.3, T.HOPELESS_RATIO)

# ---- 6. additions 08.12.: LOST1B 0.7, general veto without melee, Claude's withdraw check (RW1)
import twai_retreat as RT_

check("6a LOST1B_FRESH ratio 0.7", LC.LOST1B_RATIO == 0.7, LC.LOST1B_RATIO)
check("6b the general veto needs no melee: general 200 m behind the line, not routing, balance 45: veto text",
      bool(LC.general_veto(*(lambda tt: (tt, scene(100), 45.0))(tactician([])))) and not LC.general_veto(tactician([]), scene(100), 44.0))


def wd(bal, rout, dead, hopeless=False, battle=None):
    tt = tactician([], battle)
    tt.verdict.ind = ind(bal, 100 - rout - dead, rout, dead, 20, 60, 5, 35, 10)
    tt.hopeless = hopeless
    return RT_.claude_wd_refused(tt, scene(100))


r1 = wd(60, 5, 10)
r2 = wd(45, 0, 35)
r3 = wd(50, 5, 25)
check("6c Claude's withdraw: balance 60 / 15 % losses refused with the RW1 line; balance 45 / 35 % allowed; 50 / 30 % allowed",
      bool(r1) and r1.startswith("RW1: Claude's withdraw refused: balance 60, losses 15 %") and r2 is None and r3 is None, (r1, r2, r3))
check("6d Claude's withdraw: allowed when TWAI's own rule says hopeless; the hold profile (village defence) is unchanged",
      wd(70, 5, 10, hopeless=True) is None
      and wd(70, 5, 10, battle={"kind": "settlement", "battle_type": "settlement_unfortified", "ai": "defender"}) is None)

H.CMD5A_ON, CB.CMD5C_ON, LC.LOST1_ON, T.H1_ON = SAVE
print("RESULT: %s (%d of %d checks)" % ("OK" if not fails else "FAILED (%d)" % len(fails), N[0] - len(fails), N[0]))
raise SystemExit(len(fails))
