"""test_twai_fort1.py - FORT1: fort battles (fortify stance, twai_fort.py): the encampment map of the map dump, detection
from the deployment (game test 20261126_125743, battle at 14:00: 12 TWAI units in the fort, 13 Roman units outside),
the defence of the owner (26.11.: pikes in the gaps, archers behind the walls, riders and elephants out to harass and
back in through a free gap), the gap attack, prompt, briefing, level easy plan, Commander hook, switch off.
Synthetic situations (positions in metres, types from twai_units.json). Start: python twai_dev\\tests\\test_twai_fort1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import tempfile
import types

import twai_arbclaim as AC
import twai_arbiter as AR
import twai_cavhold as CH
import twai_fort as F
import twai_fort2 as F2
import twai_general2 as G2
import twai_localplan as LP
import twai_paths as P
import twai_promptrules as PR
import twai_startplan as SP
import twai_tactics as T
import twai_village as V

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
F2.FORT2_GENERAL = False   # FORT1 rule "the general stays at the centre"; the FORT2 general sortie: test_twai_fort2
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


PIKE, HOPL, SPEAR = "Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Car_Libyan_Spears"
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": (PIKE, "inf"), "A1.3": (PIKE, "inf"), "A1.4": (HOPL, "inf"),
         "A1.5": (HOPL, "inf"), "A1.6": (HOPL, "inf"), "A1.7": ("3c_Aux_Archers", "ranged"),
         "A1.8": ("3c_Ara_Arabian_Slingers", "ranged"), "A1.9": ("3c_Ala_Armoured_Steppe_Lancers", "cav"),
         "A1.10": ("3c_Ala_Alani_Horse_Skirmishers", "cav"), "A1.11": ("3c_Sas_Armoured_Indian_War_Elephants", "other"),
         "A1.12": (SPEAR, "inf")}
for _i in range(1, 14):
    TYPES["E1.%d" % _i] = ("Rom_Principes_Early_Allied", "inf")
TYPES["E1.14"] = ("3c_Ala_Armoured_Steppe_Lancers", "cav")
OWN = ["A1.%d" % i for i in range(1, 13)]
# game test 20261126_125743, tick 20 of the battle at 14:00 (twai_heights_log.txt): TWAI (Epirus) in the fort
GT_OWN = [(0, 438), (-10, 385), (-75, 450), (-40, 436), (2, 450), (-16, 429), (-40, 446), (-35, 456), (-16, 446),
          (0, 463), (-40, 464), (-18, 468)]
GT_HIS = [(635, 411), (553, 338), (556, 355), (-498, 507), (-497, 480), (-497, 450), (6, 5), (31, 5), (56, 4),
          (-478, 480), (-478, 462), (-478, 444), (-478, 426)]
DEF = {u: p for u, p in zip(OWN, GT_OWN)}
HIS = {"E1.%d" % (i + 1): p for i, p in enumerate(GT_HIS)}


def unit(uid, x, z, men=150):
    t, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": 20 if uid in ("A1.7", "A1.8",
                                                                                               "A1.10") else None,
            "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, phase="battle", men=None):
    us = [unit(k, x, z, (men or {}).get(k, 150)) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": phase, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(ai="defender", logs=None, kind="field", bt="land_normal"):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.game_dir = GAME
    t.anchor, t.face = (-15.0, 445.0), (-15.0, 0.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.7": "missile", "A1.8": "missile", "A1.9": "hammer_left",
               "A1.10": "hammer_right", "A1.11": "hammer_left"}
    t.roles.update({u: "line1" for u in ("A1.2", "A1.3", "A1.4", "A1.5", "A1.6", "A1.12")})
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": kind, "ai": ai, "battle_type": bt, "text": "BATTLE TYPE FIELD BATTLE"} if kind else None
    t.gabil.avail = {}
    t.gabil.known = True
    return t


def by_unit(t):
    return {x: g for g in t.last_groups for x in g["units"]}


def fort_groups(t):
    return [g for g in t.last_groups if g["name"].startswith("FORT1 ")]


def holders_of(t):
    out = {}
    for g in fort_groups(t):
        p = g["name"].split()
        if p[1] == "hold":
            out.setdefault(" ".join(p[2:4]), []).append(g["units"][0])
    return out


# ---------------------------------------------------------------- 1. the encampment map
ms = []
for tl in F.FORT1_TILES:
    c = F.load_city(KARTEN, tl)
    ms.append(F.FortModel(KARTEN, tl, tl.split("/")[-1], city=c) if c else None)
m = F.encampment(KARTEN)
walls = [sorted((round(b["x"], 1), round(b["y"], 1)) for b in x.city.buildings if b.get("cat") == "fort_wall")
         for x in ms if x]
check("map dump: the 4 encampment tiles load and share the palisade (56 wall pieces, 4 towers, 3 gaps)",
      len([x for x in ms if x]) == 4 and all(w == walls[0] for w in walls) and len(walls[0]) == 56
      and all(len(x.towers) == 4 and len(x.gaps) == 3 for x in ms), [(x.tile, len(x.gaps)) for x in ms if x])
gl = {g["name"]: g for g in m.gaps}
r = m.rect
check("palisade square at x -79..60, z 381..519 (the fort of the game test), plaza inside, defender zone found",
      abs(r[0] + 79) < 2 and abs(r[1] - 60) < 2 and abs(r[2] - 381) < 2 and abs(r[3] - 519) < 2
      and m.is_inside(*m.plaza) and m.def_zone is not None, (r, m.plaza, m.def_zone))
check("gaps from the wall pieces: South (-14,381) out south, East (60,445) out east, West (-79,455) out west, 20 m",
      sorted(gl) == ["East gap", "South gap", "West gap"] and V._d(gl["South gap"]["pt"], (-14, 381)) < 3
      and gl["South gap"]["out"] == (0.0, -1.0) and gl["East gap"]["out"] == (1.0, 0.0)
      and gl["West gap"]["out"] == (-1.0, 0.0) and all(18 <= g["width"] <= 22 for g in m.gaps),
      [(g["name"], g["pt"], g["width"]) for g in m.gaps])
check("each gap has its screen wall about 20 m out, two ways round it outside the palisade",
      all(15 <= (g["screen"] or 0) <= 25 and len(g["ways"]) == 2 and not any(m.is_inside(*w) for w in g["ways"])
          for g in m.gaps), [(g["name"], g["screen"], g["ways"]) for g in m.gaps])

# ---------------------------------------------------------------- 2. detection
s1, t1 = F.judge(m, GT_OWN, GT_HIS)
s2, _t2 = F.judge(m, GT_HIS, GT_OWN)
s3, _t3 = F.judge(m, [(282, -36), (358, 42), (282, -73), (300, 10)], [(600, -30), (650, 0)])
check("judge: the game test deployment is a fort you defend, swapped you attack, a field deployment none",
      s1 == "defender" and s2 == "attacker" and s3 is None and "100 % inside the palisade" in t1, (s1, s2, s3, t1))
lg = []
t = tactician(logs=lg)
ok = F.check(t, scene(0, dict(DEF, **HIS), phase="deploy"), lg.append)
check("check: the campaign field battle becomes a fort battle (tac.battle fort, FORT BATTLE text, kind stays field)",
      ok and t.battle["fort"] == "defender" and t.battle["kind"] == "field" and "FORT BATTLE" in t.battle["text"]
      and any(x.startswith("FORT1: fort battle (fortify stance), you are the defender") for x in lg), (t.battle, lg))
check("news once for the Commander, then not waiting and decided for good",
      F.news(t) and not F.news(t) and not F.waiting(t) and not F.check(t, scene(1, dict(DEF, **HIS)), lg.append),
      F.state(t)["fort"])
lg = []
tf = tactician(logs=lg)
F.check(tf, scene(0, {u: (p[0] + 300, p[1] - 440) for u, p in dict(DEF, **HIS).items()}, phase="deploy"), lg.append)
tp = tactician()
F.check(tp, scene(0, dict({u: (5.0, 5.0) for u in OWN}, **{k: (6.0, 6.0) for k in HIS}), phase="deploy"))
ts = tactician(kind="siege", bt="settlement_unfortified")
F.check(ts, scene(0, dict(DEF, **HIS), phase="deploy"))
tm = tactician(ai="attacker")
lm = []
F.check(tm, scene(0, dict(DEF, **HIS), phase="deploy"), lm.append)
check("field layout: no fort (logged); placeholders wait; a village or siege is no candidate; campaign role mismatch: no",
      F.state(tf)["fort"] is False and any(x.startswith("FORT1: no fort battle") for x in lg)
      and F.state(tp)["fort"] is None and F.waiting(tp) and F.state(ts)["fort"] is False and not F.waiting(ts)
      and F.state(tm)["fort"] is False and any("campaign says attacker" in x for x in lm), (lg, lm))

# ---------------------------------------------------------------- 3. defence (owner 26.11.)
lg = []
t = tactician(logs=lg)
t.step(scene(10, dict(DEF, **HIS)))
hd = holders_of(t)
g = by_unit(t)
rk = {u: V.holder_rank(t, unit(u, 0, 0)) for us in hd.values() for u in us}
check("every gap has holders, the pikes in the two most threatened gaps (his west and south masses), a hoplite in the "
      "third", sorted(hd) == ["East gap", "South gap", "West gap"] and rk[hd["West gap"][0]] == 0
      and rk[hd["South gap"][0]] == 0 and rk[hd["East gap"][0]] == 1 and any(x.startswith("FORT1: fort defence") for x in lg),
      (hd, rk))
t0 = tactician()   # no riders: nobody passes a gap, the holders stand in their places
t0.step(scene(10, dict({u: p for u, p in DEF.items() if u not in ("A1.9", "A1.10", "A1.11")}, **HIS)))
h0, g0 = holders_of(t0), by_unit(t0)
w0 = g0[h0["West gap"][0]]
w1 = g0[h0["West gap"][1]] if len(h0["West gap"]) > 1 else None
check("the first holder stands in the opening facing out and fills it; the second stands behind it, not beside",
      V._d(w0["to"], (gl["West gap"]["pt"][0] + F.FORT1_HOLD_IN_M, gl["West gap"]["pt"][1])) < 1.5
      and w0["face"][0] < -100 and abs(w0.get("width", 0) - gl["West gap"]["width"]) < 1 and w1 is not None
      and abs(w1["to"][1] - w0["to"][1]) < 1 and w1["to"][0] - w0["to"][0] > 10, (w0, w1))
a7, a8 = g["A1.7"], g["A1.8"]
check("archers stand 8 m behind a threatened wall off the gaps; slingers behind the holders of a gap",
      a7["name"].startswith("FORT1 archers ") and m.is_inside(*a7["to"])
      and min(V._d(a7["to"], x["pt"]) for x in m.gaps) > F.FORT1_ARCHER_GAP_M
      and a8["name"].startswith("FORT1 missiles "), (a7, a8))
rid = {u: g[u] for u in ("A1.9", "A1.10", "A1.11")}
check("riders, javelin riders and the elephant ride out through a free gap (waypoints through it) to a flank spot",
      all(x["name"].startswith("FORT1 out ") and x.get("waypoints") and not m.is_inside(*x["to"]) for x in rid.values())
      and any(x.startswith("FORT1: A1.9 rides out through the") for x in lg), rid)
eg = rid["A1.9"]["name"].split()[2] + " gap"
aside = [u for u in hd.get(eg, [])]
check("the holders of the exit gap make way inside while the riders pass and no enemy is near (logged)",
      aside and all(m.is_inside(*g[u]["to"]) and V._d(g[u]["to"], gl[eg]["pt"]) > gl[eg]["width"] / 2.0 for u in aside)
      and any("makes way in the %s for" % eg in x for x in lg), (eg, [g[u] for u in aside]))
check("the general stays at the centre; the spare foot waits as reserve inside; all FORT1 claims are class task",
      g["A1.1"]["name"] == "FORT1 general A1.1" and V._d(g["A1.1"]["to"], m.plaza) < 1
      and g["A1.12"]["name"].startswith("FORT1 reserve") and all(
          (AC.claim_of(t, u) or {}).get("src") == "FORT1" and (AC.claim_of(t, u) or {}).get("cls") == "task"
          for u in OWN), {u: g[u]["name"] for u in OWN})
outpos = dict(DEF, **HIS)
for u in ("A1.9", "A1.10"):
    outpos[u] = tuple(F.state(t)["riders"][u]["spot"])
s0 = hd["South gap"][0]
outpos[s0] = (gl["South gap"]["pt"][0], gl["South gap"]["pt"][1] - 3)
outpos["E1.7"] = (gl["South gap"]["pt"][0] + 2, gl["South gap"]["pt"][1] - 22)   # at the South gap, fights our pike
F.FORT1F_FIGHT_ON = False   # FORT1f: E1.7 stands 22 m outside the gap; this scene pins the old 30 m holder fight
t.step(scene(12, outpos))
F.FORT1F_FIGHT_ON = True
g = by_unit(t)
check("out: the rider attacks the rear of the enemy at a gap, the javelin rider throws from range",
      g["A1.9"]["task"] == "attack" and g["A1.9"]["target"] == "E1.7" and g["A1.9"].get("attack_from") == "rear"
      and g["A1.10"]["task"] == "attack" and g["A1.10"].get("keep_range_m") and g[s0]["target"] == "E1.7"
      and any("A1.9 is out, harasses" in x for x in lg), (g["A1.9"], g["A1.10"], g[s0]))
th = dict(outpos)
th["E1.14"] = (outpos["A1.9"][0] + 30, outpos["A1.9"][1])   # strong enemy riders next to A1.9
TYPES["E1.14"] = ("Rom_General", "cav")
t.step(scene(14, th))
g = by_unit(t)
rs = F.state(t)["riders"]["A1.9"]
check("threatened: back in through the nearest free gap (round the screen, through the gap), logged",
      rs["st"] == "back" and g["A1.9"]["name"].startswith("FORT1 back in ") and g["A1.9"].get("waypoints")
      and m.is_inside(*g["A1.9"]["to"]) and any("A1.9 comes back in through the" in x for x in lg), (rs, g["A1.9"]))
th["A1.9"] = (m.plaza[0] + 5, m.plaza[1] + 5)
t.step(scene(16, th))
check("back inside: it stays in as a reserve rider", F.state(t)["riders"]["A1.9"]["st"] == "in"
      and by_unit(t)["A1.9"]["name"].startswith("FORT1 riders A1.9") and any("A1.9 is back inside" in x for x in lg),
      by_unit(t)["A1.9"])
check("arbiter row FORT1 (task); CS1 and CH1 leave FORT1 riders alone (twai_cavhold.EXEMPT)",
      AR.owner_of("FORT1 flank A1.9") == ("FORT1", "task")
      and CH.exempt(t, th, {"id": "A1.9"}, {"name": "FORT1 flank A1.9", "task": "move"}, 16), AR.owner_of("FORT1 x"))

# ---------------------------------------------------------------- 4. attack
lg = []
ta = tactician(ai="attacker", logs=lg)
F.check(ta, scene(0, dict({u: p for u, p in zip(OWN, GT_HIS)}, **{k: p for k, p in zip(HIS, GT_OWN)}), phase="deploy"))
att = dict({u: p for u, p in zip(OWN, GT_HIS)}, **{k: p for k, p in zip(list(HIS)[:12], GT_OWN)})
ta.step(scene(10, att))
stg = [x for x in fort_groups(ta) if x["name"].endswith(" stage")]
check("attack: the village gap attack with the fort model, staged outside the gaps, named and logged FORT1",
      F.state(ta)["fort"] == "attacker" and stg and all(not m.is_inside(*x["to"]) for x in stg)
      and any(x.startswith("FORT1: fort attack by") for x in lg), ([x["name"] for x in fort_groups(ta)], lg[-4:]))

# ---------------------------------------------------------------- 5. prompt, briefing, level easy, Commander hook
txt, files = SP.build_system_prompt("hard", t.battle, MOD_CODE)
vtxt, vfiles = SP.build_system_prompt("hard", {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"},
                                      MOD_CODE)
check("prompt: field + settlement + fort note, under 40,000 characters, HARD RULES first; village prompt unchanged",
      files == ["strategy_field.md", "strategy_settlement.md", "strategy_fort.md"] and len(txt) < 40000
      and PR.file_starts_hard("strategy_fort.md") and "fortify stance" in txt
      and vfiles == ["strategy_field.md", "strategy_settlement.md"] and "fortify stance" not in vtxt, (files, len(txt)))
sl = F.start_lines(t, th)
check("briefing: the START PLAN DATA names the palisade, the 3 gaps and the engine's fort play",
      len(sl) == 3 and sl[0].startswith("FORT (fortify stance)") and "South gap (-14,381)" in sl[1]
      and sl[2].startswith("FORT PLAY") and F.start_lines(tf, th) == [], sl)
gdir = tempfile.mkdtemp()
lg = []
ce = tactician()
F.check(ce, scene(0, dict(DEF, **HIS), phase="deploy"))
cm = types.SimpleNamespace(level="easy", tac=ce, log=lg.append, plan_log=os.path.join(gdir, "plans.txt"))
ce.plan = None
ce.step(scene(10, dict(DEF, **HIS)))
okp = LP.step(cm, scene(10, dict(DEF, **HIS)))
check("level easy: no plain field plan; the FORT1 local plan (defend at the plaza, a reserve), logged",
      okp and LP.plain_field(ce)[0] is False and ce.plan["intent"].startswith("Local plan (fort, FORT1)")
      and ce.plan["posture"] == "defend" and any(x.startswith("LP1: local fort start plan (FORT1)") for x in lg),
      (okp, lg[-3:]))
asked, calls = [], []
fake = types.SimpleNamespace(tac=tactician(), log=calls.append, backend=types.SimpleNamespace(system_prompt=""),
                             started=True, turns=1, plans=[1], pending=None, setup_s=lambda: calls.append("setup_s"))
fake.tac.ask = asked.append
G2.Commander.fort1(fake, scene(0, dict(DEF, **HIS), phase="deploy"))
G2.Commander.fort1(fake, scene(1, dict(DEF, **HIS), phase="deploy"))
check("Commander hook: once a fort, the prompt is rebuilt, a new conversation and one review of the plan",
      calls.count("setup_s") == 1 and fake.turns >= G2.SESSION_TURNS and asked == [F.REASON], (calls, asked, fake.turns))

tu = tactician()
F.check(tu, scene(0, dict(DEF, **HIS), phase="deploy"))
tu.step(scene(10, dict(DEF)))   # no enemy known yet
gu = by_unit(tu)
t1u = tactician()
d1 = F.check(t1u, scene(0, dict({"A1.2": (282.0, -36.0)}, **{k: (p[0] + 300, p[1] - 440) for k, p in HIS.items()}),
                          phase="deploy"))
check("no enemy known: the gaps are held, riders wait inside without a flank side; a one-unit field army is decided "
      "in the deployment (no wait for the start plan)",
      gu["A1.9"]["name"] == "FORT1 riders A1.9" and m.is_inside(*gu["A1.9"]["to"])
      and F.state(tu)["riders"]["A1.9"]["st"] is None and holders_of(tu)
      and not d1 and F.state(t1u)["fort"] is False and not F.waiting(t1u), (gu.get("A1.9"), F.state(t1u)["fort"]))

# ---------------------------------------------------------------- 6. switch off, field battles unchanged
def run(on, pos):
    F.FORT1_ON = on
    try:
        x = tactician()
        x.step(scene(10, pos))
        return json.dumps(sorted(x.last_groups, key=lambda g: g["name"]), sort_keys=True, default=str), x
    finally:
        F.FORT1_ON = True


FIELD = {u: (p[0] + 300, p[1] - 440) for u, p in dict(DEF, **HIS).items()}
a_on, _x = run(True, FIELD)
a_off, _y = run(False, FIELD)
f_off, xo = run(False, dict(DEF, **HIS))
check("switch off: no FORT1 group and no fort battle; a field battle gives the same groups with the switch on and off",
      a_on == a_off and "FORT1" not in f_off and not xo.battle.get("fort") and F.prompt_kind(t.battle) == "fort",
      (len(a_on), len(a_off)))

print("RESULT: %s" % ("OK" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
