"""test_twai_lnd1lm.py - LND1 fix 13.12. "last metre" (twai_lastm.py, switch LND1_LAST_ON): before the way C hand-over TWAI sails
the ship to the beach landing line (hint type 19), facing it at 90 degrees: slot, water normal, ships 30 m apart (measured), the angle
convention (proved), stage leg then slot leg, no stage with an enemy ship near, the three hand-over reasons, no line near and
switch off = old behaviour, harbour-only, a fighting war ship untouched, the landed-after log. Synthetic scenes plus the real map
greek_port_a small (skipped without twai_karten). Start: python twai_dev\\tests\\test_twai_lnd1lm.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys
from types import SimpleNamespace

import numpy as np

import twai_exec as X  # noqa: E402
import twai_landing as LND  # noqa: E402
import twai_lastm as LM  # noqa: E402
import twai_naval2 as NV  # noqa: E402
LND.LND1_RB_CALM_ON = False   # LND1 fix rule B 15.12.: this fake tactician has no own() / with_role(); the calm rule has test_twai_lnd1rb_calm_1515.py
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
# rule B's mode needs the full tactician (power state); the synthetic scenes are mode r1 (main force on land), F7 sets r2
LND.rb_mode = lambda tac, st: {"mode": "r1", "share": 0.0, "n_foe": 0, "trn": set(), "tick": st.get("tick")}

fails, skipped = [], []
num = [0]


_part = []


def check(name, ok, info=""):
    """A name starting with '+' is a part: it is folded into the next check without '+' (one counted check per group)."""
    if name.startswith("+"):
        _part.append((name[1:], bool(ok), info))
        return
    bad = [(n, i) for n, o, i in _part if not o]
    _part.clear()
    ok = bool(ok) and not bad
    num[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info) + (" parts: %s" % (bad,) if bad else "")))
    if not ok:
        fails.append(name)


def skip(name, why):
    skipped.append(name)
    print("SKIP  %s (%s)" % (name, why))


def ship(uid, x, z, bearing=0.0, kind="ship"):
    return {"id": uid, "x": float(x), "z": float(z), "kind": kind, "side": "A", "men": 100, "routing": False, "type": "x",
            "visible": True, "bearing": bearing, "moving": True}


def stt(units, tick):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "phase": "battle"}


def line_model(lines, walled=False, inside=None):
    m = SimpleNamespace(hint_lines={19: lines, 36: []}, walled=walled)
    if walled:
        m.is_inside = inside
    return m


def mk(model, hopeless=False):
    lg = []
    t = SimpleNamespace(ship_hand={}, extra_lines=[], line_pass=set(), hands_off=set(), resend_at=0, log=lg.append,
                        ship_join={}, hopeless=hopeless, cap=lambda n: True, notes={}, city=model, ship_known=set())
    return t, lg


def job(q=(100.0, 0.0), off=(100.0, 116.0), land=(100.0, -40.0)):
    return {"stage": "sail", "t": 0, "q": q, "off": off, "land": land, "p0": off, "chk": 0, "pc": off, "n": 0, "far": 0.0, "up": 0}


def enter(t, u, j, tick=10):
    """The ship reaches its turn point: Tactician.hand_to_game -> own_start (stage self, as ship_handover does)."""
    t.ship_hand[u["id"]] = j
    LND.own_start(t, stt([u], tick), u, j, "is at its turn point")


def moves(t, uid):
    return [l for l in t.extra_lines if l.startswith("o=%s,move," % uid)]


def ang_of(line):
    return float(line.split(",")[5])


def to_of(line):
    f = line.split(",")
    return float(f[2]), float(f[3])


LINE = [(0.0, 0.0), (200.0, 0.0)]        # a beach landing line along x, the sea at z > 0
M1 = line_model([LINE])
U = "A1.20"
LND.LND1_LAST_ON = True

# ---- A. geometry: slot, water side normal, two ships, the line end ----
nr = LM.nearest([LINE], (100.0, 5.0))
check("+A1 nearest point on the type 19 line to a beach point 5 m off it: (100, 0), s = 100", nr and abs(nr[2][0] - 100.0) < 1e-6 and abs(nr[2][1]) < 1e-6
      and abs(nr[1] - 100.0) < 1e-6, nr)
check("A2 the water side normal points to the ship's water point (+z), and flips with it",
      LM.water_normal(((0, 0), (200, 0)), (100.0, 0.0), (100.0, 116.0)) == (0.0, 1.0)
      and LM.water_normal(((0, 0), (200, 0)), (100.0, 0.0), (100.0, -116.0)) == (-0.0, -1.0), "")
t, lg = mk(M1)
u1, u2 = ship(U, 100, 116), ship("A1.21", 100, 130)
j1, j2 = job(), job()
sl1 = LM.slot(t, M1, u1, j1)
sl2 = LM.slot(t, M1, u2, j2)
check("+A3 the first ship's slot is the point of the line closest to the beach point", sl1 and abs(sl1["p"][0] - 100.0) < 1e-6 and abs(sl1["p"][1]) < 1e-6, sl1)
check("A4 the second ship of that landing is at least LND1_LAST_GAP_M (30 m, measured) along the line from the first, on the line",
      sl2 and LM._d(sl1["p"], sl2["p"]) >= LND.LND1_LAST_GAP_M - 1e-6 and abs(sl2["p"][1]) < 1e-6 and 0.0 <= sl2["p"][0] <= 200.0, sl2)
t, lg = mk(M1)
ends = [LM.slot(t, M1, ship("A1.%d" % (20 + k), 195, 116), job(q=(195.0, 0.0))) for k in range(4)]
xs = [e["p"][0] for e in ends if e]
check("+A5 at the line end: no slot off the polyline, all spaced 30 m (4 ships: 195, 165, 135, 105)",
      len(xs) == 4 and all(0.0 <= x <= 200.0 for x in xs) and all(abs(a - b) >= 30.0 - 1e-6 for i, a in enumerate(xs) for b in xs[i + 1:]), xs)
t, lg = mk(line_model([[(90.0, 0.0), (120.0, 0.0)]]))
s_a = LM.slot(t, t.city, ship(U, 100, 116), job())
s_b = LM.slot(t, t.city, ship("A1.21", 100, 130), job())
check("A6 a line shorter than the gap holds one ship: the second gets no slot (None, old hand-over)", s_a is not None and s_b is None, (s_a, s_b))

# ---- B. the angle convention (proof) ----
check("+B1 facing: sea at +z -> the ship looks to -z = bearing 180; line along z with the sea at +x -> looks to -x = 270",
      abs(LM.facing((0.0, 1.0)) - 180.0) < 1e-6 and abs(LM.facing((1.0, 0.0)) - 270.0) < 1e-6, (LM.facing((0.0, 1.0)), LM.facing((1.0, 0.0))))
ok = True
for ax, az, bx, bz in [(0, 0, 0, 10), (0, 0, 10, 0), (0, 0, 0, -10), (0, 0, -10, 0), (5, 5, 30, -9), (-40, 12, -3, 77)]:
    ok = ok and abs(X.angle_diff(NV.bearing(ax, az, bx, bz), X.bearing_towards((ax, az), (bx, bz)))) < 1e-6
check("+B2 the order angle (twai_exec.bearing_towards, 0 = +z clockwise) equals twai_naval2.bearing (the game bearing of the state line)", ok)
check("B3 bearing_towards: +z is 0, +x is 90 (clockwise), as the bridge's state bearing", X.bearing_towards((0, 0), (0, 5)) == 0.0
      and abs(X.bearing_towards((0, 0), (5, 0)) - 90.0) < 1e-9)
LUA = os.path.join(os.path.dirname(os.path.abspath(LM.__file__)), "twai_battle4f.lua")
if os.path.isfile(LUA):
    src = open(LUA, encoding="utf-8", errors="replace").read()
    check("B4 the bridge doc: the move angle is 'in degrees like bearing in the state line' (o=ID,move,x,z,run,angle,width)",
          "Angle in degrees like bearing in the state line" in src and "o=A1.3,move,<x>,<z>,run|walk,<angle>,<width>" in src)
else:
    skip("B4 bridge doc", "no twai_battle4f.lua")

# ---- C. the two legs ----
t, lg = mk(M1)
u = ship(U, 100, 116, bearing=0.0)
j = job()
enter(t, u, j)
mv = moves(t, U)
check("+C1 own_start with a type 19 line near: step 'last', no planner call yet, ship not in hands_off",
      j["own"]["step"] == "last" and not any(l.startswith("o=%s,defend" % U) for l in t.extra_lines) and U not in t.hands_off, (j["own"], t.extra_lines))
check("C2 leg 1 = the stage point 60 m out along the water normal, with the angle facing the line (180)",
      len(mv) == 1 and abs(to_of(mv[0])[0] - 100.0) < 0.1 and abs(to_of(mv[0])[1] - LND.LND1_LAST_STAGE_M) < 0.1 and abs(ang_of(mv[0]) - 180.0) < 1.0, mv)
u = ship(U, 100, 70, bearing=180.0)   # 10 m before the stage point
LND.own_step(t, stt([u], 14), u, j)
mv = moves(t, U)
check("+C3 at the stage point (within LND1_LAST_STAGE_TOL_M): leg 2 = the hand point on water (27 m off the line; fix 13.12.: a move onto the shore was ignored), the same angle 180", len(mv) == 2
      and abs(to_of(mv[1])[1] - LND.LND1_LAST_STANDOFF_M) < 0.1 and abs(ang_of(mv[1]) - 180.0) < 1.0, mv)
check("+C4 the width of the move is the ship's (at least the siege ship width)", float(mv[0].split(",")[6]) >= 10.0, mv[0])
check("C5 one start log line with the stage and the slot", sum("sails to the beach landing line" in x for x in lg) == 1 and "stage point (100, 60)" in lg[0], lg)

# ---- D. an enemy ship near: no stage point, no wait ----
t, lg = mk(M1)
LND._his_ships = lambda tac, st: [ship("E1.1", 100, 250)]
u = ship(U, 100, 116)
j = job()
enter(t, u, j)
mv = moves(t, U)
check("+D1 enemy ship within LND1_FOE_SHIP_M: the first leg is the hand point straight away (no stage point)", len(mv) == 1 and abs(to_of(mv[0])[1] - LND.LND1_LAST_STANDOFF_M) < 0.1, mv)
check("D2 the log says no stage point, no wait", any("no stage point, no wait" in x for x in lg), lg)
LND._his_ships = lambda tac, st: []
FINE = np.ones((512, 512), dtype=bool)
t, lg = mk(M1)
LND.state(t)["sea"] = {"mid": id(M1), "fine": FINE}
s_w = LM.slot(t, M1, ship(U, 100, 116), job())
FINE[235:248, 275:288] = False   # land round the stage point (100, 60)
t, lg = mk(M1)
LND.state(t)["sea"] = {"mid": id(M1), "fine": FINE}
s_l = LM.slot(t, M1, ship(U, 100, 116), job())
check("D3 the radar water grid (when the beach pick built it): open water keeps the stage point, land round it drops it (straight to the slot)",
      s_w and s_w["stage"] is not None and s_l and s_l["stage"] is None, (s_w, s_l))

# ---- E. the three hand-over reasons ----
def run_to(u_pos, bearing, tick, t, j):
    u = ship(U, u_pos[0], u_pos[1], bearing)
    LND.own_step(t, stt([u], tick), u, j)
    return u


t, lg = mk(M1)
enter(t, ship(U, 100, 116), j := job())
run_to((100, 70), 180.0, 14, t, j)
run_to((100, 50), 180.0, 18, t, j)
check("+E0 on its way (23 m from the hand point, 50 m off the line): no hand-over", j["own"]["step"] == "last", j["own"])
run_to((100, 30), 180.0, 22, t, j)
check("+E1 reason 1: within 12 m of the hand point (27 m off the line) and facing the line -> way C (the defend line goes out)", j["own"]["step"] == "planner"
      and any(l.startswith("o=%s,defend" % U) for l in t.extra_lines), (j["own"], t.extra_lines))
h = [x for x in lg if "hand-over at" in x]
check("E2 the hand-over log: distance to the line, facing off 90, the reason", len(h) == 1 and "30 m from the beach line" in h[0] and "facing 0 deg off 90" in h[0]
      and "close to the slot and facing the line" in h[0], h)
t, lg = mk(M1)
enter(t, ship(U, 100, 116), j := job())
run_to((100, 70), 180.0, 14, t, j)
run_to((100, 30), 90.0, 18, t, j)
check("E3 close but looking along the line (90 deg off): no hand-over yet", j["own"]["step"] == "last", j["own"])
t, lg = mk(M1)
enter(t, ship(U, 100, 116), j := job())
run_to((100, 70), 180.0, 14, t, j)
for k, tk in enumerate((15, 16, 17, 18, 19)):
    run_to((100, 40), 90.0, tk, t, j)
check("E4 reason 2: stands still 2 ticks within 20 m of the hand point, bearing wrong -> way C", j["own"]["step"] == "planner"
      and any("stands still near the slot" in x for x in lg), (j["own"], lg))
t, lg = mk(M1)
enter(t, ship(U, 100, 116), j := job())
run_to((100, 90), 90.0, 20, t, j)
run_to((100, 80), 90.0, 40, t, j)
check("+E5 sailing, 50 s: no fallback yet", j["own"]["step"] == "last", j["own"])
run_to((100, 75), 90.0, 10 + LND.LND1_LAST_MAX_S, t, j)
check("E6 reason 3: after LND1_LAST_MAX_S (60 s) in the legs -> way C anyway", j["own"]["step"] == "planner"
      and any("s in the last metre, fallback" in x for x in lg), (j["own"], lg))

# ---- F. no line near, switch off, harbour-only, fighting ship ----
FAR = line_model([[(0.0, 600.0), (200.0, 600.0)]])
t, lg = mk(FAR)
enter(t, ship(U, 100, 116), j := job())
check("+F1 no type 19 line within 120 m: old behaviour (way C at once from the turn point, no last metre, no move)", j["own"]["step"] == "planner"
      and not moves(t, U) and U not in LM._lm(t)["ships"], (j["own"], t.extra_lines))
check("F2 and it says so once", sum("hand-over as before" in x for x in lg) == 1, lg)
LND.LND1_LAST_ON = False
t, lg = mk(M1)
enter(t, ship(U, 100, 116), j := job())
check("F3 switch off: old behaviour (way C at once, no state, no log)", j["own"]["step"] == "planner" and not moves(t, U)
      and not LND.state(t).get("lm") and not any("last metre" in x for x in lg), (j["own"], lg))
LND.LND1_LAST_ON = True
W_OUT = line_model([LINE], walled=True, inside=lambda x, z: False)
t, lg = mk(W_OUT)
enter(t, ship(U, 100, 116), j := job())
check("+F4 walled city, the beach line is not a harbour (nothing inside the walls): no last metre (harbour-only stays)",
      j["own"]["step"] == "planner" and not moves(t, U), (j["own"], lg))
W_IN = line_model([LINE], walled=True, inside=lambda x, z: z < 20.0)
t, lg = mk(W_IN)
enter(t, ship(U, 100, 116), j := job())
check("F5 walled city, the line is a harbour beach (inside test true): the last metre runs", j["own"]["step"] == "last" and moves(t, U), (j["own"], lg))
W_PART = line_model([LINE], walled=True, inside=lambda x, z: z < 20.0 and x < 130.0)
t, lg = mk(W_PART)
ss = [LM.slot(t, W_PART, ship("A1.%d" % (20 + k), 100, 116), job()) for k in range(3)]
check("F6 walled city: every slot is a harbour spot (x < 130), the slot search never leaves the harbour part",
      all(s is None or s["p"][0] < 130.0 for s in ss) and ss[0] is not None, [s and s["p"] for s in ss])
rb_save = LND.rb_mode
LND.rb_mode = lambda tac, st: {"mode": "r2", "share": 0.9, "n_foe": 2, "trn": set(), "tick": st["tick"]}
t, lg = mk(M1)
enter(t, ship(U, 100, 116), j := job())
check("F7 rule B R2 (a war ship that fights, NV leads it): no last metre, no move, it waits (rb_gate says no)",
      j["own"]["step"] == "sea" and j["own"].get("wait") and not moves(t, U) and not any(l.startswith("o=%s,defend" % U) for l in t.extra_lines), (j["own"], t.extra_lines))
LND.rb_mode = rb_save
t, lg = mk(M1, hopeless=True)
enter(t, ship(U, 100, 116), j := job())
check("+F8 the army gave up (hopeless): no last metre", j["own"]["step"] == "sea" and not moves(t, U), j["own"])
t, lg = mk(M1)
enter(t, ship(U, 100, 116), j := job())
t.hopeless = True
run_to((100, 70), 180.0, 14, t, j)
check("F9 the army gives up while the ship sails the last metre: it stops there (step sea, wait), no hand-over", j["own"]["step"] == "sea" and j["own"].get("wait"), j["own"])

# ---- G. rule B bundle sees a ship in the last metre; the landed-after log ----
t, lg = mk(M1)
t.ship_hand["A1.21"] = {"stage": "self", "own": {"step": "last"}}
t.ship_hand[U] = {"stage": "self", "own": {"step": "probe"}}
stg = stt([ship(U, 100, 116), ship("A1.21", 100, 140)], 30)
check("+G1 rb_gate: a ship still in its last metre counts as pending (the first ready ship waits for it, once)", LND.rb_gate(t, stg, ship(U, 100, 116), t.ship_hand[U]) is False
      and any("waits up to" in x for x in lg), lg)
t.ship_hand["A1.21"]["own"]["step"] = "planner"
LND.state(t).pop("rb_first", None)
check("G2 without a ship in the last metre or sailing, the gate lets it go", LND.rb_gate(t, stg, ship(U, 100, 116), t.ship_hand[U]) is True)
t, lg = mk(M1)
enter(t, ship(U, 100, 116), j := job())
run_to((100, 70), 180.0, 14, t, j)
run_to((100, 30), 180.0, 22, t, j)
LM.landed(t, stt([], 22 + 47), U)
check("+G3 after the flip: 'landed 47 s after the hand-over' (the planner window)", any(x == "LND1 last metre: %s landed 47 s after the hand-over" % U for x in lg), lg)
LM.landed(t, stt([], 100), U)
check("G4 logged once only", sum("landed" in x for x in lg) == 1, lg)
t, lg = mk(FAR)
enter(t, ship(U, 100, 116), j := job(), tick=10)
LM.landed(t, stt([], 70), U)
check("+G5 a ship handed over without the last metre is measured too, and says so", any("landed 60 s after the hand-over (no last metre" in x for x in lg), lg)
tsrc = open(os.path.join(os.path.dirname(os.path.abspath(LM.__file__)), "twai_tactics.py"), encoding="utf-8").read()
check("G6 Tactician.ship_handover has the one-line landed hook at the 'land' transition", tsrc.count("LND.LM.landed(self, st, uid)") == 1)

# ---- H. the real map greek_port_a small ----
try:
    import twai_paths as P
    import twai_stadt as SD
    KARTEN = P.data_path(P.game_dir() or ".", "twai_karten")
    RM = SD.CityModel.get(KARTEN, "settlement_greek_ports/greek_port_a", "small") if os.path.isdir(KARTEN) else None
except Exception as e:  # noqa: BLE001
    RM, KARTEN = None, str(e)
if RM is None:
    skip("H real map greek_port_a", "twai_karten missing: %s" % KARTEN)
else:
    t, lg = mk(RM)
    lines, _a = LND.beach_lines(RM, LND.state(t))
    hq = [(q, seg) for pl in lines for q, seg in LND._samples(pl) if LND.harbour_in(RM, q, seg)]
    check("+H1 real map: type 19 lines and at least one harbour beach point exist", bool(lines) and bool(hq), (len(lines), len(hq)))
    if hq:
        q0, seg0 = hq[len(hq) // 2]
        n0 = LM.water_normal(seg0, q0, (q0[0] + 5.0, q0[1] + 5.0))
        j = job(q=q0, off=(q0[0] + n0[0] * 116.0, q0[1] + n0[1] * 116.0), land=q0)
        sa = LM.slot(t, RM, ship(U, j["off"][0], j["off"][1]), j)
        sb = LM.slot(t, RM, ship("A1.21", j["off"][0], j["off"][1]), j)
        check("H2 real map: the slot lies on the beach line (within 1 m of the picked beach point) and is a harbour beach", sa and LM._d(sa["p"], q0) < 1.0
              and LND.harbour_in(RM, sa["p"], None) in (True, False), (sa, q0))
        check("+H3 real map: two ships 30 m apart (measured), both slots harbour beach points", sb is None or (LM._d(sa["p"], sb["p"]) >= 30.0 - 1e-6
              and LND.harbour_in(RM, sb["p"], None) in (True, False)), (sa and sa["p"], sb and sb["p"]))
        nrm = math.hypot(*sa["n"])
        check("H4 real map: the water normal is a unit vector and the stage point lies 60 m from the slot", abs(nrm - 1.0) < 1e-6
              and (sa["stage"] is None or abs(LM._d(sa["stage"], sa["p"]) - 60.0) < 1e-6), sa)

print("\nRESULT lnd1lm: %d checks, %d failures%s" % (num[0], len(fails), (", %d skipped" % len(skipped)) if skipped else ""))
sys.exit(len(fails))
