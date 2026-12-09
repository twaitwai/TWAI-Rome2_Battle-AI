"""test_twai_ph5b.py - PH5b (owner report 07.12., village finding B4): in a village a pike or hoplite on a street march
gets no phalanx on until the street distance to its target or the nearest enemy is at most PH5B_ON_M (twai_phaloff.py,
the PH5 hook in twai_phalanx.unit). Synthetic scenes in metres with a hand-made street net: the pike A1.4 at (0, 0),
his foot E1.9 at (0, 147), the only street way goes round a house block (297 m). Field battles and walled sieges are
unchanged. Section 3 is a full-step guard: Tactician.step in a village and the real Commander over a field SceneSim,
PH5b on and off.
Start: python twai_dev\\tests\\test_twai_ph5b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_scene as SC   # sets TWAI_GAME to a fresh temp folder before any runtime import

import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_phalanx as PH  # noqa: E402
import twai_phaloff as PHO  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, FOOT, GEN = "Gre_Bronze_Shield_Pike", "3c_Rom_Evocati_Cohort", "Rom_General"
KEEP = PHO.PH5B_ON
VIL = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
WISH = ("on", "phalanx line, his foot E1.9 147 m away")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": 40.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def sq(c, r=10.0):
    return [(c[0] - r, c[1] - r), (c[0] + r, c[1] - r), (c[0] + r, c[1] + r), (c[0] - r, c[1] + r)]


def net():
    """Street net round a house block: N1 (0,0) - N2 (75,0) - N3 (75,147) - N4 (0,147), 297 m from N1 to N4."""
    m = V.VillageModel.__new__(V.VillageModel)
    pts = {1: (0.0, 0.0), 2: (75.0, 0.0), 3: (75.0, 147.0), 4: (0.0, 147.0)}
    m.nodes = {i: {"id": i, "kind": "area", "c": c, "poly": sq(c)} for i, c in pts.items()}
    m.links, m.streets = [], []
    for k, (a, b) in enumerate(((1, 2), (2, 3), (3, 4))):
        pa, pb = pts[a], pts[b]
        m.streets.append({"id": k, "a": a, "b": b, "kind": "street", "width": 20.0, "line": [pa, pb],
                          "pt": ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2), "len": T.dist(pa, pb)})
    m.node_at = lambda x, z, near_m=0.0: next((i for i, c in pts.items() if T.dist((x, z), c) <= max(10.0, near_m)), None)
    return m


NET = net()


def tac(battle=VIL, model=NET, foes=((0, 147),), az=0.0, speed=1.0, belief="on", sure=True, foe=FOOT):
    us = [unit("A1.1", GEN, 0, -150, 100), unit("A1.4", PIKE, 0, az)] + [
        unit("E1.%d" % (9 + i), foe, x, z) for i, (x, z) in enumerate(foes)]
    st = {"tick": 500, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle"}
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = dict(battle) if battle else None
    if model is not None:
        V.state(t)["model"] = model
    t.siege_motion.speed = lambda uid, span=4: speed
    S = PH.state(t)
    PH._set(t, S, "A1.4", belief, None if sure else "start")
    return t, st, S, logs


def adj(t, st, S, g=None, wish=WISH, on=True):
    g = g or {"name": "VIL1 East gap A1.4 attack", "units": ["A1.4"], "task": "attack", "target": "E1.9"}
    PHO.PH5B_ON = on
    try:
        return PHO.adjust(t, S, st["by_id"]["A1.4"], g, t.foes(st), st, wish[0], wish[1])
    finally:
        PHO.PH5B_ON = KEEP


def move(t, st, z):
    st["by_id"]["A1.4"]["z"] = float(z)


def b5(logs):
    return [x for x in logs if x.startswith("PH5b:")]


print("--- 1. street march in a village")
d, by = PHO.street_m(NET, (0.0, 0.0), (0.0, 147.0))
check("1a street_m: 147 m straight line, 297 m by street", by and abs(d - 297.0) < 1.0, (d, by))
BAD = net()
BAD.streets = [{k: v for k, v in e.items() if k not in ("pt", "line", "kind")} for e in BAD.streets]
d, by = PHO.street_m(BAD, (0.0, 30.0), (0.0, 147.0))
check("1a2 an incomplete street net (edges without a point, as some test models): the straight line, no error",
      not by and abs(d - 117.0) < 0.1, (d, by))
t, st, S, lg = tac()
w = adj(t, st, S)
check("1b B4 scene (VIL1 East gap A1.4 attack, his foot 147 m straight, 297 m by street, marching): phalanx off, "
      "a PH5b 'marches' reason by street", w[0] == "off" and w[1].startswith("marches") and "297 m by street" in w[1]
      and "(PH5b)" in w[1], w)
check("1c one PH5b log line with the old wish", len(b5(lg)) == 1 and "wish was on" in b5(lg)[0], b5(lg))
adj(t, st, S)
check("1d the same state again: no second PH5b line", len(b5(lg)) == 1, b5(lg))
t, st, S, lg = tac(speed=0.0)
w = adj(t, st, S)
check("1e the same attack still standing: no toggle (wish None), no on", w[0] is None and "PH5b" in w[1], w)
t, st, S, lg = tac(battle=dict(VIL, kind="settlement"))
check("1f kind settlement (not siege): the same off", adj(t, st, S)[0] == "off")
t, st, S, lg = tac(az=107.0)
w = adj(t, st, S)
check("1g at 40 m: the phalanx goes on (wish passes), PH5b says close", w == WISH and any("close" in x for x in b5(lg)),
      (w, b5(lg)))
move(t, st, 87.0)
check("1h hysteresis: armed at 40 m, then 60 m away: on stays allowed", adj(t, st, S) == WISH)
move(t, st, 0.0)
w = adj(t, st, S)
check("1i back to 297 m by street (above PH5B_OFF_M): off again with a 'far again' line",
      w[0] == "off" and any("far again" in x for x in b5(lg)), (w, b5(lg)))
t, st, S, lg = tac(foes=((0, 147), (0, 20)))
check("1j contact (an enemy 20 m away): today's wish passes", adj(t, st, S) == WISH)
t, st, S, lg = tac()
g = {"name": "VIL1 hold East gap", "units": ["A1.4"], "task": "halt"}
check("1k a holder (no march need) 147 m from his foot: today's wish passes", adj(t, st, S, g) == WISH)
t, st, S, lg = tac(model=None)
w = adj(t, st, S)
check("1l no street net: the straight line (147 m) decides, off", w[0] == "off" and "straight" in w[1], w)
t, st, S, lg = tac(model=None, az=102.0)
check("1m no street net, 45 m straight: on", adj(t, st, S) == WISH)
t, st, S, lg = tac(sure=False)
w = adj(t, st, S)
check("1n belief on but only assumed (not sure): no toggle (wish None), never a blind off", w[0] is None, w)
t, st, S, lg = tac()
check("1o today's off stays off with its own reason", adj(t, st, S, wish=("off", "marches 120 m")) == ("off", "marches 120 m"))
t, st, S, lg = tac()
check("1p switch off: the wish is untouched, no PH5b line", adj(t, st, S, on=False) == WISH and not b5(lg))

print("--- 2. field battles and walled sieges unchanged")
for name, bt in (("field battle", {"kind": "land", "ai": "attacker", "battle_type": "land_normal"}),
                 ("walled siege", {"kind": "siege", "ai": "attacker", "battle_type": "settlement_major"})):
    t, st, S, lg = tac(battle=bt)
    a = adj(t, st, S, on=True)
    t2, st2, S2, lg2 = tac(battle=bt)
    b = adj(t2, st2, S2, on=False)
    check("2 %s: PH5b on gives the same wish as off, no PH5b line" % name, a == b and not b5(lg), (a, b, b5(lg)))

print("--- 3. full step")


def vil_step(on, ticks=8):
    pos = {"A1.1": (0, -260), "A1.2": (-20, -200), "A1.3": (20, -200), "E1.9": (0, 0), "E1.10": (30, 10)}
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -200.0), (0.0, 300.0)
    t.plan = {"intent": "Default plan: attack.", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1"}
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.battle = dict(VIL)
    V.state(t)["model"] = NET
    PHO.PH5B_ON = on
    err = None
    try:
        for k in range(ticks):
            us = [unit(u, GEN if u == "A1.1" else PIKE if u[0] == "A" else FOOT, x, z + (k * 6 if u[0] == "A" else 0))
                  for u, (x, z) in pos.items()]
            t.step({"tick": 100 + k, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}})
    except Exception as e:  # noqa
        err = "%s: %s" % (type(e).__name__, e)
    finally:
        PHO.PH5B_ON = KEEP
    return err, logs


for on in (True, False):
    err, lg = vil_step(on)
    bad = [x for x in lg if "PH5 error" in x or "Traceback" in x]
    check("3a Tactician.step in a village with pikes, PH5b %s: no exception, no PH5 error line" % ("on" if on else "off"),
          err is None and not bad, (err, bad[:2]))


def run_sim(on, ticks=30):
    for fn in os.listdir(SC.GAME_DIR):
        p = os.path.join(SC.GAME_DIR, fn)
        if fn != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    SC._write_prebattle("AI attacker")
    u = SC.unit
    A = [u("A1.1", GEN, 0, -360), u("A1.2", PIKE, -30, -300, men=120), u("A1.3", PIKE, 30, -300, men=120)]
    E = [u("E1.1", GEN, 0, 360), u("E1.2", FOOT, -30, -150), u("E1.3", FOOT, 30, -150)]
    sim = SC.SceneSim(A + E, {"E1.2": SC.hold(), "E1.3": SC.hold()})
    logs, sent = [], []
    PHO.PH5B_ON = on
    try:
        GF.new_battle(SC.DB, logs.append, None)
        cmd = G2.Commander(G2.NoBackend(), SC.DB, SC.GAME_DIR, logs.append, G2.NullDiag())
        cmd.level = "easy"
        seq_ = 1000
        for _ in range(ticks):
            sim.step()
            lines_ = cmd.tick(X.parse_state(sim.state_text())) or []
            sent.append(sorted(lines_))
            if lines_:
                seq_ += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq_, "\n".join(lines_)))
        cmd.close()
    finally:
        PHO.PH5B_ON = KEEP
    return sent, logs


s_on, l_on = run_sim(True)
s_off, l_off = run_sim(False)
check("3b field SceneSim (real Commander, pikes attack): PH5b on and off send the same lines, no PH5b line, no error",
      s_on == s_off and not b5(l_on) and not [x for x in l_on if "PH5 error" in x or "Traceback" in x],
      (sum(1 for a_, b_ in zip(s_on, s_off) if a_ != b_), b5(l_on)[:2]))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
