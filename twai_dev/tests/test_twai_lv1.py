"""test_twai_lv1.py - LV1: local start plan for level easy (twai_localplan.py).

The start situation of session 20261124_190959 (hard, won 73:27; plan 1 briefing: positions, men, ammunition, the
MATCHUP table) rebuilt as a state dict; types from twai_units.json. decide must give the plan Claude gave there: the
block A1.2 on the levies E1.3, one unit holds off the pikes E1.2, A1.4 escorts the general against E1.1, A1.5 first
the missiles E1.4 then E1.3 from the rear. Start: python twai_dev\\tests\\test_twai_lv1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import json
import os
import re
import tempfile

import twai_general2 as G2
import twai_localplan as LP
import twai_startplan as SP
import twai_tactics as T
__import__("twai_mapwait").MPW1_ON = False   # MPW1 21.12. pin: these village and siege ticks run in no time while the
#   map pick (a thread) still runs; the wait itself: test_twai_mapwait

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
num = [0]


def check(name, ok, info=""):
    num[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# 20261124_190959 plan 1 briefing (OWN UNITS, VISIBLE ENEMIES)
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("AOR_10_Greek_Colonist_Levies", "inf"),
         "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged")}
POS = {"A1.1": (7, -260), "A1.2": (-7, -192), "A1.3": (14, -215), "A1.4": (29, -194), "A1.5": (-31, -193),
       "E1.1": (69, 239), "E1.2": (31, 215), "E1.3": (-11, 236), "E1.4": (30, 238)}
MEN = {"A1.1": 75, "A1.2": 150, "A1.3": 150, "A1.4": 150, "A1.5": 75, "E1.1": 75, "E1.2": 192, "E1.3": 225, "E1.4": 132}
AMMO = {"A1.3": 150.0, "A1.4": 150.0, "A1.5": 375.0, "E1.2": 0.0, "E1.4": 792.0}
LOGGED = """
  A1.1 never,y   wins,y    never,y   even,y
  A1.2 even,n    wins,n    loses,y   wins,n
  A1.3 even,y    wins,n    loses,y   wins,n
  A1.4 even,y    wins,n    loses,y   wins,n
  A1.5 never,y   wins,y    never,y   even,y"""
COLS = ["E1.3", "E1.4", "E1.2", "E1.1"]
FIELD = {"kind": "field", "ai": "attacker", "battle_type": "land_normal",
         "text": "BATTLE TYPE FIELD BATTLE: you attack, the player defends."}
BAD = ("discarded", "ignored", "invalid", "refused", "dropped")


def unit(uid):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(POS[uid][0]), "z": float(POS[uid][1]),
            "bearing": 184.0 if uid[0] == "E" else 0.0, "men": MEN[uid], "routing": False, "moving": False,
            "visible": True, "ammo": AMMO.get(uid), "general": uid.endswith(".1"), "width": 30.0, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick):
    us = [unit(k) for k in POS]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.battle = dict(FIELD)
    t.gabil.avail = {}
    t.gabil.known = True
    return t


# --- 1. situation from live data = START PLAN DATA of the won battle
logs = []
tac = tactician(logs)
tac.step(scene(1))                     # default plan, start men
st = scene(2)
sit = LP.situation(tac, st)
check("situation is plain JSON (round trip equal)", json.loads(json.dumps(sit)) == sit)
want = {}
for ln in LOGGED.strip("\n").splitlines():
    p = ln.split()
    want[p[0]] = {c: dict(zip(("result", "catch"), cell.split(","))) for c, cell in zip(COLS, p[1:])}
def three(table):   # EL6: the logged table has 3 grades; "wins/loses clearly" are "wins/loses" there
    return {a: {e: dict(c, result=c["result"].replace(" clearly", "")) for e, c in r.items()} for a, r in table.items()}


check("MATCHUP equals the logged table of 190959 plan 1", three(sit["matchup"]["table"]) == want
      and sit["matchup"]["columns"] == COLS, sit["matchup"])
txt = "\n".join(SP.start_text(tac, st))
lines_txt = re.search(r"LINES left to right[^\n]*", txt).group(0).split(":", 1)[1]
got = [(d["unit"], d["offset"]) for s in ("yours", "his") for d in sit["lines"][s]]
check("lines are the engine's START PLAN DATA (start_text) offsets, left to right",
      got == [(u, int(v)) for u, v in re.findall(r"([AE]\d+\.\d+) ([-+]\d+)", lines_txt)], (lines_txt, got))
by = {u["id"]: u for u in sit["own"] + sit["his"]}
check("classes: A1.2 hoplite block, E1.2 real pikes, E1.4 missile foot, pila foot A1.3 no missile unit, A1.5 is",
      by["A1.2"]["block"] and not by["A1.2"]["pike"] and by["E1.2"]["pike"] and by["E1.4"]["arm"] == "missile_foot"
      and not by["A1.3"]["missile"] and by["A1.5"]["missile"] and by["E1.1"]["general"]
      and sit["enemy_general"]["unit"] == "E1.1", [(k, by[k]["class"], by[k]["arm"]) for k in sorted(by)])
check("default plan: PS1 posture attack, A1.4 line2, A1.5 hammer_left (as the briefing)",
      sit["default_plan"]["posture"] == "attack" and sit["default_plan"]["roles"]["A1.4"] == "line2"
      and sit["default_plan"]["roles"]["A1.5"] == "hammer_left" and sit["side"] == "attack", sit["default_plan"])

# --- 2. decide = Claude's plan 1 of 190959
plan = LP.decide(sit)
opp = {p["unit"]: p["enemy"] for p in plan["opposite"]}
tasks = {t["unit"]: t for t in plan["tasks"]}
check("the block A1.2 is opposite the levies E1.3 (weakest foot it is even with)", opp.get("A1.2") == "E1.3", opp)
check("A1.2 not opposite the pikes E1.2", opp.get("A1.2") != "E1.2")
hold = [t for t in plan["tasks"] if t["action"] == "hold_off" and t["target"] == "E1.2"]
check("one unit holds off the pikes E1.2 and is paired opposite them (A1.3)", len(hold) == 1
      and hold[0]["unit"] == "A1.3" and opp.get("A1.3") == "E1.2", plan["tasks"])
check("escort A1.3 or A1.4 against E1.1 (A1.4, line2)", plan.get("escort") in ("A1.3", "A1.4")
      and plan.get("escort") == "A1.4", plan.get("escort"))
t5 = tasks.get("A1.5") or {}
check("A1.5: first the missiles E1.4, then E1.3 from the rear", t5.get("action") == "attack"
      and t5.get("target") == "E1.4" and t5.get("then") == "E1.3" and t5.get("then_from") == "rear", t5)
tab = sit["matchup"]["table"]
front = [t for t in plan["tasks"] if t["action"] == "attack" and (by[t["target"]]["pike"]
         or tab[t["unit"]][t["target"]]["result"] in ("never", "loses")
         or (t.get("then") and not t.get("then_from")))]
check("no attack task into the pike front E1.2 or any spear front", not front
      and not any(t["action"] == "attack" and "E1.2" in (t["target"], t.get("then")) for t in plan["tasks"]), front)
check("focus (LV4, field.11): his general E1.1 first, then the missiles E1.4, the block's E1.3, the pikes",
      plan["focus"] == ["E1.1", "E1.4", "E1.3", "E1.2"], plan["focus"])
check("general_hunt missiles, posture attack, hammer_side left, keep_plan false, default roles",
      plan["general_hunt"] == "missiles" and plan["posture"] == "attack" and plan["hammer_side"] == "left"
      and plan["keep_plan"] is False and {r["unit"]: r["role"] for r in plan["roles"]} == sit["default_plan"]["roles"],
      plan)
check("decide is pure: same plan from the JSON copy and twice", LP.decide(json.loads(json.dumps(sit))) == plan
      and LP.decide(sit) == plan)
check("intent: one short English sentence like Claude's", plan["intent"].endswith(".")
      and not re.search(r"\.\s", plan["intent"]) and plan["intent"].startswith("A1.2 breaks E1.3 with A1.5 in its rear") and len(plan["intent"]) < 220,
      plan["intent"])
warn = tac.set_plan(copy.deepcopy(plan), st)
pt = tac.pt1["tasks"]
check("set_plan takes it without a warning: opposite, escort, focus, hunt, PT1 tasks",
      not [w for w in warn if any(b in w for b in BAD)] and not warn
      and tac.sp["opposite"] == {"A1.2": "E1.3", "A1.3": "E1.2"} and tac.sp["escort"] == "A1.4"
      and tac.sp["hunt"] == "missiles" and pt["A1.5"]["kind"] == "attack" and pt["A1.5"]["then_from"] == "rear"
      and pt["A1.3"]["kind"] == "hold_off", (warn, tac.sp, {k: (v["kind"], v["target"]) for k, v in pt.items()}))

# --- 3. hook in Commander.tick: level easy only, plain field battle only, once, plan log record
gdir = tempfile.mkdtemp(prefix="twai_lv1_")


def commander(level, battle=FIELD, name="plans"):
    lg = []
    path = os.path.join(gdir, name + ".txt")
    c = G2.Commander(G2.NoBackend(), DB, gdir, lg.append, G2.NullDiag(), None, path)
    c.level = level
    c.setup_done = True
    c.tac.battle = dict(battle)
    c.tac.gabil.avail = {}
    c.tac.gabil.known = True
    return c, lg, path


def records(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


cm, lg, path = commander("easy")
cm.tick(scene(1))
first = cm.tac.plan["intent"]
cm.tick(scene(2))
cm.tick(scene(3))
recs = records(path)
check("easy: tick 1 default plan, tick 2 the local plan, logged once", first.startswith("Default plan")
      and cm.tac.plan["intent"] == plan["intent"] and sum(1 for x in lg if x.startswith("LP1: local start plan: ")) == 1
      and not any(x.startswith("LP1 error") for x in lg), (first, [x for x in lg if x.startswith("LP1")]))
check("plan log: one record, source local, Claude's record keys, answer = decide, no warnings", len(recs) == 1
      and recs[0]["source"] == "local" and recs[0]["answer"] == plan and recs[0]["warnings"] == []
      and {"plan", "time", "asked_tick", "tick", "latency", "why", "briefing", "answer", "warnings", "tokens"} <= set(recs[0])
      and three(recs[0]["situation"]["matchup"]["table"]) == want, recs[:1])
check("easy does not wait for a start plan (no hold, no Claude question)", not cm.hold_s(scene(4))
      and cm.pending is None and not any("holds its place" in x for x in lg))
ch, lgh, pathh = commander("hard", name="plans_hard")   # level hard, Claude failed (NoBackend): stays as it was
for k in (1, 2, 3):
    ch.tick(scene(k))
check("level hard with no Claude: no local plan", ch.tac.plan["intent"].startswith("Default plan")
      and not records(pathh) and not any(x.startswith("LP1") for x in lgh))
res = []
for name, b, city in (("siege", dict(FIELD, kind="siege"), None), ("village", dict(FIELD, kind="settlement"), None),
                      ("ambush", dict(FIELD, kind="ambush"), None), ("city", FIELD, {"name": "x"})):
    c, lgx, px = commander("easy", b, "plans_" + name)
    c.tac.city = city
    __import__("twai_ambush2").AM1_ON = name != "ambush"   # AM1 gives ambush its own local plan (test_twai_am1)
    for k in (1, 2, 3):
        c.tick(scene(k))
    if name in ("siege", "village") and __import__("twai_battlefield").open_sally(c.tac):   # SO1b: open-ground sally
        res.append((name, bool(records(px))))   # = a plain field battle: LV1 makes its local plan
        continue
    res.append((name, c.tac.plan["intent"].startswith("Default plan") and not records(px)
                and any(x.startswith("LP1: no local start plan") for x in lgx)))
__import__("twai_ambush2").AM1_ON = True
for kind in ("siege", "settlement", "naval", "ambush", None):   # the gate itself, without the SO1 sally out turn
    tg = tactician([])
    tg.battle = dict(FIELD, kind=kind)
    res.append((kind, not LP.plain_field(tg)[0]))
res.append(("field", LP.plain_field(tac)[0]))
check("siege, village (both via SO1 sally out), ambush, settlement map, naval, unknown: no local plan (logged)",
      all(ok for _n, ok in res), res)
cb, lgb, pb = commander("easy", dict(FIELD, battle_type="land_bridge"), "plans_bridge")   # fix 24.11.
for k in (1, 2, 3):
    cb.tick(scene(k))
check("fix 24.11.: battle_type land_bridge or missing (kind field): no local plan, the real type logged",
      cb.tac.plan["intent"].startswith("Default plan") and not records(pb)
      and any(x.startswith("LP1: no local start plan (battle type land_bridge, maybe a river crossing")
              for x in lgb) and not LP.plain_field(type("B", (), {"battle": {"kind": "field"}, "city": None})())[0],
      [x for x in lgb if x.startswith("LP1")])
LP.LP1_ON = False
co, lgo, po = commander("easy", name="plans_off")
for k in (1, 2, 3):
    co.tick(scene(k))
LP.LP1_ON = True
check("switch LP1_ON off: no local plan", co.tac.plan["intent"].startswith("Default plan") and not records(po)
      and not any(x.startswith("LP1") for x in lgo))

# --- 4. other situations: defend posture, no pikes and no enemy riders
sd = copy.deepcopy(sit)
sd["default_plan"]["posture"] = "defend"
pd = LP.decide(sd)
check("posture defend (field.5): kept, no cavalry attack task, the pikes still held off",
      pd["posture"] == "defend" and not [t for t in pd["tasks"] if t["action"] == "attack"]
      and [t["unit"] for t in pd["tasks"] if t["action"] == "hold_off"] == ["A1.3"], pd["tasks"])
sn = copy.deepcopy(sit)
sn["his"] = [e for e in sn["his"] if e["id"] in ("E1.3", "E1.4")]
for e in sn["his"]:
    e["general"] = False
pn = LP.decide(sn)
check("no pikes, no riders: no hold_off, no escort, the block on the levies", not [t for t in pn["tasks"]
      if t["action"] == "hold_off"] and "escort" not in pn and {p["unit"]: p["enemy"] for p in pn["opposite"]}.get("A1.2")
      == "E1.3", pn)

print("LV1: %d checks, %d fails" % (num[0], len(fails)))
raise SystemExit(len(fails))
