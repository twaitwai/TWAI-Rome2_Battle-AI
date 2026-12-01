"""test_twai_lv5.py - LV5: situation profile on scales for the local planner (twai_sitprofile.py).

Corpus: profile values of the gold battle 20261124_190959, of the ten unit army 20261121_101943 and of a start record
without enemy data (20261124_155201 battle 1) through lv3_adapter. Synthetic extremes: an army of riders only,
elephants, a pike wall, a much weaker army. decide and review changes driven by the profile; LV5_ON False gives
today's decisions (the profile is not even called). Live: the Commander at level easy logs "LV5: profile ..." at the
start plan and at each review (scene of test_twai_lv2). Start: python twai_dev\\tests\\test_twai_lv5.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import json
import os
import tempfile

import lv3_adapter as A
import lv3_compare as C
import twai_general2 as G2
import twai_localplan as LP
import twai_localreview as LR
import twai_sitprofile as SPF
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
num = [0]


def check(name, ok, info=""):
    num[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


RECS = A.load()


def csit(s, b, p=1):
    r = next(x for x in RECS if x["session"] == s and x["battle"] == b and x["plan"] == p)
    return A.from_corpus(r, db=DB, records=RECS)


def off(fn, *a):
    """fn(*a) with LV5_ON False and a profile that raises: today's decision, the profile never called."""
    keep, keep_p = SPF.LV5_ON, SPF.profile

    def boom(_sit):
        raise RuntimeError("profile called with LV5 off")
    SPF.LV5_ON, SPF.profile = False, boom
    try:
        return fn(*a)
    finally:
        SPF.LV5_ON, SPF.profile = keep, keep_p


# --- 1. corpus profiles
gold = csit("20261124_190959", 1)
pg = SPF.profile(gold)
check("gold 190959: power 1.69 strong (by power), cavalry 1.9 strong, missiles 3.5 very strong",
      pg["basis"] == "power" and abs(pg["power"]["raw"] - 1.69) < 0.02 and pg["power"]["word"] == "strong"
      and abs(pg["cavalry"]["raw"] - 1.9) < 0.05 and pg["cavalry"]["word"] == "strong"
      and pg["missiles"]["word"] == "very strong" and -1 <= pg["power"]["norm"] <= 1,
      {k: pg[k] for k in ("basis", "power", "cavalry", "missiles")})
check("gold: quality high (cost per man 1.75), mass even 0.96, no own pikes, his pikes about 0.3 (E1.2), his general guarded",
      pg["quality"]["word"] == "high" and abs(pg["quality"]["raw"] - 1.75) < 0.02 and abs(pg["quality"]["mass"] - 0.96)
      < 0.02 and pg["pikes"]["raw"] == 0.0 and abs(pg["pikes"]["his"] - 0.31) < 0.07
      and pg["general"]["word"] == "guarded", {k: pg[k] for k in ("quality", "pikes", "general")})
check("gold: speed from the adapter (briefing Spd run), the slowest line unit, terrain keys None (TR1)",
      pg["speed"]["mean"] is not None and pg["speed"]["slowest_line"] is not None and pg["speed"]["word"] in
      ("slow", "even", "fast") and pg["terrain"] == {"high_ground": None, "forest": None, "river": None},
      (pg["speed"], pg["terrain"]))
t = SPF.text(pg)
check("text: 'profile: power 1.7 strong, cavalry 1.9 strong, missiles 3.5 very strong, quality high, ...'",
      t.startswith("profile: power 1.7 strong, cavalry 1.9 strong, missiles 3.5 very strong, quality high, mass 1")
      and "pikes 0" in t and "his general guarded" in t, t)
p10 = SPF.profile(csit("20261121_101943", 1))
check("ten unit army 101943: pikes 0.14, elephants 1/0, mass 1.63, quality even, cavalry even",
      p10["pikes"]["raw"] == 0.14 and p10["elephants"]["own"] == 1 and p10["elephants"]["his"] == 0
      and abs(p10["quality"]["mass"] - 1.63) < 0.02 and p10["quality"]["word"] == "even"
      and p10["cavalry"]["word"] == "even", SPF.text(p10))
