"""test_twai_clt1.py - CLT1: Claude hears when the engine changes its frame (twai_framer.py, frame kind in twai_advtell).

A. wrappers: attach once, ARB0 names, tuple writes of FORT1, VIL1, RIV1, SEEK1 and GATHER1 caught, pass through
   without a baseline. B. detection on a fake tactician: thresholds (anchor 15 m, face 20 deg, the 60 m set_plan rule),
   normal update_phase progression, inner writers, LV6 over set_plan, RQ1. C. the ADV3 frame kind: one line first,
   shared budget, pending until answered. D. real Commander (fake Claude backend, level normal and easy): baseline
   only after Claude's plan, a GATHER1 anchor move in the full step gives one line naming GATHER1 in the next ask,
   orders identical with FRAME_MODE off and tell. E. hook placement.
Start: python twai_dev\\tests\\test_twai_clt1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import json
import math
import os
import tempfile

import twai_advtell as AV
import twai_framer as FRM
import twai_general2 as G2
import twai_quickask as QA
import twai_tactics as T

import twai_attackpos as AQ
import twai_faceguard as FG
import twai_fort as FT
import twai_frontface as FC
import twai_gather as GTR
import twai_river as RV
import twai_seek as SK
import twai_village as VIL
import twai_whiteflag as WD

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
QA.QUICKASK_ON = False      # no real quick claude process in a test
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


class Tac(object):
    """Fake tactician: the frame fields and a log."""
    def __init__(self, anchor=(0.0, 0.0), face=(0.0, 300.0), posture="defend", phase="hold"):
        self.anchor, self.face, self.plan, self.phase = anchor, face, {"posture": posture}, phase
        self.logs = []
        self.tick = 10

    def log(self, s):
        self.logs.append(s)


class Cmd(object):
    def __init__(self, tac, level="normal"):
        self.tac, self.level, self.plans = tac, level, 1


def based(**kw):
    t = Tac(**kw)
    FRM.baseline(Cmd(t), {"tick": 10})
    return t


def swapped(fn, fake):
    """Context-like helper: run fn's wrapper with fake as the original."""
    class W(object):
        def __enter__(self):
            self.keep = fn._clt1_orig
            fn._clt1_orig = fake

        def __exit__(self, *a):
            fn._clt1_orig = self.keep
    return W()


FIELD_ST = {"tick": 11, "pa1_field": True}


def tell_of(t, st=FIELD_ST):
    FRM.detect(Cmd(t), st)
    return (t.__dict__.get("_clt") or {}).get("text")


def rot(face_deg, a=(0.0, 0.0)):
    r = math.radians(90.0 + face_deg)
    return (a[0] + 300.0 * math.cos(r), a[1] + 300.0 * math.sin(r))


print("--- A. wrappers")
n1, miss1 = FRM.attach(None)
n2, miss2 = FRM.attach(None)
wrapped = [getattr(__import__(m), a.split(".")[0]) if "." not in a else T.Tactician.__dict__[a.split(".")[1]]
           for m, a, _n, _k in FRM.WRITERS]
check("A1 attach is idempotent (a second attach wraps nothing, no wrapper wraps a wrapper); ARB0 owner_of names",
      n2 == 0 and not miss1 and not miss2 and all(getattr(w, "_clt1_orig", None) is not None
                                                 and getattr(w._clt1_orig, "_clt1_orig", None) is None for w in wrapped)
      and [FRM._name(x) for x in ("@FORT1 ", "@VIL1 ", "@RIV1 ", "@SEEK1 ", "@AM1 ", "@DW1")]
      == ["FORT1", "VIL1", "RIV1", "SEEK1", "AM1", "DW1"], (n1, n2, miss1, miss2))

got = {}
for fn, name in ((FT.groups, "FORT1"), (VIL.groups, "VIL1"), (RV.groups, "RIV1"), (SK.apply, "SEEK1"),
                 (GTR.update, "GATHER1")):
    t = based()

    def tup(tac, *a, **k):
        tac.anchor, tac.face = (tac.anchor[0] + 30.0, tac.anchor[1]), (tac.anchor[0] + 330.0, tac.anchor[1])
        return ["g"]
    with swapped(fn, tup):
        r = fn(t, FIELD_ST, [], set())
    got[name] = (t._clt["last"].get("anchor"), t._clt["last"].get("face"), r)
