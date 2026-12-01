"""test_twai_cmd8.py - CMD8a (twai_cmdroute.py): GN1, EL2, H2, H2b and PK1 yield units held by a leader, scenes S1 to
S17 of Plan_CMD8.md section 4 plus the holders added after the plan (CMD5b re-route, CMD6b book, CMD9a commit).
Real Tactician and unit json; the leaders' stores are hand-set (the gate reads them live). The hooks are driven through
the writers' own functions: twai_front2.arb_ok, twai_pikes._arb_ok, twai_genplus.general_group (_start, _keep) and
Tactician.step (EL2 helpers). Start: python twai_dev\\tests\\test_twai_cmd8.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys
import types

import twai_arbclaim as A
import twai_cmdroute as CR
import twai_front2 as F2
import twai_genplus as GNP
import twai_genradius as GR
import twai_pikes as PK
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (CR.CMD8A_ON, GNP.GN1_ON, GR.GN2_ON, T.H1_ON, __import__("twai_elescort").EL3_ON,
        __import__("twai_cmdeleph").CMD9A_ON, __import__("twai_giveup").GIVEUP_ON)
CR.CMD8A_ON = GNP.GN1_ON = True   # the regression may run this file with the switch off: the package checks pin it
GR.GN2_ON = False                 # as test_twai_gn1: the old GN1 reach
T.H1_ON = False                   # the stub below stands in for tac.h1
__import__("twai_elescort").EL3_ON = False    # as test_twai_el2: the elephant charges alone
__import__("twai_cmdeleph").CMD9A_ON = False  # as test_twai_el2: no timing gate (the CMD9a store is hand-set below)
__import__("twai_giveup").GIVEUP_ON = False   # as test_twai_el2
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYP = {"gen": ("Rom_General", "cav"), "cit": ("GAR_Gre_Armed_Citizens", "inf"), "eq": ("Rom_Equites", "cav"),
       "ele": ("MERC_Syri_Mercenary_Elephants_Start", "ranged"), "rgen": ("Gre_Royal_Cav", "cav"),
       "vel": ("Rom_Velites", "ranged")}


def unit(uid, typ, x, z, men=70):
    t, kind = TYP[typ]
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": 400 if kind == "ranged" else None, "general": uid in ("A1.1", "E1.1"),
            "width": 20.0, "hidden": False, "under_fire": False, "range": 180.0 if typ == "ele" else None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {},
            "vehicles": {}, "caps": {"withdraw", "rout"}}


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_left",
         "A1.6": "line2", "A1.7": "reserve", "A1.8": "line1", "A1.9": "hammer_right"}


def tactician(logs, roles=ROLES):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = dict(roles)
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = {"withdraw", "rout"}, True
    t.h1 = H1()
    return t


def book5(t, jobs, now=100, ended=None):
    """A CMD5a book (tac._cmd5) and SU1 jobs {helper: (request unit, threat, t0)}."""
    t.__dict__["_cmd5"] = {"tick": now, "loans": {}, "rest": {}, "ended": dict(ended or {}), "said": {}, "esc": {},
                           "keep": {}, "touch": {}, "err": False}
    t.__dict__["su1"] = types.SimpleNamespace(jobs={h: {"spot": s, "foe": f, "t0": t0} for h, (s, f, t0) in jobs.items()})


def y(t, uid, w, now=100):
    return CR.yields(t, uid, w, now)


def said(L, text):
    return sum(1 for x in L if x.startswith(text))


C = types.SimpleNamespace   # the H2 context of arb_ok: c.tac, c.now

# ---- S1 switch off, S2 unknown and direct writers
L = []
t = tactician(L)
book5(t, {"A1.7": ("A1.2", "E1.3", 90)})
CR.CMD8A_ON = False
off = [y(t, "A1.7", w) for w in CR.WRITERS]
CR.CMD8A_ON = True
check("S1 switch off: every listed writer gets None on a loaned unit, no CMD8 line, no tac._cmd8",
      off == [None] * len(CR.WRITERS) and not any(x.startswith("CMD8") for x in L) and "_cmd8" not in t.__dict__, (off, L))
check("S2 unknown and direct writers (SV1, WF1, ESC1, XYZ) are never gated, even on a loaned unit",
      [y(t, "A1.7", w) for w in ("SV1", "WF1", "ESC1", "XYZ")] == [None] * 4 and y(t, "A1.7", "H2") == "commander")

# ---- S3 GN1 and a GE2 emergency claim on the general (10 s hold)
L = []
t = tactician(L)
A.write(t, "A1.1", "GE2", "General GE2 guard", 100)
got = [y(t, "A1.1", "GN1", 100), y(t, "A1.1", "GN1", 109), y(t, "A1.1", "GN1", 111)]
check("S3 GN1 with a GE2 emergency claim: 'general' at 100 and 109, None once the claim ran out (111); "
      "'CMD8: GN1 yields A1.1 to general (GE2 claim, emergency)'", got == ["general", "general", None]
      and said(L, "CMD8: GN1 yields A1.1 to general (GE2 claim, emergency)") == 1, (got, L))

# ---- S4 GN1, the general in a CMD4 group
t = tactician([])
t.__dict__["_cmd4"] = {"tick": 100, "state": "charge", "ids": ["A1.1", "A1.5"], "core": "A1.5"}
g4 = [y(t, "A1.1", "GN1")]
t.__dict__["_cmd4"]["state"] = "hold"
g4.append(y(t, "A1.1", "GN1"))
check("S4 GN1: the general in a CMD4 group in charge 'cavalry'; in state hold (released) None", g4 == ["cavalry", None], g4)

# ---- S5 EL2 and a CS1 sweep (A1.4 EL2/CS1 ping-pong of 20261123_200448)
L = []
t = tactician(L)
t.__dict__["_cs1"] = {"mode": "A", "tick": 99, "u": {"A1.5": ("hunt", "E1.6", False), "A1.9": ("sr1", "wavering"),
                                                      "_b": ("nob",)}}
g5 = [y(t, "A1.5", "EL2"), y(t, "A1.9", "EL2")]
t.__dict__["_cs1"]["tick"] = 90
g5.append(y(t, "A1.5", "EL2"))
check("S5 EL2: a CS1 hunter 'cavalry' ('CMD8: EL2 yields A1.5 to cavalry (CS1 sweep)'); a rider CS1 refused (sr1 key) "
      "None; a stale sweep (10 s old) None", g5 == ["cavalry", None, None]
      and said(L, "CMD8: EL2 yields A1.5 to cavalry (CS1 sweep)") == 1, (g5, L))

# ---- S6 EL2, a foot unit on an SU1 loan
L = []
t = tactician(L)
book5(t, {"A1.7": ("A1.2", "E1.3", 90)})
g6 = [y(t, "A1.7", "EL2")]
book5(t, {"A1.7": ("A1.2", "E1.3", 90)}, ended={("A1.7", "SU1", 90): 100})
g6.append(y(t, "A1.7", "EL2", 101))
check("S6 EL2: foot on an SU1 loan 'commander' ('loan SU1 to A1.2'); the loan ended by CMD5 None",
      g6 == ["commander", None] and said(L, "CMD8: EL2 yields A1.7 to commander (loan SU1 to A1.2)") == 1, (g6, L))

# ---- S7 EL2, a BF1 binder
t = tactician([])
t.__dict__["_bf1"] = {"cases": {"E1.2": {"b": "A1.2", "f": ["A1.5"], "e": "E1.2"}}}
check("S7 EL2: the BF1 binder 'line 1', its flanker too", [y(t, "A1.2", "EL2"), y(t, "A1.5", "EL2")] == ["line 1"] * 2)

# ---- S8 H2 through arb_ok
L = []
t = tactician(L)
book5(t, {"A1.7": ("A1.2", "E1.3", 90)})
A.write(t, "A1.4", "GE2", "Guard general GE2", 100)
c8 = C(tac=t, now=100)
r8 = [F2.arb_ok(c8, "A1.7"), F2.arb_ok(c8, "A1.6")]
check("S8 H2 arb_ok: a unit on a loan False, a free one True", r8 == [False, True], r8)
r8b = [y(t, "A1.4", "H2"), F2.arb_ok(c8, "A1.4")]
check("S8 H2 and a unit with only a GE2 claim: CMD8 None (H2 skips the claim part), ARB1 refuses it, no CMD8 line",
      r8b == [None, False] and not any(x.startswith("CMD8: H2 yields A1.4") for x in L)
      and any(x.startswith("ARB1: A1.4") for x in L), (r8b, L))

# ---- S9 H2b and the missile leader (CMD7a records of the last tick)
L = []
t = tactician(L)
t.tick = 100
M = {"focus": "left", "since": 80, "units": {"A1.8": {"tier": 1, "target": "E1.2", "side": None, "why": "relieve"},
                                             "A1.9": {"tier": 3, "target": "E1.3", "side": None, "why": "main"},
                                             "A1.6": {"tier": 6, "target": "E1.4", "side": None, "why": "duel"}}, "asks": []}
t.board = {"missiles": M}
t.__dict__["_cmd1"] = {"cmd7": {"snap": {"tick": 99, "missiles": M}, "field": None}}
c9 = C(tac=t, now=100)
r9 = [y(t, "A1.8", "H2b"), y(t, "A1.9", "H2b"), y(t, "A1.6", "H2b"), F2.arb_ok(c9, "A1.8", "H2b", True)]
check("S9 H2b: CMD7 tier 1 relieve 'missiles', tier 3 main None, tier 6 (CMD7b duel) 'missiles'; arb_ok False",
      r9 == ["missiles", None, "missiles", False]
      and said(L, "CMD8: H2b yields A1.8 to missiles (CMD7 relieve on E1.2)") == 1, (r9, L))

# ---- S10 PK1: the front take is never refused
t = tactician([])
book5(t, {"A1.7": ("A1.2", "E1.3", 90)})
ctx = {"now": 100}
r10 = [PK._arb_ok(t, "A1.7", ctx, True), PK._arb_ok(t, "A1.7", ctx), PK._arb_ok(t, "A1.6", ctx)]
check("S10 PK1 _arb_ok: front take on a loaned unit True (safety), non front False, a free unit True",
      r10 == [True, False, True], r10)

# ---- S11 log gap, S12 summary
L = []
t = tactician(L)
book5(t, {"A1.7": ("A1.2", "E1.3", 90)})
for k in (100, 105, 109, 110, 125):
    y(t, "A1.7", "EL2", k)
n11 = said(L, "CMD8: EL2 yields A1.7")
check("S11 one line per writer and unit per 10 s (100, 110; not 105, 109), again at 125: 3 lines", n11 == 3, L)
y(t, "A1.7", "H2", 130)
y(t, "A1.6", "EL2", 159)
s59 = said(L, "CMD8 summary")
y(t, "A1.6", "EL2", 160)
check("S12 summary 60 s after the first counted yield: 'CMD8 summary t=160: EL2 x3, H2 x1' (none at 159)",
      s59 == 0 and said(L, "CMD8 summary t=160: EL2 x3, H2 x1") == 1, L)

# ---- S13 siege
L = []
t = tactician(L)
book5(t, {"A1.7": ("A1.2", "E1.3", 90)})
t.siege_def = lambda: True
check("S13 siege: None, no CMD8 line, no tac._cmd8", y(t, "A1.7", "EL2") is None and "_cmd8" not in t.__dict__
      and not any(x.startswith("CMD8") for x in L), L)

# ---- S14 broken CMD5 book
L = []
t = tactician(L)
book5(t, {"A1.7": ("A1.2", "E1.3", 90)})
del t.__dict__["_cmd5"]["ended"]
r14 = [y(t, "A1.7", "EL2", 100), y(t, "A1.7", "H2", 101)]
check("S14 broken tac._cmd5: None for both writers, one 'CMD8 error' line", r14 == [None, None]
      and said(L, "CMD8 error") == 1, (r14, L))

# ---- S15 EL2 helpers (Tactician.step): A1.4 has a GE1 guard claim, A1.5 and A1.6 help (scene of test_twai_el2)
OWN = [unit("A1.1", "gen", 100, -20, 35), unit("A1.9", "ele", 60, 0, 13), unit("A1.4", "cit", 60, -80, 90),
       unit("A1.5", "eq", 140, -30, 60), unit("A1.6", "cit", -60, -40, 90), unit("A1.7", "cit", 60, -30, 90),
       unit("A1.8", "cit", -20, 40, 90)]
FOE = [unit("E1.3", "cit", 60, 20, 150), unit("E1.6", "cit", -20, 60, 150)]


def helpers(on):
    CR.CMD8A_ON = on
    L = []
    t = tactician(L)
    A.write(t, "A1.4", "GE1", "Guard general GE1", 99)
    t.step(scene(100, OWN + FOE))
    CR.CMD8A_ON = True
    return sorted(g["units"][0] for g in t.last_groups if g["name"].startswith("EL2 help")), L


h15, L15 = helpers(True)
check("S15 helpers skip A1.4 (GE1 guard claim, 'CMD8: EL2 yields A1.4 to unit safety') and take A1.5 and A1.6",
      h15 == ["A1.5", "A1.6"] and said(L15, "CMD8: EL2 yields A1.4 to unit safety (GE1 claim, emergency)") == 1,
      (h15, [x for x in L15 if "EL2" in x or "CMD8" in x]))

# ---- S16 GN1 _start and _keep (the duel scene of test_twai_gn1: E1.1 at 30 men beside the general)
GTYP = {"A1.1": "gen", "A1.2": "cit", "E1.1": "rgen", "E1.3": "cit"}
GPOS = {"A1.1": (60, -120, 75), "A1.2": (-150, -20, 150), "E1.1": (60, -60, 30), "E1.3": (-150, 0, 150)}


def gn1(t, tick):
    st = scene(tick, [unit(k, GTYP[k], x, z, men) for k, (x, z, men) in GPOS.items()])
    t.tick = tick
    t.observe(st)
    return GNP.general_group(t, st, st["by_id"]["A1.1"], t.foes(st))


def gtac(L):
    t = tactician(L, {"A1.1": "general", "A1.2": "line1"})
    t.plan = {"intent": "x", "posture": "attack"}
    return t


L = []
t = gtac(L)
A.write(t, "A1.1", "GE2", "General GE2", 0)
g16 = gn1(t, 0)
check("S16 _start: a general with a GE2 claim takes no duel on E1.1 (None, 'CMD8: GN1 yields A1.1 to general')",
      g16 is None and said(L, "CMD8: GN1 yields A1.1 to general (GE2 claim, emergency)") == 1
      and not any(x.startswith("GN1: general A1.1 attacks") for x in L), (g16, L))
L = []
t = gtac(L)
k16 = [(gn1(t, 0) or {}).get("name")]
A.write(t, "A1.1", "GE2", "General GE2", 1)
k16.append(gn1(t, 1))
rest = t.__dict__["gn1"]["rest"]
check("S16 _keep: the running duel ends at the claim ('GN1: general ends his strike on E1.1 (yields to general)') "
      "with GN1's rest (%s), so no jump back when the claim runs out at 11" % rest,
      k16 == ["General GN1 enemy general", None] and rest == 1 + GNP.GN1_REST_S > 11
      and said(L, "GN1: general ends his strike on E1.1 (yields to general)") == 1, (k16, rest, L))

# ---- holders added after the plan: CMD5b re-route, CMD6b line 1 book, CMD9a elephant commit
t = tactician([])
book5(t, {})
t.__dict__["_cmd5"]["reroute"] = {"A1.4": {"to": "A1.3", "threat": "E1.4", "writer": "H4", "old": "SU1", "t0": 80,
                                           "from": "A1.2", "since": 100, "until": 105}}
check("CMD5b: a pending re-route holds the helper for the commander (100 to 105), not after",
      [y(t, "A1.4", "H2", 100), y(t, "A1.4", "EL2", 105), y(t, "A1.4", "H2", 106)] == ["commander", "commander", None])
L = []
t = tactician(L)
t.tick = 100
B1 = {"left": {}}
t.board = {"line1": B1, "large": {}}
t.__dict__["_cmd6b"] = {"snap": {"tick": 100, "line1": B1}, "field": None, "book": {"A1.2": {"target": "E1.2"}}}
L9 = {"sector": "right", "since": 90, "why": "break", "units": {}}
t.board["large"]["elephants"] = L9
t.__dict__["_cmd1"] = {"cmd9a": {"snap": {"tick": 99, "large": L9, "sector": "right", "members": {"A1.9"}},
                                 "field": None}}
__import__("twai_cmdeleph").CMD9A_ON = True
r17 = [y(t, "A1.2", "EL2"), y(t, "A1.2", "H2"), y(t, "A1.2", "PK1"), y(t, "A1.9", "PK1"), y(t, "A1.9", "EL2")]
__import__("twai_cmdeleph").CMD9A_ON = False
check("CMD6b book holds A1.2 against EL2 ('line 1', 'CMD6b book on E1.2'), not against its own writers H2 and PK1; "
      "the CMD9a commit holds the elephant A1.9 against PK1 ('elephants'), not against EL2",
      r17 == ["line 1", None, None, "elephants", None]
      and said(L, "CMD8: EL2 yields A1.2 to line 1 (CMD6b book on E1.2)") == 1
      and said(L, "CMD8: PK1 yields A1.9 to elephants (CMD9a commit right)") == 1, (r17, L))

# ---- S17 switch off: the hooks as before
CR.CMD8A_ON = False
t = tactician([])
book5(t, {"A1.7": ("A1.2", "E1.3", 90)})
r = [F2.arb_ok(C(tac=t, now=100), "A1.7"), PK._arb_ok(t, "A1.7", {"now": 100})]
L = []
t = gtac(L)
A.write(t, "A1.1", "GE2", "General GE2", 0)
r.append((gn1(t, 0) or {}).get("name"))
CR.CMD8A_ON = True
h17, L17 = helpers(False)
check("S17 off: arb_ok and _arb_ok True on a loan, GN1 duels despite the GE2 claim, helpers take A1.4 and A1.5, no "
      "CMD8 line", r == [True, True, "General GN1 enemy general"] and h17 == ["A1.4", "A1.5"]
      and not any(x.startswith("CMD8") for x in L + L17), (r, h17))

(CR.CMD8A_ON, GNP.GN1_ON, GR.GN2_ON, T.H1_ON, __import__("twai_elescort").EL3_ON,
 __import__("twai_cmdeleph").CMD9A_ON, __import__("twai_giveup").GIVEUP_ON) = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
