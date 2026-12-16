"""test_twai_arb5b.py - ARB5b: special tasks and rescues become live ARB5 jobs, ranked by the commander's goal.

Owner decision 06.12.: every rule proposes a job; the CMD2 goal ranks (owner tiers: emergency, melee, relief, formation,
special, free; twai_arbclaim.CLASSES stay the base value); a special task asks the unit's leader (CMD8a, CMD5); ARB7b's
minimum hold stays. twai_arb5b.py with hooks in twai_propose (decide, _resolve, _verdict, summary) and note() lines in
the claim writers (PT1, GE1/GE2, GE3, SPG1/SPG1f), GE4's escort group for the PT1 escort (twai_genpos.escort_job).
Checks: A tables; B stub resolver (game case 00:19:41 H4 relief vs PT1 escort by goal, GE rescues, the ARB3 melee
veto, stale groups, same in effect, ARB7b hold, the leader ask, shadow, summary, switch off); C real Tactician (GE4
escort_job, SPG1's job group sends SPG1's order) and full Commander scenes 1 to 6 with the switch on and off.
Start: python twai_dev\\tests\\test_twai_arb5b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, C4 expects ARB5b jobs in scenes where riders stand below the old CS1 bar 2.0; with KU1 live the CS1 sweep takes those riders first; the live KU1 bars are tested in test_twai_ku1_live_1512
__import__("twai_wingpic").REPLY1_PIC_ON = False
# REPLY1 fix 15.12.: pinned off: scene 3 needs the FE1 hunt for the GE3 rescue; the wing there is "cover" (outnumbered) and the picture ends the hunt (test_twai_wingpic_1412.py)
import copy
import hashlib
import math
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import
__import__("twai_strength").STR1_GLOBAL_ON = False   # pinned (STR1b 09.12.): the C4 scenes trigger ARB5b jobs only on cost ratios

S.ensure_hashseed()

import twai_arb5b as B5  # noqa: E402
import twai_arbclaim as ACL  # noqa: E402
import twai_arbiter as ARB  # noqa: E402
import twai_cmdhelp as H  # noqa: E402
import twai_cmdlead as LD  # noqa: E402
import twai_cmdroute as CR  # noqa: E402
import twai_commit as CM  # noqa: E402
import twai_enemyview as VI  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_flankrule as FLR  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_genpos as GP  # noqa: E402
import twai_meleeclaim as MCL  # noqa: E402
import twai_pikefront as PF  # noqa: E402
import twai_propose as PRO  # noqa: E402
import twai_spearsongen as SOG  # noqa: E402
import twai_startplan as SP  # noqa: E402
import twai_tactics as T  # noqa: E402
__import__("twai_idlerider").SPV1_ON = False   # pin 07.12. (SPV1): the rider evade moves scene 3 (cav-spears) ARB0b lines on/off 8/5; this test pins the ARB5b on/off fingerprint
__import__("twai_cavspear").SP2_FIELD_ON = False   # pin 15.12. (SP2 field gate, CAV step 1): scene 3 (cav-spears) runs another course with the spear gate (SU1 sends no rider to free spears); this test pins the ARB5b on/off fingerprint, the gate is tested in test_twai_sp2_field_1412.py

fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:900]))
    if not ok:
        fails.append(name)


class setting:
    """with setting([(module, name, value)]): values set, restored afterwards."""
    def __init__(self, pairs):
        self.pairs, self.old = pairs, []

    def __enter__(self):
        for mod, name, v in self.pairs:
            self.old.append((mod, name, getattr(mod, name)))
            setattr(mod, name, v)
        return self

    def __exit__(self, *exc):
        for mod, name, v in reversed(self.old):
            setattr(mod, name, v)
        return False


class Tac:
    """Stub tactician for the resolver: tick, notes, log, the CMD board with the goal."""
    def __init__(self, tick=100, goal="attack"):
        self.tick, self.notes, self.lines = tick, {}, []
        self.board = {"goal": {"army": goal}} if goal else {}

    def log(self, t):
        self.lines.append(t)

    def siege_def(self):
        return False

    def siege_att(self):
        return False


def unit(uid, x, z, **kw):
    return dict({"id": uid, "side": uid[0], "x": float(x), "z": float(z), "men": 150, "type": "Rom_Hastati",
                 "kind": "inf", "routing": False}, **kw)


def st_at(tick, by=()):
    return {"tick": tick, "pa1_field": True, "by_id": {u["id"]: u for u in by}, "units": list(by)}


NOEXIT = [(PRO, "_stay_exit", lambda *a: None)]   # the may_leave recheck needs a real Tactician (section C)
# the game case 06.12. battle 1 (00:19:41): spears A1.8 relieve hoplites A1.6 against E1.7; A1.8 is Claude's escort
U = [unit("A1.1", 0, -150, kind="cav", type="Rom_General"), unit("A1.6", 0, 0), unit("A1.8", 30, -20),
     unit("E1.7", 0, 4), unit("E1.1", 60, -120, kind="cav", type="Car_General")]
RELIEF = {"name": "Relief A1.8", "units": ["A1.8"], "task": "attack", "target": "E1.7", "run": True}
ESC = {"name": "Guard general GE4 escort A1.8", "units": ["A1.8"], "task": "move", "to": [10.0, -140.0],
       "shape": "free", "positions": [{"unit": "A1.8", "x": 10.0, "z": -140.0}], "face": [60.0, -120.0], "run": True}
PT1C = ("A1.8", "PT1", "PT1 escort", None)
LOAN = [(H, "_live", lambda tac, m: {"A1.8": ("H4", "A1.6", "E1.7", 90)})]   # CMD5: A1.8 is on loan H4 to A1.6


def pt1_escort(t):
    t.pt1 = {"tasks": {"A1.8": {"kind": "escort", "target": None, "status": "running", "part": 1}}}
    t.__dict__["_cmd5"] = {"loans": {}}


def run(groups, by=U, claims=(), notes=(), melee=(), goal="attack", mode="live", pairs=(), pre=None, esc=ESC,
        on=True):
    """One resolver slot at tick 100 on the stub: claims (uid, src, why, until), notes (uid, src, group, tick), ARB3
    melee claims (uid, record). Returns (tac, groups after the slot)."""
    t = Tac(100, goal)
    if pre:
        pre(t)
    for uid, src, why, until in claims:
        ACL.write(t, uid, src, why, 100, until)
    for uid, rec in melee:
        MCL._slot(t, uid, True)["ARB3"] = dict(rec)
    g = copy.deepcopy(groups)
    with setting([(PRO, "ARB5_MODE", mode), (B5, "ARB5B_ON", on),
                  (GP, "escort_job", lambda tac, st, foes, uid: copy.deepcopy(esc) if esc and uid == "A1.8" else None)]
                 + NOEXIT + list(pairs)):
        for uid, src, grp, tick in notes:
            B5.note(t, uid, src, grp, tick)
        PRO.resolve(t, st_at(100, by), g, [u for u in by if u["side"] == "E"])
    return t, g


def holder(gs, uid):
    return next((x for x in gs if uid in (x.get("units") or ())), None)


def done(t, uid):
    return (t.__dict__.get("_arb5") or {}).get("done", {}).get(uid)


def b5lines(t):
    return [x for x in t.lines if x.startswith("ARB5b")]


# ---------------------------------------------------------------- A. tables
print("--- A. switch, family and rank tables")
src = open(B5.__file__, encoding="utf-8").read()
check("A1 defaults: ARB5B_ON True; ARB5_LIVE_FAM untouched (4 families); the melee rule registered; CMD8a writers "
      "PT1 and SPG1; tier bases fall from emergency to free by 200; CLASSES unchanged (task 70, safety 60, "
      "emergency 90, melee 95); owner goal shifts (save the army: special, break the stand-off: formation)",
      "ARB5B_ON = True" in src and B5.ARB5B_ON is True
      and tuple(PRO.ARB5_LIVE_FAM) == ("may_leave", "ARB3", "ridertable", "lure")
      and "ARB5b" in [r[0] for r in PRO._RULES] and CR.WRITERS["PT1"][1] is False and CR.WRITERS["SPG1"][1] is False
      and [B5.TIER_BASE[x] for x in B5.TIERS] == [1000, 800, 600, 400, 200, 0]
      and [ACL.CLASSES[c][0] for c in ("task", "safety", "emergency", "melee")] == [70, 60, 90, 95]
      and B5.GOAL_SHIFT["save the army"] == {"special": 500} and B5.GOAL_SHIFT["break the stand-off"] == {
          "formation": 200}, (B5.TIER_BASE, PRO.ARB5_LIVE_FAM))
cases = {"H4 relief": ({"src": "H4", "cls": "safety", "kind": "final", "label": "Relief A1.8"}, "relief"),
         "PT1 claim": ({"src": "PT1", "cls": "task", "kind": "claim"}, "special"),
         "SPG1 claim": ({"src": "SPG1", "cls": "task", "kind": "claim"}, "special"),
         "GE3 claim": ({"src": "GE3", "cls": "emergency", "kind": "claim"}, "emergency"),
         "SPG1f claim": ({"src": "SPG1f", "cls": "emergency", "kind": "claim"}, "emergency"),
         "guard box": ({"src": "guard", "cls": "emergency", "kind": "final"}, "emergency"),
         "SU1 help": ({"src": "SU1", "cls": "emergency", "kind": "final"}, "relief"),
         "ARB3 stay": ({"src": "ARB3", "cls": "melee", "kind": "claim3"}, "melee"),
         "Line 1": ({"src": "line", "cls": "role", "kind": "final", "label": "Line 1"}, "formation"),
         "Pair": ({"src": "pair", "cls": "role", "kind": "final", "label": "Pair A1.6"}, "formation"),
         "Claude": ({"src": "HS1", "cls": "directive", "kind": "final"}, "formation"),
         "Line 2": ({"src": "line", "cls": "role", "kind": "final", "label": "Line 2"}, "free"),
         "GE4 escort": ({"src": "GE4", "cls": "safety", "kind": "final"}, "free"),
         "PK1": ({"src": "PK1", "cls": "shape", "kind": "final"}, "free")}
got = {k: B5.tier(c) for k, (c, _w) in cases.items()}
check("A2 tiers of the game pairs: H4 relief 3, PT1/SPG1 claims 5, GE3/SPG1f/guard 1, SU1 3, ARB3 2, Line 1 and "
      "Pair 4, Claude directive 4, Line 2, GE4 escort and PK1 free", all(got[k] == w for k, (_c, w) in cases.items()),
      got)

# ---------------------------------------------------------------- B. stub resolver
print("--- B. the resolver with ARB5b on a stub tactician (game case 06.12. 00:19:41 and others)")
ta, ga = run([RELIEF], claims=[PT1C], goal="attack", pre=pt1_escort, pairs=LOAN)
check("B1 goal attack: H4's relief (relief 660) beats the PT1 escort (special 270): A1.8 keeps 'Relief A1.8', no "
      "disagreement; the ARB5b line names the goal and both scores", ga == [RELIEF] and not ta._arb5["pend"]
      and ta._arb5["chosen"]["A1.8"]["src"] == "H4" and any(
          "goal attack: 'Relief A1.8' (H4 relief 660) over 'PT1 claim (PT1 escort)' (PT1 special 270)" in x
          for x in b5lines(ta)), (ga, b5lines(ta), ta._arb5["chosen"].get("A1.8")))
ts, gs = run([RELIEF], claims=[PT1C], goal="save the army", pre=pt1_escort, pairs=LOAN)
check("B2 goal save the army: the escort (special 770) beats the relief: A1.8 runs GE4's escort group under its own "
      "name (executed live); the H4 loan does not refuse PT1 (a CMD5 taker), no CMD8 line",
      [x["name"] for x in gs] == ["Guard general GE4 escort A1.8"] and gs[0]["to"] == ESC["to"]
      and done(ts, "A1.8") == "executed" and not any(x.startswith("CMD8") for x in ts.lines),
      (gs, done(ts, "A1.8"), ts.lines[-3:]))
to, go = run([RELIEF], claims=[PT1C], goal="save the army", pre=pt1_escort, pairs=LOAN, on=False)
check("B3 switch off, same scene: today's resolver exactly: PT1 wins by number (70 over 60) and stays log only "
      "('family claim not live'), groups unchanged, no ARB5b memory, no ARB5b line",
      go == [RELIEF] and done(to, "A1.8") == "family claim not live" and to._arb5["chosen"]["A1.8"]["src"] == "PT1"
      and "b5" not in to._arb5 and not b5lines(to), (go, done(to, "A1.8"), b5lines(to)))
GE3G = {"name": "Guard general GE3 rescue A1.8", "units": ["A1.8"], "task": "attack", "target": "E1.1", "run": True}
GE3C = ("A1.8", "GE3", "rescue of the general from E1.1", 120)
rows = []
for fin in ({"name": "Relief SU1 A1.8", "units": ["A1.8"], "task": "attack", "target": "E1.7"}, RELIEF,
            {"name": "Claude: A1.8", "units": ["A1.8"], "task": "attack", "target": "E1.7"},
            {"name": "Line 1", "units": ["A1.8"], "task": "move", "to": [30.0, -20.0]}):
    for gl in ("attack", "hold", "save the army", "break the stand-off", "win time", "pursue"):
        t, g = run([fin], claims=[GE3C], notes=[("A1.8", "GE3", GE3G, 100)], goal=gl)
        rows.append((fin["name"], gl, [x["name"] for x in g] == [GE3G["name"]] and done(t, "A1.8") == "executed"))
check("B4 a GE3 rescue with its group of this tick wins and runs over SU1 help, H4 relief, a Claude directive and "
      "line 1 under every goal", all(r[2] for r in rows), [r for r in rows if not r[2]])
MEL = ("A1.2", {"src": "ARB3", "cls": "melee", "prio": 95, "why": "held", "with": ["E1.2"], "since": 90,
                "until": 200, "x": 0.0, "z": 0.0})
UM = [unit("A1.2", 0, 0), unit("E1.2", 0, 4), unit("E1.1", 50, 0, kind="cav", type="Car_General")]
AWAY = [{"name": "Line 2", "units": ["A1.2"], "task": "move", "to": [0.0, -80.0]}]
GE2C = ("A1.2", "GE2", "helps the general against E1.1", 110)
G21 = {"name": "Guard general GE2 A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.1", "run": True}
tv, gv = run(AWAY, by=UM, claims=[GE2C], notes=[("A1.2", "GE2", G21, 100)], melee=[MEL])
G22 = dict(G21, target="E1.2")
tk, gk = run(AWAY, by=UM, claims=[GE2C], notes=[("A1.2", "GE2", G22, 100)], melee=[MEL])
check("B5 ARB3 melee stay: a GE2 job that leaves the melee (on E1.1) drops out (twai_meleeclaim.veto): the stay on "
      "E1.2 runs, ARB5b veto line, no 'ARB3:' line; a GE2 job on the melee enemy E1.2 keeps the melee and runs",
      [x["name"] for x in gv] == ["melee stay E1.2 A1.2"] and gv[0]["target"] == "E1.2"
      and any("GE2 job leaves the melee ARB3 holds" in x for x in b5lines(tv)) and not any(
          x.startswith("ARB3:") for x in tv.lines)
      and [x["name"] for x in gk] == ["Guard general GE2 A1.2"] and done(tk, "A1.2") == "executed",
      (gv, b5lines(tv), gk, done(tk, "A1.2")))
t6, g6 = run([RELIEF], claims=[GE3C], notes=[("A1.8", "GE3", GE3G, 99)])
t6b, g6b = run([RELIEF], claims=[PT1C], goal="save the army", pre=pt1_escort, pairs=LOAN, esc=None)
check("B6 no job of this tick: a GE3 group noted last tick, or a PT1 escort GE4 does not need: 'no job group', "
      "today's group stays", g6 == [RELIEF] and str(done(t6, "A1.8")).startswith("no job group")
      and g6b == [RELIEF] and str(done(t6b, "A1.8")).startswith("no job group"),
      (done(t6, "A1.8"), done(t6b, "A1.8")))
t7, g7 = run([ESC], claims=[PT1C], goal="save the army", pre=pt1_escort)
check("B7 same in effect: today's group is GE4's escort group, the PT1 escort's job is the same: no change, no "
      "disagreement (the 41 GE4->PT1 unit ticks of battle 2 become agreements)",
      g7 == [ESC] and done(t7, "A1.8") == "same in effect" and not t7._arb5["pend"], (g7, done(t7, "A1.8")))
tr = Tac(100, "save the army")
fin = dict(PRO._cand(tr, "A1.8", "final", "H4", "Relief A1.8", "Relief A1.8", 0, "safety"), group=RELIEF)
ptc = dict(PRO._cand(tr, "A1.8", "claim", "PT1", None, "PT1 claim (PT1 escort)", 2, "task"), group=ESC,
           value=("move", 10.0, -140.0))
gec = dict(PRO._cand(tr, "A1.8", "claim", "GE3", None, "GE3 claim (rescue)", 2, "emergency"), group=GE3G,
           value=("attack", "E1.1"))
with setting([(CM, "ARB7B_MODE", "live")]):
    free_w = PRO.decide(tr, "A1.8", "job", [fin, ptc], 100)["src"]
    tr.__dict__["_arb7b"] = {"tick": 100, "events": [(100, "A1.8", "kept", "Relief A1.8", None)]}
    held_w = PRO.decide(tr, "A1.8", "job", [fin, ptc], 100)["src"]
    resc_w = PRO.decide(tr, "A1.8", "job", [fin, ptc, gec], 100)["src"]
check("B8 ARB7b minimum hold: under save the army the escort wins a free relief, but not one the commitment keeps this "
      "tick (PT1 is no reflex); a GE3 rescue (reflex) still wins the kept unit",
      (free_w, held_w, resc_w) == ("PT1", "H4", "GE3"), (free_w, held_w, resc_w))
U9 = [unit("A1.3", 0, 0, bearing=None), unit("E1.3", 0, 30), unit("E1.1", 80, 60, kind="cav", type="Car_General")]
SPG = {"name": "Spears on general SPG1 A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.1", "run": True,
       "on_target_lost": "halt"}
SPC = ("A1.3", "SPG1", "spears on his general E1.1", 110)
L1 = [{"name": "Line 1", "units": ["A1.3"], "task": "move", "to": [0.0, -5.0]}]


def line1(t):
    t.board["formations"] = {"line1": {"units": {"A1.3": {}}}}


t9, g9 = run(L1, by=U9, claims=[SPC], notes=[("A1.3", "SPG1", SPG, 100)], goal="save the army", pre=line1,
             pairs=[(VI, "VIS1_ON", False)])
t9a, g9a = run(L1, by=U9, claims=[SPC], notes=[("A1.3", "SPG1", SPG, 100)], goal="attack", pre=line1,
               pairs=[(VI, "VIS1_ON", False)])


def book(t):
    t.__dict__["_cmd6b"] = {"book": {"A1.3": {"target": "E1.3"}}}


L2 = [{"name": "Line 2", "units": ["A1.3"], "task": "move", "to": [0.0, -40.0]}]
t9b, g9b = run(L2, by=U9, claims=[SPC], notes=[("A1.3", "SPG1", SPG, 100)], goal="attack", pre=book,
               pairs=[(LD, "held", lambda tac, uid: uid == "A1.3")])
t9c, g9c = run(L2, by=U9, claims=[SPC], notes=[("A1.3", "SPG1", SPG, 100)], goal="attack",
               pre=lambda t: (pt1_escort(t), t.__dict__["_cmd5"].update(loans={})), pairs=[(
                   H, "_live", lambda tac, m: {"A1.3": ("H4", "A1.6", "E1.7", 90)})])
check("B9 the leader ask: a line 1 member with an enemy 30 m in front is refused to SPG1 even under save the army "
      "('leader line 1 refuses (CMD5: line 1 with an enemy in front)'); under attack line 1 (formation 410) already "
      "beats SPG1 (special 280); a CMD6b book row refuses through CMD8a ('CMD8: SPG1 yields A1.3 to line 1'); an H4 "
      "loan refuses SPG1 (no CMD5 taker); today's groups stay",
      g9 == L1 and done(t9, "A1.3") == "leader line 1 refuses (CMD5: line 1 with an enemy in front)"
      and g9a == L1 and t9a._arb5["chosen"]["A1.3"]["src"] == "line"
      and g9b == L2 and str(done(t9b, "A1.3")).startswith("leader line 1 refuses (CMD6b book on E1.3)")
      and any(x.startswith("CMD8: SPG1 yields A1.3 to line 1") for x in t9b.lines)
      and g9c == L2 and str(done(t9c, "A1.3")).startswith("leader commander refuses (loan H4"),
      (done(t9, "A1.3"), t9a._arb5["chosen"].get("A1.3", {}).get("src"), done(t9b, "A1.3"), done(t9c, "A1.3"),
       [x for x in t9b.lines if "CMD8" in x]))
t10, g10 = run([RELIEF], claims=[PT1C], goal="save the army", pre=pt1_escort, pairs=LOAN, mode="shadow")
with setting([(PRO, "ARB5_MODE", "shadow")]):
    PRO.post(t10, None, st_at(100, U), {"A1.8": ("attack", "E1.7")})
check("B10 shadow: the same decision is only logged ('live would execute it'), groups unchanged",
      g10 == [RELIEF] and done(t10, "A1.8") == "would execute"
      and any("live would execute it" in x for x in t10.lines), (g10, t10.lines[-2:]))
PRO.post(ts, None, st_at(100, U), {"A1.8": ("move", 10.0, -140.0)})
PRO.summary(ts)
sm = [x for x in ts.lines if x.startswith("ARB5b summary")]
check("B11 summary: one 'ARB5b summary' line after the ARB5 lines (job groups 1, goal rank changed 1, jobs that run "
      "1 (PT1 1)); the disagreement line says 'executed (live)'",
      len(sm) == 1 and "job groups 1" in sm[0] and "jobs that run 1 (PT1 1)" in sm[0]
      and any("executed (live)" in x for x in ts.lines), (sm, ts.lines[-4:]))

# ---------------------------------------------------------------- C. real Tactician, full scenes
print("--- C. real Tactician: GE4's escort group, SPG1's job group; Commander scenes on and off")
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TY = {"A1.1": ("Rom_General", "cav"), "A1.6": ("Rom_Principes_Early_Allied", "inf"),
      "A1.2": ("Gal_Axewarriors", "inf"), "A1.10": ("Rom_Hastati_Early_Allied", "inf"),
      "A1.7": ("3c_Aux_Archers", "ranged"), "A1.11": ("Gal_Axewarriors", "inf"),
      "A1.12": ("Rom_Hastati_Early_Allied", "inf"), "A1.13": ("Rom_Hastati_Early_Allied", "inf"),
      "E1.1": ("Car_General", "cav"), "E1.4": ("Syr_Greek_Levies", "inf"), "E1.5": ("Gre_Light_Cav", "cav")}


def tunit(uid, x, z, men=150):
    typ, kind = TY[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def tscene(tick, pos):
    us = [tunit(k, *v) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self):
        self.levels = {}

    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def ttac(roles, anchor=(0.0, -150.0), face=(0.0, 300.0), logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = anchor, face
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = dict(roles)
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


old_h1 = T.H1_ON
T.H1_ON = False
BASE = {"A1.1": (0, -170), "A1.10": (-30, -100), "A1.2": (30, -100), "A1.6": (150, -200), "A1.7": (0, -130),
        "E1.4": (0, 300)}
eq = []
for pos in ({"E1.5": (200, -260)}, {"E1.5": (300, 300)}):
    t = ttac({"A1.1": "general", "A1.10": "line1", "A1.2": "line1", "A1.6": "line2", "A1.7": "missile"})
    SP.state(t)["escort"] = "A1.6"
    for k in range(3):
        st = tscene(k, dict(BASE, **pos))
        t.step(st)
    es = holder(t.last_groups, "A1.6")
    job = GP.escort_job(t, st, t.foes(st), "A1.6")
    eq.append((es.get("name"), (job or {}).get("name"), job and math.hypot(job["to"][0] - es["to"][0],
                                                                           job["to"][1] - es["to"][1]) <= 5.0,
               GP.escort_job(t, st, t.foes(st), "A1.10"), GP.escort_job(t, tscene(9, dict(BASE, **pos)),
                                                                        t.foes(st), "A1.6")))
check("C1 GE4 escort_job (read only): with a threat behind the line it is the group escort_groups gave A1.6 this "
      "tick (same name and point within the 5 m rounding); None for another unit, without a threat and for a tick "
      "GE4 did not run", eq[0][0] == eq[0][1] == "Guard general GE4 escort A1.6" and eq[0][2] and eq[0][3] is None
      and eq[0][4] is None and eq[1][0] == "Line 2" and eq[1][1] is None, eq)
SPOS = {"A1.1": (-54, 456, 75), "A1.11": (-6, 490), "A1.12": (63, 506), "A1.13": (70, 440), "E1.1": (120, 482, 60),
        "E1.4": (130, 640, 200)}
LINE2 = {"name": "Line 2", "units": ["A1.11", "A1.12", "A1.13"], "task": "move", "to": [20.0, 440.0], "shape": "line"}


def spg1_tick(on, later):
    """twai_spearsongen.apply over 9 ticks (test_twai_spg1 scene: A1.12 attacks his general at tick 8); at tick 8 a
    later writer may put A1.12 into 'PK1 back A1.12', then the live resolver slot runs. Returns A1.12's group."""
    t = ttac({"A1.1": "general", "A1.11": "line2", "A1.12": "line2", "A1.13": "line2"}, (0.0, 300.0), (200.0, 500.0))
    gs = []
    with setting([(PRO, "ARB5_MODE", "live"), (B5, "ARB5B_ON", on), (SOG, "SPG1_ON", True), (ACL, "ARB1_ON", True)]):
        for k in range(9):
            st = tscene(k, SPOS)
            t.tick = k
            t.observe(st)
            gs = copy.deepcopy([LINE2])
            SOG.apply(t, st, gs, t.foes(st))
        if later:
            gs = [dict(x, units=[u for u in x["units"] if u != "A1.12"]) for x in gs]
            gs = [x for x in gs if x["units"]] + [{"name": "PK1 back A1.12", "units": ["A1.12"], "task": "move",
                                                   "to": [63.0, 420.0]}]
        st["pa1_field"] = True
        PRO.resolve(t, st, gs, t.foes(st))
    return holder(gs, "A1.12"), t


