"""test_twai_lv2.py - LV2: local reviews for level easy (twai_localreview.py, adapter twai_dev/tools/lv3_adapter.py).

Gold: Claude's reviews 2 to 6 of session 20261124_190959 (hard, won 73:27) from the LV3a corpus
(testdata/lv3_situations.json) through the adapter: review must give the same kind of decision. The whole corpus: no
crash, no attack into a spear or pike front. Live: the Commander at level easy on the plan 3 situation rebuilt as a
state dict (types from twai_units.json, as test_twai_lv1): the review is applied, set_plan gives no warning, the plans
log gets source local; level hard, a siege and the switch off give no local review; the C0r losses trigger at easy.
Start: python twai_dev\\tests\\test_twai_lv2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import json
import math
import os
import tempfile

import lv3_adapter as A
import twai_general2 as G2
import twai_localplan as LP
import twai_localreview as LR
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


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def att(ans):
    return {(d["unit"], d.get("target"), d.get("attack_from")) for d in ans["directives"] if d["action"] == "attack"}


def front_ok(sit, ans, why=()):
    """No rider attack on a spear or pike unit and no foot attack on a pike or phalanx unit without attack_from flank or
    rear (LV4: plain spear fronts are open to foot); no foot onto riders, except plain spears on a rider in melee."""
    his = {e["id"]: e for e in sit["his"]}
    own = {u["id"]: u for u in sit["own"]}
    rv = LR._Review(sit, list(why))
    bad = []
    for d in ans["directives"]:
        if d["action"] != "attack":
            continue
        e, u = his.get(d["target"]), own.get(d["unit"])
        if e is None or u is None:
            bad.append(("unknown", d))
        elif (LR.spearish(e) if LR.mounted(u) else LR.hard_front(e)) and d.get("attack_from") not in ("flank", "rear"):
            bad.append(("front", d))
        elif LR.mounted(e) and not LR.mounted(u) and not (LR.plain_spear(u) and rv.fighting(e)):
            bad.append(("foot on riders", d))
    return bad


# --- 1. adapter and gold reviews (20261124_190959 plans 2 to 6)
RECS = A.load()
GOLD = {r["plan"]: r for r in RECS if r["session"] == "20261124_190959" and r["battle"] == 1}
S = {p: A.from_corpus(GOLD[p], db=DB, records=RECS) for p in range(2, 7)}
AN = {p: LR.review(S[p], GOLD[p]["why"]) for p in range(2, 7)}
s3 = S[3]
check("adapter: LV1 keys from the start record, LV2 keys from the review, power by unit name, JSON round trip",
      s3["matchup"]["table"]["A1.2"]["E1.3"]["result"] == "even" and s3["default_plan"]["roles"]["A1.4"] == "line2"
      and s3["opposite"] == {"A1.2": "E1.3"} and s3["escort"] == "A1.4" and s3["battle_state"]["label"] == "critical"
      and all(u["power"] for u in s3["own"] + s3["his"]) and {"melee_with", "state", "mounted"} <= set(s3["own"][1])
      and json.loads(json.dumps(s3)) == s3, (s3["opposite"], s3["escort"], [u["power"] for u in s3["own"]]))
ev = LR.parse_why(GOLD[4]["why"])
check("parse_why: outnumbered with attackers and free units, idle, the wavering change",
      ev["out"][0] == ("A1.2", ["E1.2", "E1.3", "E1.4"], ["A1.3"]) and ev["idle"] == ["A1.3"] and len(ev["change"]) == 1
      and LR.parse_why(GOLD[2]["why"])["broken"][0][0::2] == ("A1.5", "E1.4"), ev)
a2 = AN[2]
mv = a2["directives"][0] if a2["directives"] else {}
e14 = next(e["pos"] for e in S[2]["his"] if e["id"] == "E1.4")
a15 = next(u["pos"] for u in S[2]["own"] if u["id"] == "A1.5")
check("plan 2 (lost javelin duel): only A1.5 moves, away from E1.4 out of its range, 150 m from every enemy",
      len(a2["directives"]) == 1 and mv.get("unit") == "A1.5" and mv.get("action") == "move"
      and dist((mv["x"], mv["z"]), e14) > dist(a15, e14) + 85 and a2["keep_plan"] is True
      and all(dist((mv["x"], mv["z"]), e["pos"]) >= 150 for e in S[2]["his"]), a2)
check("plan 3 (A1.2 outnumbered): the free A1.3 onto the extra attacker E1.2 from the flank",
      ("A1.3", "E1.2", "flank") in att(AN[3]), AN[3])
check("plan 3: A1.4 onto E1.3 (from the flank), A1.5 binds his free shock general E1.1 with javelins",
      ("A1.4", "E1.3", "flank") in att(AN[3]) and ("A1.5", "E1.1", None) in att(AN[3]), AN[3])
s3n = copy.deepcopy(s3)
s3n["own"] = [u for u in s3n["own"] if u["id"] != "A1.5"]
check("never strip the escort: without a javelin binder for E1.1 the escort A1.4 gets no job",
      not [d for d in LR.review(s3n, GOLD[3]["why"])["directives"] if d["unit"] == "A1.4"], LR.review(s3n, GOLD[3]["why"]))
check("plan 4: A1.5 into the rear of his general E1.1 (bound by our general), A1.4 onto the shaken E1.3",
      ("A1.5", "E1.1", "rear") in att(AN[4]) and ("A1.4", "E1.3", "flank") in att(AN[4]), AN[4])
s4a = dict(S[4], abilities={"inspire": True, "rally": False})
check("plan 4: inspire only when the engine says it is ready (corpus: unknown, none)",
      {"unit": "A1.1", "action": "ability", "ability": "inspire"} in LR.review(s4a, GOLD[4]["why"])["directives"]
      and not [d for d in AN[4]["directives"] if d["action"] == "ability"]
      and not [d for d in LR.review(dict(S[4], abilities={"inspire": False}), GOLD[4]["why"])["directives"]
               if d["action"] == "ability"])
check("plan 5: A1.3 onto E1.3 from the flank, A1.5 into the rear of the worn E1.1 (as Claude)",
      att(AN[5]) == {("A1.3", "E1.3", "flank"), ("A1.5", "E1.1", "rear")}, AN[5])
check("plan 6 (won): A1.5 and A1.1 into the rear of the last bound foot E1.3, nobody on the fleeing E1.1",
      att(AN[6]) == {("A1.5", "E1.3", "rear"), ("A1.1", "E1.3", "rear")}
      and not [d for d in AN[6]["directives"] if d.get("target") == "E1.1"], AN[6])
ss = copy.deepcopy(S[3])
check("review is pure: same answer twice, the situation unchanged",
      LR.review(S[3], GOLD[3]["why"]) == AN[3] and S[3] == ss)
bad, errs, n = [], [], 0
for r in RECS:
    if r["kind"] != "review":
        continue
    try:
        sx = A.from_corpus(r, db=DB, records=RECS)
        ax = LR.review(sx, r["why"])
        n += 1
        bad += [(r["session"], r["plan"], b) for b in front_ok(sx, ax, r["why"])]
        if ax["keep_plan"] is not True or any(d["action"] not in ("attack", "move", "ability") for d in ax["directives"]):
            bad.append((r["session"], r["plan"], "format"))
    except Exception as ex:  # noqa
        errs.append((r["session"], r["plan"], repr(ex)))
check("whole corpus (%d reviews): no crash, keep_plan true, no foot or rider into a spear or pike front" % n,
      n >= 150 and not errs and not bad, (errs[:3], bad[:5]))
check("gold plans 2 to 6: no directive into a spear or pike front", not any(front_ok(S[p], AN[p], GOLD[p]["why"]) for p in S))

# --- 2. live: Commander at level easy (20261124_190959, the plan 3 situation; A1.2 in melee with E1.2 and E1.3)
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
    us = []
    for uid, (typ, kind) in TYPES.items():
        us.append({"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(pos[uid][0]),
                   "z": float(pos[uid][1]), "bearing": 184.0 if uid[0] == "E" else 0.0, "men": men[uid],
                   "routing": False, "moving": False, "visible": True, "ammo": ammo.get(uid),
                   "general": uid.endswith(".1"), "width": 30.0, "hidden": False, "under_fire": False, "range": None,
                   "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None})
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


gdir = tempfile.mkdtemp(prefix="twai_lv2_")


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


def run(c, crit=True):
    for k in (1, 2, 3):
        c.tick(scene(k))
    first = (c.tac.last_ask, len(records(c.plan_log)))
    if crit:
        c.tac.ask("Battle state critical: balance 63:37 (test)")
    c.tick(scene(229, POS3, MEN3, AMMO3))
    return first


cm, lg, path = commander("easy")
first = run(cm)
recs = records(path)
rv = [x for x in lg if x.startswith("LR1: local review (")]
check("easy: tick 2 local start plan, tick 3 the review clock starts (asked, no review)",
      first == (3, 1) and len(rv) == 1 and not any(x.startswith("LR1 error") for x in lg),
      (first, [x for x in lg if x.startswith(("LR1", "LP1"))]))
dirs = {u: (d.get("target"), d.get("attack_from")) for u, (d, _u, _t) in cm.tac.directives.items()}
# LR1b 06.12.: FR1 finds both ways round the pikes E1.2 blocked for A1.3 (E1.1, E1.3, E1.4): A1.3 takes E1.3 instead
check("easy tick 229: the review gives A1.3 on E1.3 (flank, LR1b: E1.2 blocked both ways round), A1.4 on E1.3 "
      "(flank), A1.5 binds E1.1, all applied",
      dirs.get("A1.3") == ("E1.3", "flank") and dirs.get("A1.4") == ("E1.3", "flank") and dirs.get("A1.5") == ("E1.1", None)
      and rv and rv[0].startswith("LR1: local review (Battle state critical"), (dirs, rv, [x for x in lg if "LR1" in x]))
check("set_plan accepts the local answer without warnings", len(recs) == 2 and recs[1]["warnings"] == []
      and not any(x.startswith("LR1:    Note") for x in lg), (recs[1]["warnings"] if len(recs) > 1 else recs))
r2 = recs[1] if len(recs) > 1 else {}
check("plans log: record 2, source local, Claude's keys, the why list, the live situation with LV2 keys",
      r2.get("plan") == 2 and r2.get("source") == "local" and r2.get("why", [""])[0].startswith("Battle state critical")
      and {"plan", "time", "asked_tick", "tick", "latency", "why", "briefing", "answer", "warnings", "tokens"} <= set(r2)
      and r2["answer"]["keep_plan"] is True and r2["situation"]["escort"] == "A1.4"
      and next(u for u in r2["situation"]["own"] if u["id"] == "A1.2")["melee_with"] == ["E1.2", "E1.3"]
      and "matchup" in r2["situation"], {k: r2.get(k) for k in ("plan", "source", "why")})
check("live situation: LP.decide still runs on it (LV1 schema kept, keys only added)",
      bool(LP.decide(r2.get("situation") or {}).get("opposite")))
cm.tick(scene(230, POS3, MEN3, AMMO3))
check("no second review on the next tick without a new reason", len(records(path)) == 2)

# LV4 (owner answer 6, common.12): an unreachable plan task goes back to its role; the review gives that unit no job
w3 = GOLD[3]["why"] + ["Plan task broken: A1.3 (E1.2 unreachable: pike front, 12:00:00)"]
a3u = LR.review(S[3], w3)
check("LV4 unreachable (pure): plan 3 with A1.3's task unreachable: A1.3 gets no job (else E1.2 flank), A1.4 takes "
      "E1.2 instead, A1.5 still binds E1.1", not [d for d in a3u["directives"] if d["unit"] == "A1.3"]
      and ("A1.3", "E1.2", "flank") in att(AN[3]) and ("A1.4", "E1.2", "flank") in att(a3u)
      and ("A1.5", "E1.1", None) in att(a3u), a3u)
cu, lgu, pu = commander("easy", name="plans_unreach")
for k in (1, 2, 3):
    cu.tick(scene(k))
cu.tac.set_plan({"intent": "test", "keep_plan": True, "tasks": [{"unit": "A1.3", "action": "attack", "target": "E1.1"}]},
                scene(60, POS3, MEN3, AMMO3))
for k in range(60, 75):
    cu.tick(scene(k, POS3, MEN3, AMMO3))
lru = [x for x in lgu if x.startswith("LR1: local review (Plan task broken: A1.3 (E1.1 unreachable")]
gu = [g.get("name") for g in cu.tac.last_groups if "A1.3" in g.get("units", [])]
check("LV4 unreachable (live, easy): PT1 ends A1.3's task on E1.1, the local review on that why gives A1.3 no job, "
      "A1.3 is back in its line 1 group", any(x.startswith("PT1: A1.3 task E1.1 unreachable") and "task ended" in x
                                               for x in lgu)
      and lru and not any(x.startswith("LR1:    A1.3 ") for x in lgu) and cu.tac.roles.get("A1.3") == "line1"
      and gu and not str(gu[0]).startswith(("Plan:", "Claude:")), (lru, gu, [x for x in lgu if "A1.3" in x][-6:]))

ch, lgh, ph = commander("hard", name="plans_hard")   # level hard, Claude failed (NoBackend): unchanged
run(ch)
check("level hard: no local review (and LR.step refuses the level)", not records(ph)
      and not any(x.startswith("LR1") for x in lgh) and LR.step(ch, scene(231, POS3, MEN3, AMMO3)) is False)
# SO1b 30.11.: the scene is a siege on open ground without a city map, which the sally check rightly turns into a
# field battle (owner rule); a real siege has its city map. The siege case is checked with the check off.
import twai_battlefield as BFG  # noqa: E402
_fc, BFG.FIELD_CHECK_ON = BFG.FIELD_CHECK_ON, False
cs, lgs, pss = commander("easy", dict(FIELD, kind="siege"), "plans_siege")
run(cs)
BFG.FIELD_CHECK_ON = _fc
# LR1 fix 15.12.: a siege event gets one "LR1 fix: siege ... has no local re-plan yet" log line (twai_localevent), no review
check("siege at level easy: no local start plan, no local review", not records(pss)
      and not any(x.startswith("LR1") and not x.startswith("LR1 fix:") for x in lgs) and "_lr1" not in cs.__dict__)
LR.LR1_ON = False
co, lgo, po = commander("easy", name="plans_off")
run(co)
LR.LR1_ON = True
check("switch LR1_ON off: the local start plan only, no review", len(records(po)) == 1
      and not any(x.startswith("LR1") for x in lgo))

ct, lgt, pt = commander("easy", name="plans_c0r")   # C0r losses trigger at easy (twai_reviewtrig checks)
for k in (1, 2, 3):
    ct.tick(scene(k))
ct.tac.last_ask = 100
s = LR._state(ct)
ct.tac.ask_reasons = []
LR._triggers(ct, scene(100, POS3, MEN3, AMMO3), s)
ml = {u: (m * 6) // 10 if u[0] == "A" else m for u, m in MEN3.items()}
LR._triggers(ct, scene(161, POS3, ml, AMMO3), s)
check("C0r at easy: the losses check of twai_reviewtrig asks a local review", any(
      r.startswith("Battle state change: own army lost") for r in ct.tac.ask_reasons)
      and any(x.startswith("LR1: early review (losses)") for x in lgt), (ct.tac.ask_reasons, lgt[-3:]))

print("LV2: %d checks, %d fails" % (num[0], len(fails)))
raise SystemExit(len(fails))