check("A2 the tuple writes (tac.anchor, tac.face = ...) of FORT1, VIL1, RIV1, SEEK1, GATHER1 are caught and named",
      all(v == (k, k, ["g"]) for k, v in got.items()), got)

t = Tac()
with swapped(GTR.update, lambda tac, *a: setattr(tac, "anchor", (50.0, 0.0)) or 7):
    r = GTR.update(t, FIELD_ST, [])
check("A3 without a baseline (level easy, before Claude's plan): the call passes through, no state",
      r == 7 and t.anchor == (50.0, 0.0) and "_clt" not in t.__dict__, t.__dict__.keys())

print("--- B. detection")
t = based()
with swapped(GTR.update, lambda tac, *a: setattr(tac, "anchor", (20.0, 0.0))):
    GTR.update(t, FIELD_ST, [])
txt = tell_of(t)
FRM.detect(Cmd(t), {"tick": 12, "pa1_field": True})
check("B1 a 20 m GATHER1 anchor move: one CLT1 line naming GATHER1 (not again next tick), text for the tell",
      txt == "anchor moved 20 m by GATHER1" and len([x for x in t.logs if x.startswith("CLT1: t=")]) == 1
      and t._clt["tell"] == {"text": txt, "shown": False}, (txt, t.logs))

t25, t15 = based(), based()
with swapped(FC.update, lambda tac, *a: setattr(tac, "face", rot(25.0))):
    FC.update(t25, FIELD_ST, [], [])
with swapped(FC.update, lambda tac, *a: setattr(tac, "face", rot(15.0))):
    FC.update(t15, FIELD_ST, [], [])
check("B2 a 25 deg face turn by FC1 gives a line, 15 deg none",
      tell_of(t25) == "face turned 25 deg by FC1" and tell_of(t15) is None, (tell_of(t25), tell_of(t15)))


def up_normal(tac, st, *a):
    tac.phase = "advance"   # form/hold -> advance and an advance step of 40 m along the face
    tac.anchor = (tac.anchor[0], tac.anchor[1] + 40.0)
    tac.face = (tac.face[0] + 3.0, tac.face[1] + 40.0)


t = based(phase="form", posture="attack")
with swapped(T.Tactician.update_phase, up_normal):
    T.Tactician.update_phase(t, FIELD_ST, [], [], None, {})
    T.Tactician.update_phase(t, FIELD_ST, [], [], None, {})
prog_ok = tell_of(t) is None and not [x for x in t.logs if x.startswith("CLT1: t=")]
tp = based(phase="form", posture="attack")
with swapped(T.Tactician.update_phase, up_normal),         swapped(GTR.update, lambda tac, *a: setattr(tac, "anchor", (20.0, 0.0))):
    for _ in range(4):   # each tick: an advance step of 40 m, then GATHER1 pins its point 20 m off Claude's anchor
        T.Tactician.update_phase(tp, FIELD_ST, [], [], None, {})
        GTR.update(tp, FIELD_ST, [])
        FRM.detect(Cmd(tp), FIELD_ST)
check("B3 normal update_phase progression (form -> advance, advance steps of 40 m) gives no line; a GATHER1 pin "
      "against the steps stays 20 m (one line)", prog_ok and tell_of(tp) == "anchor moved 20 m by GATHER1"
      and len([x for x in tp.logs if x.startswith("CLT1: t=")]) == 1, (t.logs, tell_of(tp), tp.logs))


def up_inner(tac, st, *a):
    AQ.step_to(tac, st, (0.0, 500.0))   # TERR2b inside update_phase writes the anchor
    tac.anchor = (tac.anchor[0], tac.anchor[1] + 10.0)   # then the body steps on


t = based(phase="advance", posture="attack")
with swapped(AQ.step_to, lambda tac, st, fc: setattr(tac, "anchor", (25.0, 0.0)) or fc), \
        swapped(T.Tactician.update_phase, up_inner):
    T.Tactician.update_phase(t, FIELD_ST, [], [], None, {})
check("B4 an inner writer inside update_phase (TERR2b) keeps its anchor move, it is not taken as progression",
      (tell_of(t) or "").startswith("anchor moved 27 m by TERR2b"), tell_of(t))