s0 = csit("20261124_155201", 1)
p0 = SPF.profile(s0)
check("no enemy data (155201 b1): power and cavalry unknown, nothing weighs, decide as without LV5",
      p0["power"]["raw"] is None and p0["power"]["word"] == "unknown" and p0["cavalry"]["word"] == "unknown"
      and SPF.effects(p0, "start") == [] and LP.decide(s0) == off(LP.decide, s0), SPF.text(p0))


# --- 2. synthetic extremes
def U(i, cls, arm, men=100, power=500.0, pos=(0, 0), speed=4.0, **kw):
    d = {"id": i, "name": i, "class": cls, "arm": arm, "men": men, "power": power, "pos": list(pos),
         "general": False, "missile": cls in ("missile_inf", "missile_cav"), "ammo": None, "pike": cls == "pike phalanx",
         "block": cls in ("pike phalanx", "spear phalanx"),
         "mounted": cls in ("shock_cav", "melee_cav", "missile_cav", "general", "chariot"), "speed": speed}
    d.update(kw)
    return d


def S(own, his, roles=None, table=None, posture="attack", **kw):
    lines = {"yours": [{"unit": u["id"], "offset": u["pos"][0]} for u in own],
             "his": [{"unit": e["id"], "offset": e["pos"][0]} for e in his]}
    s = {"version": 1, "kind": "field", "side": "attack", "own": own, "his": his, "enemy_general": None,
         "enemy_facing": {}, "forces": {}, "lines": lines, "matchup": {"columns": [e["id"] for e in his],
                                                                      "table": table or {}},
         "default_plan": {"roles": roles or {}, "hammer_side": "both", "posture": posture, "min_reserve": 0}}
    s.update(kw)
    return s


riders = S([U("A1.1", "general", "generals", 60, 900, (0, -200), 10, general=True)]
           + [U("A1.%d" % k, "shock_cav", "cavalry", 80, 700, (k * 30, -180), 10) for k in (2, 3, 4)],
           [U("E1.%d" % k, "spear_inf", "spears_and_pikes", 160, 400, (k * 30, 200), 4) for k in (1, 2, 3)])
pr = SPF.profile(riders)
check("extreme, riders only: cavalry share 1.0, superiority capped (he has none) very strong, speed fast, outruns",
      pr["cavalry"]["share"] == 1.0 and pr["cavalry"]["raw"] == SPF.CAP and pr["cavalry"]["word"] == "very strong"
      and pr["speed"]["word"] == "fast" and pr["speed"]["outruns"] is True, (pr["cavalry"], pr["speed"]))
ele = S([U("A1.1", "general", "generals", 60, 900, general=True), U("A1.2", "elephant", "elephants_and_chariots", 12,
                                                                      1200)],
        [U("E1.1", "chariot", "elephants_and_chariots", 40, 600), U("E1.2", "melee_inf", "melee_foot", 160, 400)])
pe = SPF.profile(ele)
check("extreme, elephants and chariots: own elephants 1 (share 0.57), his chariots 1, chariots count as shock",
      pe["elephants"]["own"] == 1 and abs(pe["elephants"]["raw"] - 0.57) < 0.01 and pe["chariots"]["his"] == 1
      and pe["shock"]["his"] == 600 and "elephants 1/0" in SPF.text(pe), SPF.text(pe))
wall = S([U("A1.1", "general", "generals", 60, 900, general=True)]
         + [U("A1.%d" % k, "pike phalanx", "spears_and_pikes", 200, 800, speed=3) for k in (2, 3, 4)],
         [U("E1.%d" % k, "melee_inf", "melee_foot", 160, 500, speed=4) for k in (1, 2, 3)])
pw_ = SPF.profile(wall)
check("extreme, pike wall: own pikes 0.91 of the men, blocks the same, speed slow, quality high",
      abs(pw_["pikes"]["raw"] - 0.91) < 0.01 and pw_["pikes"]["block"] == pw_["pikes"]["raw"]
      and pw_["speed"]["word"] == "slow" and pw_["quality"]["word"] == "high", (pw_["pikes"], pw_["speed"]))

# a much weaker army: 7 own units against a strong enemy
WROLES = {"A1.%d" % k: ("line1" if k < 6 else "line2") for k in range(2, 9)}
weak = S([U("A1.1", "general", "generals", 60, 300, (0, -220), general=True)]
         + [U("A1.%d" % k, "melee_inf", "melee_foot", 100, 150, (k * 20 - 100, -200)) for k in range(2, 9)],
         [U("E1.%d" % k, "melee_inf", "melee_foot", 160, 600, (k * 30 - 100, 200)) for k in range(1, 6)],
         roles=WROLES, posture="defend")
