"""test_twai_rq1.py - RQ1: quick answer first, full plan right after (twai_quickask.py). Fake backends, no real claude
call: trigger, level, apply, supersede, full plan first, error, bad schema, switch off.
Start: python twai_dev\\tests\\test_twai_rq1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import tempfile
import threading

import twai_general2 as G2
import twai_quickask as QA
import twai_startplan as SP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.STARTPLAN_ON = True
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("inv_roman_Senator_Guard", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.3": ("inv_syracusan_levy_spearmen", "inf"), "E1.5": ("3c_Ala_Armoured_Steppe_Lancers", "cav")}
POS = {"A1.1": (7, -260), "A1.2": (-7, -195), "A1.3": (14, -218), "A1.4": (29, -197),
       "E1.1": (99, 240), "E1.2": (71, 237), "E1.3": (36, 240), "E1.5": (-600, -150)}


def unit(uid, x, z):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 180.0 if uid[0] == "E" else 0.0, "men": DB.get(typ).get("men") or 150, "routing": False,
            "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": 30.0,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False,
            "alt": None, "ability": None}


def scene(tick):
    us = [unit(k, x, z) for k, (x, z) in POS.items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


class Fake:
    """Backend whose ask waits for go (an Event) and returns answer."""
    model, exe, usage, tokens = "sonnet", None, None, None

    def __init__(self, answer, err=None):
        self.answer, self.err, self.go, self.timeouts, self.asked = answer, err, threading.Event(), [], []

    def start(self):
        pass

    def stop(self):
        pass

    def ask(self, text, timeout=None):
        self.asked.append(text)
        self.timeouts.append(timeout)
        self.go.wait(5)
        return (dict(self.answer) if isinstance(self.answer, dict) else self.answer), self.err


QUICK = []


def factory(answer, err=None):
    def f(cmd):
        be = Fake(answer, err)
        QUICK.append(be)
        return be
    return f


def commander(level="normal", logs=None, kind="field"):
    full = Fake({"intent": "Full plan from Claude"})
    cmd = G2.Commander(full, DB, tempfile.mkdtemp(), (logs if logs is not None else []).append, G2.NullDiag())
    cmd.level = level
    cmd.tac.battle = {"kind": kind, "ai": "attacker", "text": "x"}
    cmd.setup_done = cmd.started = True
    st = scene(10)
    cmd.tac.set_plan(None, st)
    return cmd, full, st


def finish(cmd, be, full=False):
    """Let one fake answer and wait for its thread."""
    be.go.set()
    th = cmd.pending[0] if full else cmd.rq1["cur"]["th"]
    th.join(5)
    be.go.clear()   # the next ask of this fake waits again


REINF = ["Enemy reinforcements or new units: E1.5"]
print("--- 1. trigger and level")
cmd, full, st = commander()
check("reinforcement at normal: quick ask wanted", QA.wanted(cmd, REINF))
check("battle start: quick ask wanted", QA.wanted(cmd, ["Battle start (asked in the deployment)"]))
check("timed review: no quick ask", not QA.wanted(cmd, ["Review of the objectives after 240 s"]))
cmd.level = "easy"
check("level easy: no quick ask", not QA.wanted(cmd, REINF))
cmd.level = "hard"
cmd.no_claude = True
check("Claude off (failed twice): no quick ask", not QA.wanted(cmd, REINF))
cmd2, _, _ = commander(kind="siege")
cmd2.tac.siege_known_def = lambda: True
check("siege: no quick ask (field-like battles only)", not QA.wanted(cmd2, REINF))

print("--- 2. answer check and summary")
check("valid answer", QA.validate({"focus": ["E1.2"], "posture": "hold", "note": "x"}, st) == (["E1.2"], "hold", "x"))
check("bad posture, focus not a list, no dict: discarded",
      QA.validate({"focus": [], "posture": "charge", "note": "x"}, st) is None
      and QA.validate({"focus": "E1.2", "posture": "attack", "note": ""}, st) is None and QA.validate("x", st) is None)
v = QA.validate({"focus": ["A1.2", "E9.9", "E1.1", "E1.2", "E1.3", "E1.5", 7], "posture": "delay"}, st)
check("focus: enemy ids only, at most 4", v is not None and v[0] == ["E1.1", "E1.2", "E1.3", "E1.5"], v)
s = QA.summary(cmd.tac, st, REINF)
check("summary: occasion and two enemy groups (E1.5 far away on the flank)",
      "Occasion: Enemy reinforcements" in s and "Enemy army: 4 units" in s and "2 group(s)" in s.split("Enemy army")[1], s)

print("--- 3. quick answer applied, then superseded by the full plan")
logs = []
cmd, full, st = commander(logs=logs)
p0 = cmd.tac.plan["posture"]
qpost = "hold" if p0 == "attack" else "attack"
QA.BACKEND_FACTORY = factory({"focus": ["E1.5"], "posture": qpost, "note": "Turn to the new cavalry."})
QUICK.clear()
cmd.request(st, REINF)
check("full ask and quick ask both sent", cmd.pending is not None and cmd.rq1["cur"] is not None
      and any(l.startswith("RQ1: quick ask sent") for l in logs), logs[-2:])
finish(cmd, QUICK[0])
check("quick ask timeout is QUICK_TIMEOUT", QUICK[0].timeouts == [QA.QUICK_TIMEOUT], QUICK[0].timeouts)
cmd.collect(st)
check("quick answer applied while the full ask runs: posture and focus",
      cmd.tac.plan["posture"] == QA.POSTURE_MAP[qpost] and SP.state(cmd.tac)["focus"] == ["E1.5"]
      and any(l.startswith("RQ1: applied") for l in logs), (cmd.tac.plan["posture"], SP.state(cmd.tac)["focus"]))
finish(cmd, full, full=True)
cmd.collect(st)
check("full plan in: interim posture gone before set_plan (plan without posture keeps the old one)",
      cmd.plans == 1 and cmd.tac.plan["intent"] == "Full plan from Claude" and cmd.tac.plan["posture"] == p0,
      cmd.tac.plan.get("posture"))
check("... focus back and RQ1 superseded logged", SP.state(cmd.tac)["focus"] == [] and cmd.rq1["cur"] is None
      and any("superseded (by the full plan)" in l for l in logs), logs[-4:])

print("--- 4. full plan first: quick answer dropped")
logs = []
cmd, full, st = commander(logs=logs)
QUICK.clear()
cmd.request(st, REINF)
finish(cmd, full, full=True)
cmd.collect(st)
check("full plan first: quick answer dropped", cmd.rq1["cur"] is None and cmd.plans == 1
      and any("dropped: the full plan came first" in l for l in logs), logs[-3:])
QUICK[0].go.set()
QUICK[0].go.clear()
cmd.collect(st)
check("... the late quick answer changes nothing", cmd.tac.plan["posture"] == p0 and SP.state(cmd.tac)["focus"] == [])

print("--- 5. error, bad schema, full ask failure, start in the deployment")
logs = []
cmd, full, st = commander(logs=logs)
QA.BACKEND_FACTORY = factory(None, "no answer after 10 s")
QUICK.clear()
cmd.request(st, REINF)
finish(cmd, QUICK[0])
cmd.collect(st)
check("timeout / error: nothing applied, logged", cmd.tac.plan["posture"] == p0 and cmd.rq1["cur"] is None
      and sum("RQ1: no quick answer" in l for l in logs) == 1, logs[-2:])
finish(cmd, full, full=True)
cmd.collect(st)
cmd.request(st, REINF)
finish(cmd, QUICK[-1])
cmd.collect(st)
check("... the error is logged only once per battle", sum("RQ1: no quick answer" in l for l in logs) == 1)
finish(cmd, full, full=True)
cmd.collect(st)
QA.BACKEND_FACTORY = factory({"focus": ["E1.2"], "posture": "charge", "note": ""})
cmd.request(st, REINF)
finish(cmd, QUICK[-1])
cmd.collect(st)
check("bad schema: discarded, nothing applied", cmd.tac.plan["posture"] == p0
      and any("discarded (bad schema)" in l for l in logs), logs[-2:])
finish(cmd, full, full=True)
cmd.collect(st)
full.answer = None
QA.BACKEND_FACTORY = factory({"focus": ["E1.2"], "posture": qpost, "note": "x"})
cmd.request(st, REINF)
finish(cmd, QUICK[-1])
cmd.collect(st)
applied = cmd.tac.plan["posture"] == QA.POSTURE_MAP[qpost]
finish(cmd, full, full=True)
cmd.collect(st)
check("full ask failed: the quick directive ends too", applied and cmd.tac.plan["posture"] == p0
      and SP.state(cmd.tac)["focus"] == [] and any("full ask failed" in l for l in logs), logs[-3:])
logs = []
cmd, full, st = commander(logs=logs)
cmd.tac.plan = None
QA.BACKEND_FACTORY = factory({"focus": [], "posture": qpost, "note": "x"})
cmd.request(st, ["Battle start (asked in the deployment)"])
finish(cmd, QUICK[-1])
cmd.collect(st)
waited = cmd.rq1["cur"] is not None and cmd.rq1["cur"]["saved"] is None
cmd.tac.set_plan(None, st)
cmd.collect(st)
check("battle start in the deployment: applied once a plan runs", waited
      and cmd.tac.plan["posture"] == QA.POSTURE_MAP[qpost], cmd.tac.plan.get("posture"))
full.go.set()
cmd.pending[0].join(5)
QA.BACKEND_FACTORY = None
cmd, full, st = commander(logs=logs)
check("real factory without a claude exe: no backend", QA._backend(cmd) is None)

print("--- 6. level easy and switch off")
for name, lvl, sw in (("level easy: request without a quick ask", "easy", True), ("switch off: old behaviour", "normal", False)):
    logs = []
    cmd, full, st = commander(level=lvl, logs=logs)
    QA.BACKEND_FACTORY = factory({"focus": [], "posture": "attack", "note": "x"})
    QUICK.clear()
    QA.QUICKASK_ON = sw
    cmd.request(st, REINF)
    finish(cmd, full, full=True)
    cmd.collect(st)
    check(name, not QUICK and getattr(cmd, "rq1", {"cur": None})["cur"] is None and cmd.plans == 1
          and not any(l.startswith("RQ1:") for l in logs), logs)
QA.QUICKASK_ON = True
QA.BACKEND_FACTORY = None

print("\n%d checks failed" % len(fails) if fails else "\nall checks passed")
raise SystemExit(len(fails))