def up_wait(tac, st, *a):
    tac.plan["posture"] = "attack"   # "Enemy waits, defence becomes attack"
    tac.phase = "advance"


t = based(phase="hold", posture="defend")
with swapped(T.Tactician.update_phase, up_wait):
    T.Tactician.update_phase(t, FIELD_ST, [], [], None, {})
check("B5 update_phase's own posture flip (enemy waits 120 s) is told as the wait rule, its phase step is not",
      tell_of(t) == "posture defend -> attack by the wait rule", tell_of(t))

t = based(phase="hold")
with swapped(GTR.update, lambda tac, *a: (setattr(tac, "anchor", (80.0, 0.0)), setattr(tac, "face", (80.0, 300.0)),
                                          setattr(tac, "phase", "form"))):
    GTR.update(t, FIELD_ST, [])
check("B6 the 60 m set_plan rule: an 80 m jump with phase form is one anchor item, no own phase item",
      tell_of(t) == "anchor moved 80 m by GATHER1 (the line forms anew)", tell_of(t))


def sp_fake(tac, plan, st):
    tac.anchor, tac.face = tuple(plan["anchor"]), tuple(plan["face"])
    tac.plan["posture"] = plan["posture"]
    return []


t = based()
with swapped(T.Tactician.set_plan, sp_fake), swapped(WD.local_set_plan, lambda tac, plan, st, src:
                                                       T.Tactician.set_plan(tac, plan, st)):
    WD.local_set_plan(t, {"anchor": (0.0, 40.0), "face": (0.0, 340.0), "posture": "attack"}, FIELD_ST, "LV6")
check("B7 a local plan over the weak set_plan is named by its caller (LV6 through local_set_plan)",
      tell_of(t) == "anchor moved 40 m by LV6; posture defend -> attack by LV6", tell_of(t))

t = based()
c = Cmd(t)
with swapped(QA.poll, lambda cmd, st: cmd.tac.plan.__setitem__("posture", "attack")):
    QA.poll(c, FIELD_ST)
check("B8 RQ1's quick answer is Claude's own posture: no line", tell_of(t) is None, tell_of(t))

t = based()
with swapped(GTR.update, lambda tac, *a: setattr(tac, "anchor", (30.0, 0.0))):
    GTR.update(t, FIELD_ST, [])
check("B9 a tick without pa1_field (siege, street, deployment): no line, no tell",
      tell_of(t, {"tick": 11}) is None and not t.logs[1:], t.logs)

FRM.FRAME_MODE = "off"
try:
    t = Tac()
    FRM.baseline(Cmd(t), {"tick": 10})
    with swapped(GTR.update, lambda tac, *a: setattr(tac, "anchor", (30.0, 0.0))):
        GTR.update(t, FIELD_ST, [])
    FRM.detect(Cmd(t), FIELD_ST)
    off_ok = "_clt" not in t.__dict__ and not t.logs and FRM.attach(None) == (0, [])
finally:
    FRM.FRAME_MODE = "tell"
t2 = Tac()
FRM.baseline(Cmd(t2, "easy"), {"tick": 10})
check("B10 FRAME_MODE off and level easy: no baseline, no line, attach does nothing",
      off_ok and "_clt" not in t2.__dict__ and not t2.logs, (t.__dict__.keys(), t.logs, t2.logs))

print("--- C. ADV3 frame kind")


t = based()
for i in range(6):
    AV.note(t, "A1.%d" % (i + 2), "attack", "E1.2", "A1.%d may not attack E1.2" % (i + 2))
AV.frame_note(t, "anchor moved 20 m by GATHER1")
b1 = AV.brief_lines(t, {})
check("C1 the frame line comes first and shares ADV3_MAX_LINES: frame + 5 refusals of 6",
      len(b1) == AV.ADV3_MAX_LINES and b1[0] == "ENGINE CHANGES SINCE YOUR PLAN: anchor moved 20 m by GATHER1."
      and sum(x.startswith("ENGINE REFUSED") for x in b1) == AV.ADV3_MAX_LINES - 1, b1)
