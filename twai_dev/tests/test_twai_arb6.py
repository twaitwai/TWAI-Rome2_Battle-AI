"""test_twai_arb6.py - ARB6: the frame resolver, the decide half of CLT1 (twai_framer.py, FRAME_MODE "live").

A. data and units on a fake tactician: classes and the reused ARB7b commitment, Claude's frame against GATHER1 and a
   builder, the battle lost, engine against engine, the CLT1 text with and without the live tail, the hook is a no-op
   without state. B. real Commander, level normal, fake Claude: GATHER1 against Claude's anchor (guard 1), the CLT1
   line names winner and reason (guard 3), the battle lost, a builder wins. C. level easy (no Claude frame): two
   engine writers in one tick give one write and no flip within 20 s (guard 2), a higher class takes at once, a lone
   writer acts as today. D. FRAME_MODE "tell" is CLT1 (guard 4), "off" gives today's orders, hook placement.
Start: python twai_dev\\tests\\test_twai_arb6.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import json
import os
import tempfile

import twai_commit as CM
import twai_framer as FRM
import twai_fort as FT
import twai_gather as GTR
import twai_general2 as G2
import twai_quickask as QA
import twai_seek as SK
import twai_tactics as T
import twai_whiteflag as WD

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
QA.QUICKASK_ON = False      # no real quick claude process in a test
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)[:600]))
    if not ok:
        fails.append(name)


class Tac(object):
    """Fake tactician: the frame fields and a log."""
    def __init__(self, anchor=(0.0, 0.0), face=(0.0, 300.0), posture="defend", phase="hold"):
        self.anchor, self.face, self.plan, self.phase = anchor, face, {"posture": posture}, phase
        self.phase_since, self.step_since = 0, 0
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


print("--- A. data and units")
check("A1 FRAME_MODE default live; classes builder 85 > Claude directive 80 > GATHER1 task 70 > BO2 shape 50; the "
      "commitment is ARB7b's S time (twai_commit.hold_for('S') = 20 s), no own number",
      FRM.FRAME_MODE == "live" and FRM._rank("SEEK1") == 85 and FRM._rank("Claude") == 80
      and FRM._rank("GATHER1") == 70 and FRM._rank("BO2") == 50 and FRM._hold_s() == CM.hold_for("S") == 20)

t = based()
s = FRM._state(t, {"tick": 20})
g20 = FRM._beats(t, s, "GATHER1", ((20.0, 0.0), (20.0, 300.0)), 20)
g10 = FRM._beats(t, s, "GATHER1", ((10.0, 0.0), (10.0, 300.0)), 20)
s40 = FRM._beats(t, s, "SEEK1", ((40.0, 0.0), (40.0, 300.0)), 20)
check("A2 Claude's frame: GATHER1 20 m off loses (your plan holds, directive over task), 10 m off is inside the plan "
      "(wins, no loser), the builder SEEK1 40 m off wins over Claude's plan with its reason",
      not g20[0] and g20[1] == "your plan holds (directive over task)" and g20[2] == "Claude's plan"
      and g10[0] and g10[2] is None and s40[0] and s40[2] == "Claude's plan" and "no enemy in sight" in s40[1],
      (g20, g10, s40))
keep_lost = WD.really_lost
WD.really_lost = lambda tac: True
try:
    gl = FRM._beats(t, s, "GATHER1", ((20.0, 0.0), (20.0, 300.0)), 20)
finally:
    WD.really_lost = keep_lost
check("A3 the battle lost: GATHER1 20 m off wins over Claude's plan, reason 'the battle is lost'",
      gl[0] and gl[1] == "the battle is lost" and gl[2] == "Claude's plan", gl)

t1 = Tac()   # level easy: no Claude frame
s1 = FRM._state(t1, {"tick": 100})
s1["hold"] = ("FORT1", 100)
eq_in = FRM._beats(t1, s1, "SEEK1", ((50.0, 0.0), (50.0, 300.0)), 119)
eq_out = FRM._beats(t1, s1, "SEEK1", ((50.0, 0.0), (50.0, 300.0)), 120)
low = FRM._beats(t1, s1, "GATHER1", ((50.0, 0.0), (50.0, 300.0)), 110)
s1["hold"] = ("BO2", 100)
high = FRM._beats(t1, s1, "GATHER1", ((50.0, 0.0), (50.0, 300.0)), 101)
check("A4 engine against engine (no Claude frame): an equal class loses inside the 20 s commitment and takes after "
      "it, a lower class loses, a higher class takes at once",
      not eq_in[0] and "FORT1 holds the frame (builder, commitment 20 s)" == eq_in[1] and eq_out[0]
      and not low[0] and high[0], (eq_in, eq_out, low, high))

tb = based()
cur = [(20.0, 0.0), 0.0, "attack", "hold"]
tb.__dict__["_clt"]["last"].update({"anchor": "GATHER1", "posture": "UF1"})
tell_items = FRM._items(tb.__dict__["_clt"], cur)
live_empty = FRM._items(tb.__dict__["_clt"], cur, {"won": {}, "over": {}})
live = FRM._items(tb.__dict__["_clt"], cur, {"won": {}, "over": {"GATHER1": (20.0, 0.0, "your plan holds (x)")}})
check("A5 CLT1 text: tell (no ARB6 state) is CLT1's own text; live names a posture winner with its listed engine "
      "reason and adds the proposal not taken",
      tell_items == FRM._items1(tb.__dict__["_clt"], cur) and "winner" not in "; ".join(tell_items[0])
      and live_empty[0][0] == tell_items[0][0]
      and "posture defend -> attack by UF1 (winner UF1 over Claude's plan because under missile fire the defence ends)"
      in live_empty[0] and "GATHER1 proposed the anchor 20 m off: not taken, your plan holds (x)" in live[0],
      (tell_items, live_empty, live))

tt = Tac()
FRM.resolve(tt, {"tick": 5, "pa1_field": True})
tt2 = based()
tt2.siege_on = True
s2 = FRM._state(tt2, {"tick": 5})
s2["early"].append(("GATHER1", FRM._pre6(tt2, None), ((40.0, 0.0), (40.0, 300.0))))
tt2.anchor = (40.0, 0.0)
FRM.resolve(tt2, {"tick": 5})
check("A6 the hook is a strict no-op without ARB6 state (a tactician without wrapped writers) and on a siege tick "
      "(siege mode on: a pending change is not touched)",
      "_arb6" not in tt.__dict__ and not tt.logs and tt2.anchor == (40.0, 0.0) and s2["early"]
      and FRM._six("GATHER1", tt2, (tt2, {"tick": 5})) is None, (tt.__dict__.keys(), tt.logs, tt2.anchor))

print("--- B. real Commander, level normal, fake Claude")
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


gdir = tempfile.mkdtemp(prefix="twai_arb6_")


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


def frame_lines(text):
    return [x for x in (text or "").splitlines() if x.startswith("ENGINE CHANGES SINCE YOUR PLAN")]


class fakes(object):
    """Swap the originals behind the CLT1 wrappers (and GATHER1's inner _update) for the test writers."""
    def __init__(self, gather=None, fort=None, seek=None):
        self.want = [(GTR, "_update", gather, False), (FT.groups, "_clt1_orig", fort, True),
                     (SK.apply, "_clt1_orig", seek, True)]
        self.old = []

    def __enter__(self):
        for obj, attr, fn, _w in self.want:
            if fn is not None:
                self.old.append((obj, attr, getattr(obj, attr)))
                setattr(obj, attr, fn)
        return self

    def __exit__(self, *exc):
        for obj, attr, v in reversed(self.old):
            setattr(obj, attr, v)


def dist(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


c, be, lg = commander("normal")
tick(c, 1)
tick(c, 2)
a0, f0 = tuple(c.tac.anchor), tuple(c.tac.face)
G_AT = ((a0[0] + 20.0, a0[1]), (f0[0] + 20.0, f0[1]))


def gather_fake(tac, st):
    tac.anchor, tac.face = G_AT   # GATHER1's tuple write: the meeting point, the form phase held open
    tac.phase, tac.phase_since = "form", st["tick"]


anchors, phases = [], []
with fakes(gather=gather_fake):
    for k in range(3, 9):
        tick(c, k)
        anchors.append(tuple(c.tac.anchor))
        phases.append((c.tac.phase, c.tac.phase_since))
cn, ben, lgn = commander("normal")
plain = []
for k in range(1, 9):
    tick(cn, k)
    if k >= 3:
        plain.append((cn.tac.phase, cn.tac.phase_since))
    c.tac.ask("Battle state critical: balance 40:60 (test)")
    be.answer, be.err = None, "timeout (test)"
    tick(c, 229)
    ask1 = frame_lines(be.asked[-1] if be.asked else "")
a6 = [x for x in lg if x.startswith("ARB6")]
check("B1 guard 1 (full step): GATHER1 holds a point 20 m off Claude's anchor every tick: Claude's anchor stands "
      "after each tick, GATHER1's form phase clock is not left behind (phase and phase_since as without GATHER1)",
      c.plans == 1 and all(dist(a, a0) < 1.0 for a in anchors) and phases == plain, (a0, anchors, phases, plain))
check("B2 one 'ARB6: ... GATHER1's frame not taken: your plan holds (directive over task)' line (not every tick), "
      "no ARB6 error",
      len([x for x in a6 if "GATHER1's frame not taken: your plan holds (directive over task)" in x]) == 1
      and not [x for x in lg if "ARB6 error" in x or "CLT1 error" in x], a6)
check("B3 guard 3: the next ask holds one 'ENGINE CHANGES SINCE YOUR PLAN' line that names the proposal not taken and "
      "why (GATHER1 proposed the anchor 20 m off: not taken, your plan holds (directive over task))",
      len(ask1) == 1 and "GATHER1 proposed the anchor 20 m off: not taken, your plan holds (directive over task)"
      in ask1[0] and "anchor moved" not in ask1[0], ask1)

cl, bel, lgl = commander("normal")
tick(cl, 1)
tick(cl, 2)
a0l = tuple(cl.tac.anchor)
G_AT = ((a0l[0] + 20.0, a0l[1]), (cl.tac.face[0] + 20.0, cl.tac.face[1]))
keep_lost = WD.really_lost
WD.really_lost = lambda tac: True
try:
    with fakes(gather=gather_fake):
        for k in range(3, 6):
            tick(cl, k)
        txt = (cl.tac.__dict__.get("_clt") or {}).get("text") or ""
finally:
    WD.really_lost = keep_lost
check("B4 the battle lost: GATHER1's point stands and the CLT1 text names the winner over Claude's plan and why",
      dist(cl.tac.anchor, G_AT[0]) < 1.0
      and "anchor moved 20 m by GATHER1 (winner GATHER1 over Claude's plan because the battle is lost)" in txt, txt)

cs, bes, lgs = commander("normal")
tick(cs, 1)
tick(cs, 2)
a0s = tuple(cs.tac.anchor)
S_AT = ((a0s[0] - 40.0, a0s[1]), (cs.tac.face[0] - 40.0, cs.tac.face[1]))


def seek_fake(tac, st, groups, foes):
    tac.anchor, tac.face = S_AT   # SEEK1's tuple write (late, after the line groups)


with fakes(seek=seek_fake):
    for k in range(3, 6):
        tick(cs, k)
    txs = (cs.tac.__dict__.get("_clt") or {}).get("text") or ""
check("B5 a builder (SEEK1, late) wins over Claude's plan: its point stands, one 'ARB6: ... SEEK1 sets the frame over "
      "Claude's plan' line, the CLT1 text names winner and reason",
      dist(cs.tac.anchor, S_AT[0]) < 1.0 and len([x for x in lgs if "SEEK1 sets the frame over Claude's plan" in x]) == 1
      and "by SEEK1 (winner SEEK1 over Claude's plan because no enemy in sight: the army searches and gathers)" in txs,
      ([x for x in lgs if "ARB6" in x], txs))

print("--- C. level easy (no Claude frame): engine against engine")
X_AT, Y_AT = [None], [None]


def fort_fake(tac, st, foes, used):
    tac.anchor, tac.face = (X_AT[0][0][0], X_AT[0][0][1]), (X_AT[0][1][0], X_AT[0][1][1])   # new tuples: FORT1 writes
    return []


def seek_y(tac, st, groups, foes):
    tac.anchor, tac.face = (Y_AT[0][0][0], Y_AT[0][0][1]), (Y_AT[0][1][0], Y_AT[0][1][1])


def easy_run(mode, n, fort=True, seek=True, gather=False, quiet_after=None):
    FRM.FRAME_MODE = mode
    try:
        ce, bee, lge = commander("easy")
        tick(ce, 1)
        a, f = tuple(ce.tac.anchor), tuple(ce.tac.face)
        X_AT[0] = ((a[0] + 30.0, a[1]), (f[0] + 30.0, f[1]))
        Y_AT[0] = ((a[0] - 30.0, a[1]), (f[0] - 30.0, f[1]))
        quiet = {"on": False}

        def fort_maybe(tac, st, foes, used):
            return [] if quiet["on"] else fort_fake(tac, st, foes, used)

        out, sent = [], []
        with fakes(fort=fort_maybe if fort else None, seek=seek_y if seek else None,
                   gather=(lambda tac, st: setattr(tac, "anchor", X_AT[0][0])) if gather else None):
            for k in range(2, 2 + n):
                if quiet_after is not None and k >= quiet_after:
                    quiet["on"] = True
                sent.append(tick(ce, k))
                out.append((k, tuple(ce.tac.anchor)))
    finally:
        FRM.FRAME_MODE = "live"
    return out, lge, sent, (X_AT[0][0], Y_AT[0][0])


live2, lg2, _s, xy2 = easy_run("live", 25)
off2, lgo, _s, xyo = easy_run("off", 25)
check("C1 guard 2: FORT1 and SEEK1 (both builders) write the anchor in the same tick: live ends every tick on FORT1's "
      "point (one write, no flip in 25 s), off ends on SEEK1's (the last writer, today)",
      all(dist(a, xy2[0]) < 1.0 for _k, a in live2) and all(dist(a, xyo[1]) < 1.0 for _k, a in off2),
      (live2[:3], off2[:3], xy2, xyo))
check("C2 the log names the holder once and SEEK1's proposal not taken once; off: no ARB6 line, no state",
      len([x for x in lg2 if "FORT1 holds the frame (builder), one write per tick" in x]) == 1
      and len([x for x in lg2 if "SEEK1's frame not taken (proposal for the next tick): FORT1 holds the frame" in x])
      == 1 and not [x for x in lgo if x.startswith("ARB6")] and not [x for x in lg2 if "ARB6 error" in x],
      [x for x in lg2 if "ARB6" in x])
live3, lg3, _s, xy3 = easy_run("live", 30, quiet_after=6)
took = [k for k, a in live3 if dist(a, xy3[1]) < 1.0]
check("C3 FORT1 goes quiet after its write of tick 5: SEEK1 (equal class) takes the frame only when the 20 s "
      "commitment has run out (tick 25), then keeps it",
      took and took[0] == 25 and took == list(range(25, 32)), (took, live3[:2]))
live4, lg4, _s, xy4 = easy_run("live", 8, fort=False, gather=True)
check("C4 a higher class takes at once: GATHER1 (task, before the hook) against SEEK1 (builder, late): SEEK1's point "
      "stands after every tick, GATHER1's write is reverted at the next hook",
      all(dist(a, xy4[1]) < 1.0 for _k, a in live4)
      and [x for x in lg4 if "GATHER1's frame not taken: SEEK1 holds the frame" in x], (live4[:3], [x for x in lg4 if "ARB6" in x]))
lone_l, _l, sent_l, _c = easy_run("live", 10, fort=False, seek=False, gather=True)
lone_o, _l, sent_o, _c = easy_run("off", 10, fort=False, seek=False, gather=True)
check("C5 level 1, a lone writer (GATHER1 alone): the same anchors and sent orders live and off (as today)",
      lone_l == lone_o and sent_l == sent_o, ([x for x in zip(lone_l, lone_o) if x[0] != x[1]][:2]))

print("--- D. tell, off, hook")


def normal_run(mode, ticks=8, gather=True):
    FRM.FRAME_MODE = mode
    try:
        cc, bb, ll = commander("normal")
        tick(cc, 1)
        tick(cc, 2)
        global G_AT
        a = tuple(cc.tac.anchor)
        G_AT = ((a[0] + 20.0, a[1]), (cc.tac.face[0] + 20.0, cc.tac.face[1]))
        sent = []
        with fakes(gather=gather_fake if gather else None):
            for k in range(3, 3 + ticks):
                sent.append(tick(cc, k))
        txt = (cc.tac.__dict__.get("_clt") or {}).get("text")
    finally:
        FRM.FRAME_MODE = "live"
    return sent, ll, cc, txt


s_t, l_t, c_t, x_t = normal_run("tell")
s_o, l_o, c_o, x_o = normal_run("off")
check("D1 guard 4: FRAME_MODE tell is CLT1: GATHER1's point stands (today), the CLT1 text 'anchor moved 20 m by "
      "GATHER1' without a winner tail, no ARB6 line or state",
      dist(c_t.tac.anchor, G_AT[0]) < 1.0 and x_t == "anchor moved 20 m by GATHER1"
      and not [x for x in l_t if x.startswith("ARB6")] and "_arb6" not in c_t.tac.__dict__, (x_t, c_t.tac.anchor))
check("D2 FRAME_MODE off gives today's orders: the same sent orders as tell every tick, no CLT1 or ARB6 line, no state",
      s_t == s_o and not [x for x in l_o if x.startswith(("CLT1", "ARB6"))] and not c_o.tac.__dict__.get("_clt")
      and "_arb6" not in c_o.tac.__dict__, [x for x in l_o if x.startswith(("CLT1", "ARB6"))][:3])
s_l0, l_l0, c_l0, _x = normal_run("live", gather=False)
s_o0, l_o0, c_o0, _x = normal_run("off", gather=False)
check("D3 without a conflict live gives the same orders as off (Claude's plan applied, every tick), no ARB6 line",
      s_l0 == s_o0 and not [x for x in l_l0 if x.startswith("ARB6")],
      [(i, a, b) for i, (a, b) in enumerate(zip(s_l0, s_o0)) if a != b][:2])
src = inspect.getsource(T.Tactician.step)
i_g, i_r, i_c = src.index("GTR.update(self, st, foes)"), src.index("FRM.resolve(self, st)"), src.index(
    "line1_center = self.anchor")
hook = src[i_g:i_c].splitlines()
check("D4 hook in Tactician.step right after GATHER1 (after the siege returns: field only), before line1_center, "
      "at most 10 lines, live only",
      i_g < i_r < i_c and len(hook) <= 10 and 'if FRM.FRAME_MODE == "live":' in src, hook)
others = [f for f in os.listdir(MOD_CODE) if f.endswith(".py") and f != "twai_framer.py"
          and '"ARB6:' in open(os.path.join(MOD_CODE, f), encoding="utf-8").read()]
check("D5 the ARB6 log prefix and tac._arb6 belong to twai_framer only",
      not others and not [f for f in os.listdir(MOD_CODE) if f.endswith(".py") and f != "twai_framer.py"
                          and "_arb6" in open(os.path.join(MOD_CODE, f), encoding="utf-8").read()], others)

print("\n%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
