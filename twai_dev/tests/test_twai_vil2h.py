"""test_twai_vil2h.py - VIL2h: a village map found late makes the start plan again (twai_vilreplan). A real Commander
(fake Claude backend as in test_twai_clt1.py, or the NoBackend at level easy) in the Consentia village battle
(testdata/vil2d_deployments.json, the AI attacks): the village map pick stays undecided at the start, the map comes
later (as VIL2i, VIL2f or VIL2g set it in the loader result). Levels normal/hard: one new start plan ask with the reason
through the existing review path (tac.ask, want_claude, new conversation with the full briefing); a pending ask delays
it; level easy: LP1 runs once more with the village map; no Claude: a log line. The SO1 check, VIL2i and the save
reads are off in the test; the region memory is a temporary file.
Needs the map dump (twai_karten) for the village model; without it the map checks pass empty.
Start: python twai_dev\\tests\\test_twai_vil2h.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import json
import os
import shutil
import tempfile
import threading
import types

import twai_battlefield as BF
import twai_general2 as G2
import twai_localplan as LP
import twai_paths as P
import twai_quickask as QA
import twai_tactics as T
import twai_village as V
import twai_vilrecheck as VR
import twai_vilreplan as VRP

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULTS = (VRP.VIL2H_ON, QA.QUICKASK_ON, BF.FIELD_CHECK_ON, VR.VIL2I_ON, V.VIL2D_ON, V.VIL2E_ON, V.VIL2D_RESUME,
            V.VIL1B_FILE)
TMP = tempfile.mkdtemp(prefix="twai_vil2h_")
QA.QUICKASK_ON = False          # no real quick claude process in a test
BF.FIELD_CHECK_ON = False       # the village stays a village (no SO1 sally check on the temp folder)
VR.VIL2I_ON = False             # the map is set by the test, not by a recheck thread
V.VIL2D_ON = V.VIL2E_ON = False   # no save read
V.VIL2D_RESUME = os.path.join(TMP, "resume")
V.VIL1B_FILE = os.path.join(TMP, "_villages.json")
DATA = json.load(open(os.path.join(HERE, "testdata", "vil2d_deployments.json"), encoding="utf-8"))
CONS = "20261206_185149_consentia"
VILLAGE = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified",
           "text": "BATTLE TYPE VILLAGE TEST: you attack the village."}
PLAN = {"intent": "Claude holds", "posture": "defend", "keep_plan": False}
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def scene(tick):
    us = []
    for r in DATA[CONS]["units"]:
        us.append({"id": r[0], "side": r[0][0], "type": r[1], "kind": r[2], "x": float(r[4]), "z": float(r[5]),
                   "bearing": 90.0 if r[0][0] == "A" else 270.0, "men": r[3], "routing": False, "moving": False,
                   "visible": True, "ammo": None, "general": r[0] == "A1.1", "width": 30.0, "hidden": False,
                   "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": None,
                   "ability": None})
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


class Fake(object):
    model, exe, usage, tokens = "opus", None, None, None

    def __init__(self, gate=None):
        self.answer, self.err, self.asked, self.gate = dict(PLAN), None, [], gate

    def start(self):
        pass

    def stop(self):
        pass

    def restart(self):
        pass

    def ask(self, text, timeout=None):
        self.asked.append(text)
        if self.gate is not None:
            self.gate.wait(10)
        return json.loads(json.dumps(self.answer)), self.err


def commander(level, backend=None, battle=VILLAGE, known=False):
    lg = []
    be = backend if backend is not None else Fake()
    c = G2.Commander(be, DB, TMP, lg.append, G2.NullDiag(), None, os.path.join(TMP, "plans_%s.txt" % level))
    c.level = level
    c.setup_done = True
    c.tac.battle = dict(battle)
    c.tac.gabil.avail = {}
    c.tac.gabil.known = True
    s = V.state(c.tac)
    s["tries"], s["load"] = 1, {"model": RA if known else None, "text": "test pick", "n": 0, "sure": None}
    return c, be, lg


def run(c, k0, k1, at=None, join=True):
    """Ticks k0..k1; at: tick at which the village map appears in the loader result (late "battle start")."""
    outs = []
    for k in range(k0, k1 + 1):
        if at is not None and k == at:
            ld = V.state(c.tac)["load"]
            ld["model"], ld["late"] = RA, "battle start"
        outs.append(c.tick(scene(k)) or [])
        if join and c.pending:
            c.pending[0].join(5)
    return outs


def vlines(lg):
    return [x for x in lg if x.startswith("VIL2h")]


def reason_asks(be):
    return [t for t in be.asked if "village map found late" in t]


try:
    KARTEN = P.data_path(P.game_dir(), "twai_karten")
    RA = next((V.load(KARTEN, tl, sz) for tl, sz in V.minor_maps(KARTEN) if tl.split("/")[-1] == "roman_minor_city_a"),
              None)
except Exception:  # noqa
    RA = None
REAL = RA is not None

try:
    # ------------------------------------------------------------ A. switch, reason, hook place
    check("default: VIL2H_ON on", DEFAULTS[0] is True)
    check("the reason starts with 'Battle start' (an OBJ_REASONS and QUICK_REASONS prefix: asked at once, RQ1 rules)",
          VRP.REASON.startswith(T.OBJ_REASONS) and VRP.REASON.startswith(tuple(__import__(
              "twai_quickask").QUICK_REASONS)) and "village map found late" in VRP.REASON, VRP.REASON)
    src = inspect.getsource(G2.Commander.tick)
    check("hook in Commander.tick after C0r, before the Claude ask check and before LP1",
          src.index("RT.observe(self, st)") < src.index("VRP.step(self, st)") < src.index("self.tac.want_claude(")
          < src.index("LP.step(self, st)"))

    # ------------------------------------------------------------ B. level normal, map found late
    c, be, lg = commander("normal")
    o1 = run(c, 1, 4)
    check("normal: the start plan is asked at tick 1 without the map, no VIL2h line, the start counted as blind",
          len(be.asked) == 1 and not vlines(lg) and c.__dict__["_vil2h"]["blind"] is True, (len(be.asked), vlines(lg)))
    o2 = run(c, 5, 8, at=5)
    vl = vlines(lg)
    check("normal: the map comes at tick 5: one VIL2h line naming the map and the new Claude ask",
          not REAL or (len(vl) == 1 and "roman_minor_city_a minor_a found late (tick 5, battle start)" in vl[0]
                       and "Claude is asked for a new start plan" in vl[0]), vl)
    check("normal: no ask before the ask gap is over (tick 5 to 8: still one ask)", len(be.asked) == 1, len(be.asked))
    o3 = run(c, 9, 30)
    ra = reason_asks(be)
    check("normal: after the gap exactly one new start plan ask with the reason (2 asks in all)",
          not REAL or (len(be.asked) == 2 and len(ra) == 1
                       and "Battle start again: village map found late: roman_minor_city_a minor_a" in ra[0]),
          (len(be.asked), [t[:120] for t in be.asked]))
    check("normal: the new ask is a new conversation with the full briefing (battle text, recap of the last plan)",
          not REAL or (ra and "BATTLE TYPE VILLAGE TEST" in ra[0] and ra[0].startswith("New conversation")
                       and any("new Claude conversation" in x for x in lg)), ra and ra[0][:200])
    check("normal: the plan log line names the reason and Claude's second plan came in",
          not REAL or (any(x.startswith("Battle plan requested") and "village map found late" in x for x in lg)
                       and c.plans == 2), c.plans)
    check("normal: once per battle (no second VIL2h line, no second reason ask), orders go out, no error",
          not REAL or (len(vlines(lg)) == 1 and len(reason_asks(be)) == 1 and any(o1 + o2 + o3)
                       and not [x for x in lg if "error" in x.lower()]), [x for x in lg if "error" in x.lower()])

    # ------------------------------------------------------------ C. map known when the start plan was made
    c, be, lg = commander("normal", known=True)
    run(c, 1, 25)
    check("map known at the start: no VIL2h line, no reason ask, the check ends",
          not vlines(lg) and not reason_asks(be) and (not REAL or c.__dict__["_vil2h"]["done"]), vlines(lg))

    # ------------------------------------------------------------ D. a pending ask delays it
    gate = threading.Event()
    c, be, lg = commander("hard", backend=Fake(gate))
    run(c, 1, 2, join=False)
    run(c, 3, 14, at=3, join=False)
    vl = vlines(lg)
    check("pending: the start plan ask still runs when the map comes: the VIL2h line says after the running ask",
          not REAL or (len(vl) == 1 and "after the running ask" in vl[0]), vl)
    check("pending: no second ask while the first runs (tick 3 to 14: one ask)", len(be.asked) == 1, len(be.asked))
    gate.set()
    if c.pending:
        c.pending[0].join(5)
    run(c, 15, 30)
    check("pending: after the first answer the new start plan ask goes out once",
          not REAL or (len(be.asked) == 2 and len(reason_asks(be)) == 1), len(be.asked))

    # ------------------------------------------------------------ E. level easy: LP1 once more
    c, be, lg = commander("easy", backend=G2.NoBackend())
    run(c, 1, 3)
    lp0 = [x for x in lg if x.startswith("LP1")]
    check("easy: LP1 ran without the map (no local start plan), the start counted as blind",
          lp0 and "no local start plan" in lp0[0] and c.__dict__["_vil2h"]["blind"] is True, lp0)
    run(c, 4, 12, at=4)
    vl = vlines(lg)
    lpv = [x for x in lg if x.startswith("LP1: local village start plan")]
    check("easy: the late map gives one VIL2h line and LP1 makes the village start plan once (VIL1)",
          not REAL or (len(vl) == 1 and "LP1 makes the local start plan once more" in vl[0] and len(lpv) == 1
                       and (c.tac.plan or {}).get("intent", "").startswith("Local plan (village, VIL1)")),
          (vl, lpv, (c.tac.plan or {}).get("intent")))
    check("easy: no Claude ask, no error", not getattr(c.backend, "asked", None)
          and not [x for x in lg if "error" in x.lower()], [x for x in lg if "error" in x.lower()])

    # ------------------------------------------------------------ F. no Claude at level normal
    c, be, lg = commander("normal", backend=G2.NoBackend())
    run(c, 1, 3)
    run(c, 4, 10, at=4)
    vl = vlines(lg)
    check("no Claude (level normal): one VIL2h line 'no Claude, the plan stays', no reason queued",
          not REAL or (len(vl) == 1 and "no Claude, the plan stays" in vl[0]
                       and not [r for r in c.tac.ask_reasons if "village" in r]), (vl, c.tac.ask_reasons))

    # ------------------------------------------------------------ G. switch off
    VRP.VIL2H_ON = False
    c, be, lg = commander("normal")
    outs = run(c, 1, 4) + run(c, 5, 30, at=5)
    check("switch off: no VIL2h state or line, one start plan ask only (as before), orders go out, no error",
          "_vil2h" not in c.__dict__ and not vlines(lg) and len(be.asked) == 1 and any(outs)
          and not [x for x in lg if "error" in x.lower()], (len(be.asked), vlines(lg)))
    VRP.VIL2H_ON = True

    # ------------------------------------------------------------ H. not a village, error guard
    c, be, lg = commander("normal", battle={"kind": "field", "ai": "attacker", "battle_type": "land_normal",
                                             "text": "BATTLE TYPE FIELD BATTLE"})
    run(c, 1, 12)
    check("field battle: no VIL2h line, no reason ask", not vlines(lg) and not reason_asks(be), vlines(lg))

    class Broken(object):
        level, no_claude = "normal", False
        tac = types.SimpleNamespace(battle=dict(VILLAGE), siege_def=lambda: False, siege_att=lambda: False,
                                    _vil1="not a dict")

        def __init__(self):
            self.lines = []

        def log(self, x):
            self.lines.append(x)
    b = Broken()
    VRP.step(b, scene(3))
    VRP.step(b, scene(4))
    check("error guard: a broken commander logs 'VIL2h error' once, never raises, the check ends",
          len(b.lines) == 1 and b.lines[0].startswith("VIL2h error") and b.__dict__["_vil2h"]["done"], b.lines)
finally:
    (VRP.VIL2H_ON, QA.QUICKASK_ON, BF.FIELD_CHECK_ON, VR.VIL2I_ON, V.VIL2D_ON, V.VIL2E_ON, V.VIL2D_RESUME,
     V.VIL1B_FILE) = DEFAULTS
    shutil.rmtree(TMP, ignore_errors=True)
print("RESULT %d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
