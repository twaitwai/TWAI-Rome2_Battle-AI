"""test_twai_cmd9b.py - CMD9b (twai_cmdchar.py): the chariot leader commits by the sector goal (Plan_CMD9.md
section 6). Positions in metres, the line faces +z from the anchor (0, 0), +x is the right, types from twai_units.json.
Method: the switch scene runs Tactician.step 14 ticks (off, engine alone, on). The rule scenes use a real Tactician
that is not stepped: hand-built CMD1 boards (goal included; sectors set by the board, not by the geometry) are primed
through C9B.update for n ticks, then the hooks run at the next tick, alone or inside Tactician.flank_order.
Start: python twai_dev\\tests\\test_twai_cmd9b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import sys

import twai_cmdchar as C9B
import twai_cmdeleph as C9A
import twai_command as CMD
import twai_tactics as T
import twai_giveup as GU

GU.GIVEUP_ON = False   # as test_twai_el2: no GU1 profiles in these small scenes
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (C9B.CMD9B_ON, C9A.CMD9A_ON, CMD.CMD1_ON, CMD.CMD1B_ON)
C9B.CMD9B_ON = CMD.CMD1_ON = CMD.CMD1B_ON = True   # pinned on (the regression runs it off too), restored at the end
C9A.CMD9A_ON = False   # CMD9b reads the shared commit rule without the elephant leader
fails, N = [], [0]

TYP = {"gen": ("Rom_General", "cav"), "cit": ("GAR_Gre_Armed_Citizens", "inf"), "sw": ("Gal_Shortswordsmen", "inf"),
       "pike": ("Gre_Bronze_Shield_Pike", "inf"), "hast": ("Rom_Hastati", "inf"), "vel": ("Rom_Velites", "ranged"),
       "evo": ("3c_Rom_Evocati_Cohort", "inf"), "ele": ("MERC_Syri_Mercenary_Elephants_Start", "ranged"),
       "ch": ("3c_Cel_Chariots", "cav"), "eq": ("Rom_Equites", "cav"), "lc": ("Gre_Light_Cav", "cav")}


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=100, bearing=None):
    t, kind = TYP[typ]
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": men,
            "routing": False, "moving": False, "visible": True, "ammo": 400 if kind == "ranged" else None,
            "general": uid == "A1.1", "width": 20.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {},
            "vehicles": {}, "caps": {"withdraw", "rout"}}


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.12": "hammer_left",
         "A1.13": "hammer_left", "A1.14": "reserve"}
GEN = unit("A1.1", "gen", 0, -250, 35)
L1 = [unit("A1.2", "cit", -80, 0), unit("A1.3", "cit", 0, 0), unit("A1.4", "cit", 80, 0)]
CH = unit("A1.12", "ch", -160, -30)


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan, t.roles = {"intent": "x", "posture": "attack"}, dict(ROLES)
    t.phase, t.phase_since, t.battle = "engage", 0, {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = {"withdraw", "rout"}, True
    t.hammer_go = {"hammer_left": True}
    t.__dict__["_cmd1"] = {}   # CMD.update creates it; C9B.update is called directly here
    return t


def sec_of(u, where):
    return where.get(u["id"]) or ("left" if u["x"] < -50 else "right" if u["x"] > 50 else "centre")


def board(tick, units, army="attack", task="break right", where=None, riders=(), reqs=(), members=("A1.12",)):
    where = where or {}
    secs = {}
    for s in ("left", "centre", "right"):
        secs[s] = {"own": [u["id"] for u in units if u["side"] == "A" and sec_of(u, where) == s],
                   "enemy": [u["id"] for u in units if u["side"] == "E" and sec_of(u, where) == s],
                   "routing": [], "hidden": [], "ratio": 1.6, "cls": "strong", "cls_stable": "strong", "contact": 1,
                   "lost": 0, "free_riders": [{"id": r, "near": None, "dist": None} for r in riders
                                              if sec_of(next(u for u in units if u["id"] == r), where) == s]}
    l1 = [u for u in units if ROLES.get(u["id"]) == "line1"]
    forms = {"line1": {"members": [u["id"] for u in l1],
                       "units": {u["id"]: {"sector": sec_of(u, where), "contact": True} for u in l1}},
             "chariots": {"members": list(members), "units": {m: {"sector": "left", "contact": False} for m in members}}}
    return {"tick": tick, "band": [-50, 50], "sectors": secs, "formations": forms,
            "goal": {"army": army, "main": "right", "sectors": {"left": "pin", "centre": "pin", "right": "break"},
                     "formations": {"chariots": task}},
            "msgs": {"requests": list(reqs)}}


def prime(t, units, t0, n, **kw):
    """C9B.update on n ticks from t0; the hooks then run at t0 + n (board 1 tick old)."""
    for k in range(n):
        b = board(t0 + k, units, **kw)
        t.board = b
        C9B.update(t, scene(t0 + k, units), b)
    return t.board


def side(t, units, tick, uid="A1.12", s=-1):
    st = scene(tick, units)
    return C9B.side(t, st, st["by_id"][uid], s)


def flank(t, units, tick, s=1, uid="A1.12"):
    st = scene(tick, units)
    fwd, lat = t.axes()
    foes = t.foes(st)
    g = t.flank_order(st, st["by_id"][uid], foes, s, fwd, lat)
    return g, (t.assign.get(uid) or (None,))[0]


# ---------------------------------------------------------------- 1 switch off: the engine as before
print("--- 1 switch off: the engine as before")
POS1 = [GEN] + L1 + [unit("A1.12", "ch", -180, -30), unit("E1.2", "cit", -80, 60), unit("E1.3", "cit", 0, 60),
                     unit("E1.4", "vel", 80, 80), unit("E1.5", "sw", 120, 70)]


def run(on, ident=False, ticks=14):
    C9B.CMD9B_ON = on
    keep = (C9B.side, C9B.pool, C9B.bonus, C9B.update)
    if ident:   # the engine alone: hooks and extension do nothing
        C9B.side, C9B.pool, C9B.bonus = (lambda tac, st, u, s: s), (lambda tac, st, u, p: p), (lambda *a: 0.0)
        C9B.update = lambda tac, st, b: None
    lg = []
    tt = T.Tactician(DB, log=lg.append)
    tt.anchor, tt.face, tt.front_ref = (0.0, 0.0), (0.0, 300.0), None
    tt.plan, tt.roles = {"intent": "x", "posture": "attack"}, dict(ROLES)
    tt.phase, tt.phase_since, tt.battle = "engage", 0, {"kind": "field", "ai": "attacker"}
    tt.gabil.avail, tt.gabil.known = {}, True
    tt.caps, tt.caps_told = {"withdraw", "rout"}, True
    out = []
    for k in range(ticks):
        us = [dict(u, z=u["z"] - (3 * k if u["side"] == "E" else 0)) for u in POS1]
        tt.step(scene(300 + k, us))
        out.append((json.dumps(tt.last_groups, sort_keys=True, default=str), json.dumps(tt.notes, sort_keys=True)))
    C9B.side, C9B.pool, C9B.bonus, C9B.update = keep
    C9B.CMD9B_ON = True
    return tt, out, lg


t_off, out_off, lg_off = run(False)
t_eng, out_eng, lg_eng = run(True, ident=True)
t_on, out_on, lg_on = run(True)
check("1 switch off: 14 Tactician.step ticks give the same groups and notes as the engine alone",
      out_off == out_eng, next((k for k in range(len(out_off)) if out_off[k] != out_eng[k]), None))
attrs = lambda tt: sorted(k for k in vars(tt) if k != "board" and not k.startswith("_cmd"))   # noqa: E731
check("2 off: no cmd9b memory, no board['large'], no CMD9b line; on: board['large']['chariots'], no new attribute, no error",
      "cmd9b" not in (t_off.__dict__.get("_cmd1") or {}) and "large" not in (t_off.board or {}) and
      not any(l.startswith("CMD9b") for l in lg_off) and "chariots" in ((t_on.board or {}).get("large") or {}) and
      attrs(t_on) == attrs(t_off) and not any(l.startswith("CMD9b error") for l in lg_on)
      and any(l.startswith("CMD9b: chariots commit") for l in lg_on),
      (sorted(set(attrs(t_on)) ^ set(attrs(t_off))), (t_on.board or {}).get("large"), [l for l in lg_on if "CMD9" in l][:4]))

# ---------------------------------------------------------------- 2 inactive cases
print("--- 2 inactive: siege, no board, stale board, save the army, held")
U2 = [GEN] + L1 + [CH, unit("E1.4", "pike", 80, 40), unit("E1.5", "sw", 120, 60)]
res = []
for case in ("siege", "none", "stale", "save", "held"):
    t = tactician([])
    if case == "siege":
        t.battle = {"kind": "siege"}
    if case != "none":
        prime(t, U2, 100, 11 if case != "stale" else 8, army="save the army" if case == "save" else "attack",
              task="held (CMD5)" if case == "held" else "break right")
    st = scene(111, U2)
    u, foes = st["by_id"]["A1.12"], t.foes(st)
    res.append((case, C9B.side(t, st, u, -1), [e["id"] for e in C9B.pool(t, st, u, foes)], C9B.bonus(t, st, u, foes[1])))
check("3 siege, no board, a board 4 ticks old, 'save the army', 'held (...)': side, pool and value unchanged",
      all(r[1:] == (-1, ["E1.4", "E1.5"], 0.0) for r in res), res)

# ---------------------------------------------------------------- 3 side
print("--- 3 hammer side follows the commit sector")
U3 = [GEN] + L1 + [CH, unit("E1.5", "sw", 120, 60), unit("E1.2", "sw", -80, 40)]
L3 = []
t = tactician(L3)
prime(t, U3, 100, 5)
s_early = side(t, U3, 105)
prime(t, U3, 105, 6)
s_on = side(t, U3, 111)
check("4 hammer_left chariot, break right: side -1 before 10 s (%s), +1 after (%s), log 'to the right (break right, "
      "light E1.5 there)'" % (s_early, s_on), s_early == -1 and s_on == 1
      and "CMD9b: A1.12 to the right (break right, light E1.5 there)" in L3, L3[-3:])
prime(t, U3, 111, 14, task="break left")          # left from 111: candidate, the used right is kept 20 s
s_kept = side(t, U3, 125)
prime(t, U3, 125, 6, task="break left")
s_back = side(t, U3, 131)
check("5 the commit sector turns left: right kept to 20 s (side %s at 125), then left (side %s at 131)"
      % (s_kept, s_back), s_kept == 1 and s_back == -1, (s_kept, s_back))
U3c = U3 + [unit("E1.7", "sw", -160, 0)]           # 30 m from the chariot
t = tactician([])
prime(t, U3c, 100, 11)
check("6 an enemy within 35 m: no flip (side %s)" % side(t, U3c, 111), side(t, U3c, 111) == -1)
U3d = U3 + [unit("E1.8", "lc", 180, 0)]            # free enemy rider at the right wait point (160, -30)
L3d = []
t = tactician(L3d)
prime(t, U3d, 100, 11, riders=("E1.8",))
s3d = side(t, U3d, 111)
check("7 unanswered free rider E1.8 at the right wait point: no flip, log (side %s)" % s3d,
      s3d == -1 and "CMD9b: A1.12 stays left (free rider E1.8 at the right wait point)" in L3d, L3d[-2:])
t = tactician([])
prime(t, U3, 100, 11)
t.assign["A1.12"] = ("E1.2", 100)                  # E1.2 in the left sector, 106 m away
s3e = side(t, U3, 111)
check("8 flip right drops the assign on E1.2 (left sector) (%s)" % (t.assign.get("A1.12"),),
      s3e == 1 and "A1.12" not in t.assign, t.assign.get("A1.12"))

# ---------------------------------------------------------------- 4 pool
print("--- 4 pool")
U4 = [GEN] + L1 + [CH, unit("E1.4", "pike", 80, 30), unit("E1.6", "ele", 0, 30), unit("E1.8", "lc", 150, 80),
                   unit("E1.5", "sw", 120, 60)]
t = tactician([])
prime(t, U4, 100, 11, riders=("E1.8",))
st4 = scene(111, U4)
p4 = [e["id"] for e in C9B.pool(t, st4, st4["by_id"]["A1.12"], t.foes(st4))]
check("9 enemy pikes E1.4 and elephants E1.6 leave the pool (%s)" % p4, "E1.4" not in p4 and "E1.6" not in p4
      and "E1.5" in p4, p4)
check("10 the free enemy rider E1.8 leaves the pool (%s)" % p4, "E1.8" not in p4, p4)
U4c = [GEN] + L1 + [CH, unit("E1.4", "pike", 80, 30)]   # bound by A1.4, the only target
L4c = []
t = tactician(L4c)
prime(t, U4c, 100, 11)
g4c, a4c = flank(t, U4c, 111)
C9B.CMD9B_ON = False
t_ = tactician([])
g4o, a4o = flank(t_, U4c, 111)
C9B.CMD9B_ON = True
check("11 only pikes: the hammer waits at the own spears (off: target %s)" % a4o,
      g4c["task"] == "move" and "waits at" in t.notes.get("A1.12", "") and a4c is None and a4o == "E1.4", (g4c, a4o))

# ---------------------------------------------------------------- 5 value
print("--- 5 value")
U5 = [GEN] + L1 + [unit("A1.12", "ch", 100, -60), unit("E1.5", "evo", 140, 25), unit("E1.6", "sw", 110, 25),
                   unit("A1.5", "cit", 140, 0), unit("A1.6", "cit", 110, 0)]   # both bound
W5 = {"E1.5": "centre", "A1.5": "centre"}
t = tactician([])
prime(t, U5, 100, 11, where=W5)
g5, a5 = flank(t, U5, 111)
C9B.CMD9B_ON = False
t_ = tactician([])
g5o, a5o = flank(t_, U5, 111)
C9B.CMD9B_ON = True
check("12 light E1.6 in the commit sector beats the heavier E1.5 30 m more to the side (on %s, off %s)" % (a5, a5o),
      a5 == "E1.6" and a5o == "E1.5", (a5, a5o))
U5b = [GEN] + L1 + [CH, unit("E1.5", "evo", -20, 60), unit("E1.6", "hast", 0, 200), unit("E1.7", "vel", 20, 200)]
t = tactician([])
prime(t, U5b, 100, 11, task="wait", reqs=[{"unit": "A1.3", "enemies": ["E1.5"], "harm_s": 8, "answered": False}])
st5 = scene(111, U5b)
u5 = st5["by_id"]["A1.12"]
b5 = [C9B.bonus(t, st5, u5, st5["by_id"][e]) for e in ("E1.5", "E1.6", "E1.7")]
check("13 no commit sector (wait), enemy of an open request (harm 8 s), heavy: +35 (%s)" % b5[0], b5[0] == 35.0, b5)
check("14 free Hastati (spears, v_large 17): no malus since the owner answer 25.11. (large.3), as Velites (%s, %s)"
      % (b5[1], b5[2]), b5[1] == 25.0 and b5[2] == 25.0, b5)

# ---------------------------------------------------------------- 6 not led
print("--- 6 shock cavalry hammer and a reserve chariot")
U6 = [GEN] + L1 + [unit("A1.13", "eq", -160, -30), unit("A1.14", "ch", 0, -130), unit("E1.4", "pike", 80, 30),
                   unit("E1.5", "sw", 120, 60)]
t = tactician([])
prime(t, U6, 100, 11, members=("A1.14",))
st6 = scene(111, U6)
r6 = []
for uid in ("A1.13", "A1.14"):
    u = st6["by_id"][uid]
    r6.append((C9B.side(t, st6, u, -1), [e["id"] for e in C9B.pool(t, st6, u, t.foes(st6))],
               C9B.bonus(t, st6, u, st6["by_id"]["E1.5"])))
check("15 shock cavalry hammer A1.13: side, pool and value unchanged (%s)" % (r6[0],),
      r6[0] == (-1, ["E1.4", "E1.5"], 0.0), r6)
check("16 reserve chariot A1.14 (role reserve): side, pool and value unchanged (%s)" % (r6[1],),
      r6[1] == (-1, ["E1.4", "E1.5"], 0.0), r6)

# ---------------------------------------------------------------- 7 FL1c free light foot
print("--- 7 FL1c straight charge on free light foot")
U7 = [GEN] + L1 + [unit("A1.12", "ch", 100, -60), unit("E1.7", "vel", 150, 60)]
t = tactician([])
prime(t, U7, 100, 11)
g7, a7 = flank(t, U7, 111)
C9B.CMD9B_ON = False
t_ = tactician([])
g7o, a7o = flank(t_, U7, 111)
C9B.CMD9B_ON = True
check("17 free light foot E1.7: the same straight charge on and off (%s %s)" % (g7.get("task"), g7.get("target")),
      g7 == g7o and g7.get("task") == "attack" and g7.get("target") == "E1.7", (g7, g7o))

# ---------------------------------------------------------------- 8 log, error, board
print("--- 8 log, error line, board")
L8 = []
t = tactician(L8)
b8 = prime(t, U3, 100, 11)
side(t, U3, 111)
b8 = prime(t, U3, 111, 1)
ch8 = (b8.get("large") or {}).get("chariots") or {}
st8 = scene(112, U3)
C9B.bonus(t, st8, st8["by_id"]["A1.12"], {"id": "E1.x"})
C9B.bonus(t, st8, st8["by_id"]["A1.12"], {"id": "E1.y"})
check("18 board['large']['chariots'] {sector right, since, units A1.12 side +1}, 'CMD9b: chariots commit right', one "
      "'CMD9b error' line", ch8.get("sector") == "right" and set(ch8) == {"sector", "since", "units"}
      and (ch8.get("units") or {}).get("A1.12", {}).get("side") == 1
      and any(l.startswith("CMD9b: chariots commit right (break, strong") for l in L8)
      and sum(1 for l in L8 if l.startswith("CMD9b error")) == 1, (ch8, L8[-4:]))

C9B.CMD9B_ON, C9A.CMD9A_ON, CMD.CMD1_ON, CMD.CMD1B_ON = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