g_today, _t = spg1_tick(True, False)
g_back, tb = spg1_tick(True, True)
g_off, _t = spg1_tick(False, True)

check("C2 SPG1 as a job: A1.12 attacks his general at tick 8 (SPG1's own group); a later writer takes it into 'PK1 "
      "back': the resolver runs SPG1's job group, the same group (name, target, run, halt) and so the same order; "
      "switch off: the PK1 move stays",
      (g_today or {}).get("name", "").startswith("Spears on general SPG1") and g_back is not None
      and {k: g_back.get(k) for k in ("name", "task", "target", "run", "on_target_lost")} == {
          k: g_today.get(k) for k in ("name", "task", "target", "run", "on_target_lost")}
      and done(tb, "A1.12") == "executed" and (g_off or {}).get("name") == "PK1 back A1.12",
      (g_today, g_back, done(tb, "A1.12"), g_off))
T.H1_ON = old_h1

G = {"lost": [], "broken": []}
_RES = PRO.resolve


def resolve_guard(tac, st, groups, foes):
    """Counts units the slot leaves without a group and executed jobs on a dead or routing target."""
    before = {u for g in groups for u in g.get("units") or ()}
    _RES(tac, st, groups, foes)
    after = {u for g in groups for u in g.get("units") or ()}
    G["lost"] += sorted(before - after)
    by = st.get("by_id") or {}
    for uid, w in ((tac.__dict__.get("_arb5") or {}).get("chosen") or {}).items():
        v = w.get("value") or ()
        if (tac._arb5.get("done") or {}).get(uid) == "executed" and v and v[0] == "attack" and (
                by.get(v[1]) is None or by[v[1]].get("routing")):
            G["broken"].append((st["tick"], uid, v))


