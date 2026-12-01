"""test_twai_st1.py - ST1 (owner 23.11.): no steps forward and back (LF1b in twai_linefront, ML1b in
twai_escortleash, SP3c in twai_wingguard). Session 20261123_014110: A1.8 walked forward and back 17 times per battle
(LF1 released it by its position, its Line 1 slot was 43 to 57 m ahead), A1.10 took turns between ML1 rule 3 and the
flank shot and was caught on the open flank, the SP3b in-line guard A1.8 flipped guard/keep/release every second.
Synthetic scenes in metres, the line faces +z, types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_st1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_escortleash as ML
import twai_genrescue2 as R5
import twai_linefront as LF
import twai_pikewall as PKW
import twai_tactics as T
import twai_wingguard as WG

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
DEFAULTS = (LF.LF1B_ON, ML.ML1B_ON, WG.SP3C_ON)
LF.LF1_ON = ML.ML1_ON = True
T.H1_ON = False           # the stub below stands in for tac.h1
R5.SP3_ON = R5.SP3_WING_ON = WG.SP3B_ON = True
PKW.PKW1_ON = False       # the pike wall would take units in the wing guard scenes: not under test here
PIKE, HOP, AXE, GEN = "Gre_Bronze_Shield_Pike", "AOR_9_lucanian_hoplites", "Gal_Axewarriors", "Rom_General"
SPEAR, SWORD, CAV, JAV, LCAV = "Rom_Hastati", "Gal_Shortswordsmen", "Rom_Equites", "Rom_Velites", "Gre_Light_Cav"
PSPEAR = "Rom_Principes_Early_Allied"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs, roles, st, anchor=(0.0, 0.0), phase="engage"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": "attack"}, dict(roles)
    t.anchor, t.face, t.front_ref = anchor, (anchor[0], anchor[1] + 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def gof(groups):
    return {u: g for g in groups for u in g["units"]}


# ---------------------------------------------------------------- 1. LF1b: no reversal loop with the anchor ahead
LROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.8": "line1"}
BLOCK = {"members": {"A1.3", "A1.2", "A1.6"}, "phal": {"A1.3", "A1.2", "A1.6"}}


def lscene(tick, z8):
    us = [unit("A1.1", GEN, 0, -150, 100), unit("A1.3", HOP, -42, 0), unit("A1.2", PIKE, 0, 0),
          unit("A1.6", HOP, 42, 0), unit("A1.8", AXE, 85, z8), unit("E1.2", SPEAR, 0, 220)]
    return scene(tick, us)


def lgroups(slot_z):
    return [{"name": PKW.WALL, "units": ["A1.3", "A1.2", "A1.6"], "task": "move", "shape": "line", "gap": 2.0,
             "to": [0.0, 0.0], "face": [0.0, 300.0], "run": False},
            {"name": "Line 1 right", "units": ["A1.8"], "task": "move", "shape": "free", "to": [85.0, slot_z],
             "positions": [{"unit": "A1.8", "x": 85.0, "z": slot_z}], "face": [85.0, 2000.0], "run": False}]


def walk(on, slots):
    """A1.8 starts 20 m ahead; each tick it walks at most 6 m towards its target. Returns (group names, logs)."""
    old = LF.LF1B_ON
    LF.LF1B_ON = on
    logs, names, z = [], [], 20.0
    try:
        t = None
        for k, sz in enumerate(slots):
            st = lscene(10 + k, z)
            t = t or tactician(logs, LROLES, st)
            gs = lgroups(sz)
            LF.apply(t, st, gs, t.foes(st), BLOCK)
            g = gof(gs)["A1.8"]
            names.append(g["name"])
            tz = g["positions"][0]["z"]
            z = z + max(-6.0, min(6.0, tz - z))
    finally:
        LF.LF1B_ON = old
    return names, logs


def flips(names):
    return sum(1 for a, b in zip(names, names[1:]) if a != b)


print("--- 1. LF1b: the Line 1 slot follows the anchor 45 m ahead, the block waits")
names, logs = walk(True, [45.0] * 20)
check("1a: on: A1.8 is sent back once and stays 'Line 1 LF1 back A1.8' for 20 s (no reversal)",
      names == ["Line 1 LF1 back A1.8"] * 20, names)
check("1b: on: one 'back level' line, no 'level ... again' line",
      [x for x in logs if x.startswith("LF1")] == ["LF1: A1.8 back level with the phalanx block (20 m ahead of the "
                                                    "block front)"], logs)
names0, logs0 = walk(False, [45.0] * 20)
check("1c: off: the old position release walks it forward and back (several reversals, as in the game test)",
      flips(names0) >= 4, (flips(names0), names0))
names, logs = walk(True, [45.0] * 6 + [4.0] * 4 + [2.0] * 4)
check("1d: on: a slot 4 m ahead (inside the 5 m, above 5 - 2 hysteresis) still holds; at 2 m it is released, once",
      names[:10] == ["Line 1 LF1 back A1.8"] * 10 and names[10:] == ["Line 1 right"] * 4
      and logs.count("LF1: A1.8 level with the phalanx block again") == 1, names)
check("1e: LF1B_ON on by default, LF1B_HYST_M 2 (guessed)", DEFAULTS[0] is True and LF.LF1B_HYST_M == 2.0)

# ---------------------------------------------------------------- 2. ML1b: hysteresis, hold, open flank
MROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.10": "missile"}


def marmy(x10=0.0, z10=40.0, cav=(0.0, 465.0), line_z=0.0):
    return scene(0, [unit("A1.1", GEN, 0, -90, 100), unit("A1.2", SPEAR, -60, line_z),
                     unit("A1.3", SWORD, 0, line_z), unit("A1.4", SWORD, 60, line_z),
                     unit("A1.10", JAV, x10, z10, 80), unit("E1.5", CAV, *cav), unit("E1.1", SWORD, 0, 600)])


def mplace(t, tick, spx, spz, x10=0.0, z10=40.0, cav=(0.0, 465.0), line_z=0.0, on=True):
    st = marmy(x10, z10, cav, line_z)
    st["tick"] = tick
    t.tick = tick
    u = st["by_id"]["A1.10"]
    g = {"name": "Missiles", "units": ["A1.10"], "task": "move", "to": [spx, spz], "shape": "free",
         "positions": [{"unit": "A1.10", "x": spx, "z": spz}], "face": [spx, spz + 300], "run": False}
    gs = [g]
    cv = [st["by_id"]["E1.5"]]
    cover = [st["by_id"][x] for x in ("A1.2", "A1.3", "A1.4")]
    old = ML.ML1B_ON
    ML.ML1B_ON = on
    try:
        r = ML.place(t, st, gs, {"A1.10": g}, u, g, (spx, spz), cv, cover)
    finally:
        ML.ML1B_ON = old
    return r, gs


def mrun(on, seq):
    logs = []
    t = tactician(logs, MROLES, marmy(), phase="advance")
    return [mplace(t, tick, 0.0, z, on=on)[0] is None for tick, z in seq], logs


print("--- 2. ML1b: free cavalry E1.5, the firing place moves with the target every tick")
SEQ = [(60, 100.0), (61, 5.0), (62, 25.0), (63, 3.0), (64, 30.0)]
held, logs = mrun(True, SEQ)
check("2a: on: rule 3 starts at 100 m ahead and holds through 5 / 25 / 3 / 30 m (hysteresis and the 5 s hold)",
      held == [True] * 5, held)
check("2b: on: one ML1 cavalry line only", [x for x in logs if x.startswith("ML1")]
      == ["ML1: enemy cavalry E1.5 free: A1.10 stands behind the own foot"], logs)
held0, _l = mrun(False, SEQ)
check("2c: off: the old test flips with the place (on, off, on, off, on)", held0 == [True, False, True, False, True],
      held0)
held, logs = mrun(True, [(60, 100.0), (62, -20.0), (66, -20.0)])
check("2d: on: 20 m behind the line it stays held inside 5 s (t 62) and is let go at t 66",
      held == [True, True, False], held)
check("2e: ML1B_ON on by default, hysteresis 10 m, hold 5 s, flank 10 m / 120 m (guessed)",
      DEFAULTS[1] is True and (ML.ML1B_HYST_M, ML.ML1B_HOLD_S, ML.ML1B_SIDE_M, ML.ML1B_CAV_M) == (10.0, 5, 10.0, 120.0))

print("--- 3. ML1b: A1.10 sent out to the open wing by a flank shot, enemy riders near (GL1548)")
logs = []
t = tactician(logs, MROLES, marmy(), phase="advance")
r, gs = mplace(t, 60, -150.0, -10.0, x10=-120.0, z10=-10.0, cav=(-200.0, 60.0))
g = gof(gs).get("A1.10", {})
check("3a: on: beyond the left line end (x -150, line edge -80) with E1.5 86 m away: pulled behind the own foot",
      r is None and g.get("name") == "Missiles covered A1.10" and abs(g["to"][0] + 60.0) < 0.5
      and abs(g["to"][1] + 20.0) < 0.5, (r, g))
logs = []
t = tactician(logs, MROLES, marmy(), phase="advance")
r, gs = mplace(t, 60, -150.0, -10.0, x10=-120.0, z10=-10.0, cav=(-200.0, 60.0), on=False)
check("3b: off: the old ahead-only test leaves it on the open flank", r == (-150.0, -10.0), r)
t = tactician([], MROLES, marmy(), phase="advance")
r, gs = mplace(t, 60, 20.0, -10.0, x10=20.0, z10=-10.0, cav=(-200.0, 60.0))
check("3c: on: the same place inside the line's frontage (x 20): not touched", r == (20.0, -10.0), r)
t = tactician([], MROLES, marmy(), phase="advance")
r, gs = mplace(t, 60, -150.0, -10.0, x10=-120.0, z10=-10.0, cav=(-200.0, 300.0))
check("3d: on: beyond the line end, but the riders 315 m away (over 120 m): not touched", r == (-150.0, -10.0), r)

# ---------------------------------------------------------------- 4. SP3c: the in-line guard holds
SROLES = {"A1.2": "line1", "A1.7": "line1", "A1.8": "line1", "A1.3": "line2", "A1.4": "line2", "A1.1": "general"}
STYPES = {"A1.1": GEN, "A1.2": AXE, "A1.7": AXE, "A1.8": PSPEAR, "A1.3": AXE, "A1.4": AXE, "E1.6": LCAV, "E1.7": LCAV,
          "E1.4": "Syr_Greek_Levies"}
SBASE = {"A1.1": (20, -250), "A1.2": (-60, -40), "A1.7": (0, -40), "A1.8": (60, -40), "A1.3": (0, -120),
         "A1.4": (120, -100), "E1.4": (20, 300)}


def sscene(tick, rider):
    pos = dict(SBASE, **(rider if isinstance(rider, dict) else {"E1.6": rider}))
    return scene(tick, [unit(k, STYPES[k], *v) for k, v in pos.items()])


def sguard(on, riders, lf1=True):
    """A1.8 (plain spears) is the right end of line 1; the riders per tick from tick 0. (logs, side per tick)."""
    old, old_lf = WG.SP3C_ON, LF.LF1_ON
    WG.SP3C_ON, LF.LF1_ON = on, lf1
    logs, side = [], []
    try:
        t = None
        for k, rp in enumerate(riders):
            st = sscene(k, rp)
            t = t or tactician(logs, SROLES, st, anchor=(0.0, -60.0))
            t.observe(st)
            R5.wing_guards(t, st, [], t.foes(st), set())
            side.append(dict((t.__dict__.get("_sp3b") or {}).get("side") or {}))
    finally:
        WG.SP3C_ON, LF.LF1_ON = old, old_lf
    return [x for x in logs if x.startswith("SP3b")], side


print("--- 4. SP3c: the rider moves from the right to the left end, the in-line guard A1.8 keeps the right end")
RIDE = [(200, 0)] + [(-150, -40)] * 10
lo, side = sguard(True, RIDE)
check("4a: on: A1.8 stays the right end guard every second (no release)", all(s.get(1) == "A1.8" for s in side)
      and not [x for x in lo if "released" in x], (side, lo))
check("4b: on: 'guards ... in the line' once and 'keeps the right end' once (no log spam)",
      sum("guards the right end in the line" in x for x in lo) == 1
      and sum("keeps the right end" in x for x in lo) == 1, lo)
RIDE2 = [(200, 0)] + [{"E1.6": (300, -40), "E1.7": (-150, -40)}] * 10   # riders near both ends (B3 GL1043ff)
lo0, side0 = sguard(False, RIDE2)
check("4c: off, riders near both ends: the old latch flips guard / keep / release (3 or more releases)",
      sum("released" in x for x in lo0) >= 3, lo0)
lo, side = sguard(True, [(200, 0)] * 2 + [(-150, -40)] * 17)
keeps = [x for x in lo if "keeps the right end" in x]
lo2, side2 = sguard(True, RIDE2)
check("4d: on, riders near both ends: A1.8 holds the right end, no release; 'keeps' counts from its start (2 s), "
      "after 15 s on the far side it is let go (SP3B_SWITCH_S)",
      all(x.get(1) == "A1.8" for x in side2) and not [x for x in lo2 if "released" in x]
      and keeps and "(2 s there" in keeps[0] and side[-1].get(1) != "A1.8", (keeps, side[-1]))

print("--- 5. SP3c: a fresh guard decision holds 8 s against 'no cavalry within'")
GROLES = dict(SROLES, **{"A1.8": "line2", "A1.7": "line1"})
SBASE2 = dict(SBASE, **{"A1.7": (60, -40), "A1.8": (60, -50)})


def sguard2(on, riders):
    old, old_lf = WG.SP3C_ON, LF.LF1_ON
    WG.SP3C_ON, LF.LF1_ON = on, False
    logs, held = [], []
    try:
        t = None
        for k, rp in enumerate(riders):
            pos = dict(SBASE2, **{"E1.6": rp})
            st = scene(k, [unit(x, STYPES[x], *v) for x, v in pos.items()])
            t = t or tactician(logs, GROLES, st, anchor=(0.0, -60.0))
            t.observe(st)
            gl = []
            R5.wing_guards(t, st, gl, t.foes(st), set())
            held.append(any("A1.8" in g["units"] and g["name"].startswith("Spear guard SP3b") for g in gl))
    finally:
        WG.SP3C_ON, LF.LF1_ON = old, old_lf
    return held


h = sguard2(True, [(200, 0)] + [(500, 0)] * 9)
check("5a: on: the rider goes beyond 300 m at 1 s: the guard holds until 7 s, released at 8 s (SP3C_HOLD_S)",
      h[:8] == [True] * 8 and h[8] is False and h[9] is False, h)
h0 = sguard2(False, [(200, 0)] + [(500, 0)] * 3)
check("5b: off: released at once (old rule)", h0 == [True, False, False, False], h0)
EDGE = [(200, 0)] * 20 + [(80 + R5.SP3_SIDE_M + 5, -40), (80 + R5.SP3_SIDE_M - 5, -40)] * 5
h = sguard2(True, EDGE)
h0 = sguard2(False, EDGE)
check("5d: after 20 s a rider on the 300 m edge (5 m out, 5 m in, every second): on, the guard holds; off, it flips",
      all(h) and h0.count(False) >= 3, (h, h0))
check("5c: SP3C_ON on by default, SP3C_HOLD_S 8 (guessed)", DEFAULTS[2] is True and WG.SP3C_HOLD_S == 8)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