pwk = SPF.profile(weak)
dw, dw0 = LP.decide(weak), off(LP.decide, weak)
rw, rw0 = ({r["unit"]: r["role"] for r in d["roles"]} for d in (dw, dw0))
check("much weaker army (power 0.45 very weak): the line 2 unit nearest the centre A1.6 becomes the reserve, "
      "min_reserve 1 (LV5 off: no reserve), the PS1 posture stays defend",
      pwk["power"]["word"] == "very weak" and dw["min_reserve"] == 1 and rw.get("A1.6") == "reserve"
      and dw0["min_reserve"] == 0 and "reserve" not in rw0.values() and dw["posture"] == dw0["posture"] == "defend",
      (SPF.text(pwk), dw["min_reserve"], rw, dw0["min_reserve"]))

# --- 3. decide weighed by the profile
CROLES = {"A1.2": "line1", "A1.3": "line2", "A1.4": "hammer_left"}


def cav_scene(his_cav_power, his_rider_x=-120):
    own = [U("A1.1", "general", "generals", 60, 600, (0, -230), 10, general=True),
           U("A1.2", "melee_inf", "melee_foot", 160, 500, (0, -200)),
           U("A1.3", "spear_inf", "spears_and_pikes", 160, 400, (20, -240)),
           U("A1.4", "shock_cav", "cavalry", 80, 600, (-80, -200), 10)]
    his = [U("E1.1", "melee_inf", "melee_foot", 160, 450, (0, 200)),
           U("E1.2", "missile_inf", "missile_foot", 120, 300, (10, 230)),
           U("E1.3", "shock_cav", "cavalry", 80, his_cav_power, (his_rider_x, 200), 10)]
    table = {a["id"]: {e["id"]: {"result": "wins", "catch": "y"} for e in his} for a in own}
    return S(own, his, roles=CROLES, table=table)


strong_his = cav_scene(2400)    # his riders 2400 against our 1200 (rider and general): cavalry 0.5
even_his = cav_scene(600)
ds, ds0, de = LP.decide(strong_his), off(LP.decide, strong_his), LP.decide(even_his)
check("his riders twice ours: no rider start task on his missiles (LV5 off: A1.4 attacks E1.2)",
      not any(t["unit"] == "A1.4" for t in ds["tasks"]) and any(t["unit"] == "A1.4" and t["target"] == "E1.2"
                                                               for t in ds0["tasks"]), (ds["tasks"], ds0["tasks"]))
check("his riders weaker: the rider task stays (A1.4 on the missiles E1.2), the escort stays (cover 2.0 or less)",
      any(t["unit"] == "A1.4" and t["target"] == "E1.2" for t in de["tasks"]) and de.get("escort") == "A1.3",
      (de["tasks"], de.get("escort")))
check("his riders twice ours and all on his left wing: the hammer goes right (LV5 off: left, the side of our riders)",
      ds["hammer_side"] == "right" and ds0["hammer_side"] == "left", (ds["hammer_side"], ds0["hammer_side"]))
tiny = cav_scene(100)           # our cover 16 times his shock riders; the spears A1.3 stand in line 1, line 2 has none
tiny["default_plan"]["roles"] = dict(CROLES, **{"A1.3": "line1", "A1.5": "line2"})
tiny["own"].append(U("A1.5", "melee_inf", "melee_foot", 160, 400, (40, -240)))
tiny["matchup"]["table"]["A1.5"] = {e["id"]: {"result": "wins", "catch": "y"} for e in tiny["his"]}
dt, dt0 = LP.decide(tiny), off(LP.decide, tiny)
check("cover 16 times his shock riders: the spear swap and the escort A1.3 stay (spears.13 is a hard limit)",
      dt.get("escort") == dt0.get("escort") == "A1.3" and dt["roles"] == dt0["roles"]
      and SPF.profile(tiny)["shock"]["raw"] >= 4, (dt.get("escort"), dt["roles"], SPF.profile(tiny)["shock"]))

