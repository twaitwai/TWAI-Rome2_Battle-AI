"""test_twai_lnd1ea.py - LND1 fix 13.12. (owner 13.12., test A 20261213_122824 and the planner probe "move" 20261213_124858):
four parts, each behind its own switch (all default ON), all only for ships with a landing job (tac.ship_hand):
A. LND1_EARLY_ON (LND1_EARLY_M 200, owner value): the way C hand-over happens while the ship still sails, within 200 m of its beach
   point, no halt at the turn point, no bundle wait; not in a walled city, not while a turn point of its sea route is left.
B. LND1_FOE_SHIPS_ON (LND1_FOE_SHIP_M 250, owner value): an enemy ship near: no "keeps distance" stop, no bundle wait.
C. LND1_FAR_BEACH_ON: with enemy ships the beach pick takes the safe beach farthest from them (twai_seaport.far_first); the safety
   log says "no enemy land unit" instead of 1000000000 m.
D. LND1_ROW_ON: Row Hard (the ships file's ability, the bridge's o=ID,ability,KEY line) every tick within LND1_ROW_M of the beach
   point until it reads active; handed over anyway; one log line each.
E. A ship NV leads (no landing job, port mode) is not touched; all four switches off = the old behaviour.
Start: python twai_dev\\tests\\test_twai_lnd1ea.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys
import types

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_landing as LND  # noqa: E402
import twai_beachside as _BSD  # noqa: E402
_BSD.LND1_SIDE_ON = False   # pinned off (LND1 fix 14.12.): the scenes expect the old beach pick, which sails over the land side of a village beach line; test_twai_portdef_1412.py covers the new rule
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
import twai_seaport as SPT  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402
import twai_mapgate as _MG  # noqa: E402
_MG.VIL1_MAP_SHIPS_ON = False  # synthetic ship spots lie inside houses of the real map (inland of the real beach), not a real scene; the ship check is tested in test_twai_mapgate_1415.py

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


class Switches:
    """Sets LND switches for a block and puts them back."""

    def __init__(self, **kw):
        self.kw, self.old = kw, {}

    def __enter__(self):
        for k, v in self.kw.items():
            self.old[k] = getattr(LND, k)
            setattr(LND, k, v)

    def __exit__(self, *a):
        for k, v in self.old.items():
            setattr(LND, k, v)


def un(uid, x, z, kind="inf", men=100, **kw):
    u = {"id": uid, "x": float(x), "z": float(z), "kind": kind, "side": uid[0], "men": men, "routing": False,
         "type": "x", "visible": True, "bearing": 0.0}
    u.update(kw)
    return u


def stt(units, tick):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "phase": "battle"}


def mk(**kw):
    lg = []
    t = types.SimpleNamespace(ship_hand={}, extra_lines=[], line_pass=set(), hands_off=set(), resend_at=0, log=lg.append,
                              ship_join={}, hopeless=False, cap=lambda c: True, battle={"kind": "siege", "ai": "defender"}, db=None,
                              game_dir=None)
    t.__dict__.update(kw)
    return t, lg


def job(q=(0.0, 0.0), off=(0.0, 116.0), stage="sail", **kw):
    j = {"stage": stage, "q": q, "off": off, "land": (q[0], q[1] - 30.0), "t": 0}
    j.update(kw)
    return j


# ---- switches and owner values ---------------------------------------------------------------------------------------------
check("A0 switches: early off (owner 13.12. after the test), the others on, owner values 200 and 250, guessed values named",
      not LND.LND1_EARLY_ON and LND.LND1_FOE_SHIPS_ON and LND.LND1_FAR_BEACH_ON and LND.LND1_ROW_ON
      and LND.LND1_EARLY_M == 200.0 and LND.LND1_FOE_SHIP_M == 250.0 and LND.LND1_ROW_M == 300.0)
LND.LND1_EARLY_ON = True   # the checks below test the early hand-over itself (switch off by default since owner 13.12.)

# ---- A. early hand-over: the predicate -----------------------------------------------------------------------------------
t, lg = mk()
s0 = LND.state(t)
st = stt([un("A1.20", 0, 150, "ship")], 20)
u = st["by_id"]["A1.20"]
t.ship_hand["A1.20"] = j = job()
check("A1 150 m from the beach point, sailing, planner free: early hand-over", LND.early_ok(t, st, None, u, j))
u["z"] = 250.0
check("A2 250 m from the beach point: not yet (LND1_EARLY_M 200)", not LND.early_ok(t, st, None, u, j))
u["z"] = 199.0
check("A3 199 m: yes, 201 m: no", LND.early_ok(t, st, None, u, j) and not (u.update(z=201.0) or LND.early_ok(t, st, None, u, j)))
u["z"] = 150.0
walled = types.SimpleNamespace(walled=True, is_inside=lambda x, z: True)
check("A4 walled city (harbour only): no early hand-over", not LND.early_ok(t, st, walled, u, j))
j["sw"] = {"via": (50.0, 50.0), "rt": []}
check("A5 a turn point of the sea route is left (sail_watch via): no early hand-over", not LND.early_ok(t, st, None, u, j))
j["sw"] = {"via": None, "rt": [(5.0, 5.0)]}
check("A6 more turn points queued: no early hand-over", not LND.early_ok(t, st, None, u, j))
j["sw"] = {"via": None, "rt": []}
s0["route"] = {"A1.20": {"off": (0.0, 116.0), "vias": [(80.0, 80.0)]}}
check("A7 the city pick stored a route with turn points: no early hand-over", not LND.early_ok(t, st, None, u, j))
s0["route"] = {"A1.20": {"off": (0.0, 116.0), "vias": []}}
check("A8 stored route without turn points (straight): early hand-over", LND.early_ok(t, st, None, u, j))
other = job(q=(900.0, 900.0), stage="self", own={"step": "planner"})
other["land"] = (900.0, 900.0)
t.ship_hand["A1.21"] = other
check("A9 the planner has a ship with another land point: no early hand-over (it waits as before)",
      not LND.early_ok(t, st, None, u, j))
del t.ship_hand["A1.21"]
LND.state(t)["pulled"] = True
check("A10 an army pull was seen (way C barred): no early hand-over", not LND.early_ok(t, st, None, u, j))
LND.state(t)["pulled"] = False
j["stage"] = "queue"
check("A11 stage queue (LND1a, NV may lead it): no early hand-over", not LND.early_ok(t, st, None, u, j))
j["stage"] = "sail"
with Switches(LND1_EARLY_ON=False):
    check("A12 LND1_EARLY_ON off: never", not LND.early_ok(t, st, None, u, j))


# ---- A. early hand-over in the village scene (real map, one tick-by-tick run) -------------------------------------------
MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_port_b") and x[1] == "minor_b"][0]
VM = V.load(PF.KARTEN, *MAP)
PZ = tuple(VM.plaza)
SHIP0 = (486.0, 251.0)


def vun(uid, typ, x, z, kind):
    u = PF.un(uid, typ, x, z, kind=kind)
    u["general"] = False
    return u


def vrun(ticks, hook, extra=(), pre=None):
    own = [vun("A1.%d" % (2 + i), "Rom_Hastati", PZ[0] - 40 + 20 * i, PZ[1] + 20, "inf") for i in range(5)]
    sh = {"A1.20": vun("A1.20", "3c_Aux_Archers", SHIP0[0], SHIP0[1], "ship")}
    his = [vun("E1.%d" % (i + 2), "Rom_Hastati", 20.0 + 25 * i, 120.0 + 15 * (i % 2), "inf") for i in range(6)]
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = PZ, (PZ[0], PZ[1] + 300.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "defend"}
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    V.state(t)["model"] = VM
    t.roles = {u["id"]: "line1" for u in own}
    if pre:
        pre(t)
    out = {}
    for k in range(1, ticks + 1):
        hook(t, k, sh)
        _plan, abil = t.step(PF.mkst(own + list(sh.values()) + his + list(extra), k), {})
        out[k] = list(abil or [])
    return t, lg, out


def at_dist(k0, dist, k1=None, dist1=None):
    """At tick k0 the ship stands `dist` m from its beach point on the line to its water point (at tick k1: dist1)."""
    def h(t, k, sh):
        j = t.ship_hand.get("A1.20")
        if j and k in (k0, k1):
            q, off = j["q"], j["off"]
            n, dd = d(q, off), dist if k == k0 else dist1
            sh["A1.20"]["x"], sh["A1.20"]["z"] = q[0] + (off[0] - q[0]) / n * dd, q[1] + (off[1] - q[1]) / n * dd
    return h


def every(out, word, who="o=A1.20,"):
    return [(k, x) for k in sorted(out) for x in out[k] if word in x and x.startswith(who)]


print("--- village: way C hand-over at 150 m, the ship still sails")
t, lg, out = vrun(12, at_dist(4, 150.0))
j = t.ship_hand.get("A1.20") or {}
df = every(out, ",defend,")
check("B1 defend line (way C) right after the ship came within 200 m of the beach point, no turn point halt",
      len(df) == 1 and df[0][0] <= 6 and j.get("stage") == "self" and (j.get("own") or {}).get("step") == "planner", (df, j.get("stage")))
check("B2 the defend line points at the job's land point; the ship stood 150 m off the beach point, its water point is 116 m off",
      df and d(tuple(map(float, df[0][1].split(",")[2:4])), j["land"]) < 0.1 and d(j["off"], j["q"]) < 150.0, df)
check("B3 log: early hand-over, no turn point text", any("early hand-over" in x and "way C" in x for x in lg), [x for x in lg if "LND1p" in x])
check("B4 no land line (probe skipped), no release, no switch to a nearer beach",
      not every(out, ",land,") and not every(out, ",release") and not any("takes the nearest" in x for x in lg))
with Switches(LND1_EARLY_ON=False):
    t2, lg2, out2 = vrun(12, at_dist(4, 150.0))
    check("B5 LND1_EARLY_ON off: no hand-over at 150 m (the ship sails on to its turn point)",
          not every(out2, ",defend,") and (t2.ship_hand["A1.20"].get("stage") in ("sail", "near")), t2.ship_hand["A1.20"].get("stage"))
t3, lg3, out3 = vrun(12, at_dist(4, 260.0))
check("B6 260 m from the beach point: no hand-over yet", not every(out3, ",defend,"), every(out3, ",defend,"))

# ---- B. enemy ships near ------------------------------------------------------------------------------------------------
print("--- enemy ships near: no stop, no bundle wait")
t, lg = mk()
st = stt([un("A1.20", 0, 100, "ship"), un("A1.21", 0, 110, "ship"), un("E1.10", 200, 100, "ship")], 40)
t.ship_hand["A1.20"] = job(off=(0.0, 60.0))
t.ship_hand["A1.21"] = job(off=(0.0, 60.0))
sA = LND.state(t)
sA["pick"] = {"A1.20": {"t": 0, "n": 0}, "A1.21": {"t": 0, "n": 0}}
ships = [st["by_id"]["A1.20"], st["by_id"]["A1.21"]]
check("C1 foe_near: enemy ship 100 m away is near, 300 m away is not",
      LND.foe_near(t, st, ships[0]) and not (st["by_id"]["E1.10"].update(x=300.0) or LND.foe_near(t, st, ships[0])))
st["by_id"]["E1.10"]["x"] = 200.0
LND.keep_distance(t, st, ships, sA)
check("C2 enemy ship 100 m away: A1.21 is 10 m from A1.20 but does not stop (no hold)",
      "hold" not in t.ship_hand["A1.21"] and "hold" not in t.ship_hand["A1.20"] and not t.extra_lines, (t.ship_hand, t.extra_lines))
st["by_id"]["E1.10"]["x"] = 600.0
LND.keep_distance(t, st, ships, sA)
check("C3 enemy ship 500 m away: the old stop (one of them keeps distance)",
      ("hold" in t.ship_hand["A1.21"]) != ("hold" in t.ship_hand["A1.20"]), t.ship_hand)
hold_id = "A1.21" if "hold" in t.ship_hand["A1.21"] else "A1.20"
st["by_id"]["E1.10"]["x"] = 200.0
LND.keep_distance(t, st, ships, sA)
check("C4 an enemy ship comes near during the hold: the hold ends at once, the ship sails on",
      "hold" not in t.ship_hand[hold_id] and any("no stop" in x for x in lg), t.ship_hand[hold_id])
with Switches(LND1_FOE_SHIPS_ON=False):
    t.ship_hand["A1.20"].pop("hold", None)
    t.ship_hand["A1.21"].pop("hold", None)
    t.ship_hand["A1.20"]["hold_end"] = t.ship_hand["A1.21"]["hold_end"] = -10 ** 6
    LND.keep_distance(t, st, ships, sA)
    check("C5 LND1_FOE_SHIPS_ON off: the old stop even with the enemy ship near",
          ("hold" in t.ship_hand["A1.21"]) != ("hold" in t.ship_hand["A1.20"]), t.ship_hand)


def gate(foe_x, **sw):
    """rb_gate for a ready ship A1.20 while A1.21 still sails to its turn point (rule B R1: main force on land)."""
    t, lg = mk()
    stg = stt([un("A1.20", 0, 100, "ship", men=20), un("A1.21", 0, 400, "ship", men=20), un("A1.2", 300, 300, men=400)]
              + ([un("E1.10", foe_x, 100, "ship")] if foe_x is not None else []), 20)
    t.ship_hand["A1.20"] = job(stage="self", own={"step": "sea"})
    t.ship_hand["A1.21"] = job()
    t.power = lambda x: float(x.get("men") or 0)
    with Switches(**sw):
        return LND.rb_gate(t, stg, stg["by_id"]["A1.20"], t.ship_hand["A1.20"]), lg


ok, _lg = gate(None, LND1_EARLY_ON=False)
check("C6 no enemy ship, early off: the bundle wait (as before)", ok is False, _lg)
ok, _lg = gate(250.0, LND1_EARLY_ON=False)
check("C7 enemy ship 150 m away, early off: no bundle wait, hand-over at once", ok is True, _lg)
ok, _lg = gate(900.0, LND1_EARLY_ON=False)
check("C8 enemy ship 800 m away: the bundle wait stays", ok is False, _lg)
ok, _lg = gate(None, LND1_EARLY_ON=True)
check("C9 early on: no bundle wait (the army is no longer taken)", ok is True, _lg)

# ---- C. far beach and the safety log ------------------------------------------------------------------------------------
print("--- far beach")
check("D1 log text without an enemy land unit: no 1000000000 m", LND.foe_txt(1e9, 0.0) == "no enemy land unit")
check("D2 with an enemy land unit the text names the margin", "closest enemy 40 m beyond his reach of 200 m" == LND.foe_txt(40.0, 200.0))

t0 = T.Tactician(PF.DB, log=lambda s: None)
t0.anchor, t0.face = PZ, (PZ[0], PZ[1] + 300.0)
t0.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
V.state(t0)["model"] = VM
his_land = [vun("E1.%d" % (i + 2), "Rom_Hastati", 20.0 + 25 * i, 120.0 + 15 * (i % 2), "inf") for i in range(6)]
own = [vun("A1.%d" % (2 + i), "Rom_Hastati", PZ[0] - 40 + 20 * i, PZ[1] + 20, "inf") for i in range(5)]
ship0 = vun("A1.20", "3c_Aux_Archers", SHIP0[0], SHIP0[1], "ship")
st0 = PF.mkst(own + [ship0] + his_land, 12)
base = LND.pick(t0, st0, VM, SHIP0, his_land, {}, ship0)
fs = vun("E1.50", "3c_Aux_Archers", SHIP0[0] + 300.0, SHIP0[1], "ship")   # his ship east of ours: the beach pick shifts away
stf = PF.mkst(own + [ship0, fs] + his_land, 12)
sp = []
orig = SPT.far_first
SPT.far_first = lambda free, foes: (sp.append(len(free)) or orig(free, foes))
try:
    with Switches(LND1_FAR_BEACH_ON=False):
        r_off = LND.pick(t0, stf, VM, SHIP0, his_land, {}, ship0)
        n_off = len(sp)
    r_on = LND.pick(t0, stf, VM, SHIP0, his_land, {}, ship0)
    n_on = len(sp)
    r_none = LND.pick(t0, st0, VM, SHIP0, his_land, {}, ship0)
    n_none = len(sp)
finally:
    SPT.far_first = orig
dmin = lambda r: d(r["q"], (fs["x"], fs["z"]))  # noqa: E731
check("D3 with an enemy ship: twai_seaport.far_first picked among several safe beaches (reused, not a second sorter)",
      n_on - n_off == 1 and sp[-1] > 1, sp)
check("D4 the far pick is still safe and farther from his ship than the old pick", r_on["safe"] and dmin(r_on) > dmin(r_off) + 1.0,
      (dmin(r_on), dmin(r_off)))
check("D5 it costs at most LND1_FAR_EXTRA_S more time than the fastest safe beach",
      r_on["t_total"] <= r_off["t_total"] + LND.LND1_FAR_EXTRA_S + 0.01, (r_on["t_total"], r_off["t_total"]))
check("D6 no enemy ship: the pick is the old one (no far_first call)", r_none["q"] == base["q"] and n_none == n_on)
check("D7 LND1_FAR_BEACH_ON off: no far_first call with enemy ships", n_off == 0, n_off)

# ---- D. Row Hard ---------------------------------------------------------------------------------------------------------
print("--- row hard")


class FakeSea:
    def info(self, u):
        return types.SimpleNamespace(row={"ability": "hard_20", "active_s": 40.0, "recharge_s": 120.0, "initial_s": 60.0})


def rowscene(dist=250.0, **kw):
    t, lg = mk()
    LND.state(t)["row_sea"] = FakeSea()
    u = un("A1.20", 0, dist, "ship", **kw)
    t.ship_hand["A1.20"] = j = job()
    return t, lg, u, j


t, lg, u, j = rowscene(350.0)
LND.row_try(t, stt([u], 10), u, j, LND.state(t))
check("E1 350 m from the beach point (LND1_ROW_M 300): no row line", not t.extra_lines)
u["z"] = 250.0
for k in (11, 12, 13):
    LND.row_try(t, stt([u], k), u, j, LND.state(t))
check("E2 250 m: the row line goes out every tick (3 lines), key from the ships file",
      t.extra_lines == ["o=A1.20,ability,hard_20"] * 3, t.extra_lines)
u["ability"] = "hard_20"
n = len(t.extra_lines)
LND.row_try(t, stt([u], 14), u, j, LND.state(t))
LND.row_try(t, stt([u], 15), u, j, LND.state(t))
check("E3 the state reads it active: no more lines, one log line 'row hard on'",
      len(t.extra_lines) == n and sum("A1.20 row hard on" in x for x in lg) == 1, (len(t.extra_lines), lg))
t, lg, u, j = rowscene(250.0)
LND.row_try(t, stt([u], 10), u, j, LND.state(t))
LND.row_end(t, "A1.20", LND.state(t))
LND.row_end(t, "A1.20", LND.state(t))
check("E4 not active at the hand-over: one log line 'row hard not ready at the hand-over'",
      sum("A1.20 row hard not ready at the hand-over" in x for x in lg) == 1, lg)
t, lg, u, j = rowscene(250.0, sa_read=False)
for k in (10, 11, 12):
    LND.row_try(t, stt([u], k), u, j, LND.state(t))
check("E5 no ability read-back in the state: at most one line per LND1_ROW_BLIND_S (a toggle is never hammered)",
      len(t.extra_lines) == 1, t.extra_lines)
t, lg, u, j = rowscene(250.0)
j["stage"] = "self"
LND.row_try(t, stt([u], 10), u, j, LND.state(t))
check("E6 after the hand-over (stage self): no row line", not t.extra_lines)
with Switches(LND1_ROW_ON=False):
    t, lg, u, j = rowscene(250.0)
    LND.row_try(t, stt([u], 10), u, j, LND.state(t))
    check("E7 LND1_ROW_ON off: no row line", not t.extra_lines)
t, lg, u, j = rowscene(250.0)
LND.state(t)["row_sea"] = types.SimpleNamespace(info=lambda uu: types.SimpleNamespace(row=None))
LND.row_try(t, stt([u], 10), u, j, LND.state(t))
check("E8 no row data for the ship type: no line, no error", not t.extra_lines and not lg)

# ---- the village scene: row hard line before the hand-over, hand-over anyway ----------------------------------------------
t, lg, out = vrun(14, at_dist(4, 250.0, 9, 150.0), pre=lambda tc: LND.state(tc).update(row_sea=FakeSea()))
rl = every(out, ",ability,hard_20")
df = every(out, ",defend,")
check("F1 village: the row line goes out each tick while the ship sails in (250 m, ticks 4 to 9), then the hand-over happens anyway "
      "(150 m, tick 9 or 10) with the 'not ready' log",
      len(rl) >= 5 and len(df) == 1 and df[0][0] >= 9 and max(k for k, _x in rl) <= df[0][0]
      and sum("A1.20 row hard not ready at the hand-over" in x for x in lg) == 1, (rl, df))

# ---- NV-led fighting ship: no change at all ------------------------------------------------------------------------------
print("--- a fighting ship (NV leads it, no landing job)")
fs2 = vun("E1.60", "3c_Aux_Archers", SHIP0[0] + 200.0, SHIP0[1], "ship")
fight = SPT.fight_on
SPT.fight_on = lambda tac, st: True   # port mode: the ships fight, no landing job starts
try:
    t, lg, out = vrun(10, at_dist(4, 150.0), extra=[fs2], pre=lambda tc: LND.state(tc).update(row_sea=FakeSea()))
finally:
    SPT.fight_on = fight
check("G1 an NV-led ship with an enemy ship at 200 m: no landing job, no hand-over, no LND1 row line, no LND1 row log",
      not t.ship_hand and not every(out, ",defend,") and not every(out, ",ability,") and not any("row hard" in x for x in lg),
      (t.ship_hand, every(out, ",ability,")))
tg, lgg = mk()
ug = un("A1.20", 0, 100, "ship")
check("G2 foe_near and early_ok ignore a ship without a landing job",
      not LND.foe_near(tg, stt([ug, un("E1.10", 200, 100, "ship")], 10), ug))

# ---- all four switches off = the old behaviour -------------------------------------------------------------------------
with Switches(LND1_EARLY_ON=False, LND1_FOE_SHIPS_ON=False, LND1_FAR_BEACH_ON=False, LND1_ROW_ON=False):
    t, lg, out = vrun(12, at_dist(4, 150.0), pre=lambda tc: LND.state(tc).update(row_sea=FakeSea()))
    check("G3 all four off: no hand-over at 150 m, no row line, no early log",
          not every(out, ",defend,") and not every(out, ",ability,") and not any("early" in x for x in lg), every(out, ",defend,"))
    tg.ship_hand["A1.20"] = job()
    check("G4 all four off: foe_near false, log text as before",
          not LND.foe_near(tg, stt([ug, un("E1.10", 100, 100, "ship")], 10), ug) and "1000000000" in LND.foe_txt(1e9, 0.0))

# ---- a city ship (no final() check): sail_watch hands it over early ------------------------------------------------------
print("--- city ship")
for walled_city in (False, True):
    tc, lgc = mk(city=types.SimpleNamespace(walled=walled_city, is_inside=lambda x, z: True))
    stc = stt([un("A1.20", 0, 150, "ship")], 30)
    uc = stc["by_id"]["A1.20"]
    tc.ship_hand["A1.20"] = jc = job()
    r1 = LND.sail_watch(tc, stc, uc, jc, 34.0)
    r2 = LND.sail_watch(tc, stc, uc, jc, 34.0)
    if not walled_city:
        check("H1 open city: the first tick sets the watch, the second returns the early hand-over reason",
              r1 is None and r2 and "early hand-over" in r2 and jc.get("early") is True, (r1, r2))
    else:
        check("H2 walled city (harbour only): no early reason", r1 is None and not (r2 and "early" in r2) and "early" not in jc, (r1, r2))

# ---- fix 13.12.: the game's answer (bridge log line) is the proof for a ship ------------------------------------------
import twai_genabil as GA
check("R1 the bridge line 'ability A1.17 hard_10' parses as accepted, a refusal as refused",
      GA.parse_log_line("14:11:14 [battle4f] ability A1.17 hard_10") == ("A1.17", "hard_10", True, "")
      and GA.parse_log_line("14:11:13 [battle4f] order A1.17,ability,hard_10: ability failed: x")[2] is False)
t, lg, u, j = rowscene(250.0)
LND.row_try(t, stt([u], 10), u, j, LND.state(t))
LND.row_seen(t, "A1.20", "hard_20", False)
LND.row_seen(t, "A1.20", "hard_20", True)
LND.row_seen(t, "A1.20", "hard_20", True)
n = len(t.extra_lines)
LND.row_try(t, stt([u], 11), u, j, LND.state(t))
LND.row_end(t, "A1.20", LND.state(t))
check("R2 the game took it (state still reads none): one 'row hard on' line, no more row lines, no 'not ready' line",
      n == 1 and len(t.extra_lines) == 1 and sum("A1.20 row hard on" in x for x in lg) == 1
      and not any("not ready" in x for x in lg), (t.extra_lines, lg))
t, lg, u, j = rowscene(250.0)
LND.row_seen(t, "A1.20", "hard_20", True)
LND.row_seen(t, "A1.31", "hard_10", True)
check("R3 an answer for a ship without a landing row try (or a fighting ship): nothing logged, no error",
      not any("row hard" in x or "error" in x for x in lg), lg)

print("RESULT: %d fails" % len(fails))
raise SystemExit(len(fails))