AV.frame_note(t, None)
b2 = AV.brief_lines(t, {})
AV.after_plan(t, {"intent": "x"}, [])
b3 = AV.brief_lines(t, {})
check("C2 a shown line stays pending (a second ask without answer shows it again, frame back is no drop); the answer "
      "clears it", b2[0] == b1[0] and not any(x.startswith("ENGINE CHANGES") for x in b3), (b2[:1], b3[:2]))
t = based()
AV.frame_note(t, "face turned 30 deg by FC1")
AV.frame_note(t, None)
AV.ADV3_ON = False
try:
    t3 = based()
    AV.frame_note(t3, "posture defend -> attack by DEF2")
    b_off = AV.brief_lines(t3, {})
    plain = AV.brief_lines(Tac(), {})
finally:
    AV.ADV3_ON = True
check("C3 a line no briefing showed is dropped when the frame is back; ADV3 off: the frame line alone, no _adv3 state",
      AV.brief_lines(t, {}) == [] and b_off == ["ENGINE CHANGES SINCE YOUR PLAN: posture defend -> attack by DEF2."]
      and "_adv3" not in t3.__dict__ and plain == [], (b_off, plain))

print("--- D. real Commander, fake Claude backend")
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("AOR_10_Greek_Colonist_Levies", "inf"),
         "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged")}
POS0 = {"A1.1": (7, -260), "A1.2": (-7, -192), "A1.3": (14, -215), "A1.4": (29, -194), "A1.5": (-31, -193),
        "E1.1": (69, 239), "E1.2": (31, 215), "E1.3": (-11, 236), "E1.4": (30, 238)}
MEN0 = {"A1.1": 75, "A1.2": 150, "A1.3": 150, "A1.4": 150, "A1.5": 75, "E1.1": 75, "E1.2": 192, "E1.3": 225, "E1.4": 132}
FIELD = {"kind": "field", "ai": "attacker", "battle_type": "land_normal",
         "text": "BATTLE TYPE FIELD BATTLE: you attack, the player defends."}
PLAN = {"intent": "Claude holds", "posture": "defend", "keep_plan": False}