# --- 4. review weighed by the profile: losing, the foot holds the line, riders still finish
own_r = [U("A1.1", "general", "generals", 60, 600, (0, -150), general=True),
         U("A1.2", "melee_inf", "melee_foot", 100, 300, (0, -10), melee_with=["E1.1"], role="line1"),
         U("A1.3", "melee_inf", "melee_foot", 100, 300, (60, -40), role="line1")]
his_r = [U("E1.1", "melee_inf", "melee_foot", 160, 600, (0, 10), melee_with=["A1.2"],
           state={"word": "wavering", "break": 60, "morale": "shaken"}),
         U("E1.2", "melee_inf", "melee_foot", 160, 600, (200, 60))]
TR = {a["id"]: {e["id"]: {"result": "wins", "catch": "y"} for e in his_r} for a in own_r}
lose = S(copy.deepcopy(own_r), copy.deepcopy(his_r), table=TR, battle_state={"label": "critical", "balance": [38, 62],
                                                                             "lost_per_minute": [6.0, 2.0]})
win = copy.deepcopy(lose)
win["battle_state"] = {"label": "ahead", "balance": [60, 40], "lost_per_minute": [1.0, 3.0]}
win["his"][1]["power"] = 100.0
win["his"][0]["power"] = 200.0
why = ["Battle state critical: balance 38:62 (test)"]
al, al0, aw = LR.review(lose, why), off(LR.review, lose, why), LR.review(win, why)
check("losing (balance 38, losses 3 times his): the foot A1.3 holds the line (LV5 off: A1.3 finishes E1.1)",
      not any(d["unit"] == "A1.3" for d in al["directives"])
      and any(d["unit"] == "A1.3" and d["target"] == "E1.1" for d in al0["directives"]), (al, al0))
check("not losing (balance 60): A1.3 finishes the shaken E1.1 as before",
      any(d["unit"] == "A1.3" and d["target"] == "E1.1" for d in aw["directives"]), aw)
rid = copy.deepcopy(lose)
rid["own"].append(U("A1.4", "shock_cav", "cavalry", 60, 400, (-60, -40), 10, role="hammer_left"))
rid["matchup"]["table"]["A1.4"] = {e["id"]: {"result": "wins", "catch": "y"} for e in his_r}
ar = LR.review(rid, why)
check("losing: a rider still finishes the shaken E1.1, the foot stays",
      any(d["unit"] == "A1.4" and d["target"] == "E1.1" for d in ar["directives"])
      and not any(d["unit"] == "A1.3" for d in ar["directives"]), ar)
check("losing(): two signs or balance under 40; one sign alone is not losing; no battle data is None",
      SPF.losing({"battle": {"balance": [42, 58], "lost_per_minute": [5.0, 1.0]}, "power": {"raw": 1.2}}) is True
      and SPF.losing({"battle": {"balance": [39, 61]}, "power": {"raw": 1.5}}) is True
      and SPF.losing({"battle": {"balance": [63, 37], "lost_per_minute": [2.5, 1.0]}, "power": {"raw": 1.7}}) is False
      and SPF.losing({"battle": {}, "power": {"raw": 0.5}}) is None)

# --- 5. switch off and the corpus: today's decisions, the compare column
same = True
for r in RECS:
    sit = A.from_corpus(r, db=DB, records=RECS)
    a = LP.decide(sit) if r["kind"] == "start" else LR.review(sit, r.get("why") or [])
    b = off(LP.decide, sit) if r["kind"] == "start" else off(LR.review, sit, r.get("why") or [])
    same = same and a == b
check("LV5 off: decide and review run without the profile; on the 204 corpus records LV5 on decides the same "
      "(the corpus holds no case where a profile rule fires)", same)
RES = C.run(RECS, DB)
bk = C.buckets(RES["rows"], "review", C.REVIEW_CATS)
check("lv3_compare: a profile column and a bucket per row, bucket counts add up, local mistakes stay 0",
      all(x.get("profile", "").startswith("profile: ") and x.get("bucket") for x in RES["rows"])
      and sum(v["_n"] for v in bk.values()) == sum(1 for x in RES["rows"] if x["kind"] == "review")
      and all(a == 0 for a, _b in C.mistake_counts(RES["rows"]).values()), C.mistake_counts(RES["rows"]))

# --- 6. live: the Commander at level easy logs the profile at the start plan and at each review (test_twai_lv2 scene)
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("AOR_10_Greek_Colonist_Levies", "inf"),
         "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged")}
