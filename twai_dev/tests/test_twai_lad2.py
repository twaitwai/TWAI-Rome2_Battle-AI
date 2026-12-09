"""test_twai_lad2.py - LAD2: the owner's reflex ladder rules on top of LAD1 (twai_ladrules.py, hooks in
twai_turnchaser and twai_ladder.run). Owner answers of 04.12.2026 (ARCHITECTURE_TARGET section 12):
F  TP1 one rule for all: PK1/PK4 pull back and PT1 tasked units turn on a faster pursuer from behind within 20 m.
G  a WS1b braced unit (brace attack on its front foe) turns on a faster enemy closing from behind within 20 m.
H  foot missiles: turn within 20 m, the turn holds up to 30 m (band); riders and plain foot keep their values.
A2 a reflex beats a Claude directive only while its trigger lasts; a Claude must (PT1 task) does not beat it.
A2b brace vs FA1 and CX1 vs ESC1 are checked and logged; N5 pairs keep today's winner.
Synthetic states (positions in metres, bearing 0 = facing +z, speed_run from twai_units.json: swordsmen 2.0, lancers
7.0, archers 4.0). Section F runs the real Commander over a SceneSim (full step, control LAD2 off).
Start: python twai_dev\\tests\\test_twai_lad2.py   (re-runs itself with PYTHONHASHSEED=0)"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_alone as AL  # noqa: E402
import twai_brace as BRC  # noqa: E402
import twai_cavexit as CX  # noqa: E402
import twai_elchain as EC  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_ladder as LAD  # noqa: E402
import twai_ladrules as LR  # noqa: E402
import twai_lineintact as LI  # noqa: E402
import twai_meleerepeat as MR  # noqa: E402
import twai_plantask as PTX  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_turnchaser as TC  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TC.TP1_ON, TC.TP1B_ON, LAD.LAD1_ON = True, True, True   # pinned
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)[:500]))
    if not ok:
        fails.append(name)


def with_switch(mod, name, value, fn):
    old = getattr(mod, name)
    setattr(mod, name, value)
    try:
        return fn()
    finally:
        setattr(mod, name, old)


TYPES = {"sword": ("3c_Ala_Alani_Swordsmen", "inf"), "lancer": ("3c_Ala_Armoured_Steppe_Lancers", "cav"),
         "archer": ("3c_Aux_Archers", "ranged"), "horsearch": ("3c_Ala_Alani_Noblewomen_Archers", "cav")}


def unit(uid, what, x, z, bearing=0.0):
    typ, kind = TYPES[what]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": bearing,
            "men": 120, "routing": False, "moving": True, "visible": True, "ammo": None, "general": False,
            "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, us, field=True):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle",
            "pa1_field": field}


def chase(t, uid, now, z, speed=7.0, x=0.0):
    """uid rides straight up the z axis at `speed`, now at (x, z)."""
    t.poshist[uid] = [(now - a, x, z - a * speed) for a in (5, 2, 1, 0)]


AWAY = ("move", 0.0, 100.0, "run", 0.0, None)   # A1.2 marches north (+z), away from a pursuer in the south


def tac(logs=None):
    return T.Tactician(DB, log=(logs if logs is not None else []).append)


def caught(what="sword", z=-18.0, order=AWAY, field=True, prep=None, rider="lancer", t=None, tick=300):
    """TP1 over one own unit A1.2 at (0, 0) and a pursuer E1.2 at (0, z) closing from the south."""
    t = t or tac()
    chase(t, "E1.2", tick, z)
    if prep:
        prep(t)
    ex = X.Executor()
    st = scene(tick, [unit("A1.2", what, 0, 0), unit("E1.2", rider, 0, z)], field)
    return TC.apply(t, ex, st, {"A1.2": order}), t, ex


TURN = ("attack", "E1.2", "melee")


def pk4(t):
    t.pk1_free = {"A1.2"}


def lad(v, fn):
    return with_switch(LR, "LAD2_ON", v, fn)


print("--- A. F: TP1 has one rule for all (PK1/PK4 pull back, PT1 tasks; withdrawn stays exempt)")
o_on, _, _ = lad(True, lambda: caught(prep=pk4))
o_off, _, _ = lad(False, lambda: caught(prep=pk4))
check("A1 PK4 pull back caught from behind (18 m, faster, closing): LAD2 on turns it; off: today's exemption",
      o_on["A1.2"] == TURN and o_off["A1.2"] == AWAY, (o_on, o_off))
real_nr = PTX.nr_free
PTX.nr_free = lambda t, st: {"A1.2"}
try:
    p_on, _, _ = lad(True, caught)
    p_off, _, _ = lad(False, caught)
finally:
    PTX.nr_free = real_nr
check("A2 PT1 tasked unit (a Claude must becomes a PT1 task): LAD2 on turns it (a must does not beat the reflex); "
      "off: exempt", p_on["A1.2"] == TURN and p_off["A1.2"] == AWAY, (p_on, p_off))
w_on, _, _ = lad(True, lambda: caught(prep=lambda t: setattr(t, "withdrawn", {"A1.2"})))
check("A3 withdrawn (RW1) stays exempt with LAD2 on (TP1's other conditions kept)", w_on["A1.2"] == AWAY, w_on)
saved = (AL.nr_free, EC.nr_free, LI.nr_free)
AL.nr_free = EC.nr_free = LI.nr_free = lambda *a, **k: {"A1.2"}
try:
    r_on, _, _ = lad(True, caught)
    r_off, _, _ = lad(False, caught)
finally:
    AL.nr_free, EC.nr_free, LI.nr_free = saved
check("A4 released by ALN1, EL4 or LH1c (NR1's free set): TP1 turns it, LAD2 on and off (never exempt in TP1)",
      r_on["A1.2"] == TURN and r_off["A1.2"] == TURN, (r_on, r_off))
s_on, _, _ = lad(True, lambda: caught(prep=pk4, field=False))
n_on, _, _ = lad(True, lambda: with_switch(LAD, "LAD1_ON", False, lambda: caught(prep=pk4)))
check("A5 siege (pa1_field false) and LAD1 off: today's exemption (LAD2 only while the ladder runs)",
      s_on["A1.2"] == AWAY and n_on["A1.2"] == AWAY, (s_on, n_on))
f_on, _, _ = lad(True, lambda: caught(prep=pk4, z=-18.0, rider="sword"))
check("A6 TP1's other conditions kept: a pursuer that is not faster does not turn a PK4 unit", f_on["A1.2"] == AWAY,
      f_on)

print("--- B. G: brace wins only to the front; a faster rider from behind within 20 m makes TP1 turn the unit")
BRACE = ("attack", "E1.1", None)   # the WS1b brace attack on the front foe E1.1 (north)
real_braced = BRC.braced


def braced_run(order=BRACE, z=-18.0, rider="lancer", t=None, lat_z=None):
    BRC.braced = lambda tac_, st, uid: "E1.1" if uid == "A1.2" else None
    try:
        t = t or tac()
        chase(t, "E1.2", 300, z)
        ex = X.Executor()
        us = [unit("A1.2", "sword", 0, 0), unit("E1.1", "sword", 0, 50, 180.0), unit("E1.2", rider, 0, z)]
        return TC.apply(t, ex, scene(300, us), {"A1.2": order}), t
    finally:
        BRC.braced = real_braced


(g_on, gt), (g_off, _) = lad(True, braced_run), lad(False, braced_run)
check("B1 braced (attack on its front foe), lancer 18 m behind and closing: LAD2 on turns it, off: the brace stays",
      g_on["A1.2"] == TURN and g_off["A1.2"] == BRACE, (g_on, g_off))


def next_tick():
    BRC.braced = lambda tac_, st, uid: "E1.1" if uid == "A1.2" else None
    try:
        gt.poshist["E1.2"] = [(296, 0.0, -10.0), (301, 0.0, -10.0)]   # in contact now, no longer closing
        us = [unit("A1.2", "sword", 0, 0), unit("E1.1", "sword", 0, 45, 180.0), unit("E1.2", "lancer", 0, -10)]
        return TC.apply(gt, X.Executor(), scene(301, us), {"A1.2": BRACE})
    finally:
        BRC.braced = real_braced


g2 = lad(True, next_tick)
check("B2 next tick WS1b gives the brace attack again: the TP1 latch keeps the turn", g2["A1.2"] == TURN, g2)
g3, _ = lad(True, lambda: braced_run(z=18.0))
check("B3 the rider comes from the front (north): the brace wins, no turn", g3["A1.2"] == BRACE, g3)
g4, _ = lad(True, lambda: braced_run(order=("attack", "E1.9", None)))
check("B4 an attack that is not the brace attack (not on the braced foe): TP1 leaves it (TP1's order rule)",
      g4["A1.2"] == ("attack", "E1.9", None), g4)

print("--- H. foot missiles: run over 30 m, turn under 20 m, keep the choice in the 20 to 30 m band")


def band(what, d, lat=True, on=True):
    def go():
        t = tac()
        if lat:
            t._tp1 = {"latch": {"A1.2": "E1.2"}, "err": False}
        chase(t, "E1.2", 300, -d)
        st = scene(300, [unit("A1.2", what, 0, 0), unit("E1.2", "lancer", 0, -d)])
        return TC.apply(t, X.Executor(), st, {"A1.2": AWAY})["A1.2"]
    return lad(on, go)


check("H1 archers turned on a lancer, now 27 m: LAD2 on keeps the turn (band); off: released at 25 m (T.CONTACT)",
      band("archer", 27.0) == TURN and band("archer", 27.0, on=False) == AWAY,
      (band("archer", 27.0), band("archer", 27.0, on=False)))
check("H2 archers turned, the lancer now 32 m away: the turn ends, it runs again", band("archer", 32.0) == AWAY,
      band("archer", 32.0))
check("H3 archers running, lancer at 24 m (inside the band, no turn yet): keeps running; at 18 m: turns",
      band("archer", 24.0, lat=False) == AWAY and band("archer", 18.0, lat=False) == TURN,
      (band("archer", 24.0, lat=False), band("archer", 18.0, lat=False)))
check("H4 plain foot (swordsmen) turned, lancer at 27 m: released as today (the band is for foot missiles only)",
      band("sword", 27.0) == AWAY, band("sword", 27.0))
check("H5 riders keep their own values: horse archers never get a TP1 turn (Z15b in the executor)",
      band("horsearch", 15.0, lat=False) == AWAY and band("horsearch", 27.0) == AWAY,
      (band("horsearch", 15.0, lat=False), band("horsearch", 27.0)))

print("--- D. A2: a reflex beats Claude's directive only while its trigger lasts")
DIR = ("move", 0.0, 100.0, "walk", 0.0, None)   # the directive's march


def directive(z, lat):
    def go():
        t = tac()
        t.directives = {"A1.2": {"do": "move", "to": (0.0, 100.0), "must": True}}
        if lat:
            t._tp1 = {"latch": {"A1.2": "E1.2"}, "err": False}
        chase(t, "E1.2", 300, z)
        st = scene(300, [unit("A1.2", "sword", 0, 0), unit("E1.2", "lancer", 0, z), unit("A1.3", "sword", 60, 0)])
        return TC.apply(t, X.Executor(), st, {"A1.2": DIR, "A1.3": DIR})
    return lad(True, go)


d1, d2 = directive(-18.0, False), directive(-40.0, True)
check("D1 a Claude directive (must) unit caught from behind turns; the other unit's directive order is untouched",
      d1["A1.2"] == TURN and d1["A1.3"] == DIR, d1)
check("D2 the pursuer 40 m off (trigger over): the directive's order passes again unchanged", d2["A1.2"] == DIR, d2)

print("--- E. plan rows, A2b checks, N5 table, log")
t = tac(logs := [])
t.tick = 100
LAD.note(t, "A1.5", "CX1", "exit", 130)
LAD.note(t, "A1.5", "ESC1", "counter", 100)
check("E1 rx: a CX1 exit counts only while its episode runs (twai_cavexit.active), not to its 30 s bound",
      [s for s, _r, _u in LR.rx(t, "A1.5", 100)] == ["ESC1"] and LAD.active(t, "A1.5", 100)[0][0] == "CX1",
      (LR.rx(t, "A1.5", 100), LAD.active(t, "A1.5", 100)))
t._cx1 = {"ep": {"A1.5": {"to": (0.0, -80.0), "t0": 99, "src": "CX1"}}}
us = [unit("A1.5", "lancer", 0, 0), unit("A1.2", "sword", 0, 40), unit("E1.4", "lancer", 30, 60)]
st = scene(100, us)
st["fa1_face"] = {"A1.2": (90.0, "E1.7")}
orders = {"A1.5": AWAY, "A1.2": BRACE}
BRC.braced = lambda tac_, st_, uid: "E1.4" if uid == "A1.2" else None
try:
    out = LR.post(t, X.Executor(), st, orders)
finally:
    BRC.braced = real_braced
check("E2 post: no order changed; logs the CX1 losing exit with an ESC1 note and the brace against a front rider "
      "that beats FA1", out == orders and any(l.startswith("LAD2: A1.5 CX1 losing exit") for l in logs)
      and any(l.startswith("LAD2: A1.2 brace against rider E1.4") for l in logs), logs)
check("E3 N5: five open pairs, each with today's winner; PAIRS name the five LAD2 rules and PK5's NR1 vs PK4 row",
      len(LR.N5_PAIRS) == 5 and all(w for _p, w, _y in LR.N5_PAIRS) and len(LR.PAIRS) == 6, LR.N5_PAIRS)

print("--- F. full step: real Commander over a SceneSim, lone pike A1.4 as a PT1 tasked unit falls back, his "
      "swordsmen follow (frame of test_twai_nrf1 G)")
PIKE, SWORD = "Gre_Bronze_Shield_Pike", "Gal_Shortswordsmen"


def f_run():
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -300), u("A1.2", PIKE, -60, -150), u("A1.3", PIKE, 0, -150),
         u("A1.4", PIKE, 0, -20, men=600)]
    E = [u("E1.1", "Car_General", 0, 320), u("E1.2", SWORD, 0, -14), u("E1.3", SWORD, 25, -5)]
    sim = S.SceneSim(A + E, {e.id: S.hold(40) for e in E})
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle("AI defender")
    logs, sent, seq = [], [], 1000
    GF.new_battle(S.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    for _ in range(30):
        sim.step()
        st = X.parse_state(sim.state_text())
        lines = cmd.tick(st) or []
        sent += [l for l in lines if l.startswith("o=A1.4,")]
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    return logs, sent


def f_both():
    PTX.nr_free = lambda tac_, st: real_nr(tac_, st) | {"A1.4"}   # A1.4 holds a running PT1 task
    try:
        return lad(True, f_run), lad(False, f_run)
    finally:
        PTX.nr_free = real_nr


(fl_on, fs_on), (fl_off, fs_off) = with_switch(AL, "ALN1_STAY_ON", False, lambda: with_switch(
    MR, "RP1X_ON", False, f_both))
check("F1 LAD2 on: TP1 turns the PT1 tasked A1.4 on its pursuer (melee attack sent), LAD2 names it (F)",
      any(l.startswith("TP1: A1.4 caught by") for l in fl_on) and any(
          l.startswith("LAD2: A1.4 (PT1 task) caught from behind") for l in fl_on)
      and any(l.startswith("o=A1.4,attack,") and l.endswith(",melee") for l in fs_on),
      ([l for l in fl_on if l.startswith(("TP1", "LAD2"))], fs_on))
check("F2 control LAD2 off: today's exemption, no TP1 turn and no melee attack for A1.4",
      not any(l.startswith("TP1: A1.4") for l in fl_off)
      and not any(l.startswith("o=A1.4,attack,") and l.endswith(",melee") for l in fs_off), fs_off)

print("--- S. switch and hooks")
src = inspect.getsource(TC)
check("S1 LAD2_ON defined True; hooks: three LR calls in twai_turnchaser, one post call in twai_ladder.run",
      LR.LAD2_ON is True and src.count("LR.tp1_") == 3 and inspect.getsource(LAD.run).count("ladrules") == 1,
      src.count("LR.tp1_"))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