def scene(tick):
    us = [{"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(POS0[uid][0]), "z": float(POS0[uid][1]),
           "bearing": 184.0 if uid[0] == "E" else 0.0, "men": MEN0[uid], "routing": False, "moving": False,
           "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": 30.0, "hidden": False,
           "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}
          for uid, (typ, kind) in TYPES.items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


class Fake(object):
    model, exe, usage, tokens = "opus", None, None, None

    def __init__(self):
        self.answer, self.err, self.asked = dict(PLAN), None, []

    def start(self):
        pass

    def stop(self):
        pass

    def ask(self, text, timeout=None):
        self.asked.append(text)
        return (json.loads(json.dumps(self.answer)) if isinstance(self.answer, dict) else None), self.err


gdir = tempfile.mkdtemp(prefix="twai_clt1_")


def commander(level):
    lg = []
    be = Fake()
    c = G2.Commander(be, DB, gdir, lg.append, G2.NullDiag(), None, os.path.join(gdir, "plans_%s.txt" % level))
    c.level = level
    c.setup_done = True
    c.tac.battle = dict(FIELD)
    c.tac.gabil.avail = {}
    c.tac.gabil.known = True
    return c, be, lg


def tick(c, k):
    out = c.tick(scene(k)) or []
    if c.pending:
        c.pending[0].join(5)
    return sorted(out)


def changes(lg):
    return [x for x in lg if x.startswith("CLT1: t=")]


def frame_lines(text):
    return [x for x in (text or "").splitlines() if x.startswith("ENGINE CHANGES SINCE YOUR PLAN")]


c, be, lg = commander("normal")
tick(c, 1)
tick(c, 2)
check("D1 level normal: Claude's plan sets the baseline (log line, state), not the plan before it",
      c.plans == 1 and any(x.startswith("CLT1: baseline of plan 1") for x in lg)
      and (c.tac.__dict__.get("_clt") or {}).get("base") is not None, [x for x in lg if "CLT1" in x])
a0, f0 = tuple(c.tac.anchor), tuple(c.tac.face)
target = ((a0[0] + 20.0, a0[1]), (f0[0] + 20.0, f0[1]))
keep_upd = GTR._update


def gather_fake(tac, st):
    tac.anchor, tac.face = target   # GATHER1's tuple write: the anchor holds the meeting point


GTR._update = gather_fake
try:
    for k in range(3, 9):
        tick(c, k)
    ch = changes(lg)
    c.tac.ask("Battle state critical: balance 40:60 (test)")
    be.answer, be.err = None, "timeout (test)"
    tick(c, 229)
    ask1 = frame_lines(be.asked[-1] if be.asked else "")
    n_ask1 = len(be.asked)
    tick(c, 230)   # the failed answer is collected
    c.tac.ask("Battle state critical: balance 35:65 (test)")
    be.answer, be.err = dict(PLAN, intent="Claude again"), None
    tick(c, 460)
    ask2 = frame_lines(be.asked[-1] if len(be.asked) > n_ask1 else "")
finally:
    GTR._update = keep_upd
tick(c, 461)   # the valid answer is collected: new baseline, the line is answered (GATHER1 back to its real code)
anchor_lines = [x for x in ch if "anchor moved" in x]
check("D2 full step: GATHER1 holds a point 20 m off Claude's anchor: one CLT1 anchor line naming GATHER1",
      len(anchor_lines) == 1 and "anchor moved 20 m by GATHER1" in anchor_lines[0] and not
      [x for x in lg if x.startswith("CLT1 error")], ch)
check("D3 the next ask holds exactly one 'ENGINE CHANGES SINCE YOUR PLAN: ...' line naming GATHER1",
      n_ask1 >= 2 and len(ask1) == 1 and "by GATHER1" in ask1[0], (n_ask1, ask1))
check("D4 a failed Claude call: the line is shown again in the next ask", len(ask2) == 1 and ask2 == ask1, (ask1, ask2))
tl = (c.tac.__dict__.get("_clt") or {})
check("D5 Claude's valid answer clears the line and takes a new baseline",
      c.plans == 2 and tl.get("tell") is None and tl.get("t0") == 461
      and any(x.startswith("CLT1: baseline of plan 2") for x in lg), (c.plans, tl.get("tell"), tl.get("t0")))

ce, bee, lge = commander("easy")
for k in (1, 2, 3, 4):
    tick(ce, k)
check("D6 level easy (LP1 local plan): no baseline, no CLT1 change line, no tell",
      not (ce.tac.__dict__.get("_clt") or {}) and not [x for x in lge if x.startswith("CLT1: ") and "attached" not in x]
      and any(x.startswith("LP1: local start plan") for x in lge), [x for x in lge if "CLT1" in x])


def run(mode, ticks=10):
    FRM.FRAME_MODE = mode
    try:
        cc, bb, ll = commander("normal")
        sent = [tick(cc, k) for k in range(1, ticks + 1)]
    finally:
        FRM.FRAME_MODE = "tell"
    return sent, ll, cc


s_on, l_on, c_on = run("tell")
s_off, l_off, c_off = run("off")
check("D7 orders identical with FRAME_MODE tell and off (every tick, Claude's plan applied); off: no CLT1 line, no state",
      s_on == s_off and c_on.plans == c_off.plans == 1 and not [x for x in l_off if "CLT1" in x]
      and not c_off.tac.__dict__.get("_clt"),
      ([(i, a, b) for i, (a, b) in enumerate(zip(s_on, s_off)) if a != b][:2], [x for x in l_off if "CLT1" in x]))

print("--- E. hook placement")
src_tick = inspect.getsource(G2.Commander.tick)
src_col = inspect.getsource(G2.Commander.collect)
check("E1 detect right after tac.step (before the start hold and set_plan), baseline right after AV.after_plan",
      src_tick.index("self.tac.step(") < src_tick.index("FRM.detect(self, st)") < src_tick.index("self.ex.set_plan(")
      and src_col.index("AV.after_plan(") < src_col.index("FRM.baseline(self, st)") < src_col.index("PTC.answered("))
tac_src = open(os.path.join(MOD_CODE, "twai_tactics.py"), encoding="utf-8").read()
check("E2 twai_tactics.py holds only the ARB6 hook (wrappers come from the Commander), wrapped sources readable",
      tac_src.count("twai_framer") == 1 and tac_src.count("FRM.resolve(") == 1 and "FRM.resolve(self, st)" in tac_src
      and "def update_phase" in inspect.getsource(T.Tactician.update_phase))

print("\n%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
