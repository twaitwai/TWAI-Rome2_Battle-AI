"""test_twai_cmd9a.py - CMD9a (twai_cmdeleph.py): the elephant leader commits by the sector goal (Plan_CMD9.md
section 6). Positions in metres, the line faces +z from the anchor (0, 0), +x is the right, types from twai_units.json.
Method: the switch scene runs Tactician.step 14 ticks (off, engine alone, on). The rule scenes use a real Tactician
that is not stepped: hand-built CMD1 boards (goal included, so no fragile real CMD2 hysteresis) are primed through
CM9.update for n ticks, then the EL2 functions (twai_elshock.pick / one) run at the next tick with the hooks inside.
EL3 is off in the rule scenes (no backup rule, as test_twai_el2); the EL3 and EL4 tests run as they are (scene 9).
Start: python twai_dev\\tests\\test_twai_cmd9a.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import subprocess
import sys

import twai_cmdeleph as CM9
import twai_combatstate as CS
import twai_command as CMD
import twai_elescort as E3
import twai_elshock as ES
import twai_tactics as T
import twai_giveup as GU

GU.GIVEUP_ON = False   # as test_twai_el2: no GU1 profiles in these small scenes
HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (CM9.CMD9A_ON, CMD.CMD1_ON, CMD.CMD1B_ON, E3.EL3_ON)
CM9.CMD9A_ON = CMD.CMD1_ON = CMD.CMD1B_ON = True   # pinned on (the regression runs it off too), restored at the end
fails, N = [], [0]

ELE = "MERC_Syri_Mercenary_Elephants_Start"
TYP = {"gen": ("Rom_General", "cav"), "pike": ("Gre_Bronze_Shield_Pike", "inf"), "hast": ("Rom_Hastati", "inf"),
       "cit": ("GAR_Gre_Armed_Citizens", "inf"), "ele": (ELE, "ranged"), "vel": ("Rom_Velites", "ranged"),
       "sw": ("Gal_Shortswordsmen", "inf")}
REACH = 25.0 * 1.4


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
            "general": uid == "A1.1", "width": 20.0, "hidden": False, "under_fire": False,
            "range": 180.0 if typ == "ele" else None, "idle": False, "ctl": True, "spear": False}


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {},
            "vehicles": {}, "caps": {"withdraw", "rout"}}


class FakeH1(CS.CombatState):
    """H1 with a fixed level and break score for the elephant A1.9."""
    def __init__(self, lvl, sc):
        CS.CombatState.__init__(self)
        self.f = (lvl, sc)

    def level(self, uid):
        return self.f[0] if uid == "A1.9" else None

    def score(self, uid):
        return self.f[1] if uid == "A1.9" else None


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2", "A1.8": "line1",
         "A1.9": "hammer_right"}
GEN = unit("A1.1", "gen", 0, -250, 35)
L1 = [unit("A1.2", "cit", -80, 0), unit("A1.3", "cit", 0, 0), unit("A1.4", "cit", 80, 0)]
FAR = [unit("A1.8", "cit", -300, 40, 90), unit("E1.9", "cit", -300, 60, 150)]   # fight_on, out of the elephant's reach


def tactician(logs, h1=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan, t.roles = {"intent": "x", "posture": "attack"}, dict(ROLES)
    t.phase, t.phase_since, t.battle = "engage", 0, {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = {"withdraw", "rout"}, True
    t.h1 = h1
    t.__dict__["_cmd1"] = {}   # CMD.update creates it; CM9.update is called directly here
    return t


def sec_of(u):
    return "left" if u["x"] < -50 else "right" if u["x"] > 50 else "centre"


def board(tick, units, army="attack", main="right", task="break right", tasks=None, cls=None, contact=None,
          l1c=None, reqs=()):
    cls, contact, l1c = cls or {}, contact or {}, l1c or {}
    secs = {}
    for s in ("left", "centre", "right"):
        secs[s] = {"own": [u["id"] for u in units if u["side"] == "A" and sec_of(u) == s],
                   "enemy": [u["id"] for u in units if u["side"] == "E" and sec_of(u) == s],
                   "routing": [], "hidden": [], "ratio": 0.5 if cls.get(s) == "weak" else 1.6,
                   "cls": cls.get(s, "strong"), "cls_stable": cls.get(s, "strong"), "contact": contact.get(s, 0),
                   "lost": 0, "free_riders": []}
    l1 = [u for u in units if ROLES.get(u["id"]) == "line1"]
    forms = {"line1": {"members": [u["id"] for u in l1],
                       "units": {u["id"]: {"sector": sec_of(u), "contact": bool(l1c.get(sec_of(u)))} for u in l1}},
             "elephants": {"members": ["A1.9"], "units": {"A1.9": {"sector": "centre", "contact": False}}}}
    return {"tick": tick, "band": [-50, 50], "sectors": secs, "formations": forms,
            "goal": {"army": army, "main": main, "sectors": tasks or {"left": "pin", "centre": "pin", "right": "break"},
                     "formations": {"elephants": task}},
            "msgs": {"requests": list(reqs)}}


def prime(t, units, t0, n, **kw):
    """CM9.update on n ticks from t0; the hooks then run at t0 + n (board 1 tick old)."""
    for k in range(n):
        b = board(t0 + k, units, **kw)
        t.board = b
        CM9.update(t, scene(t0 + k, units), b)
    return t.board


def one(t, units, tick):
    st = scene(tick, units)
    own, foes = t.own(st), t.foes(st)
    u = st["by_id"]["A1.9"]
    fight_on = any(not __import__("twai_elephant").is_elephant(t, a) and any(ES._d(a, e) < REACH for e in foes)
                   for a in own)
    return ES.one(t.eleph, t, st, u, foes, own, REACH, fight_on, set())


def pick(t, units, tick):
    st = scene(tick, units)
    u = st["by_id"]["A1.9"]
    return ES.pick(t, st, u, t.foes(st), t.own(st), t.eleph._r("A1.9", tick), REACH)


def tgt(gl):
    return [(g.get("name"), g.get("target")) for g in (gl or [])]


# ---------------------------------------------------------------- 1 switch off: the engine as before
print("--- 1 switch off: the engine as before")
POS1 = [GEN, unit("A1.2", "cit", -80, 0), unit("A1.3", "cit", 0, 0), unit("A1.4", "cit", 80, 0),
        unit("A1.9", "ele", 60, -40, 13), unit("E1.2", "cit", -80, 160), unit("E1.3", "cit", 0, 150),
        unit("E1.4", "vel", 80, 120), unit("E1.5", "sw", 100, 170)]


def run(on, ident=False, ticks=14):
    CM9.CMD9A_ON = on
    keep = (CM9.veto, CM9.bonus, CM9.gate, CM9.exit_away, CM9.update)
    if ident:   # the engine alone: hooks and extension do nothing
        CM9.veto, CM9.bonus, CM9.gate = (lambda *a: False), (lambda *a: 0.0), (lambda *a: None)
        CM9.exit_away, CM9.update = (lambda tac, st, u, t, foes, own, p: p), (lambda tac, st, b: None)
    lg = []
    tt = T.Tactician(DB, log=lg.append)
    tt.anchor, tt.face, tt.front_ref = (0.0, 0.0), (0.0, 300.0), None
    tt.plan, tt.roles = {"intent": "x", "posture": "attack"}, dict(ROLES)
    tt.phase, tt.phase_since, tt.battle = "engage", 0, {"kind": "field", "ai": "attacker"}
    tt.gabil.avail, tt.gabil.known = {}, True
    tt.caps, tt.caps_told = {"withdraw", "rout"}, True
    out = []
    for k in range(ticks):
        us = [dict(u, z=u["z"] - (8 * k if u["side"] == "E" else 0)) for u in POS1]
        tt.step(scene(300 + k, us))
        out.append((json.dumps(tt.last_groups, sort_keys=True, default=str), json.dumps(tt.notes, sort_keys=True)))
    CM9.veto, CM9.bonus, CM9.gate, CM9.exit_away, CM9.update = keep
    CM9.CMD9A_ON = True
    return tt, out, lg


t_off, out_off, lg_off = run(False)
t_eng, out_eng, lg_eng = run(True, ident=True)
t_on, out_on, lg_on = run(True)
check("1 switch off: 14 Tactician.step ticks give the same groups and notes as the engine alone",
      out_off == out_eng, next((k for k in range(len(out_off)) if out_off[k] != out_eng[k]), None))
attrs = lambda tt: sorted(k for k in vars(tt) if k != "board" and not k.startswith(("_cmd", "_el5")))   # noqa: E731  EL6: the target (by gang strength) decides whether EL5 runs
check("2 off: no cmd9a memory, no board['large'], no CMD9a line; on: board['large']['elephants'], no new attribute, no error",
      "cmd9a" not in (t_off.__dict__.get("_cmd1") or {}) and "large" not in (t_off.board or {}) and
      not any(l.startswith("CMD9a") for l in lg_off) and "elephants" in ((t_on.board or {}).get("large") or {}) and
      attrs(t_on) == attrs(t_off) and not any(l.startswith("CMD9a error") for l in lg_on)
      and any(l.startswith("CMD9a: elephants commit") for l in lg_on),
      (sorted(set(attrs(t_on)) ^ set(attrs(t_off))), (t_on.board or {}).get("large"), [l for l in lg_on if "CMD9" in l][:4]))

# ---------------------------------------------------------------- 2 inactive cases
print("--- 2 inactive: siege, no board, stale board, save the army, held")
U2 = [GEN] + L1 + [unit("A1.9", "ele", 60, -40, 13), unit("E1.4", "sw", 80, 60)] + FAR
res = []
for case in ("siege", "none", "stale", "save", "held"):
    t = tactician([])
    if case == "siege":
        t.battle = {"kind": "siege"}
    if case != "none":
        prime(t, U2, 100, 11 if case != "stale" else 8, army="save the army" if case == "save" else "attack",
              task="held (CMD5)" if case == "held" else "break right")
    st = scene(111, U2)
    u, e = st["by_id"]["A1.9"], st["by_id"]["E1.4"]
    res.append((case, CM9.veto(t, st, u, e, []), CM9.bonus(t, st, u, e), CM9.gate(t, st, u, None, True, t.own(st), {}),
                CM9.exit_away(t, st, u, e, t.foes(st), t.own(st), (1.0, 2.0))))
check("3 siege, no board, a board 4 ticks old, 'save the army', 'held (...)': veto False, bonus 0, gate None, exit p",
      all(r[1:] == (False, 0.0, None, (1.0, 2.0)) for r in res), res)

# ---------------------------------------------------------------- 3 the commit sector
print("--- 3 commit sector")
U3 = [GEN, unit("A1.2", "cit", -80, 0), unit("A1.3", "cit", 0, 30), unit("A1.4", "cit", 120, 95),
      unit("A1.9", "ele", 0, -40, 13), unit("E1.3", "cit", 0, 60), unit("E1.4", "cit", 120, 120)] + FAR
t = tactician([])
prime(t, U3, 100, 11, contact={"right": 1, "centre": 1}, l1c={"right": True, "centre": True})
p3 = pick(t, U3, 111)
check("4 break right: the bound right enemy E1.4 (200 m) beats the bound centre enemy E1.3 100 m nearer (%s)"
      % (p3[0] and p3[0]["id"]), p3[0] is not None and p3[0]["id"] == "E1.4", p3)
U3b = [GEN] + L1 + [unit("A1.9", "ele", 0, -40, 13), unit("E1.2", "cit", -80, 20), unit("E1.3", "cit", 0, 60)]
b3 = board(111, U3b, army="hold", task="hold", tasks={"left": "hold", "centre": "hold", "right": "hold"},
           cls={"left": "weak"}, contact={"left": 1}, l1c={"left": True})
c3 = CM9.commit(t, scene(111, U3b), b3, "elephants")
U3c = [GEN] + L1 + [unit("A1.9", "ele", 0, -40, 13), unit("E1.4", "pike", 80, 60), unit("E1.3", "cit", 0, 60)]
c3c = CM9.commit(t, scene(111, U3c), board(111, U3c), "elephants")
check("5 hold with a weak left sector in contact: commit left (%s)" % (c3,), c3 is not None and c3[0] == "left", c3)
check("6 break right with only pikes there: commit centre (%s)" % (c3c,), c3c is not None and c3c[0] == "centre", c3c)

# ---------------------------------------------------------------- 4 timing
print("--- 4 timing: fresh charges into a bound enemy line")
E3.EL3_ON = False
U4 = [GEN, unit("A1.2", "cit", -80, 0), unit("A1.3", "cit", 0, 0), unit("A1.4", "cit", 80, 22),
      unit("A1.9", "ele", 60, -60, 13), unit("E1.4", "cit", 80, 60)] + FAR     # A1.4 38 m from E1.4: soon, no contact
L4 = []
t = tactician(L4)
prime(t, U4, 100, 11)
g4 = one(t, U4, 111)
check("7 fight on, commit sector right without line 1 contact: waits behind A1.4, log (%s)" % tgt(g4),
      len(g4 or []) == 1 and g4[0]["name"] == "Elephant EL2 CMD9 waits behind A1.4" and g4[0]["task"] in ("move", "halt")
      and any(l == "CMD9a: A1.9 waits behind A1.4 (right no contact)" for l in L4), (g4, L4[-3:]))
U4b = [GEN, unit("A1.2", "cit", -80, 0), unit("A1.3", "cit", 0, 0), unit("A1.4", "cit", 80, 40),
       unit("A1.9", "ele", 60, -60, 13), unit("E1.4", "cit", 80, 60)] + FAR    # A1.4 touches E1.4
t = tactician([])
prime(t, U4b, 100, 11, contact={"right": 1}, l1c={"right": True})
g4b = one(t, U4b, 111)
check("8 right in contact, E1.4 bound: charges E1.4 (%s)" % tgt(g4b),
      tgt(g4b)[:1] == [("Elephant EL2 A1.9", "E1.4")], g4b)
U4c = [GEN] + L1 + [unit("A1.9", "ele", 60, -20, 13), unit("E1.4", "cit", 60, 50)]    # 70 m, no fight yet
t = tactician([])
prime(t, U4c, 100, 11)
g4c = one(t, U4c, 111)
CM9.CMD9A_ON = False
t_ = tactician([])
g4c_off = one(t_, U4c, 111)
CM9.CMD9A_ON = True
check("9 before contact, free E1.4 within 80 m: keeps its plan place [] (off: charges %s)" % tgt(g4c_off),
      g4c == [] and tgt(g4c_off)[:1] == [("Elephant EL2 A1.9", "E1.4")], (g4c, g4c_off))
U4d = [GEN] + L1 + [unit("A1.9", "ele", 60, -40, 13), unit("E1.4", "cit", 80, 120)] + FAR   # free, 161 m
t = tactician([])
prime(t, U4d, 100, 46)
g4d = one(t, U4d, 146)
U4f = [GEN] + L1 + [unit("A1.9", "ele", 60, -40, 13), unit("E1.4", "cit", 140, 140)] + FAR   # no EL3 backup
E3.EL3_ON = True
t3 = tactician([])
prime(t3, U4f, 100, 46)
g4f = one(t3, U4f, 146)                   # EL3 refuses the charge (no backup): no charge started
prime(t3, U4f, 146, 1)
x4 = CM9._snap(t3, scene(147, U4f))
gs4 = CM9.gate_state(x4[0], x4[1], "A1.9", 147) if x4 else None
E3.EL3_ON = False
check("10 fight on 45 s without contact or charge: the gate opens, charges free E1.4 (%s); EL3 refuses one (%s): "
      "still open next tick (%s)" % (tgt(g4d), tgt(g4f)[:1], gs4),
      tgt(g4d)[:1] == [("Elephant EL2 A1.9", "E1.4")] and not any(n == "Elephant EL2 A1.9" for n, _ in tgt(g4f))
      and str(gs4).startswith("open"), (g4d, g4f, gs4))
t = tactician([])
prime(t, U4d, 100, 11, army="break the stand-off")
g4e = one(t, U4d, 111)
check("11 goal 'break the stand-off': the gate is open at once, charges free E1.4 (%s)" % tgt(g4e),
      tgt(g4e)[:1] == [("Elephant EL2 A1.9", "E1.4")], g4e)

# ---------------------------------------------------------------- 5 free skirmishers
print("--- 5 free skirmishers")
U5 = [GEN] + L1 + [unit("A1.9", "ele", 60, -40, 13), unit("E1.12", "vel", 60, 40), unit("E1.4", "sw", 100, 120)] + FAR
L5 = []
t = tactician(L5)
prime(t, U5, 100, 11, army="break the stand-off")
p5 = pick(t, U5, 111)
check("12 free javelin foot E1.12 nearest: skipped, E1.4 taken, log 'skips E1.12 (free skirmishers)' (%s)"
      % (p5[0] and p5[0]["id"]), p5[0] is not None and p5[0]["id"] == "E1.4"
      and "CMD9a: A1.9 skips E1.12 (free skirmishers)" in L5, (p5, L5[-3:]))
U5b = U5 + [unit("A1.5", "cit", 60, 60)]   # A1.5 touches E1.12
t = tactician([])
prime(t, U5b, 100, 11, army="break the stand-off")
p5b = pick(t, U5b, 111)
check("13 bound javelin foot (A1.5 fights it): taken (%s)" % (p5b[0] and p5b[0]["id"]),
      p5b[0] is not None and p5b[0]["id"] == "E1.12", p5b)

# ---------------------------------------------------------------- 6 pikes from the front
print("--- 6 pikes from the front")
U6 = [GEN] + L1 + [unit("A1.9", "ele", 80, -40, 13), unit("E1.4", "pike", 80, 30), unit("A1.6", "cit", 80, 55)] + FAR
t = tactician([])
t.__dict__["_cmd5"] = {"loans": {"A1.3": {"threat": "E1.4", "to": "A1.6"}}}
prime(t, U6, 100, 11, army="break the stand-off", reqs=[{"unit": "A1.6", "enemies": ["E1.4"], "harm_s": 5,
                                                        "answered": False}])
p6 = pick(t, U6, 111)
check("14 pikes facing it in the commit sector, request and loan threat: never taken (%s)" % (p6[0] and p6[0]["id"]),
      p6[0] is None, p6)

# ---------------------------------------------------------------- 7 worn (rampage proxy)
print("--- 7 worn elephant near own units")
U7 = [GEN] + L1 + [unit("A1.9", "ele", 60, -40, 13), unit("E1.3", "cit", 30, 60), unit("A1.5", "cit", 10, 60),
                   unit("A1.6", "cit", 50, 70), unit("E1.4", "sw", 160, 90)] + FAR
L7 = []
t = tactician(L7, FakeH1(2, 55))
prime(t, U7, 100, 11, army="break the stand-off")
p7 = pick(t, U7, 111)
check("15 worn (break 55), own A1.5 and A1.6 within 40 m of E1.3: skipped, E1.4 taken, log (%s)"
      % (p7[0] and p7[0]["id"]), p7[0] is not None and p7[0]["id"] == "E1.4"
      and "CMD9a: A1.9 worn: skips E1.3 (own A1.5, A1.6 within 40 m)" in L7, (p7, L7[-3:]))
U7b = [GEN, unit("A1.9", "ele", 0, 0, 13), unit("E1.3", "cit", 0, 25), unit("A1.5", "cit", 0, -45),
       unit("A1.6", "cit", 30, -40)] + FAR
t = tactician([])
prime(t, U7b, 100, 11, army="break the stand-off")
st7 = scene(111, U7b)
u7, e7 = st7["by_id"]["A1.9"], st7["by_id"]["E1.3"]
p_e1 = t.eleph.exit_point(t, u7, e7, t.foes(st7))
p_c9 = CM9.exit_away(t, st7, u7, e7, t.foes(st7), t.own(st7), p_e1)
alone = [u for u in U7b if u["id"] not in ("A1.5", "A1.6")]
st7a = scene(111, alone)
p_al = CM9.exit_away(t, st7a, st7a["by_id"]["A1.9"], st7a["by_id"]["E1.3"], t.foes(st7a), t.own(st7a), p_e1)
dmin = lambda p: min(ES._d({"x": p[0], "z": p[1]}, a) for a in U7b if a["id"] in ("A1.5", "A1.6"))   # noqa: E731
check("16 exit: E1 goes out through own A1.5 (%.0f m), CMD9a away from own units (%.0f m); alone: E1's point"
      % (dmin(p_e1), dmin(p_c9)), dmin(p_c9) > dmin(p_e1) + 20 and abs(p_al[0] - p_e1[0]) < 1e-6
      and abs(p_al[1] - p_e1[1]) < 1e-6, (p_e1, p_c9, p_al))
U7c = [GEN] + L1 + [unit("A1.9", "ele", 100, -40, 13), unit("E1.4", "cit", 100, 400)] + FAR
t = tactician([], FakeH1(2, 55))
prime(t, U7c, 100, 11)
g7c = one(t, U7c, 111)
far = g7c and g7c[0].get("to") and min(ES._d({"x": g7c[0]["to"][0], "z": g7c[0]["to"][1]}, a)
                                       for a in U7c if a["side"] == "A" and a["id"] != "A1.9")
check("17 worn, fight on, no target: parks 60 m from every own unit behind the right end, walk (%s, %s m)"
      % (g7c and g7c[0].get("to"), far and round(far)),
      len(g7c or []) == 1 and g7c[0]["name"] == "Elephant EL2 CMD9 parks A1.9" and g7c[0]["run"] is False
      and far >= 60.0 and g7c[0]["to"][0] > 80.0 and g7c[0]["to"][1] < 0.0, g7c)

# ---------------------------------------------------------------- 8 request and loan threats
print("--- 8 request and loan threats")
U8 = [GEN] + L1 + [unit("A1.9", "ele", 60, -40, 13), unit("E1.4", "sw", -80, 30), unit("E1.5", "sw", -60, 30)] + FAR
t = tactician([])
t.__dict__["_cmd5"] = {"loans": {"A1.3": {"threat": "E1.5", "to": "A1.2"}}}
prime(t, U8, 100, 11, reqs=[{"unit": "A1.2", "enemies": ["E1.4"], "harm_s": 8, "answered": False}])
st8 = scene(111, U8)
b8 = (CM9.bonus(t, st8, st8["by_id"]["A1.9"], st8["by_id"]["E1.4"]),
      CM9.bonus(t, st8, st8["by_id"]["A1.9"], st8["by_id"]["E1.5"]))
check("18 enemy of an open request (harm 8 s, A1.2 within 150 m): +6 (%s)" % (b8[0],), b8[0] == 6.0, b8)
check("19 threat of a live CMD5 loan: +4 (%s)" % (b8[1],), b8[1] == 4.0, b8)

# ---------------------------------------------------------------- 9 log, error, board; EL3 and EL4 unchanged
print("--- 9 log, error line, board; EL3 and EL4")
L9 = []
t = tactician(L9)
b9 = prime(t, U3, 100, 11, contact={"right": 1}, l1c={"right": True})
el9 = (b9.get("large") or {}).get("elephants") or {}
st9 = scene(111, U3)
CM9.veto(t, st9, st9["by_id"]["A1.9"], {"id": "E1.x"}, [])
CM9.veto(t, st9, st9["by_id"]["A1.9"], {"id": "E1.y"}, [])
check("20 board['large']['elephants'] {sector right, since, why, units}, 'CMD9a: elephants commit right (break, ...)',"
      " one 'CMD9a error' line", el9.get("sector") == "right" and set(el9) == {"sector", "since", "why", "units"}
      and any(l.startswith("CMD9a: elephants commit right (break, strong") for l in L9)
      and sum(1 for l in L9 if l.startswith("CMD9a error")) == 1, (el9, L9[-4:]))
E3.EL3_ON = SAVE[3]
rc = [subprocess.run([sys.executable, os.path.join(HERE, "test_twai_%s.py" % k)], capture_output=True).returncode
      for k in ("el3", "el4")]
check("21 EL3 and EL4 scenes unchanged with CMD9a on (test_twai_el3, test_twai_el4 exit 0)", rc == [0, 0], rc)

CM9.CMD9A_ON, CMD.CMD1_ON, CMD.CMD1B_ON, E3.EL3_ON = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