PRO.resolve = resolve_guard
CAP = {}


def run_sim(sim, ticks, ai_role="AI defender", probe=None):
    """Real Commander over a SceneSim (as test_twai_golive1.run_sim) -> (cmd, logs); fills CAP."""
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle(ai_role)
    del FLR._LINES[:]
    del PF._LINES[:]
    PF._SAID.clear()
    logs = []
    GF.new_battle(S.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    seq, sent = 1000, []
    for i in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        lines = cmd.tick(st) or []
        sent.append(tuple(lines))
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        if probe:
            probe(i, sim, cmd, st)
    cmd.close()
    CAP.clear()
    CAP.update(sent=sent, logs=logs, cmd=cmd)
    return cmd, logs


calls = [0]
_MEM = B5._mem


def mem_count(tac, now):
    calls[0] += 1
    return _MEM(tac, now)


B5._mem = mem_count
with setting([(PRO, "ARB5_MODE", "off")]):   # warm-up: wrappers that attach once per process (as test_twai_golive1)
    sim, role = S.SCENES[1][1]()
    run_sim(sim, S.SCENES[1][2], role)
scen = {}
for no in sorted(S.SCENES):
    name, build, ticks = S.SCENES[no]
    out = {}
    for on in (True, False):
        del G["lost"][:], G["broken"][:]
        calls[0] = 0
        with setting([(PRO, "ARB5_MODE", "live"), (B5, "ARB5B_ON", on)]):
            sim, role = build()
            run_sim(sim, ticks, role)
        cap = dict(CAP)
        tac = cap["cmd"].tac
        b = (tac.__dict__.get("_arb5") or {}).get("b5") or {}
        out[on] = {"lines": sum(len(x) for x in cap["sent"]), "lost": list(G["lost"]), "broken": list(G["broken"]),
                   "sha": hashlib.sha1(repr(cap["sent"]).encode()).hexdigest()[:10],
                   "err": [x for x in cap["logs"] if x.startswith(("ARB5 error", "ARB5b error"))],
                   "b5lines": len([x for x in cap["logs"] if x.startswith("ARB5b")]),
                   "pp": len([x for x in cap["logs"] if x.startswith("ARB0b") and not x.startswith("ARB0b rider:")]),   # ARB0b fix 11.12.: rider lines are no churn lines
                   "exec": dict(b.get("exec") or {}), "n": dict(b.get("n") or {}), "mem": calls[0],
                   "b5": "b5" in (tac.__dict__.get("_arb5") or {})}
    scen[no] = out
B5._mem = _MEM
bad = {no: {k: v for k, v in o[True].items() if k in ("lost", "broken", "err") and v} for no, o in scen.items()
       if o[True]["lost"] or o[True]["broken"] or o[True]["err"]}
check("C3 scenes 1 to 6 with ARB5b on: no unit loses its group in the slot, no executed job on a dead or routing "
      "target, no ARB5/ARB5b error; ARB5b jobs that run %s, notes %s" % (
          {no: o[True]["exec"] for no, o in scen.items()}, {no: o[True]["n"].get("notes") for no, o in scen.items()}),
      not bad, bad)
more = {no: (o[True]["lines"], o[False]["lines"], o[True]["pp"], o[False]["pp"]) for no, o in scen.items()
        if o[True]["pp"] > o[False]["pp"] + 2 or (not o[True]["exec"] and o[True]["sha"] != o[False]["sha"])}
# scene 3 (cav-spears): GE3's rescue of the general takes A1.6 back from 'FE1 hunt' for 4 ticks (meet points of the
# writer), then 'rescue over'; the battle runs another course (128 vs 106 order lines, ARB0b 8 vs 7)
check("C4 scenes 1 to 6: on writes no more ARB0b churn lines than off (+2), a scene without an ARB5b job sends "
      "exactly off's orders, ARB5b jobs ran in some scene; lines, ARB0b lines and hashes on/off %s" % {
          no: (o[True]["lines"], o[False]["lines"], o[True]["pp"], o[False]["pp"], o[True]["sha"], o[False]["sha"])
          for no, o in scen.items()}, not more and any(o[True]["exec"] for o in scen.values()), more)
offs = {no: (o[False]["mem"], o[False]["b5"], o[False]["b5lines"]) for no, o in scen.items()}
check("C5 switch off: ARB5b never touches the resolver memory (0 memory calls, no 'b5' key) and writes no ARB5b line "
      "in any scene", all(v == (0, False, 0) for v in offs.values()), offs)
PRO.resolve = _RES

print("%d checks, %d failed" % (N[0], len(fails)))
print("RESULT arb5b: %s" % ("OK (%d checks)" % N[0] if not fails else "%d FAILED of %d: %s" % (
    len(fails), N[0], "; ".join(fails))))
raise SystemExit(len(fails))
