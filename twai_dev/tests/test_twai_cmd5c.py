"""test_twai_cmd5c.py - CMD5c (twai_cmdbig.py): large help and lost battle, scenes of Plan_CMD5b.md section 5.
Real Tactician and unit json, the real CMD1 board (twai_command.build) with a hand-set CMD2 goal, the CMD5a book, the
CMD6a leader (twai_cmdline.update after CMD5c, as in twai_command.EXTENSIONS) and the hooks in twai_reserve,
twai_cmdline and twai_cmdassign. The lost scenes drive the real Tactician.hopeless_groups. Line faces +z from (0, 0);
line 1 at x -100, 0, 100: left is x < -40, right x > 40.
Start: python twai_dev\tests\test_twai_cmd5c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_giveup as _GU2_PIN   # noqa: E402  GU2 (13.12.2026) pinned off: this file checks the rules at the 09.12. values;
_GU2_PIN.GU2_CONTACT_ON = _GU2_PIN.GU2_LOSS_ON = False   # GU2 itself: test_twai_w1_1312.py
import os

import twai_cmdassign as CA
import twai_cmdbig as CB
import twai_cmdhelp as H
import twai_cmdline as CL
import twai_command as CMD
import twai_flankrule as FL
import twai_lostcheck as LC
import twai_reserve as RS
import twai_support as SU
import twai_tactics as T
import twai_giveup as _GU_PIN   # noqa: E402
# owner 08.12.: this test was written for the old field values (hold 20 s, field loss_min 30); pinned here, the new ones
# are tested in test_twai_lost1_fix.py
LC.LOST1_HOLD_S = 20
LC.LOST1_OWN_BAL = 100.0   # no own-balance gate and no general veto here
for _k in (("field", "attack"), ("field", "defend")):
    _GU_PIN.PROFILES[_k] = (_GU_PIN.PROFILES[_k][0], 30.0, _GU_PIN.PROFILES[_k][2])

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (H.CMD5A_ON, CA.CMD5B_ON, CB.CMD5C_ON, CL.CMD6A_ON)
H.CMD5A_ON = CA.CMD5B_ON = CB.CMD5C_ON = CL.CMD6A_ON = True
T.H1_ON = False
SAVE_LC, LC.LOST1_ON = LC.LOST1_ON, False   # LOST1 replaces the old lost gate tested here (test_twai_lost1.py)
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


P, HO, RC = "Rom_Principes_Early_Allied", "Gre_Hoplites", "Gre_Royal_Cav"
TYPES = {"A1.1": "Rom_General", "A1.2": P, "A1.3": P, "A1.4": P, "A1.5": P, "A1.6": P, "A1.7": P, "A1.8": P,
         "E1.1": P, "E1.2": P, "E1.3": P, "E1.4": P, "E1.5": P, "E1.6": P, "E1.7": P, "E1.8": RC}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2", "A1.6": "line2",
         "A1.7": "reserve", "A1.8": "reserve"}
BASE = {"A1.1": (0, -200), "A1.2": (-100, 0), "A1.3": (0, 0), "A1.4": (100, 0), "A1.5": (-100, -50),
        "A1.6": (-20, -50), "A1.7": (-35, -40), "A1.8": (-30, -60),
        "E1.1": (-100, 20), "E1.2": (-110, 22)}
GOAL = {"army": "attack", "main": "right", "why": "x",
        "sectors": {"left": "hold", "centre": "pin", "right": "break"},
        "formations": {"line2": "support", "cavalry": "wait", "reserve": "wait", "line1": "attack"}}


def unit(uid, x, z, **kw):
    typ = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if typ in (RC, "Rom_General") else "inf",
         "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 150, "routing": False,
         "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
         "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None, drop=()):
    pos, kw = dict(BASE, **(pos or {})), kw or {}
    us = [unit(k, *v, **kw.get(k, {})) for k, v in pos.items() if k not in drop]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": 1}
    t.roles = dict(ROLES)
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = {k: 150 for k in TYPES}
    t.su1 = SU.Support()
    return t


def tick(t, st, goal=None, cl=True):
    t.tick = st["tick"]
    b = CMD.build(t, st)
    b["goal"] = dict(goal or GOAL)
    b["msgs"] = {"requests": [], "offers": []}
    t.board = b
    H.update(t, st, b)
    CB.update(t, st, b)
    if cl:
        CL.update(t, st, b)
    return b


def ans(b, s):
    return (((b.get("big") or {}).get("sectors") or {}).get(s) or {}).get("answer")


def logc(logs):
    return [x for x in logs if x.startswith("CMD5c")]


FOUR = {"E1.3": (-95, 18), "E1.4": (-105, 25)}                       # left: four enemies on A1.2

# ---- 1. triggers
logs = []
t = tactician(logs)
st = scene(10)
t._cmd6 = {"snap": {"tick": 9, "lines": {"asks": [{"sector": "left"}]}}}
b = tick(t, st, cl=False)
check("1a a CMD6a ask (last snapshot) triggers a decision for left", ans(b, "left") is not None, b.get("big"))
logs = []
t = tactician(logs)
r9 = [ans(tick(t, scene(k, drop=("A1.5",))), "left") for k in range(20, 30)]
r10 = ans(tick(t, scene(30, drop=("A1.5",))), "left")
check("1b ratio under 0.7 with line 1 in contact: no answer for 9 s, an answer at 10 s",
      all(x is None for x in r9) and r10 is not None, (r9, r10, t.board["sectors"]["left"]))

# ---- 2. reserve alone: commit, keep 0 only for that sector, CMD6a reserve focus
logs = []
t = tactician(logs)
t._cmd6 = {"snap": {"tick": 9, "lines": {"asks": [{"sector": "left"}]}}}
b = tick(t, scene(10, drop=("A1.5",)))
check("2a two left enemies on A1.2: 'commit reserve' (reserve A1.7, A1.8 within 40 s), logged",
      ans(b, "left") == "commit reserve" and any(x.startswith("CMD5c: left loses (ratio ") and "reserve committed A1.7, A1.8"
                                                  in x for x in logs), (b.get("big"), logc(logs)))
st = scene(11, {"A1.4": (100, 0), "E1.5": (100, 20)}, drop=("A1.5",))
tick(t, st)
a2, a4 = st["by_id"]["A1.2"], st["by_id"]["A1.4"]
check("2b committed: keep 0 for the fight of A1.2 (left), min_reserve 1 for A1.4 (right)",
      CB.committed(t) and CB.fight_keep(t, st, a2, 1) == 0 and CB.fight_keep(t, st, a4, 1) == 1)
for k in range(12, 24):
    b = tick(t, scene(k, drop=("A1.5",)))
check("2c CMD6a reserve focus moves to left (as a CMD2 'commit left')",
      (b.get("lines") or {}).get("focus", {}).get("reserve") == "left", b.get("lines"))

# ---- 3. reserve plus line 2, line 2 alone, cap 120 m, never out of a breaking main
logs = []
t = tactician(logs)
t._cmd6 = {"snap": {"tick": 9, "lines": {"asks": [{"sector": "left"}]}}}
b = tick(t, scene(10, FOUR, drop=("A1.8",)), cl=False)
check("3a four left enemies, one reserve: 'commit reserve, lend line 2' (A1.7, A1.5, A1.6)",
      ans(b, "left") == "commit reserve, lend line 2", b.get("big"))
logs = []
t = tactician(logs)
t._cmd6 = {"snap": {"tick": 9, "lines": {"asks": [{"sector": "left"}]}}}
b = tick(t, scene(10, dict(FOUR), drop=("A1.7", "A1.8", "E1.4")), cl=False)
check("3b no reserve: 'lend line 2'; line 2 focus left, cap 120 m (60 m for another focus)",
      ans(b, "left") == "lend line 2" and CB.line2(t) == "left" and CB.l2_cap(t, "left", 60.0) == 120.0
      and CB.l2_cap(t, "right", 60.0) == 60.0, b.get("big"))
st = scene(12, {"A1.6": (90, -50), "E1.7": (60, -20)}, drop=("A1.7", "A1.8"))
b = tick(t, st, cl=False)
near = [st["by_id"]["E1.7"]]                                          # an enemy within reach of A1.6 for the eta
l2 = [u for u, _p, _h in CB._offers(t, st, b, "left", near, {})[1]]
l2c = [u for u, _p, _h in CB._offers(t, st, dict(b, goal=dict(GOAL, main="centre")), "left", near, {})[1]]
check("3c line 2 A1.6 in the right (main, break) is never lent; with the main in the centre it is",
      "A1.6" not in l2 and "A1.6" in l2c, (l2, l2c, b["sectors"]["right"]))
st = scene(13, drop=("A1.7", "A1.8"))
b = tick(t, st, cl=False)
v, u = st["by_id"]["A1.6"], st["by_id"]["A1.2"]
check("3d lend line 2: lend_cost of line 2 A1.6 on a left request is 10 s lower",
      CB.loan_cost(t, st, v, u, 30.0)[0] == -10.0, CB.loan_cost(t, st, v, u, 30.0))

# ---- 4. not saveable: refuse in a hold sector; hold in the main, the general's and the block's sector
MANY = {"E1.3": (-95, 18), "E1.4": (-105, 25), "E1.5": (-90, 15), "E1.6": (-115, 18), "E1.7": (-100, 30)}
logs = []
t = tactician(logs)
t._cmd6 = {"snap": {"tick": 9, "lines": {"asks": [{"sector": "left"}]}}}
st = scene(10, MANY, drop=("A1.5", "A1.6", "A1.7", "A1.8"))
b = tick(t, st, cl=False)
cost = CA.lend_cost(t, st, st["by_id"]["A1.3"], st["by_id"]["A1.2"], "SU1")
check("4a seven enemies, nothing free: left (hold) 'refuse', no new loan into left (INF), logged",
      ans(b, "left") == "refuse" and cost == CA.INF and any("CMD5c: left refused (need " in x for x in logs),
      (b.get("big"), cost, logc(logs)))
gm = CB._choose(t, st, dict(b, goal=dict(GOAL, main="left")), "left")[0]
gen = CB._choose(t, scene(10, dict(MANY, **{"A1.1": (-100, -100)}), drop=("A1.5", "A1.6", "A1.7", "A1.8")), tick(
    t, scene(10, dict(MANY, **{"A1.1": (-100, -100)}), drop=("A1.5", "A1.6", "A1.7", "A1.8")), cl=False), "left")[0]
keep_blk, FL.block = FL.block, (lambda tac, st: {"A1.3"})        # the block in the centre, its frontage
st_b = scene(11, dict(MANY, **{"A1.3": (-30, 0)}), drop=("A1.5", "A1.6", "A1.7", "A1.8"))   # reaches into left
blk = CB._choose(t, st_b, tick(t, st_b, cl=False), "left")[0]
FL.block = keep_blk
check("4b 'hold' in the main sector, the general's sector and the phalanx block's sector", (gm, gen, blk) ==
      ("hold", "hold", "hold"), (gm, gen, blk))
check("4c refuse: nobody withdrawn, the battle not hopeless; CMD6b reads board['big'] refuse",
      not getattr(t, "hopeless", False) and not t.withdrawn and b["big"]["lost"] is None
      and b["big"]["sectors"]["left"]["answer"] == "refuse")

# ---- 5. lost: two sectors broken, the gate, line 1 broken, a gap, hold profile, encircled
IND = {"balance": 31.0, "own": {"free": 5.0, "rout": 20.0, "dead": 18.0, "fight": 62.0}}
LOST = {"E1.5": (100, 20)}
ROUT = {"A1.2": {"routing": True}, "A1.5": {"routing": True}, "A1.4": {"routing": True}}


def lost_run(logs, ind, battle=None, last=35):
    t = tactician(logs)
    if battle:
        t.battle = battle
    t.verdict.ind = dict(ind)
    tick(t, scene(10, dict(LOST, **{"A1.6": (100, -50)})), cl=False)
    seen = {}
    for k in range(20, last + 1):
        tick(t, scene(k, dict(LOST, **{"A1.6": (100, -50)}), kw=dict(ROUT, **{"A1.6": {"routing": True}})), cl=False)
        seen[k] = bool(getattr(t, "hopeless", False))
    return t, seen


logs = []
t, seen = lost_run(logs, IND)
t_lost = t
check("5a left and right broken, balance 31, losses 38 %: hopeless after 15 s (not at 34, at 35), logged, asked",
      not seen[34] and seen[35] and any(x.startswith("CMD5c: battle lost (") and "balance 31, losses 38 %" in x
                                         for x in logs) and any("CMD5c" in r for r in t.ask_reasons),
      (seen, logc(logs)))
logs45 = []
t45, seen45 = lost_run(logs45, dict(IND, balance=45.0))
check("5b the same at balance 45: not lost", not any(seen45.values()) and any("not lost: balance 45" in x for x in logs45),
      logc(logs45))
logs = []
t = tactician(logs)
b = tick(t, scene(10), cl=False)
m = t._cmd5c
st = scene(11, kw={"A1.2": {"routing": True}, "A1.3": {"men": 0}})
b = tick(t, st, cl=False)
w1 = CB._lines_broken(t, st, b, m, 11)
st = scene(12, {"E1.3": (0, -40), "E1.8": (50, -40)})
b = tick(t, st, cl=False)
w2 = CB._lines_broken(t, st, b, m, 12)
check("5c line 1 broken (A1.2, A1.3 gone) and enemy foot E1.3 40 m behind line 1 (rider E1.8 does not count)",
      "line 1 broken (A1.2, A1.3 gone)" in (w1 or "") and "E1.3 passed line 1" in (w2 or "")
      and "E1.8" not in (w2 or ""), (w1, w2))
logsh = []
th, seenh = lost_run(logsh, IND, battle={"kind": "settlement", "battle_type": "settlement_unfortified",
                                         "ai": "defender"})
check("5d hold profile (village defence): never hopeless by CMD5c", not any(seenh.values()), logc(logsh))
# encircled: the real hopeless_groups after CMD5c's decision
t.hopeless, t.caps = True, {"withdraw"}
st = scene(40, {"E1.1": (0, 20), "E1.2": (0, -20), "E1.3": (100, 20), "A1.2": (-300, -300), "E1.4": (-300, -300)})
foes = t.foes(st)
gs = t.hopeless_groups(st, foes, set())
names = {g["units"][0]: g["name"] for g in gs}
check("5e hopeless path: A1.3 (front and rear) makes the last stand, A1.4 in melee from the front withdraws",
      names.get("A1.3", "").startswith("Last stand") and names.get("A1.4", "").startswith("Withdraw"), names)
check("5f board['big']['lost'] carries the reason after the decision",
      "left and right broken" in (t_lost.board["big"]["lost"] or ""), t_lost.board.get("big"))

# ---- 6. hysteresis: re-decided every 15 s, kept 30 s
logs = []
t = tactician(logs)
t._cmd6 = {"snap": {"tick": 9, "lines": {"asks": [{"sector": "left"}]}}}
b = tick(t, scene(10), cl=False)
first = ans(b, "left")
hist = {}
for k in range(11, 41):
    t._cmd6 = {"snap": {"tick": k - 1, "lines": {"asks": [{"sector": "left"}]}}}
    b = tick(t, scene(k, MANY, drop=("A1.5", "A1.6", "A1.7", "A1.8")), cl=False)
    hist[k] = ans(b, "left")
check("6a 'commit reserve' at 10 is kept at 25 (decided again, too young) and replaced by 'refuse' at 40",
      first == "commit reserve" and hist[25] == "commit reserve" and hist[39] == "commit reserve" and hist[40] == "refuse",
      (first, hist))

# ---- 7. off, logs, error once
CB.CMD5C_ON = False
logs = []
t = tactician(logs)
t._cmd6 = {"snap": {"tick": 9, "lines": {"asks": [{"sector": "left"}]}}}
st = scene(10)
b = tick(t, st, cl=False)
off = ("big" not in b and "_cmd5c" not in t.__dict__ and not CB.committed(t) and CB.fight_keep(t, st, st["by_id"]["A1.2"], 1)
       == 1 and CB.commit(t) is None and CB.line2(t) is None and CB.l2_cap(t, "left", 60.0) == 60.0
       and CB.loan_cost(t, st, st["by_id"]["A1.6"], st["by_id"]["A1.2"], 30.0) == (0.0, None) and not logc(logs))
t2, seen2 = lost_run([], IND)
CB.CMD5C_ON = True
check("7a switch off: no board key, every hook returns its input, no CMD5c line, never hopeless by CMD5c",
      off and not any(seen2.values()))
logs = []
t, seen = lost_run(logs, IND)
check("7b logs: English, 'CMD5c:' prefix, one battle lost line", all(x.startswith("CMD5c: ") for x in logc(logs))
      and len([x for x in logs if x.startswith("CMD5c: battle lost")]) == 1, logc(logs))
logs = []
t = tactician(logs)
CB.update(t, scene(10), {"tick": 10})
CB.update(t, scene(11), {"tick": 11})
check("7c error: one 'CMD5c error' line, no raise", len([x for x in logs if x.startswith("CMD5c error")]) == 1, logs)

H.CMD5A_ON, CA.CMD5B_ON, CB.CMD5C_ON, CL.CMD6A_ON = SAVE
LC.LOST1_ON = SAVE_LC
print("RESULT: %s (%d of %d checks)" % ("OK" if not fails else "FAILED (%d)" % len(fails), N[0] - len(fails), N[0]))
raise SystemExit(len(fails))