POS0 = {"A1.1": (7, -260), "A1.2": (-7, -192), "A1.3": (14, -215), "A1.4": (29, -194), "A1.5": (-31, -193),
        "E1.1": (69, 239), "E1.2": (31, 215), "E1.3": (-11, 236), "E1.4": (30, 238)}
MEN0 = {"A1.1": 75, "A1.2": 150, "A1.3": 150, "A1.4": 150, "A1.5": 75, "E1.1": 75, "E1.2": 192, "E1.3": 225, "E1.4": 132}
AMMO0 = {"A1.3": 150.0, "A1.4": 150.0, "A1.5": 375.0, "E1.2": 0.0, "E1.4": 792.0}
POS3 = {"A1.1": (1, -104), "A1.2": (-14, -25), "A1.3": (16, -55), "A1.4": (-26, -80), "A1.5": (-94, -111),
        "E1.1": (-76, 5), "E1.2": (-2, -8), "E1.3": (-26, -8), "E1.4": (-4, 22)}
MEN3 = dict(MEN0, **{"A1.5": 68, "E1.4": 109})
AMMO3 = {"A1.3": 0.0, "A1.4": 150.0, "A1.5": 81.0, "E1.2": 0.0, "E1.4": 27.0}
FIELD = {"kind": "field", "ai": "attacker", "battle_type": "land_normal",
         "text": "BATTLE TYPE FIELD BATTLE: you attack, the player defends."}


def scene(tick, pos=POS0, men=MEN0, ammo=AMMO0):
    us = [{"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(pos[uid][0]), "z": float(pos[uid][1]),
           "bearing": 184.0 if uid[0] == "E" else 0.0, "men": men[uid], "routing": False, "moving": False,
           "visible": True, "ammo": ammo.get(uid), "general": uid.endswith(".1"), "width": 30.0, "hidden": False,
           "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": None,
           "ability": None} for uid, (typ, kind) in TYPES.items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


gdir = tempfile.mkdtemp(prefix="twai_lv5_")


def live(name):
    lg = []
    path = os.path.join(gdir, name + ".txt")
    c = G2.Commander(G2.NoBackend(), DB, gdir, lg.append, G2.NullDiag(), None, path)
    c.level = "easy"
    c.setup_done = True
    c.tac.battle = dict(FIELD)
    c.tac.gabil.avail = {}
    c.tac.gabil.known = True
    for k in (1, 2, 3):
        c.tick(scene(k))
    c.tac.ask("Battle state critical: balance 63:37 (test)")
    c.tick(scene(229, POS3, MEN3, AMMO3))
    with open(path, encoding="utf-8") as f:
        recs = [json.loads(x) for x in f if x.strip()]
    return lg, recs


lg, recs = live("on")
lv5 = [x for x in lg if x.startswith("LV5")]
check("live easy: 'LV5: profile: power ...' once after the start plan and once after the review, no LV5 error",
      len(lv5) == 2 and all(x.startswith("LV5: profile: power ") for x in lv5)
      and lg.index(lv5[0]) == lg.index(next(x for x in lg if x.startswith("LP1: local start plan"))) + 1
      and any(x.startswith("LR1: local review") for x in lg), [x for x in lg if x.startswith(("LV5", "LP1", "LR1"))])
r1 = recs[0]["situation"] if recs else {}
r2 = recs[1]["situation"] if len(recs) > 1 else {}
check("plans log: the start and review records keep the raw profile; live units carry mounted, the review "
      "battle_state lost_per_minute",
      (r1.get("profile") or {}).get("power", {}).get("raw") is not None and "profile" in r2
      and all("mounted" in u for u in r1.get("own", [])) and "lost_per_minute" in (r2.get("battle_state") or {}),
      (r1.get("profile"), (r2.get("battle_state") or {})))
SPF.LV5_ON = False
try:
    lg0, recs0 = live("off")
finally:
    SPF.LV5_ON = True
check("live with LV5_ON False: no LV5 line, the same start plan and review as with LV5 on",
      not any(x.startswith("LV5") for x in lg0) and len(recs0) == len(recs) == 2
      and [x["answer"] for x in recs0] == [x["answer"] for x in recs], [x for x in lg0 if "LV5" in x])

print("LV5: %d checks, %d fails" % (num[0], len(fails)))
raise SystemExit(len(fails))
