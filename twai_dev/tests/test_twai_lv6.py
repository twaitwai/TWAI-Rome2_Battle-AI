"""test_twai_lv6.py - LV6: Python base plan for levels normal and hard, Claude improves it (twai_basecall.py).

Scene of session 20261124_190959 (as test_twai_lv2: start positions, then the plan 3 situation with A1.2 in melee with
E1.2 and E1.3). A fake Claude backend whose ask waits for an Event, so the test sees the army before Claude's answer.
Checks: switch off changes nothing; switch on at hard: the base start plan runs before the answer, the briefing holds
the base block, Claude's answer replaces it, a failed Claude keeps it, a review gets the base review first; easy, siege
and other battle kinds unchanged. Start: python twai_dev\\tests\\test_twai_lv6.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import tempfile
import threading

import lv3_compare as LC
import twai_basecall as BC
import twai_general2 as G2
import twai_localplan as LP
import twai_quickask as QA
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
QA.QUICKASK_ON = False      # no real quick claude process in a test
BC.LV6B_ON = False          # LV6b pinned off: this test measures LV6's plain field base and the old start hold exactly
fails = []
num = [0]


def check(name, ok, info=""):
    num[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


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
SIEGE = {"kind": "siege", "ai": "defender", "battle_type": "settlement_standard",
         "text": "BATTLE TYPE SIEGE: you defend."}
HEAD_P = "PYTHON BASE PLAN (computed by the engine, improve it where you see better; keep what is right)"
HEAD_R = "PYTHON BASE REVIEW"


def scene(tick, pos=POS0, men=MEN0, ammo=AMMO0, phase="battle"):
    us = []
    for uid, (typ, kind) in TYPES.items():
        us.append({"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(pos[uid][0]),
                   "z": float(pos[uid][1]), "bearing": 184.0 if uid[0] == "E" else 0.0, "men": men[uid],
                   "routing": False, "moving": False, "visible": True, "ammo": ammo.get(uid),
                   "general": uid.endswith(".1"), "width": 30.0, "hidden": False, "under_fire": False, "range": None,
                   "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None})
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": phase, "last_seq": None}


class Fake:
    """Claude backend whose ask waits for go (an Event) and returns answer (a plan dict, or None with err)."""
    model, exe, usage, tokens = "opus", None, None, None

    def __init__(self, answer, err=None):
        self.answer, self.err, self.go, self.asked = answer, err, threading.Event(), []

    def start(self):
        pass

    def stop(self):
        pass

    def ask(self, text, timeout=None):
        self.asked.append(text)
        self.go.wait(5)
        return (json.loads(json.dumps(self.answer)) if isinstance(self.answer, dict) else self.answer), self.err


gdir = tempfile.mkdtemp(prefix="twai_lv6_")


def commander(level="hard", battle=FIELD, answer=None, err=None, name="plans"):
    lg = []
    path = os.path.join(gdir, name + ".txt")
    be = Fake(answer if answer is not None or err else {"intent": "Claude start plan", "keep_plan": False}, err)
    c = G2.Commander(be, DB, gdir, lg.append, G2.NullDiag(), None, path)
    c.level = level
    c.setup_done = True
    c.tac.battle = dict(battle)
    c.tac.gabil.avail = {}
    c.tac.gabil.known = True
    return c, be, lg, path


def finish(c, be):
    """Let one fake answer go, wait for its thread, take it over on the next collect."""
    be.go.set()
    if c.pending:
        c.pending[0].join(5)
    be.go.clear()


def records(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def lv6_lines(lg):
    return [x for x in lg if x.startswith("LV6")]


def block_json(text, head):
    """The JSON answer line right after the block head."""
    ls = text.splitlines()
    i = next((k for k, x in enumerate(ls) if x.startswith(head)), None)
    return json.loads(ls[i + 1]) if i is not None and i + 1 < len(ls) else None


# --- 1. switch off: nothing changes at any level
BC.LV6_ON = False
c0, be0, lg0, p0 = commander("hard", name="off")
c0.tick(scene(1))
check("off, hard: the start is asked, no base plan applied, no LV6 line", c0.pending is not None and c0.tac.plan is not None
      and not c0.tac.plan.get("intent", "").startswith("Hold") and not lv6_lines(lg0)
      and "PYTHON BASE" not in (be0.asked or [""])[0], lv6_lines(lg0))
check("off, hard: plan before the answer is the default plan (not LV1's)",
      c0.tac.plan.get("intent") == c0.tac.default_plan(scene(1)).get("intent"), c0.tac.plan.get("intent"))
finish(c0, be0)
c0.tick(scene(2))
check("off, hard: Claude's answer applied, record without a source key", c0.plans == 1
      and c0.tac.plan.get("intent") == "Claude start plan" and records(p0) and "source" not in records(p0)[0],
      records(p0)[:1])
ce, _be, lge, pe = commander("easy", name="off_easy")
for k in (1, 2, 3):
    ce.tick(scene(k))
check("off, easy: LV1 start plan as before (source local), no LV6", any(x.startswith("LP1: local start plan") for x in lge)
      and [r.get("source") for r in records(pe)] == ["local"] and not lv6_lines(lge))

# --- 2. switch on, level hard: base start plan before Claude's answer, block in the briefing
BC.LV6_ON = True
c1, be1, lg1, p1 = commander("hard", name="on")
st1 = scene(1)
want_base = LP.decide(LP.situation(c1.tac, st1))["intent"]
c1.tick(st1)
check("on, hard: the base start plan is applied before Claude answers (tac.plan is LV1's plan)",
      c1.pending is not None and c1.tac.plan.get("intent") == want_base and c1.plans == 0,
      (c1.tac.plan.get("intent"), want_base))
check("on, hard: LV6 log line, no LV6 error", any(x.startswith("LV6: base start plan applied") for x in lg1)
      and not any(x.startswith("LV6 error") for x in lg1), lv6_lines(lg1))
txt = (be1.asked or [""])[0]
bj = block_json(txt, HEAD_P)
check("on, hard: the start briefing holds the PYTHON BASE PLAN block in Claude's JSON shape",
      HEAD_P in txt and isinstance(bj, dict) and bj.get("intent") == want_base and bj.get("keep_plan") is False
      and "opposite" in bj and "START PLAN DATA" in txt, txt[-600:])
check("on, hard: the block carries the LV5 profile line", "Engine situation profile: power" in txt)
check("on, hard: the army holds for Claude as before (hold_s), the base waits in the tactician",
      c1.hold_s(scene(2)) is True)
rb = records(p1)
check("on, hard: plans log record source base, plan 1, situation kept", len(rb) == 1 and rb[0].get("source") == "base"
      and rb[0].get("plan") == 1 and rb[0]["answer"] == bj and "matchup" in rb[0].get("situation", {}),
      [(r.get("source"), r.get("plan")) for r in rb])
be1.answer = dict(bj, intent="Claude keeps the base and improves it")   # Claude keeps it, with a new intent
finish(c1, be1)
c1.tick(scene(2))
rc = records(p1)
check("on, hard: Claude's answer replaces the base (set_plan), record source claude, same asked tick",
      c1.plans == 1 and c1.tac.plan.get("intent") == "Claude keeps the base and improves it" and len(rc) == 2
      and rc[1].get("source") == "claude" and rc[1]["asked_tick"] == rc[0]["asked_tick"],
      (c1.tac.plan.get("intent"), [(r.get("source"), r.get("asked_tick")) for r in rc]))

# --- 3. a review: the base review is applied first and sent with the profile line
c1.tac.ask("Battle state critical: balance 63:37 (test)")
n_ask = len(be1.asked)
c1.tick(scene(229, POS3, MEN3, AMMO3))
rtxt = be1.asked[-1] if len(be1.asked) > n_ask else ""
rj = block_json(rtxt, HEAD_R)
dirs = {u: (d.get("target"), d.get("attack_from")) for u, (d, _u, _t) in c1.tac.directives.items()}
check("on, hard review: the base review directives run before Claude answers",
      c1.pending is not None and rj and rj.get("directives")
      and all(dirs.get(d["unit"], (None,))[0] == d.get("target") for d in rj["directives"] if d.get("action") == "attack"),
      (rj, dirs))
check("on, hard review: block PYTHON BASE REVIEW with release_to_engine hint and the profile line",
      HEAD_R in rtxt and "release_to_engine ends it" in rtxt and "Engine situation profile: " in rtxt
      and rj.get("keep_plan") is True, rtxt[-500:])
check("on, hard review: LV6 review log lines and a base record", any(x.startswith("LV6: base review (Battle state")
                                                                     for x in lg1)
      and records(p1)[-1].get("source") == "base" and records(p1)[-1].get("plan") == 2)
gone = rj["directives"][0]["unit"] if rj and rj.get("directives") else "A1.3"
be1.answer = {"intent": "Claude review", "keep_plan": True,
              "directives": [{"unit": gone, "action": "release_to_engine"}]}
finish(c1, be1)
c1.tick(scene(230, POS3, MEN3, AMMO3))
check("on, hard review: Claude's answer replaces the base review (release_to_engine ends a base directive)",
      c1.plans == 2 and gone not in c1.tac.directives and c1.tac.plan.get("intent") == "Claude review"
      and records(p1)[-1].get("source") == "claude", (c1.plans, sorted(c1.tac.directives)))
res = LC.base_vs_claude(p1)
check("lv3_compare.base_vs_claude pairs base and Claude by asked tick (start and review)",
      res["pairs"] == 2 and res["unpaired"] == 0 and res["start"].get("posture") == [1, 1] and "units" in res["review"],
      res)

# --- 4. a failed Claude keeps the base; the start re-ask sends the stored block without a second set_plan
c2, be2, lg2, p2 = commander("hard", answer=None, err="timeout (test)", name="fail")
c2.tick(scene(1))
base2 = c2.tac.plan.get("intent")
finish(c2, be2)
c2.tick(scene(2))
check("on, hard, Claude fails: the base start plan stays applied, LV6 says so",
      c2.plans == 0 and c2.tac.plan.get("intent") == base2 and base2 == want_base
      and any(x.startswith("LV6: Claude failed, the base stays") for x in lg2), lv6_lines(lg2))
c2.tick(scene(3))
check("on, hard, start asked again: the same block, the base applied only once",
      len(be2.asked) >= 2 and HEAD_P in be2.asked[1]
      and sum(1 for x in lg2 if x.startswith("LV6: base start plan applied")) == 1
      and any(x.startswith("LV6: base start plan sent again") for x in lg2), (len(be2.asked), lv6_lines(lg2)))

# --- 5. the start asked in the deployment (the real start path: the tactician never stepped)
c3, be3, lg3, p3 = commander("normal", name="deploy")
c3.deploy(scene(1, phase="deploy"))
check("on, normal, deployment ask: base start plan applied without a tactician step, block sent",
      c3.pending is not None and c3.tac.plan is not None and c3.tac.plan.get("intent") == want_base
      and HEAD_P in (be3.asked or [""])[0] and not any(x.startswith("LV6 error") for x in lg3),
      (lv6_lines(lg3), c3.tac.plan and c3.tac.plan.get("intent")))
finish(c3, be3)

# --- 6. easy, siege and other kinds unchanged; errors never stop the ask
ce2, _b, lge2, pe2 = commander("easy", name="on_easy")
for k in (1, 2, 3):
    ce2.tick(scene(k))
check("on, easy: LV1 unchanged (source local), no LV6, before() gives nothing",
      [r.get("source") for r in records(pe2)] == ["local"] and not lv6_lines(lge2)
      and BC.before(ce2, scene(4), ["Battle start"]) == "")
# SO1b 30.11.: open-ground siege scene without a city map becomes a field battle by the sally check (owner
# rule); a real siege has its city map. Checked with the check off.
import twai_battlefield as BFG  # noqa: E402
_fc, BFG.FIELD_CHECK_ON = BFG.FIELD_CHECK_ON, False
cs, bes, lgs, ps = commander("hard", battle=SIEGE, name="siege")
cs.tick(scene(1))
check("on, hard siege: no base plan, no block, no LV6 line, no base record",
      not lv6_lines(lgs) and all("PYTHON BASE" not in t for t in bes.asked)
      and not any(r.get("source") == "base" for r in records(ps)), lv6_lines(lgs))
finish(cs, bes)
kinds = []
for kind in ("ambush", "settlement", "naval"):
    ck, _bk, _lk, _pk = commander("hard", battle=dict(FIELD, kind=kind), name="k_" + kind)
    kinds.append(BC.gate(ck)[0])
ck, _bk, _lk, _pk = commander("hard", battle=dict(FIELD, battle_type="river_crossing_battle"), name="k_river")
kinds.append(BC.gate(ck)[0])
check("on: ambush, village or settlement, sea battle and river crossing get no base", kinds == [False] * 4, kinds)
c4, be4, lg4, p4 = commander("hard", name="err")
old = LP.decide
LP.decide = lambda sit: (_ for _ in ()).throw(ValueError("test"))
try:
    c4.tick(scene(1))
finally:
    LP.decide = old
check("on: an error in the base gives one LV6 error line and the ask still goes out without a block",
      c4.pending is not None and any(x.startswith("LV6 error: ValueError") for x in lg4)
      and "PYTHON BASE" not in (be4.asked or [""])[0], lv6_lines(lg4))
finish(c4, be4)
c4.no_claude = True
check("on: Claude given up (no_claude): gate closed", BC.gate(c4) == (False, "no Claude"))
BFG.FIELD_CHECK_ON = _fc

BC.LV6_ON = False
print("LV6: %d checks, %d failures" % (num[0], len(fails)))
raise SystemExit(len(fails))
