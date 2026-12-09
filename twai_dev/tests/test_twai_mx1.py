"""test_twai_mx1.py - MX1 to MX4 (findings of game test 20261130_000308):
MX1 idle line 2 behind the hardest fighting line 1 unit, Free flank off far cavalry melees (twai_line2help.py);
MX2 minimum owner hold of 8 s (twai_arbhold.py); MX3 E501 only for notes on Claude's groups (twai_planwarn.py);
MX4 TERR1 rechecked once when the TERR2 map attaches, and the real reason when TERR1 finds no spot
(twai_terrrecheck.py, twai_position.no_spot). Synthetic states (metres), types from twai_units.json (frame of
test_twai_gh2.py). Start: python twai_dev\\tests\\test_twai_mx1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_arbhold as AH
import twai_arbiter as ARB
import twai_line2help as L2H
import twai_planwarn as PW
import twai_position as TP
import twai_tactics as T
import twai_terrrecheck as TRC

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, HOP, TAR, LCV, RGEN = "Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Gre_Tarantine_Cav", "Gre_Light_Cav", "Gre_Royal_Cav"
HAS, PRI, CAMP = "Rom_Hastati", "Rom_Principes", "AOR_9_Campanian_Cav"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=None):
    d = DB.get(typ) or {}
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) or typ == RGEN else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men or d.get("men") or 100, "routing": False, "moving": False, "visible": True, "ammo": None,
            "general": typ == RGEN, "width": 30.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, spec):
    us = [unit(k, *v) for k, v in spec.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.7": "hammer_left", "A1.8": "line2"}


def tactician(phase="engage"):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(ROLES)
    t.phase, t.phase_since, t.step_since = phase, 0, 0
    t.battle = {"kind": "field", "ai": "attacker", "battle_type": "land_normal"}
    t.init_men, t.notes, t.tick = {}, {}, 1
    return t, logs


def prep(t, st):
    for u in st["units"]:
        t.init_men.setdefault(u["id"], u["men"])
    t.tick = st["tick"]
    return t.foes(st)


def mv(name, uid, x, z, task="move"):
    g = {"name": name, "units": [uid], "task": task, "to": [x, z], "shape": "free",
         "positions": [{"unit": uid, "x": x, "z": z}]}
    if task == "attack":
        g.update(target="E1.9")
    return g


def owner(gs, uid):
    return next((g["name"] for g in gs if uid in (g.get("units") or ())), None)


# ---------------------------------------------------------------- MX3
print("--- MX3: E501 only for notes on Claude's groups")
GR = [{"name": "Line 2"}, {"name": "Line 1 pike wall waits"}, {"name": "Claude: A1.3"}, {"name": "Plan: A1.4"},
      {"name": "Elephant out A1.9"}]
W = ["Line 2: slots lay on those of Line 1 pike wall waits, shifted back by 25 m",
     "Line 2: slots lay on those of Elephant out A1.9, shifted back by 55 m",
     "Claude: A1.3: slots lay on those of Line 2, shifted back by 10 m", "Plan: A1.4: no valid units",
     "not in the plan, holding: A1.6"]
mine, eng = PW.split(W, GR)
check("3a: the notes on 'Claude: A1.3' and 'Plan: A1.4' stay E501; the Line 2 overlaps (pike wall, elephant out) and "
      "the note without a group are engine notes", mine == W[2:4] and eng == [W[0], W[1], W[4]], (mine, eng))


class Cmdr:
    def __init__(self):
        self.lines = []

    def log(self, x):
        self.lines.append(x)


cm = Cmdr()
out = PW.e501(cm, W[:2], {"groups": GR}, 100)
out2 = PW.e501(cm, W[:2], {"groups": GR}, 110)
check("3b: commander hook: engine notes give no E501, one 'MX3: engine plan note: ...' line each, not again in 30 s",
      out == [] and out2 == [] and len(cm.lines) == 2 and cm.lines[0].startswith("MX3: engine plan note: Line 2: slots"),
      (out, cm.lines))
PW.MX3_ON = False
off = PW.e501(Cmdr(), W, {"groups": GR}, 100)
PW.MX3_ON = True
check("3c: MX3_ON off: every note goes on as E501 (old behaviour)", off == W, off)

# ---------------------------------------------------------------- MX2
print("--- MX2: minimum owner hold")
SP2 = {"A1.7": (TAR, -60, -20), "A1.4": (TAR, -80, -20), "E1.9": (LCV, -300, 300)}
check("2a: MX2_ON on, hold 8 s; held classes safety/shape/cycle/skirmish; 'Cav group' is CMD4 safety, 'JG1 ' skirmish",
      AH.MX2_ON is True and AH.MX2_HOLD_S == 8 and ARB.owner_of("Cav group left") == ("CMD4", "safety")
      and ARB.owner_of("JG1 A1.7") == ("JG1", "skirmish"))
def cg(*units):
    return {"name": "Cav group left", "units": list(units), "task": "move", "to": [-60.0, -40.0], "shape": "line"}


t, logs = tactician()
st = scene(100, SP2)
AH.apply(t, st, [cg("A1.7", "A1.4")], prep(t, st))
st = scene(103, SP2)
gs = [cg("A1.4"), mv("JG1 A1.7", "A1.7", -100, 50)]
AH.apply(t, st, gs, prep(t, st))
check("2b: CMD4's 'Cav group left' took A1.4 + A1.7 at 100 and still runs at 103; JG1 (lower class) takes A1.7 out: "
      "A1.7 goes back into the group, log 'MX2: A1.7 stays with CMD4 ...: JG1 waits'", owner(gs, "A1.7") ==
      "Cav group left" and len(gs) == 1 and any(x.startswith("MX2: A1.7 stays with CMD4") and "JG1 waits" in x
                                                 for x in logs), (gs, logs[-2:]))
st = scene(109, SP2)
gs = [cg("A1.4"), mv("JG1 A1.7", "A1.7", -100, 50)]
AH.apply(t, st, gs, prep(t, st))
check("2c: after 8 s (tick 109) JG1 takes it", owner(gs, "A1.7") == "JG1 A1.7", gs)
t, logs = tactician()
st = scene(100, SP2)
AH.apply(t, st, [cg("A1.7", "A1.4")], prep(t, st))
gs = [cg("A1.4"), mv("F5 out A1.7", "A1.7", -60, -20)]
AH.apply(t, scene(102, SP2), gs, prep(t, scene(102, SP2)))
g2 = [cg("A1.4"), mv("Hammer left waits", "A1.7", -60, -20)]
AH.apply(t, scene(103, SP2), g2, prep(t, scene(103, SP2)))
check("2d: F5 (cycle, lower) does not get A1.7 within 8 s either; the role default (hammer) is a release and takes it "
      "at once", owner(gs, "A1.7") == "Cav group left" and owner(g2, "A1.7") == "Hammer left waits", (gs, g2))
ok = []
for name, extra in (("ESC1 A1.7", {}), ("Escape SV1 A1.7", {}), ("GH2 mass on E1.1", {}), ("Line 1 pike wall", {}),
                    ("JG1 A1.7", {"E1.9": (LCV, -60, -5)})):
    t, logs = tactician()
    st = scene(100, SP2)
    AH.apply(t, st, [cg("A1.7", "A1.4")], prep(t, st))
    st = scene(102, dict(SP2, **extra))
    gs = [cg("A1.4"), mv(name, "A1.7", -60, 0)]
    AH.apply(t, st, gs, prep(t, st))
    ok.append(owner(gs, "A1.7") == name)
check("2e: always free within the hold: ESC1, an SV1 escape, a higher class (GH2 task), a return into the pike wall "
      "block, and any writer while the unit is in melee contact", all(ok), ok)
res = []
for first, then in ((mv("Cav group A1.7 charges", "A1.7", -60, -40, task="attack"), [mv("JG1 A1.7", "A1.7", -100, 50)]),
                    (mv("ESC1 A1.7 to spears", "A1.7", -60, -40), [mv("CH1 A1.7 waits", "A1.7", -60, -20)])):
    t, logs = tactician()
    st = scene(100, SP2)
    AH.apply(t, st, [first], prep(t, st))
    gs = copy.deepcopy(then)
    AH.apply(t, scene(102, SP2), gs, prep(t, scene(102, SP2)))
    res.append(owner(gs, "A1.7") == then[0]["name"] and len(gs) == 1)
check("2f: never held or copied: an attack job (its writer ended it for a reason), and a one-unit job that is gone "
      "(ESC1 ended its run, CH1 has the unit again: no copy of the ESC1 job)", all(res), res)
AH.MX2_ON = False
t, logs = tactician()
st = scene(100, SP2)
AH.apply(t, st, [cg("A1.7", "A1.4")], prep(t, st))
gs = [cg("A1.4"), mv("JG1 A1.7", "A1.7", -100, 50)]
AH.apply(t, scene(102, SP2), gs, prep(t, scene(102, SP2)))
AH.MX2_ON = True
check("2g: MX2_ON off: no hold (old behaviour)", owner(gs, "A1.7") == "JG1 A1.7", gs)

# ---------------------------------------------------------------- MX1
print("--- MX1: idle line 2 behind the hardest fighting line 1 unit")
SP1 = {"A1.1": (RGEN, 0, -80), "A1.2": (PIKE, -40, 0), "A1.3": (PIKE, 40, 0), "A1.8": (HOP, 0, -40),
       "E1.2": (HAS, -40, 20), "E1.3": (PRI, 40, 20)}
LINE2 = {"name": "Line 2", "units": ["A1.8"], "task": "move", "to": [0, -40], "shape": "line"}
check("1a: MX1_ON on, idle 30 s, far cavalry melee 120 m; group 'Relief MX1 A1.8' is owner MX1 class shape (H4 "
      "'Relief' stays H4)", L2H.MX1_ON is True and L2H.MX1_IDLE_S == 30 and L2H.MX1_FAR_M == 120.0
      and ARB.owner_of(L2H.NAME % "A1.8") == ("MX1", "shape") and ARB.owner_of("Relief A1.8") == ("H4", "safety"))


def mx1(t, tick, spec, groups, lost=None):
    st = scene(tick, spec)
    foes = prep(t, st)
    for uid, n in (lost or {}).items():   # loss history for tac.losses
        u = st["by_id"][uid]
        t.hist[uid] = [(tick - 25, u["men"] + n), (tick, u["men"])]
    gs = copy.deepcopy(groups)
    L2H.apply(t, st, gs, foes)
    return gs


t, logs = tactician()
g0 = mx1(t, 100, SP1, [LINE2])
g1 = mx1(t, 131, SP1, [LINE2], lost={"A1.3": 30})
job = next((g for g in g1 if g["name"] == "Relief MX1 A1.8"), None)
check("1b: line 1 in melee, A1.8 in 'Line 2': at 100 nothing (idle < 30 s); at 131 it walks behind A1.3 (lost most "
      "men), the post 25 m behind it away from E1.3, facing E1.3; log 'MX1: A1.8 (line 2, idle 31 s) moves behind A1.3'",
      owner(g0, "A1.8") == "Line 2" and job is not None and abs(job["to"][0] - 40) < 1 and abs(job["to"][1] + 25) < 1
      and job["face"] == [40.0, 20.0] and owner(g1, "A1.8") == "Relief MX1 A1.8" and len(g1) == 1
      and any(x.startswith("MX1: A1.8 (line 2, idle 31 s) moves behind A1.3") for x in logs), (g1, logs[-1:]))
GUARD = {"name": "Spear guard SP3b A1.8", "units": ["A1.8"], "task": "move", "to": [-60, -10], "shape": "free",
         "positions": [{"unit": "A1.8", "x": -60, "z": -10}], "face": [-250, 0]}
BOUND = dict(SP1, **{"A1.7": (TAR, -200, 0), "E1.6": (CAMP, -200, 15)})   # his rider bound with ours, 200 m away
FREE = dict(SP1, **{"E1.6": (CAMP, -250, 0)})                             # his rider free, 250 m away
t, logs = tactician()
mx1(t, 100, BOUND, [GUARD])
gb = mx1(t, 131, BOUND, [GUARD])
t, logs = tactician()
mx1(t, 100, FREE, [GUARD])
gf = mx1(t, 131, FREE, [GUARD])
check("1c: an SP3b guard post facing a rider bound in melee 200 m away is idle: it goes to relief; facing a free rider "
      "it stays a guard (a real guard task stays)", owner(gb, "A1.8") == "Relief MX1 A1.8"
      and owner(gf, "A1.8") == "Spear guard SP3b A1.8", (gb, gf))
ESCG = mv("Guard general GE4 A1.8", "A1.8", 0, -70)
t, logs = tactician()
mx1(t, 100, SP1, [ESCG])
ge = mx1(t, 131, SP1, [ESCG])
QUIET = {k: v for k, v in SP1.items() if k not in ("E1.2", "E1.3")}
QUIET.update({"E1.2": (HAS, -40, 200), "E1.3": (PRI, 40, 200)})
t, logs = tactician()
mx1(t, 100, QUIET, [LINE2])
gq = mx1(t, 131, QUIET, [LINE2])
check("1d: a GE4 escort keeps its unit; without a line 1 melee line 2 stays in 'Line 2'",
      owner(ge, "A1.8") == "Guard general GE4 A1.8" and owner(gq, "A1.8") == "Line 2", (ge, gq))
st = scene(100, dict(SP1, **{"A1.7": (TAR, -200, 0), "E1.6": (LCV, -200, 15, 40), "E1.5": (HAS, 30, 10)}))
t, logs = tactician()
foes = prep(t, st)
u = st["by_id"]["A1.8"]
pool = [st["by_id"]["E1.6"], st["by_id"]["E1.3"]]
kept = [e["id"] for e in L2H.flank_pool(t, st, u, pool, "line2")]
kept1 = [e["id"] for e in L2H.flank_pool(t, st, u, pool, "line1")]
st2 = scene(100, dict(SP1, **{"A1.7": (LCV, -200, 0, 10), "E1.6": (CAMP, -200, 15)}))
t2, _l = tactician()
prep(t2, st2)
need = [e["id"] for e in L2H.flank_pool(t2, st2, st2["by_id"]["A1.8"], [st2["by_id"]["E1.6"]], "line2")]
check("1e: Free flank for line 2: the cavalry melee 200 m away is dropped, the foot melee nearby stays; line 1 keeps "
      "its pool; a far cavalry melee where our rider is losing badly (ratio under 1.0) stays", kept == ["E1.3"]
      and kept1 == ["E1.6", "E1.3"] and need == ["E1.6"], (kept, kept1, need))
L2H.MX1_ON = False
t, logs = tactician()
mx1(t, 100, SP1, [LINE2])
goff = mx1(t, 131, SP1, [LINE2])
L2H.MX1_ON = True
check("1f: MX1_ON off: line 2 stays in 'Line 2' (old behaviour)", owner(goff, "A1.8") == "Line 2", goff)

# ---------------------------------------------------------------- MX4
print("--- MX4: TERR1 recheck when the battle map attaches; the real reason text")
check("4a: no spot text: no known heights -> 'no position with known heights'; known spots all late -> 'no position "
      "in reach: 211 spots with known heights, rejected: 200 not reached before contact, 11 too far towards him'",
      TP.no_spot({"known": 0, "rej": {}}) == "no position with known heights"
      and TP.no_spot({"known": 211, "rej": {"late": 200, "forward": 11}}) == "no position in reach: 211 spots with "
      "known heights, rejected: 200 not reached before contact, 11 too far towards him",
      TP.no_spot({"known": 211, "rej": {"late": 200, "forward": 11}}))
SP4 = {"A1.2": (PIKE, -20, 0), "A1.3": (PIKE, 20, 0), "E1.2": (HAS, 0, 500)}
calls = []
_gate, _pa = TP.gate, TP.plan_anchor


def fake_pa(tac, st, anchor, fwd, posture, roles):
    calls.append((tuple(anchor), posture))
    tac.__dict__["_terr1"] = {"taken": posture == "defend", "base": tuple(anchor), "best": {"pos": (100.0, 100.0)}}
    return ((100.0, 100.0), (0.0, 1.0)) if posture == "defend" else (anchor, fwd)


def mx4(phase, posture, anchor, left, state="checked", spec=SP4):
    t, logs = tactician(phase)
    t.roles = {"A1.2": "line1", "A1.3": "line1"}
    t.plan = {"intent": "x", "posture": posture, "anchor": list(anchor)}
    t.anchor, t.face = anchor, (anchor[0], anchor[1] + 300.0)
    t.__dict__["_terr1"] = {"taken": False, "base": left, "best": None}
    t.__dict__["terr2"] = {"state": state}
    st = scene(50, spec)
    prep(t, st)
    TRC.update(t, st)
    TRC.update(t, st)
    return t, logs


TP.gate, TP.plan_anchor = (lambda tac: (True, "")), fake_pa
try:
    t, logs = mx4("form", "defend", (0.0, 150.0), (0.0, 150.0))
    check("4b: engine plan, defence, form phase, anchor 150 m off: TERR1 asked once more (once only) and the anchor "
          "moves to its spot; log 'MX4: TERR1 rechecked with the battle map: engine anchor (0, 150) -> (100, 100)'",
          len(calls) == 1 and t.anchor == (100.0, 100.0) and t.plan["anchor"] == [100.0, 100.0]
          and any(x.startswith("MX4: TERR1 rechecked with the battle map: engine anchor (0, 150) -> (100, 100)")
                  for x in logs), (calls, t.anchor, logs))
    calls[:] = []
    t, logs = mx4("form", "defend", (16.0, 81.0), (58.0, 144.0))
    check("4c: Claude's anchor (not the one TERR1 left): advice logged only, the anchor stays",
          len(calls) == 1 and t.anchor == (16.0, 81.0) and any("Claude's anchor (16, 81) stays" in x for x in logs),
          (t.anchor, logs))
    calls[:] = []
    ta, la = mx4("advance", "defend", (0.0, 150.0), (0.0, 150.0))
    tb, lb = mx4("form", "defend", (0.0, 150.0), (0.0, 150.0), state="attached")
    tc, lc = mx4("form", "defend", (0.0, 5.0), (0.0, 5.0))
    check("4d: no recheck past the form phase, before the map is checked, or when the line stands at the anchor",
          calls == [] and ta.anchor == (0.0, 150.0) and tc.anchor == (0.0, 5.0)
          and any("past forming" in x for x in la) and any("stands at the anchor" in x for x in lc), (calls, la, lc))
    TRC.MX4_ON = False
    t, logs = mx4("form", "defend", (0.0, 150.0), (0.0, 150.0))
    TRC.MX4_ON = True
    check("4e: MX4_ON off: no recheck (old behaviour)", calls == [] and t.anchor == (0.0, 150.0), calls)
finally:
    TP.gate, TP.plan_anchor = _gate, _pa

# ---------------------------------------------------------------- MX4 fix 08.12.: a blind TERR1 check never counts as reached
_src, _ps, _da = TP.source, __import__("twai_engineposture").posture, __import__("twai_terraintac").default_anchor
PSM = __import__("twai_engineposture")
TTM = __import__("twai_terraintac")
srcl = ["game map files, checked against 6 live cells (rms 2.0 m)"]
TP.source = lambda tac: (None, srcl[0])
PSM.posture = lambda tac, st, old: "defend"
TTM.default_anchor = lambda tac, st, a, f, p, r: (a[0] + 5.0, a[1])


def mx4b(cache, anchor=(51.0, 123.0), line_at=(63.0, 152.0), ask=None, plan_intent="Default plan: form a line, "
         "advance and attack, cavalry on both wings."):
    t, logs = tactician("form")
    t.roles = {"A1.2": "line1", "A1.3": "line1"}
    t.plan = {"intent": plan_intent, "posture": "attack", "anchor": list(anchor)}
    t.anchor, t.face = anchor, (anchor[0], anchor[1] + 300.0)
    t.last_ask = ask
    if cache is not None:
        t.__dict__["_terr1"] = cache
    t.__dict__["_tr1_anchor"] = {"base": (51.0, 123.0), "anchor": (51.0, 123.0)}
    t.__dict__["terr2"] = {"state": "checked"}
    st = scene(50, {"A1.2": (PIKE, line_at[0] - 20, line_at[1]), "A1.3": (PIKE, line_at[0] + 20, line_at[1]),
                    "E1.2": (HAS, 0, 500)})
    prep(t, st)
    TRC.update(t, st)
    TRC.update(t, st)
    return t, logs


BLIND = {"taken": False, "base": (51.0, 123.0), "best": None, "src": "live unit heights (2 cells); game map files not used"}
SEEN = {"taken": False, "base": (51.0, 123.0), "best": None, "src": "game map files, checked against 8 live cells"}
TP.gate, TP.plan_anchor = (lambda tac: (True, "")), fake_pa
try:
    calls[:] = []
    t, logs = mx4b(dict(BLIND))
    check("4f: blind TERR1 check, map attached, line 31 m from the anchor: recheck runs; engine posture attack -> "
          "defend and the TR1 anchor again (log 'MX4: engine posture', 'MX4: TR1 anchor again')",
          len(calls) == 1 and calls[0][1] == "defend" and t.plan["posture"] == "defend"
          and any(x.startswith("MX4: engine posture attack -> defend") for x in logs)
          and any(x.startswith("MX4: TR1 anchor again") for x in logs), (calls, logs))
    check("4g: the engine anchor takes the new spot (100, 100) and the intent says hold", t.anchor == (100.0, 100.0)
          and "Stellung halten" in t.plan["intent"], (t.anchor, t.plan))
    calls[:] = []
    t, logs = mx4b(dict(SEEN))
    check("4h: TERR1 saw the map, line at the anchor: no recheck (old behaviour)", calls == []
          and any("stands at the anchor" in x for x in logs) and t.plan["posture"] == "attack", (calls, logs))
    t, logs = mx4b(None)
    check("4i: no TERR1 cache at all counts as blind: recheck runs", len(calls) == 1, (calls, logs))
    calls[:] = []
    srcl[0] = "live unit heights (2 cells); game map files not used (only 3 live cells to check it)"
    t, logs = mx4b(dict(BLIND))
    d4 = t.__dict__["terr2"]
    check("4j: map attached but TERR1's map fit not met: the one try is not spent, no recheck yet",
          calls == [] and not d4.get("mx4"), (calls, d4))
    srcl[0] = "game map files, checked against 6 live cells (rms 2.0 m)"
    calls[:] = []
    t, logs = mx4b(dict(BLIND), ask=12.0, plan_intent="Claude plan")
    check("4k: Claude's plan (asked, not the default intent): recheck runs, advice only, posture and anchor stay",
          len(calls) == 1 and t.plan["posture"] == "attack" and t.anchor == (51.0, 123.0)
          and not any("engine posture" in x for x in logs), (calls, t.anchor, logs))
    calls[:] = []
    TRC.MX4_BLIND_ON = False
    t, logs = mx4b(dict(BLIND))
    TRC.MX4_BLIND_ON = True
    check("4l: MX4_BLIND_ON off: old skip (line within 40 m of the anchor, no recheck)", calls == []
          and any("stands at the anchor" in x for x in logs), (calls, logs))
    calls[:] = []
    t, logs = mx4b(dict(BLIND), line_at=(300.0, 600.0))
    check("4m: blind and the line far away: recheck runs once only", len(calls) == 1, calls)
finally:
    TP.gate, TP.plan_anchor, TP.source = _gate, _pa, _src
    PSM.posture, TTM.default_anchor = _ps, _da

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
