"""test_twai_arb7c.py - ARB7c: one exit point (twai_exitpoint.py; hooks in twai_cavexit.exit_to, Tactician.escape_point,
twai_gen4.pull_point, twai_riderexit.gen_escape and gen3_exit, twai_pikeback, twai_genescape, twai_retreat.endgame_cover,
twai_hopeless_cav). Owner 04.12.2026: live. The shared point goes around units, never across a pike or spear front,
never past own units that fight; the general's escape leads toward his own troops, a rider leaving for own spears keeps
heading toward them, RW1's withdraw stays the game's withdraw.
A. data. B. the shared point on synthetic scenes (positions in metres, types from twai_units.json). C. off, shadow,
siege, retired deciders. D. full steps (real Commander over a SceneSim): general escape, losing rider exit, PK4 pull
back, RW1 endgame cover and withdraw. E. scenes 1 to 6: shadow equals off, live without error.
Start: python twai_dev\\tests\\test_twai_arb7c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import re
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import
S.ensure_hashseed()

import twai_tactics as T  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_cavexit as CX  # noqa: E402
import twai_exitpoint as EP  # noqa: E402
import twai_flankrule as FLR  # noqa: E402
import twai_gen4 as G4  # noqa: E402
import twai_genplus as GNP  # noqa: E402
import twai_pikefront as PF  # noqa: E402
import twai_riderexit as RX  # noqa: E402

DB = S.DB
T.H1_ON = False
GNP.GN1_ON = False        # GN1's forecast is not under test here (as test_twai_cx1.py)
SHIPPED = EP.ARB7C_MODE   # the default in the module file (A1)
EP.ARB7C_MODE = "live"    # the package under test (the regression may run the file with the switch off)
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)[:500]))
    if not ok:
        fails.append(name)


def mode(md):
    EP.ARB7C_MODE = md


def unit(uid, typ, kind, x, z, men=100, **kw):
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False, "alt": None}
    u.update(kw)
    return u


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else (lambda s: None)))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def ready(t, st):
    t.tick = st["tick"]
    PF.update(t, st)   # the pike and spear model of this tick (Tactician.step does it after H1)
    return st


def fighters(st, side="A"):
    us = st["units"]
    foes = [e for e in us if e["side"] != side and (e.get("men") or 0) > 0 and not e.get("routing")]
    return [o for o in us if o["side"] == side and any(T.dist(T.pos(o), T.pos(e)) <= T.CONTACT for e in foes)]


def own_fighter_near(st, uid, p, q, pad=RX.RX1_OWN_CLEAR_M):
    """An own unit in melee (not uid) within pad (edge) of the way p -> q (independent of twai_exitpoint)."""
    return [o["id"] for o in fighters(st) if o["id"] != uid and RX._near_way(p, q, o, pad)]


SPR, HAS, RID = "Car_Libyan_Spears", "Rom_Hastati_Early_Allied", "MERC_Sam_Hired_Riders"

# ---------------------------------------------------------------- A. data
print("--- A. data")
check("A1: ARB7C_MODE 'live' (owner 04.12.), modes off/shadow/live; keep 10 s, reached 15 m (as RX1_HOLD_S, "
      "RX1_REACHED_M)", SHIPPED == "live" and EP.MODES == ("off", "shadow", "live") and EP.EP_KEEP_S == 10
      and EP.EP_REACHED_M == 15.0, (EP.ARB7C_MODE, EP.MODES))

# ---------------------------------------------------------------- B. the shared point
print("--- B. the shared point")


def rider_scene(tick=10):
    """Rider A1.5 touches E1.3 (north); free enemy spears E1.5 west of the way south, facing east: the caller point
    (70, -60) passes no unit body but crosses their front."""
    return scene(tick, [unit("A1.5", RID, "cav", 100, 20), unit("E1.3", HAS, "inf", 100, 36),
                        unit("E1.5", SPR, "inf", 45, -40, bearing=90.0, spear=True),
                        unit("A1.8", HAS, "inf", -200, -250), unit("E1.1", "Rom_General", "cav", 0, 600)])


logs = []
t = tactician(logs)
st = ready(t, rider_scene())
r5, foes = st["by_id"]["A1.5"], t.foes(st)
D = PF._data(st, t)
DEF = (70.0, -60.0)
clear = (130.0, -60.0)
x_clear = EP.rider(t, st, r5, foes, clear, 10, "F5")
check("B1: rider: a caller point whose way passes no body, no front and no own fighter is kept (no new line)",
      x_clear is not None and x_clear[0] == clear and x_clear[2] is None, x_clear)
x_front = EP.rider(t, st, r5, foes, DEF, 10, "F5")
p5 = T.pos(r5)
check("B2: rider: the caller point (70, -60) crosses the front of the free spears E1.5 (no body): replaced by a "
      "point whose way crosses no front and no unit body; 'ARB7c:' line",
      PF.crossed(D, p5, DEF, True) == "E1.5" and x_front is not None and x_front[0] != DEF
      and not PF.crossed(D, p5, x_front[0], True) and CX.first_block(p5, x_front[0], CX._blockers(st, r5)) is None
      and any(x.startswith("ARB7c: A1.5 exit for F5") for x in logs), (x_front, logs[-3:]))
# F5T1 spear_exit (owner A2b): own spears A1.3 behind an own unit A1.2: the way is blocked, the point still heads there
st3 = ready(t, scene(11, [unit("A1.5", RID, "cav", 100, 20), unit("E1.3", HAS, "inf", 100, 36),
                          unit("A1.2", HAS, "inf", 100, -40), unit("A1.3", SPR, "inf", 100, -110, spear=True),
                          unit("E1.1", "Rom_General", "cav", 0, 600)]))
r5b = st3["by_id"]["A1.5"]
sp = (100.0, -140.0)
x_sp = EP.rider(t, st3, r5b, t.foes(st3), sp, 11, "CX1")
ang = None
if x_sp is not None:
    v = (x_sp[0][0] - 100.0, x_sp[0][1] - 20.0)
    ang = math.degrees(math.acos(max(-1.0, min(1.0, (-v[1]) / (math.hypot(*v) or 1.0)))))
check("B3: F5T1 spear_exit: the way to the point behind the own spears passes the own A1.2: the shared point still "
      "heads toward the spears (within 60 deg) and passes no body",
      x_sp is not None and x_sp[0] != sp and ang is not None and ang <= 60.0
      and CX.first_block(T.pos(r5b), x_sp[0], CX._blockers(st3, r5b)) is None, (x_sp, ang))


def esc_scene(tick=20):
    """The general A1.1 touches E1.3 (north); own A1.6 fights E1.6 south-west; free enemy spears E1.5 south-east
    facing west; his safe troops A1.8 far south."""
    return scene(tick, [unit("A1.1", "Rom_General", "cav", 0, 0), unit("E1.3", HAS, "inf", 0, 14),
                        unit("A1.6", HAS, "inf", -60, -60), unit("E1.6", HAS, "inf", -60, -44),
                        unit("E1.5", SPR, "inf", 60, -40, bearing=270.0, spear=True),
                        unit("A1.8", HAS, "inf", 0, -200), unit("E1.1", "Rom_General", "cav", 0, 600)])


logs = []
t = tactician(logs)
st = ready(t, esc_scene())
g = st["by_id"]["A1.1"]
D = PF._data(st, t)


def near_own(p):
    return T.dist(p, (0.0, -200.0))


q = EP.escape(t, st, g, T.GENERAL_ESC_M)
check("B4: general escape point: the way passes no front and no own fighter, it ends out of the spears' reach and "
      "not next to an enemy, and it brings him no farther from his own troops (RX1 rule, 10 m slack)",
      q is not None and not PF.crossed(D, (0, 0), q, True) and not own_fighter_near(st, "A1.1", (0, 0), q)
      and not EP._in_front({"d": D}, q) and near_own(q) <= near_own((0, 0)) + RX.RX1_ESC_SLACK_M
      and all(T.dist(q, T.pos(e)) - RX._half(e) >= T.GENERAL_ESC_CONTACT_M for e in t.foes(st)), (q, logs[-2:]))
g["x"], g["z"] = g["x"] + 0.3 * (q[0] - g["x"]), g["z"] + 0.3 * (q[1] - g["z"])
st["tick"] = 23
q2 = EP.escape(t, ready(t, st), g, T.GENERAL_ESC_M)
check("B5: one exit point: 3 s later, on the way, the same escape point is returned (kept EP_KEEP_S)", q2 == q, (q, q2))
ep_old = t.escape_point(g, [st["by_id"]["E1.3"]], T.GENERAL_ESC_M, st)
p_pull = G4.pull_point(t, st, g, [st["by_id"]["E1.3"]], ep_old, t.foes(st))
check("B6: live: Tactician.escape_point returns the shared point, GEN4 pull_point steps aside (its point unchanged, "
      "no stored pull, no 'pulls out of the reach' line)",
      ep_old == q2 and p_pull == ep_old and not (G4._mem(t, 23) or {}).get("pull")
      and not any("pulls out of the reach" in x for x in logs), (ep_old, p_pull))


def path_scene(tick, fight=True):
    """Foot A1.4 goes to (0, -200); the own A1.6 fights E1.6 on the way (or stands aside)."""
    a6 = (0, -150) if fight else (120, -150)
    return scene(tick, [unit("A1.4", HAS, "inf", 0, -100), unit("A1.6", HAS, "inf", *a6),
                        unit("E1.6", HAS, "inf", a6[0], a6[1] - 16), unit("E1.1", "Rom_General", "cav", 0, 600)])


logs = []
t = tactician(logs)
st = ready(t, path_scene(30))
a4 = st["by_id"]["A1.4"]
dest = (0.0, -200.0)
w1 = EP.path(t, st, a4, dest, 30, "PK4")
st = ready(t, path_scene(31))
w2 = EP.path(t, st, st["by_id"]["A1.4"], dest, 31, "PK4")
st = ready(t, path_scene(32, fight=False))
w3 = EP.path(t, st, st["by_id"]["A1.4"], dest, 32, "PK4")
check("B7: path: the way to the destination passes the own fighting A1.6: a waypoint first that passes no own fighter "
      "and no body, kept the next tick; once the way is free the destination itself",
      w1 != dest and not own_fighter_near(path_scene(30), "A1.4", (0, -100), w1) and w2 == w1 and w3 == dest
      and any(x.startswith("ARB7c: A1.4 way for PK4") for x in logs), (w1, w2, w3, logs[-2:]))

# ---------------------------------------------------------------- C. off, shadow, siege
print("--- C. off, shadow, siege")


def exit_case(md, siege=False):
    mode(md)
    try:
        lg = []
        tt = tactician(lg)
        if siege:
            tt.siege_def = lambda: True
        s = ready(tt, rider_scene())
        r = s["by_id"]["A1.5"]
        to = CX.exit_to(tt, s, r, tt.foes(s), DEF, 10, "F5")
        return to, lg, tt, (EP.on(tt, s), EP.rider(tt, s, r, tt.foes(s), DEF, 11, "F5"),
                            EP.escape(tt, s, r, 30.0), EP.path(tt, s, r, DEF, 11, "PK4"))
    finally:
        mode("live")


to_off, lg_off, t_off, x_off = exit_case("off")
check("C1: off: exit_to keeps CX1's point (70, -60) across the spears' front (today's fault), no ARB7c line, no "
      "ARB7c state; rider/escape/path give today's values",
      to_off == DEF and not any("ARB7c" in x for x in lg_off) and "_arb7c" not in t_off.__dict__
      and x_off == (False, None, None, DEF), (to_off, lg_off, x_off))
to_sh, lg_sh, t_sh, _ = exit_case("shadow")
check("C2: shadow: the same point as off (CX1's episode too), one 'ARB7c shadow:' line, no kept point",
      to_sh == DEF and (CX.active(t_sh, "A1.5") or {}).get("to") == DEF
      and any(x.startswith("ARB7c shadow: A1.5 exit for F5") for x in lg_sh)
      and not (t_sh.__dict__.get("_arb7c") or {}).get("keep"), (to_sh, lg_sh))
to_sg, lg_sg, t_sg, _ = exit_case("live", siege=True)
check("C3: siege: live changes nothing (field only), no ARB7c line", to_sg == DEF and not any("ARB7c" in x for x in lg_sg),
      (to_sg, lg_sg))
mode("off")
try:
    tt = tactician()
    s = ready(tt, esc_scene())
    gg = s["by_id"]["A1.1"]
    e_off = tt.escape_point(gg, [s["by_id"]["E1.3"]], T.GENERAL_ESC_M, s)
    pl_off = G4.pull_point(tt, s, gg, [s["by_id"]["E1.3"]], e_off, tt.foes(s))
    path_off = EP.path(tt, s, gg, (0.0, -200.0), 20, "GE1")
finally:
    mode("live")
check("C4: off: escape_point decides as today (its 16 directions, not the shared point), GEN4 pull_point decides "
      "(the free spears E1.5 face him: a pull point), path returns the destination",
      e_off != q and pl_off != e_off and (G4._mem(tt, 20) or {}).get("pull") and path_off == (0.0, -200.0),
      (e_off, pl_off, path_off))

# ---------------------------------------------------------------- D. full steps
print("--- D. full steps (Commander over a SceneSim)")
u = S.unit


def crun(units, scripts, ticks, md, role="AI defender", setup=None, probe=None):
    mode(md)
    try:
        sim = S.SceneSim(units, scripts)
        for f in os.listdir(S.GAME_DIR):
            p = os.path.join(S.GAME_DIR, f)
            if f != "twai_trace_off.txt" and os.path.isfile(p):
                os.remove(p)
        del FLR._LINES[:]
        del PF._LINES[:]
        PF._SAID.clear()
        S._write_prebattle(role)
        lg, cap = [], []
        GF.new_battle(DB, lg.append, None)
        cmd = G2.Commander(G2.NoBackend(), DB, S.GAME_DIR, lg.append, G2.NullDiag())
        cmd.level = "easy"
        if setup:
            setup(cmd)
        step0 = cmd.tac.step

        def step(stt, ex_status=None):   # records the final groups of the tactician with the state of the tick
            out = step0(stt, ex_status)
            cap.append((stt, [dict(x) for x in getattr(cmd.tac, "last_groups", None) or ()]))
            return out
        cmd.tac.step = step
        seq, sent = 1000, []
        for _ in range(ticks):
            sim.step()
            stt = X.parse_state(sim.state_text())
            lines = cmd.tick(stt) or []
            sent.append(lines)
            if probe:
                probe(cmd, stt, lines)
            if lines:
                seq += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        return cmd, lg, sent, cap
    finally:
        mode("live")


def groups_of(cap, uid, name=None):
    """(state, group) pairs of the final groups that move uid (name: the group name starts with it)."""
    out = []
    for stt, gs in cap:
        for gr in gs:
            if uid in (gr.get("units") or ()) and gr.get("task") == "move" and gr.get("to") \
                    and (name is None or str(gr.get("name", "")).startswith(name)):
                out.append((stt, gr))
    return out


def way_faults(stt, uid, to, cav, model):
    """Front crossed, own fighters passed, unit bodies crossed on the way of uid to `to` (independent checks)."""
    me = stt["by_id"][uid]
    p = (me["x"], me["z"])
    bl = [o for o in stt["units"] if o["id"] != uid and (o.get("men") or 0) > 0]
    hit = CX.first_block(p, tuple(to), [o for o in bl if o["side"] == me["side"]])
    return {"front": PF.crossed(model, p, tuple(to), cav), "fighters": own_fighter_near(stt, uid, p, tuple(to)),
            "body": hit[1]["id"] if hit else None}


# D1 general escape: enemy foot on him, free enemy spears beside the way home, an own unit fighting on the way
def gen_units():
    A = [u("A1.1", "Rom_General", 0, -100), u("A1.2", "Rom_Hastati", 0, -260), u("A1.3", "Rom_Hastati", 0, -150),
         u("A1.4", "Rom_Hastati", -120, -260)]
    E = [u("E1.2", "Rom_Hastati", 0, -86), u("E1.4", "Car_Libyan_Spears", 0, -136),
         u("E1.5", "Car_Libyan_Spears", -70, -60), u("E1.1", "Rom_General", 0, 700)]
    return A + E, {e.id: S.hold(40) for e in E}


models = {}


def keep_model(cmd, stt, lines):
    models[stt["tick"]] = PF._data(None, cmd.tac) or (cmd.tac.__dict__.get("_pike1"))


models.clear()
cmd, lg, sent, cap = crun(*gen_units(), 12, "live", probe=keep_model)
esc = groups_of(cap, "A1.1", "General escapes")
mod_ok = esc and all("E1.5" in [z["id"] for z in (models.get(s_["tick"]) or {}).get("spears") or ()] for s_, _ in esc)
bad = []
for stt, gr in esc:
    f = way_faults(stt, "A1.1", gr["to"], True, models.get(stt["tick"]) or {})
    if f["front"] or f["fighters"]:
        bad.append((stt["tick"], gr["to"], f))
home = (0.0, -260.0)
check("D1: general escape (full step): every escape move of the general crosses no spear front and passes no own "
      "fighting unit, leads toward his own troops, the shared point decided (ARB7c line, pull_point unused)",
      esc and mod_ok and not bad and all(T.dist(tuple(gr["to"]), home) <= T.dist(T.pos(stt["by_id"]["A1.1"]), home)
                              + RX.RX1_ESC_SLACK_M for stt, gr in esc)
      and any(x.startswith("ARB7c: A1.1 escape point") for x in lg)
      and not any("pulls out of the reach" in x for x in lg) and not any("ARB7c error" in x for x in lg),
      (len(esc), bad, [x for x in lg if "A1.1" in x][:4]))


# D2 losing rider exit: A1.5 loses against E1.3 (foot); free enemy spears west of the way south
def rider_units():
    A = [u("A1.1", "Rom_General", 0, -300), u("A1.3", "Rom_Hastati", 0, -280),
         u("A1.5", "MERC_Sam_Hired_Riders", 100, 20, men=30)]
    E = [u("E1.1", "Rom_General", 0, 700), u("E1.3", "Rom_Hastati", 100, 36),
         u("E1.5", "Car_Libyan_Spears", 45, -40)]
    return A + E, {e.id: S.hold(40) for e in E}


def losing(cmd):
    cmd.tac.losses = lambda uid, now, span=10: {"A1.5": 8, "E1.3": 1}.get(uid, 0)


models.clear()
cmd, lg, sent, cap = crun(*rider_units(), 10, "live", setup=losing, probe=keep_model)
outs = [ln for s in sent for ln in s if ln.startswith("o=A1.5,move")]
pts = sorted(set(ln.split(",")[2:4][0] + "," + ln.split(",")[3] for ln in outs))
rg = groups_of(cap, "A1.5")
mod_r = rg and all("E1.5" in [z["id"] for z in (models.get(s_["tick"]) or {}).get("spears") or ()] for s_, _ in rg)
badr = []
for stt, gr in rg:
    f = way_faults(stt, "A1.5", gr["to"], True, models.get(stt["tick"]) or {})
    if f["front"] or f["fighters"] or f["body"]:
        badr.append((stt["tick"], gr["to"], f))
check("D2: losing rider exit (full step): CX1 takes the losing A1.5 out through the shared point, its way crosses no "
      "spear front, no own fighter and no body; one exit point for the episode (the CX1 KNOWN_FIXES scene of four "
      "points does not return)",
      any(x.startswith("CX1: A1.5 loses against E1.3") for x in lg) and mod_r and not badr and len(pts) == 1
      and EP.stats(cmd.tac).get("rider", 0) >= 1 and not any("ARB7c error" in x for x in lg),
      (pts, badr, [x for x in lg if "A1.5" in x][:4]))


# D3 PK4: A1.4 pulls back off the pike front of E1.3; the own A1.8 stands right behind it
def pk4_units():
    A = [u("A1.1", "Rom_General", 300, -300), u("A1.3", "Rom_Hastati", 0, -46), u("A1.8", "Rom_Principes", 60, -100),
         u("A1.2", "Rom_Hastati", -60, -46), u("A1.4", "Rom_Hastati", 60, -46)]
    E = [u("E1.4", "Gre_Bronze_Shield_Pike", 0, -30), u("E1.2", "Gre_Bronze_Shield_Pike", -60, -30),
         u("E1.3", "Gre_Bronze_Shield_Pike", 60, -30), u("E1.1", "Rom_General", 0, 700)]
    return A + E, {e.id: S.hold(40) for e in E}


res = {}
for md in ("off", "live"):
    models.clear()
    cmd, lg, sent, cap = crun(*pk4_units(), 8, md, probe=keep_model)
    pk = groups_of(cap, "A1.4", "PK4") or [(s_, g_) for s_, g_ in groups_of(cap, "A1.4")
                                          if any("PK4" in str(v) for v in g_.values())]
    first = None
    for stt, gr in pk:
        f = way_faults(stt, "A1.4", gr["to"], False, models.get(stt["tick"]) or {})
        dp = T.dist(tuple(gr["to"]), (60.0, -30.0))
        zs = [z["id"] for z in (models.get(stt["tick"]) or {}).get("zones") or ()]
        first = first or (stt["tick"], tuple(gr["to"]), f, dp, T.dist(T.pos(stt["by_id"]["A1.4"]), (60.0, -30.0)),
                          "E1.3" in zs)
    res[md] = (first, lg)
fo, fl = res["off"][0], res["live"][0]
check("D3: PK4 pull back (full step): off walks straight through the own A1.8; live goes round it (way through no "
      "body, no own fighter, no pike front) and never nearer to the pikes E1.3 than it stands",
      fo is not None and fo[2]["body"] == "A1.8" and fl is not None and not fl[2]["body"] and not fl[2]["fighters"]
      and not fl[2]["front"] and fl[3] >= fl[4] and fl[5] and any(x.startswith("ARB7c: A1.4 way for PK4") for x in res["live"][1]),
      (fo, fl))


# D4 RW1 endgame cover: the general on the right flank of his weak line; the cover spot lies behind its centre
def rw1_units():
    A = [u("A1.1", "Rom_General", 120, -60), u("A1.2", "Rom_Hastati", 0, -50, men=20),
         u("A1.3", "Rom_Hastati", 45, -50, men=20), u("A1.4", "Rom_Hastati", 90, -50, men=20)]
    E = [u("E1.2", "Rom_Hastati", 0, -36), u("E1.3", "Rom_Hastati", 45, -36), u("E1.4", "Rom_Hastati", 90, -36),
         u("E1.1", "Rom_General", 0, 700), u("E1.5", "Rom_Principes", -300, 600)]
    return A + E, {e.id: S.hold(40) for e in E}


def cautious(cmd):
    cmd.tac.aggression = lambda: 5   # endgame mode "cautious": the RW1 cover spot (no target)


res = {}
for md in ("off", "live"):
    models.clear()
    cmd, lg, sent, cap = crun(*rw1_units(), 6, md, setup=cautious, probe=keep_model)
    cv = groups_of(cap, "A1.1", "General endgame cover")
    res[md] = [(stt["tick"], tuple(gr["to"]), way_faults(stt, "A1.1", gr["to"], True, models.get(stt["tick"]) or {}))
               for stt, gr in cv], lg
co, cl = res["off"][0], res["live"][0]
check("D4: RW1 endgame cover (full step): off rides straight through his own fighting A1.4 to the cover spot; live "
      "rides round it first (no own fighter, no body, no front), the cover spot itself unchanged",
      co and (co[0][2]["fighters"] or co[0][2]["body"]) and cl
      and all(not f["fighters"] and not f["body"] and not f["front"] for _, _, f in cl)
      and any(x.startswith("ARB7c: A1.1 way for RW1 to") and "via" in x for x in res["live"][1]),
      (co[:1], cl[:2]))


# D5 RW1 withdraw: in a hopeless battle the units out of melee withdraw (the game's withdraw, WF1): same lines
def hopeless(cmd):
    cmd.tac.hopeless = True
    c0 = cmd.tac.cap
    cmd.tac.cap = lambda k: k == "withdraw" or c0(k)   # the bridge cap withdraw (the sim state has no cap line)


wd = {}
for md in ("off", "live"):
    cmd, lg, sent, cap = crun(*rw1_units(), 6, md, setup=hopeless)
    wd[md] = [ln for s in sent for ln in s if "withdraw" in ln]
    wd[md + "g"] = [gr for _, gs in cap for gr in gs if str(gr.get("name", "")).startswith("Withdraw")]
check("D5: RW1 withdraw (full step, battle hopeless): the withdraw lines are the same with ARB7c live and off and the "
      "withdraw groups stay a plain withdraw (no move leg: WF1, any move would end the game's withdraw)",
      wd["off"] and wd["live"] == wd["off"] and wd["liveg"]
      and all(gr.get("task") == "withdraw" and not gr.get("to") for gr in wd["liveg"]), (wd["off"][:3], wd["live"][:3]))

# ---------------------------------------------------------------- E. scenes 1 to 6
print("--- E. scenes 1 to 6")


def scene_run(no, md):
    name, build, ticks = S.SCENES[no]
    sim, role = build()
    units = None
    mode(md)
    try:
        for f in os.listdir(S.GAME_DIR):
            p = os.path.join(S.GAME_DIR, f)
            if f != "twai_trace_off.txt" and os.path.isfile(p):
                os.remove(p)
        del FLR._LINES[:]
        del PF._LINES[:]
        PF._SAID.clear()
        S._write_prebattle(role)
        lg = []
        GF.new_battle(DB, lg.append, None)
        cmd = G2.Commander(G2.NoBackend(), DB, S.GAME_DIR, lg.append, G2.NullDiag())
        cmd.level = "easy"
        seq, sent = 1000, []
        for _ in range(ticks):
            sim.step()
            lines = cmd.tick(X.parse_state(sim.state_text())) or []
            sent.append(list(lines))
            if lines:
                seq += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        cmd.close()
    finally:
        mode("live")
    del units
    return sent, [re.sub(r"\d\d:\d\d:\d\d", "hh:mm:ss", x) for x in lg   # PT1 ask wall clock (GOLIVE1)
                  if not x.startswith(("ARB7c shadow", "ARB5", "ARB0c", "CLT1"))], lg


diff, used, errs = [], 0, 0
for no in sorted(S.SCENES):
    off, sh, lv = scene_run(no, "off"), scene_run(no, "shadow"), scene_run(no, "live")
    if off[0] != sh[0] or off[1] != sh[1]:
        diff.append(no)
    used += sum(1 for x in lv[2] if x.startswith("ARB7c: "))
    errs += sum(1 for x in lv[2] + sh[2] if "ARB7c error" in x)
check("E1: scenes 1 to 6: shadow equals off (the same sent orders every tick, the same log lines apart from 'ARB7c "
      "shadow' and timing lines)", not diff, diff)
check("E2: scenes 1 to 6 live: no 'ARB7c error', the shared point serves exits (%d ARB7c lines)" % used,
      errs == 0 and used > 0, (errs, used))

print("%d checks" % N[0])
if fails:
    print("RESULT arb7c: %d FAILED: %s" % (len(fails), "; ".join(fails)))
else:
    print("RESULT arb7c: OK (%d checks)" % N[0])
raise SystemExit(len(fails))
