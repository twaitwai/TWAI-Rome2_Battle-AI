"""test_twai_cmd7d.py - CMD7d (twai_overranks.py, owner rule 06.12.): javelins and slings may throw over own ranks,
a free corridor is still preferred, an own unit right in front still blocks, the friendly fire at the target stays.
Synthetic scenes (positions in metres, types from twai_units.json): CMD7a's _blocker directly, CMD7c in full
Tactician.step scenes (army goal pinned to "break the stand-off" as test_twai_cmd7c), CMD7b's back spot helpers.
Start: python twai_dev\\tests\\test_twai_cmd7d.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12. (owner: all ratios from stats): exact missile scenes measured on cost (javelin spot over own A1.5)
import math
import os

import twai_cmdgoal as CG
import twai_cmdmiss as CM7
import twai_cmdshoot as CM7C
import twai_mcover as MC
import twai_overranks as OV
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


JAV, BOW, SLING = "AOR_10_Sicily_Lucanian_Light_Infantry", "3c_Aux_Archers", "3c_Ara_Arabian_Slingers"
TYPES = {"A1.1": "Rom_General", "A1.2": "Rom_Principes_Early_Allied", "A1.3": "Rom_Principes_Early_Allied",
         "A1.4": "Rom_Principes_Early_Allied", "A1.10": JAV, "A1.11": BOW, "A1.12": SLING,
         "E1.1": "Gre_Light_Cav", "E1.2": "Aux_Ita_Socii_Extraordinarii", "E1.3": "Gal_Shortswordsmen"}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.10": "missile"}
T.H1_ON = False   # the H1 level store needs a live game (stub below), as test_twai_cmd7c


class H1:
    def score(self, uid):
        return None
    level = score

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def unit(uid, x, z, ammo=600.0):
    typ = TYPES[uid]
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 100, "routing": False, "moving": False,
            "visible": True, "ammo": ammo if uid in ("A1.10", "A1.11", "A1.12") else None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def state(pos, tick=300):
    us = [unit(uid, x, z) for uid, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tac(lg=None):
    return T.Tactician(DB, log=(lg.append if lg is not None else (lambda s: None)))


def blk(pos, uid="A1.10", eid="E1.3", on=True, lg=None):
    old = OV.CMD7D_ON
    OV.CMD7D_ON = on
    try:
        s = state(pos)
        t = tac(lg)
        u = s["by_id"][uid]
        return CM7._blocker(t, s, u, s["by_id"][eid], CM7._rng(t, u))
    finally:
        OV.CMD7D_ON = old


def bid(x):
    return x["id"] if x else None


# ---------------------------------------------------------------- 1. defaults and helpers
check("1 defaults: switch on, front 8 m below MC_HOLD_BACK_M (CMD7c's behind spot stays legal), say 30 s",
      (OV.CMD7D_ON, OV.CMD7D_FRONT_M, OV.CMD7D_SAY_S) == (True, 8.0, 30) and OV.CMD7D_FRONT_M < MC.MC_HOLD_BACK_M)
J = {"id": "A1.10", "x": 0.0, "z": 0.0}
E = {"id": "E1.3", "x": 0.0, "z": 80.0}
check("2 front_block: an own unit 5 m in front blocks, 5 m behind and 12 m in front do not",
      bid(OV.front_block(J, (0.0, 0.0), E, [{"id": "A1.3", "x": 2.0, "z": 5.0}])) == "A1.3"
      and OV.front_block(J, (0.0, 0.0), E, [{"id": "A1.3", "x": 0.0, "z": -5.0}]) is None
      and OV.front_block(J, (0.0, 0.0), E, [{"id": "A1.3", "x": 0.0, "z": 12.0}]) is None)
check("3 corridor_block (old CMD7a corridor): 10 m beside the line blocks, 15 m beside and 5 m short of e do not",
      bid(OV.corridor_block(J, (0.0, 0.0), E, [{"id": "A1.3", "x": 10.0, "z": 40.0}])) == "A1.3"
      and OV.corridor_block(J, (0.0, 0.0), E, [{"id": "A1.3", "x": 15.0, "z": 40.0}]) is None
      and OV.corridor_block(J, (0.0, 0.0), E, [{"id": "A1.3", "x": 0.0, "z": 75.0}]) is None)

# ---------------------------------------------------------------- 2. CMD7a's _blocker
# E1.3 at (0, 100) in melee with own A1.4 from the side (30 m, 90 degrees); the javelin A1.10 70 m behind it.
BASE = {"A1.4": (30, 100), "E1.3": (0, 100), "A1.10": (0, 30)}
OVER = dict(BASE, **{"A1.3": (0, 60)})          # own A1.3 30 m in front of the javelin, on the line of fire
lg2 = []
check("4 CMD7a off: own A1.3 on the line of fire refuses the javelin (old corridor)", bid(blk(OVER, on=False)) == "A1.3")
check("5 CMD7a on: the javelin throws over own A1.3, one CMD7d line why",
      blk(OVER, lg=lg2) is None and any("CMD7d: A1.10 may throw at E1.3 over own A1.3 (no free corridor)" in x
                                         for x in lg2), lg2)
check("6 CMD7a on: own A1.3 5 m right in front still refuses", bid(blk(dict(BASE, **{"A1.3": (0, 35)}))) == "A1.3")
FF = dict(OVER, **{"A1.2": (0, 85)})            # own A1.2 in melee with E1.3 between thrower and target (0 degrees)
check("7 CMD7a on and off: own melee A1.2 at the target in the line keeps the friendly-fire refusal",
      bid(blk(FF)) == "A1.2" and bid(blk(FF, on=False)) == "A1.2")
BOWS = {"A1.4": (30, 100), "E1.3": (0, 100), "A1.11": (0, 30), "A1.3": (0, 35)}
check("8 bows unchanged: an archer over own A1.3 (even 5 m in front) passes on and off",
      blk(BOWS, uid="A1.11") is None and blk(BOWS, uid="A1.11", on=False) is None)
SL = {"A1.4": (30, 100), "E1.3": (0, 100), "A1.12": (0, -50), "A1.3": (0, 20)}
check("9 slings as javelins: refused off by the corridor, allowed on",
      bid(blk(SL, uid="A1.12", on=False)) == "A1.3" and blk(SL, uid="A1.12") is None)

# ---------------------------------------------------------------- 3. CMD7c in full Tactician.step scenes
# Line 1 A1.2 (-60, 0), A1.3 (0, 0), A1.4 (60, 0); E1.2 130 m ahead (keeps the phase hold), E1.3 Gallic swordsmen
# (-170, 30) beyond our left wing (the CMD7c scene of test_twai_cmd7c: A1.10 walks to the left end (-105, 0)).
POS = {"A1.1": (0, -80), "A1.2": (-60, 0), "A1.3": (0, 0), "A1.4": (60, 0), "A1.10": (0, -30),
       "E1.1": (150, 600), "E1.2": (0, 130), "E1.3": (-170, 30)}
TYPES["A1.5"] = TYPES["A1.6"] = "Rom_Principes_Early_Allied"   # own foot without a role, set as obstacles


def run(pos, ov=True, ticks=4, typ=JAV):
    old, keep, o2, t10 = CM7C.CMD7C_ON, CG.army_goal, OV.CMD7D_ON, TYPES["A1.10"]
    CM7C.CMD7C_ON, OV.CMD7D_ON, TYPES["A1.10"] = True, ov, typ
    CG.army_goal = lambda tac_, now, board=None: ("break the stand-off", "test stand-off")
    lg, out = [], []
    try:
        tt = tac(lg)
        tt.anchor, tt.face, tt.front_ref = (0.0, 0.0), (0.0, 300.0), None
        tt.plan, tt.roles = {"intent": "x", "posture": "attack"}, dict(ROLES)
        tt.phase, tt.phase_since, tt.battle = "hold", 0, {"kind": "field", "ai": "attacker"}
        tt.init_men = {k: 100 for k in pos}
        tt.gabil.avail, tt.gabil.known, tt.h1 = {}, True, H1()
        for k in range(ticks):
            tt.step(state(pos, 300 + k))
            g = next((x for x in tt.last_groups if "A1.10" in x["units"]), None) or {}
            out.append({"name": g.get("name"), "task": g.get("task"), "target": g.get("target"), "to": g.get("to")})
    finally:
        CM7C.CMD7C_ON, CG.army_goal, OV.CMD7D_ON, TYPES["A1.10"] = old, keep, o2, t10
    return tt, out, lg


def pick(tt):
    return ((tt.__dict__.get("_cmd1") or {}).get("cmd7c") or {}).get("pick", {}).get("A1.10") or {}


def d7(lg):
    return [x for x in lg if x.startswith("CMD7d")]


OBST = dict(POS, **{"A1.5": (-130, 12)})        # own A1.5 on the line of fire from the left end to E1.3
t_on, o_on, l_on = run(OBST)
t_off, o_off, l_off = run(OBST, ov=False)
check("10 CMD7c on: the javelin throws at E1.3 from the left end over own A1.5 (no free spot in reach)",
      (pick(t_on).get("kind"), pick(t_on).get("eid")) == ("left end", "E1.3"), (pick(t_on), o_on[-1]))
check("11 CMD7c on: one CMD7d line names the shot over own ranks",
      any("CMD7d: A1.10 throws at E1.3 over own A1.5 from the left end" in x for x in l_on), d7(l_on))
check("12 CMD7d off (old): the corridor refuses, no CMD7c pick, no CMD7d line",
      not pick(t_off) and not d7(l_off), (pick(t_off), o_off[-1]))
# The slinger A1.10 (165 m) behind A1.2: E1.3 125 m from its place over own A1.5 (19 m ahead, beside its path), the
# engine already shoots E1.3 from there (the here-pick); the left end (-105, 0) 54 m away has a free corridor.
PREF = dict(POS, **{"A1.10": (-60, -30), "A1.5": (-76, -21)})
t_p, o_p, l_p = run(PREF, typ=SLING)
check("13 CMD7c on: the free left-end spot in reach beats the shot over own ranks from its place",
      (pick(t_p).get("kind"), pick(t_p).get("eid")) == ("left end", "E1.3") and o_p[-1]["task"] == "move"
      and not d7(l_p), (pick(t_p), o_p[-1], d7(l_p)))
t_b, o_b, l_b = run(dict(PREF, **{"A1.6": (-140, 15)}), typ=SLING)   # own A1.6 also blocks the left end's corridor
t_b0, o_b0, l_b0 = run(dict(PREF, **{"A1.6": (-140, 15)}), typ=SLING, ov=False)
check("14 left end blocked too: the slinger throws from its place over own A1.5 (on); off no shot (old)",
      (pick(t_b).get("kind"), o_b[-1]["task"], o_b[-1]["target"]) == ("here", "attack", "E1.3")
      and any("over own A1.5 from its place" in x for x in l_b) and not pick(t_b0), (pick(t_b), o_b[-1], pick(t_b0)))
s0 = state(PREF)
c0 = {"mtype": "sling", "own": [u for u in s0["units"] if u["side"] == "A"]}
u0, e0 = s0["by_id"]["A1.10"], s0["by_id"]["E1.3"]
OV.CMD7D_ON = False
r_off = OV.rank(None, u0, (-60.0, -30.0), e0, c0)
OV.CMD7D_ON = True
check("15 rank: its place over own A1.5 class 1, the left end class 0, a bow class 0, switch off always 0",
      OV.rank(None, u0, (-60.0, -30.0), e0, c0) == 1 and OV.rank(None, u0, (-105.0, 0.0), e0, c0) == 0
      and OV.rank(None, u0, (-60.0, -30.0), e0, dict(c0, mtype="arrow")) == 0 and r_off == 0)
CLOSE = dict(POS, **{"A1.10": (-60, -30), "A1.5": (-63, -24), "A1.6": (-140, 15)})   # A1.5 6.7 m right in front
t_c, o_c, l_c = run(CLOSE, typ=SLING)
check("16 CMD7c on: own A1.5 6.7 m right in front, no throw from its place", pick(t_c).get("kind") != "here",
      (pick(t_c), o_c[-1]))
UB = {"id": "A1.10", "x": -60.0, "z": -30.0}
SB = OV.step_back(UB, {"id": "E1.3", "x": -170.0, "z": 30.0}, {"mtype": "sling", "own": [UB, {"id": "A1.5", "x": -63.0, "z": -24.0}]})
check("24 step back (owner 06.12.): blocked 6.7 m in front, the spot lies 8 m back away from E1.3; a bow or a free front gets none",
      SB is not None and abs(math.dist(SB, (-60, -30)) - OV.CMD7D_FRONT_M) < 0.1 and math.dist(SB, (-170, 30)) > math.dist((-60, -30), (-170, 30))
      and OV.step_back(UB, {"id": "E1.3", "x": -170.0, "z": 30.0}, {"mtype": "arrow", "own": [UB, {"id": "A1.5", "x": -63.0, "z": -24.0}]}) is None
      and OV.step_back(UB, {"id": "E1.3", "x": -170.0, "z": 30.0}, {"mtype": "sling", "own": [UB]}) is None, SB)
check("25 CLOSE scene: the slinger steps back or walks to a free spot, never shoots from its blocked place",
      pick(t_c).get("kind") in ("step back", "behind", "left end", "right end", "engine place") or not pick(t_c), (pick(t_c), o_c[-1]))

# ---------------------------------------------------------------- 4. CMD7b back spot helpers
s4 = state({"A1.3": (0, 0), "A1.10": (0, -25), "A1.11": (-30, -25), "A1.12": (30, -25), "E1.3": (0, 60)})
t4 = tac()
by4 = s4["by_id"]
check("17 CMD7b back spot: bows always shoot, javelins and slings too with the switch on",
      OV.back(t4, by4["A1.11"]) and OV.back(t4, by4["A1.10"]) and OV.back(t4, by4["A1.12"])
      and OV.front_ok(t4, s4, by4["A1.10"], by4["E1.3"]))
OV.CMD7D_ON = False
b_off = (OV.back(t4, by4["A1.11"]), OV.back(t4, by4["A1.10"]), OV.back(t4, by4["A1.12"]))
OV.CMD7D_ON = True
check("18 CMD7b back spot with the switch off: only the bow (old)", b_off == (True, False, False), b_off)
s5 = state({"A1.3": (0, 0), "A1.10": (0, -5), "E1.3": (0, 60)})
check("19 CMD7b back spot: own A1.3 5 m in front of the javelin, no throw",
      not OV.front_ok(t4, s5, s5["by_id"]["A1.10"], s5["by_id"]["E1.3"]))

# ---------------------------------------------------------------- 5. guards
err = [x for x in l_on + l_off + l_p + l_b + l_b0 + l_c if "error" in x.lower() and "CMD7" in x]
check("20 full Tactician.step on and off: no CMD7 error line", not err, err)
check("21 no new tactician attribute: the CMD7d memory sits in tac._cmd1['cmd7d']",
      isinstance((t_on.__dict__.get("_cmd1") or {}).get("cmd7d"), dict)
      and not any(k.startswith("_cmd7d") or k.startswith("_ov") for k in t_on.__dict__))
check("22 the CMD7d line comes once per key per CMD7D_SAY_S (4 ticks, one line)",
      sum(1 for x in l_on if x.startswith("CMD7d")) == 1, d7(l_on))

C = [((0, 12, 0, 50, "E1.3"), "left end", (0, 0), {"id": "E1.3"}), ((1, 0, 0, 60, "E1.3"), "here", (0, 0), {"id": "E1.3"}),
     ((0, 5, 0, 55, "E1.3"), "behind", (0, 0), {"id": "E1.3"})]
R = sorted(OV.relax(C), key=lambda x: x[0])
check("23 fix: a free spot 120 m away counts as over own ranks (more than CMD7D_WALK_M 60 m extra walk), a free spot 50 m away still wins; off unchanged",
      [x[1] for x in R] == ["behind", "here", "left end"] and OV.relax(C)[0][0][0] == 1
      and sorted(OV.relax(C[:2]), key=lambda x: x[0])[0][1] == "here", [(x[0], x[1]) for x in R])
print("RESULT cmd7d: %s (%d errors)" % ("OK" if not fails else "FAIL", len(fails)))
raise SystemExit(len(fails))
