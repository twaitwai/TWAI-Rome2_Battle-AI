"""test_twai_gh2.py - GH2 (owner 30.11., twai_genmass.py): all free own riders, our general at CMD4_GEN_R, mass on his
far general; riders go round a spear front; a committed mass holds 15 s and keeps down to need minus DD2_KEEP_D; VIS1e
riders stay; JG1 cannot cancel it. Also the JG1 thrash fix (twai_javgeneral: the cover of a running hunt keeps its
start basis, JG1_HOLD_S hold). Synthetic states (metres), types from twai_units.json (frame of test_twai_dd2.py).
Start: python twai_dev\\tests\\test_twai_gh2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_arbclaim as AC
import twai_arbiter as ARB
import twai_cavrisk as CR
import twai_cmdcav as C4
import twai_detailstrike as DS
import twai_genmass as GM
import twai_javgeneral as JG
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, HOP, TAR, LCV, RGEN, NUM = ("Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Gre_Tarantine_Cav", "Gre_Light_Cav",
                                  "Gre_Royal_Cav", "Aux_Gre_Num_Cav")
TRI, HAS, PRI, GEN, CAMP = "Rom_Triarii", "Rom_Hastati", "Rom_Principes", "Rom_General", "AOR_9_Campanian_Cav"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


OWN = {"A1.1": (RGEN, 0, -60, "general"), "A1.2": (PIKE, -35, 0, "line1"), "A1.3": (PIKE, 0, 0, "line1"),
       "A1.4": (PIKE, 35, 0, "line1"), "A1.5": (HOP, -20, -40, "line2"), "A1.6": (HOP, 20, -40, "line2"),
       "A1.7": (NUM, -60, -20, "hammer_left"), "A1.8": (TAR, -90, -20, "hammer_left"),
       "A1.9": (LCV, 90, -20, "hammer_right")}
MAIN = {"E1.2": (HAS, -30, 350), "E1.3": (PRI, 30, 350), "E1.4": (TRI, 0, 380)}   # his main body, 350 m north
FAR = {"E1.1": (GEN, -300, 150), "E1.10": (CAMP, -310, 175)}                      # his general, one rider escort
SPEAR = {"E1.1": (GEN, -300, 150), "E1.11": (HAS, -260, 120, 60, 135.0)}          # a spear unit holds his front
ALL4 = ["A1.1", "A1.7", "A1.8", "A1.9"]


def unit(uid, typ, x, z, men=None, b=180.0, rout=False):
    d = DB.get(typ) or {}
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) or typ == GEN else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": b,
            "men": men or d.get("men") or 100, "routing": rout, "moving": False, "visible": True, "ammo": None,
            "general": typ in (GEN, RGEN), "width": 30.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, his=(MAIN, FAR), own_pos=None, rout=(), drop=()):
    own = {k: v for k, v in OWN.items() if k not in drop}
    for k, p in (own_pos or {}).items():
        own[k] = (own[k][0], p[0], p[1], own[k][3])
    us = [unit(k, v[0], v[1], v[2]) for k, v in own.items()]
    for f in his:
        us += [unit(k, *v[:3], men=(v[3] if len(v) > 3 else None), b=(v[4] if len(v) > 4 else 180.0),
                    rout=k in rout) for k, v in f.items() if k not in drop]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician():
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {k: v[3] for k, v in OWN.items()}
    t.phase, t.phase_since, t.step_since = "hold", 0, 0
    t.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
    t.init_men = {}
    t.notes, t.tick = {}, 1
    return t, logs


def mv(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


GROUPS = [mv("Hammer left waits", "A1.7", -60.0, -20.0), mv("Hammer left waits", "A1.8", -90.0, -20.0),
          mv("Hammer right waits", "A1.9", 90.0, -20.0),
          {"name": "Line 1", "units": ["A1.2", "A1.3", "A1.4"], "task": "halt"},
          {"name": "Line 2", "units": ["A1.5", "A1.6"], "task": "halt"}, mv("General", "A1.1", 0.0, -60.0)]


def run(t, st, groups=None, chain=False):
    gs = copy.deepcopy(groups or GROUPS)
    for u in st["units"]:
        t.init_men.setdefault(u["id"], u["men"])
    t.tick, t.notes = st["tick"], {}
    foes = t.foes(st)
    if chain:   # the step order: JG1, DD2, GH2
        JG.apply(t, st, gs, foes)
        DS.apply(t, st, gs, foes)
    GM.apply(t, st, gs, foes)
    return gs


def mass(gs):
    return next((g for g in gs if str(g.get("name") or "").startswith("GH2 mass")), None)


def gh2_ids(gs):
    return sorted(u for g in gs if str(g.get("name") or "").startswith("GH2 ") for u in g.get("units") or ())


print("--- 1. switch, values, arbitration")
check("1a: GH2_ON on, hold 15 s, cool 15 s; group 'GH2 mass on E1.1' is owner GH2 class task (over JG1 skirmish and "
      "the role defaults, under emergencies)", GM.GH2_ON is True and GM.GH2_HOLD_S == 15 and GM.GH2_COOL_S == 15
      and ARB.owner_of(GM.NAME % "E1.1") == ("GH2", "task") and AC.cls_of("GH2")[1] > AC.cls_of("JG1")[1]
      and AC.cls_of("GH2")[1] < AC.cls_of("emergency")[1])

print("--- 2. his general far away with one rider escort: 3 riders and our general mass on him")
t, logs = tactician()
st = scene(100)
gs = run(t, st)
g = mass(gs)
check("2a: group 'GH2 mass on E1.1' attacks E1.1 at a run with A1.1, A1.7, A1.8, A1.9 (all out of their old groups)",
      g is not None and g["task"] == "attack" and g["target"] == "E1.1" and g["run"] and sorted(g["units"]) == ALL4
      and not any(set(ALL4) & set(x.get("units") or []) for x in gs if x is not g), gs)
line = [x for x in logs if x.startswith("GH2: mass on his general E1.1 with A1.1, A1.7, A1.8, A1.9")]
check("2b: log 'GH2: mass on his general E1.1 with ... (ratio ..., needs 1.5; his group E1.1, E1.10; ... his help in')",
      len(line) == 1 and "needs 1.5" in line[0] and "his group E1.1, E1.10" in line[0] and "his help in" in line[0], logs)
b = st["by_id"]
r3 = DS.value(t, [b["A1.7"], b["A1.8"], b["A1.9"]], [b["E1.1"], b["E1.10"]])
r1 = DS.value(t, [b["A1.8"]], [b["E1.1"], b["E1.10"]])
check("2c: one rider alone (DD2's team, %.2f) is under 1.5, the three (%.2f) hold it, our general joins at 2.0" % (
      r1, r3), r1 < 1.5 <= r3 and any("ratio 2." in x for x in line), (r1, r3, line))
c = AC.claim_of(t, "A1.7", 100)
check("2d: A1.7 holds GH2's task claim; JG1 may not take it", c is not None and c["src"] == "GH2"
      and c["cls"] == "task" and not AC.may_take(t, "A1.7", "JG1", 100), c)
gs = run(t, scene(101), chain=True)
check("2e: next tick in the step order JG1, DD2, GH2: the mass stays whole, no JG1 hunt and no DD2 strike takes a rider",
      gh2_ids(gs) == ALL4 and not any(str(x.get("name")).startswith(("JG1 ", "DD1 strike")) for x in gs), gs)

print("--- 3. our general only at CMD4_GEN_R, the army keeps enough")
ESC2 = {"E1.1": (GEN, -300, 150), "E1.10": (CAMP, -310, 175), "E1.12": (LCV, -290, 180, 70)}
t, logs = tactician()
st = scene(100, his=(MAIN, ESC2))
b = st["by_id"]
grp = [b["E1.1"], b["E1.10"], b["E1.12"]]
rw, rwo = DS.value(t, [b[i] for i in ALL4], grp), DS.value(t, [b["A1.7"], b["A1.8"], b["A1.9"]], grp)
gs = run(t, st)
# owner 15.12.: CMD4_GEN_R 1.5 (was 2.0): the ratio 1.89 with him is over the need now, our general joins the mass
check("3a: a second escort rider: with our general %.2f (1.5 or more, CMD4_GEN_R %.1f owner 15.12.), without him %.2f: "
      "the mass takes all four riders with A1.1, log 'needs 1.5'" % (rw, C4.CMD4_GEN_R, rwo),
      1.5 <= rw < 2.0 and rwo < 1.5 and gh2_ids(gs) == ALL4 and "A1.1" in (mass(gs) or {}).get("units", ())
      and any(x.startswith("GH2: mass on his general E1.1") and "needs 1.5" in x for x in logs), (gs, logs))
_gen_r, C4.CMD4_GEN_R = C4.CMD4_GEN_R, 2.0   # the old need of 2.0 pinned: the general stays under it
t, logs = tactician()
gs = run(t, scene(100, his=(MAIN, ESC2)))
C4.CMD4_GEN_R = _gen_r
check("3a2: with CMD4_GEN_R pinned to the old 2.0 the same scene (ratio %.2f): no mass, log 'our general A1.1 stays "
      "(ratio with him ..., needs 2.0)'" % rw, not gh2_ids(gs)
      and any("our general A1.1 stays" in x and "needs 2.0" in x for x in logs), (gs, logs))
t, logs = tactician()
st = scene(100, drop=("A1.2", "A1.3", "A1.4", "A1.5", "A1.6"))
gs = run(t, st)
check("3b: without our foot the riders are the army: a rider whose loss leaves the rest under min(1.0, our ratio) "
      "stays, no mass, log 'the army needs'", gh2_ids(gs) == [] and any(
      x.startswith("GH2: his general E1.1 not committed") and "the army needs" in x for x in logs), logs)

print("--- 4. ratio below need: no commit")
t, logs = tactician()
gs = run(t, scene(100, drop=("A1.1", "A1.7", "A1.9")))
check("4a: only A1.8 free against general and escort: no mass, log 'GH2: his general E1.1 not committed (ratio ... "
      "under 1.5'", mass(gs) is None and any(x.startswith("GH2: his general E1.1 not committed (ratio")
                                              and "under 1.5" in x for x in logs), logs)
n0 = len([x for x in logs if x.startswith("GH2: his general")])
run(t, scene(101, drop=("A1.1", "A1.7", "A1.9")))
run(t, scene(110, drop=("A1.1", "A1.7", "A1.9")))
check("4b: the 'not committed' line is said at most every 30 s", len([x for x in logs if x.startswith(
      "GH2: his general")]) == n0, logs)

print("--- 5. a spear unit holds his front: the riders go round, never through its front")
t, logs = tactician()
st = scene(100, his=(MAIN, SPEAR))
gs = run(t, st)
rnd = [x for x in gs if str(x.get("name") or "").startswith("GH2 round")]
b, his = st["by_id"], [u for u in st["units"] if u["side"] == "E"]
straight = [i for i in ALL4 if DS.spear_front(t, b[i], b["E1.1"], his) is not None]
ok = bool(rnd)
for x in rnd:
    u = b[x["units"][0]]
    w = {"id": "_wp", "x": x["to"][0], "z": x["to"][1]}
    ok = ok and DS.spear_front(t, u, w, his) is None and DS.spear_front(t, dict(u, x=w["x"], z=w["z"]), b["E1.1"],
                                                                         his) is None and x["task"] == "move"
check("5a: the straight rides pass the front of E1.11 (%s): each rider gets 'GH2 round <id> E1.1', a move to a point "
      "beside and behind it, clear of every spear front" % ", ".join(straight), straight and ok
      and sorted(u for x in rnd for u in x["units"]) == sorted(straight), (straight, rnd))
check("5b: need 2.0 with the spear escort, log names the way round", any(
      x.startswith("GH2: mass on his general E1.1") and "needs 2.0" in x and "round a spear front" in x for x in logs),
      logs)
w = rnd[0]["to"] if rnd else (0, 0)
gs = run(t, scene(101, his=(MAIN, SPEAR), own_pos={"A1.8": (w[0], w[1])}))
check("5c: a rider at its way point attacks him straight", "A1.8" in ((mass(gs) or {}).get("units") or ()), gs)

print("--- 6. hold and keep band, no flip within 15 s")
t, logs = tactician()
run(t, scene(100))
STRONG = {"E1.1": (GEN, -300, 150), "E1.10": (CAMP, -310, 175), "E1.12": (LCV, -290, 180), "E1.13": (LCV, -320, 160)}
gs = run(t, scene(106, his=(MAIN, STRONG)))
check("6a: two more riders of his join him at 6 s: inside the 15 s hold the mass goes on", gh2_ids(gs) == ALL4,
      [x for x in logs if x.startswith("GH2")])
gs = run(t, scene(116, his=(MAIN, STRONG)))
check("6b: after the hold the ratio is under need minus 0.2: the mass stops, claims released, log 'GH2: the mass on "
      "E1.1 stops (ratio'", not gh2_ids(gs) and AC.claim_of(t, "A1.8", 116) is None
      and any(x.startswith("GH2: the mass on E1.1 stops (ratio") for x in logs), logs[-3:])
gs = run(t, scene(120))
check("6c: the escort is weak again 4 s later: no new commit inside GH2_COOL_S", not gh2_ids(gs), gs)
gs = run(t, scene(132))
check("6d: after the cool time it commits again", gh2_ids(gs) == ALL4, [x for x in logs if x.startswith("GH2")][-2:])
t, logs = tactician()
run(t, scene(100))
gs = run(t, scene(102, rout=("E1.1",)))
check("6e: his general routs: the mass stops at once (no hold)", not gh2_ids(gs) and any(
      x.startswith("GH2: the mass on E1.1 stops (E1.1 dead, routing or out of sight") for x in logs), logs[-2:])

print("--- 7. the jobs of other rules and the battle kind")
t, logs = tactician()
t._vis1e = {"jobs": {"A1.8": {"foe": "E1.9", "kind": "far", "t0": 99}}, "tick": 99}
gs = run(t, scene(100, his=(MAIN, {"E1.1": (GEN, -300, 150), "E1.10": (CAMP, -310, 175, 30)})))
check("7a: a rider with a running VIS1e job is not taken (a weaker escort: the others mass without it)",
      "A1.8" not in gh2_ids(gs) and len(gh2_ids(gs)) >= 2, (gh2_ids(gs), logs))
t, logs = tactician()
NEAR = {"E1.1": (GEN, -100, 100), "E1.10": (CAMP, -110, 120), "E1.14": (HAS, -35, 20)}
gs = run(t, scene(100, his=(MAIN, NEAR)))
check("7b: a unit of his within 150 m of him fights our line: he is not far, no mass, log 'near his fighting line'",
      mass(gs) is None and any("not committed (near his fighting line (E1.14" in x for x in logs), logs)
ok = []
for bt in ({"kind": "ambush", "ai": "defender"}, {"kind": "siege", "ai": "defender",
                                                  "battle_type": "settlement_unfortified"},
           {"kind": "field", "ai": "defender", "battle_type": "river_crossing_battle"}):
    t, logs = tactician()
    t.battle = bt
    ok.append(gh2_ids(run(t, scene(100))) == [])
check("7c: no mass outside a plain field battle (ambush, village, river crossing)", all(ok), ok)
GM.GH2_ON = False
try:
    t, logs = tactician()
    gs = run(t, scene(100))
    check("7d: GH2_ON False: groups unchanged, no log", gs == GROUPS and not [x for x in logs if "GH2" in x], gs)
finally:
    GM.GH2_ON = True

print("--- 8. JG1 thrash fix: a hunt started with cover keeps its basis")
JT = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"), "A1.3": ("Gre_Hoplites", "inf"),
      "A1.5": ("Aux_Gre_Num_Cav", "cav"), "A1.6": ("Rom_Equites", "cav"),
      "E1.1": ("3c_Ala_Noble_Steppe_Cataphracts", "cav"), "E1.2": ("Gre_Hoplites", "inf"),
      "E1.3": ("Rom_Principes_Early_Allied", "inf"), "E1.4": ("Gre_Hoplites", "inf"), "E1.6": ("Gre_Light_Cav", "cav")}


def junit(uid, x, z, **kw):
    typ, kind = JT[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 100, "routing": False, "moving": False, "visible": True,
         "ammo": 100.0 if uid == "A1.5" else None, "general": uid.endswith(".1"),
         "width": 40.0 if kind == "inf" else None, "hidden": False, "under_fire": False, "range": None, "idle": False,
         "ctl": True, "spear": False}
    u.update(kw)
    return u


def jscene(tick, pos, **kw):
    us = [junit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def jtac(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_left", "A1.6": "hammer_right"}
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = {k: 100 for k in JT}
    return t


def jrun(t, st):
    gs = [mv("Hammer left waits", "A1.5", -150.0, -20.0), mv("Hammer right waits", "A1.6", 150.0, -20.0),
          mv("General", "A1.1", 0.0, -70.0), {"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "halt"}]
    t.observe(st)
    JG.apply(t, st, gs, t.foes(st))
    return any(str(x.get("name")).startswith("JG1 ") and "A1.5" in x["units"] for x in gs)


POS = {"A1.1": (0, -70), "A1.2": (-40, 0), "A1.3": (40, 0), "A1.5": (-150, -20), "A1.6": (400, -300),
       "E1.2": (-100, 320), "E1.3": (0, 320), "E1.4": (100, 320), "E1.1": (-60, 150), "E1.6": (-200, 230)}
_c2, CR.CAV2_ON = CR.CAV2_ON, False   # the pre-CAV2 fixed cover basis (CAV2 drops a general left behind: test_twai_cav2)
jl = []
jt = jtac(jl)
h0 = jrun(jt, jscene(100, POS))
cov = ((jt.__dict__.get("_jg1") or {}).get("hunts") or {}).get("A1.5", {}).get("cover")
h1 = jrun(jt, jscene(101, dict(POS, **{"A1.1": (250, -250)})))
check("8a: the hunt starts with our general in its cover (need 2.0); he falls behind (the live catch point team would "
      "drop him): the hunt goes on on its start basis", h0 and cov is not None and "A1.1" in cov and h1
      and not any(x.startswith("JG1: hunt ends") for x in jl), (h0, cov, h1, jl[-3:]))
h2 = jrun(jt, jscene(105, dict(POS, **{"A1.1": (250, -250)}), **{"A1.1": {"routing": True}}))
h3 = jrun(jt, jscene(116, dict(POS, **{"A1.1": (250, -250)}), **{"A1.1": {"routing": True}}))
check("8b: our general routs: inside JG1_HOLD_S (15 s) the hunt holds, after it the hunt ends", h2 and not h3
      and any(x.startswith("JG1: hunt ends (A1.5") for x in jl), (h2, h3, jl[-2:]))
CR.CAV2_ON = _c2

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
