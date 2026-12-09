"""test_twai_lnd1d.py - LND1 fix 08.12. (twai_landing.LND1_PASS_ON): the ship hand-over in a village defence.
Owner game test 20261208_005524: LND1 handed A1.20 and A1.21 to the game AI planner 82 to 94 m off the beach, the
planner never moved them (no planner probe in the Lua log: the defend line was dropped, because ship_handover clears
line_pass after LND1's final() had put the line there), A1.21 stood for minutes, A1.20 landed only after 5 min.
Scene: the port map of test_twai_lnd1 (roman_minor_port_b), our army round the square, his army north.
Start: python twai_dev\\tests\\test_twai_lnd1d.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_landing as LND  # noqa: E402
LND.LND1_TURN_ON = False   # fix 09.12. (15): these checks pin the old 70/80 m water point; the turn point: test_twai_lnd1n.py
import twai_tactics as T  # noqa: E402
import twai_landing as _L9  # noqa: E402
_L9.LND1_TIME_ON = _L9.LND1_SEA_SAFE_ON = False   # pin 09.12.: the old beach score (shortest walk, land reach only)
_L9.LND1_OFF_CITY_ON = False   # pin 09.12.: these checks measure the 70 m water point of 07.12. (owner 09.12.: now 80 m, see test_twai_lnd1e.py)
import twai_village as V  # noqa: E402

fails = []
LND.LND1_PLANNER_ON = True   # the 08.12. checks below are about the planner defend line; the 09.12. section turns it off
LND.LND1_OWN_ON = False   # pin LND1 fix 08.12. (3): this test measures the game AI hand-over (release / planner); the own landing is test_twai_lnd1f.py

def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_port_b") and x[1] == "minor_b"][0]
VM = V.load(PF.KARTEN, *MAP)
PZ = tuple(VM.plaza)
SHIP0 = (486.0, 251.0)   # A1.20 at t=12 of battle D (owner game test 07.12.)


def un(uid, typ, x, z, kind):
    u = PF.un(uid, typ, x, z, kind=kind)
    u["general"] = False
    return u


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def seaward(j, m):
    """The spot m metres beyond the water point, away from the beach point."""
    ox, oz = j["off"]
    n = d(j["off"], j["q"]) or 1.0
    return ox + (ox - j["q"][0]) / n * m, oz + (oz - j["q"][1]) / n * m


def run(ticks, hook, on=True):
    """Full Tactician.step; hook(t, k, ship unit, job) moves the ship. Returns (t, logs, {tick: lines}, {tick: pass})."""
    LND.LND1_PASS_ON = on
    own = [un("A1.%d" % (2 + i), "Rom_Hastati", PZ[0] - 40 + 20 * i, PZ[1] + 20, "inf") for i in range(5)]
    sh = un("A1.20", "3c_Aux_Archers", SHIP0[0], SHIP0[1], "ship")
    his = [un("E1.%d" % (i + 2), "Rom_Hastati", 20.0 + 25 * i, 120.0 + 15 * (i % 2), "inf") for i in range(6)]
    units = own + [sh] + his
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
    ab, lp = {}, {}
    for k in range(1, ticks + 1):
        hook(t, k, sh, t.ship_hand.get("A1.20"))
        st = PF.mkst(units, k)
        _plan, abil = t.step(st, {})
        ab[k] = [x for x in (abil or []) if x.startswith("o=A1.20,")]
        lp[k] = set(t.line_pass)
    LND.LND1_PASS_ON = True
    return t, lg, ab, lp


def at_tick(k0, m, then=None):
    """The ship appears m metres seaward of its water point at tick k0; then(t, k, u, j) for later ticks."""
    def h(t, k, u, j):
        if j and k == k0:
            u["x"], u["z"] = seaward(j, m)
        if then and j and k > k0:
            then(t, k, u, j)
    return h


def handed(lg):
    return [x for x in lg if "A1.20" in x and "handed to the game AI planner" in x]


def defend_ticks(ab, lp):
    """Ticks with a defend line for A1.20 that the commander lets through (it is in line_pass)."""
    return [k for k in sorted(ab) for x in ab[k] if ",defend," in x and x in lp[k]]


try:
    print("--- the hand-over line reaches the game (cause of 20261208_005524)")

    def to_off(k1):
        def th(t, k, u, j):
            if k == k1:
                u["x"], u["z"] = seaward(j, 3.0)
        return th
    t, lg, ab, lp = run(12, at_tick(6, 25.0, to_off(9)))
    dt = defend_ticks(ab, lp)
    check("P1 the planner defend line is in line_pass after the whole step (the commander lets it through)",
          len(dt) == 1, (dt, ab))
    check("P2 one hand-over, logged", len(handed(lg)) == 1, handed(lg))
    t0, lg0, ab0, lp0 = run(12, at_tick(6, 25.0), on=False)
    dl0 = [k for k in sorted(ab0) for x in ab0[k] if ",defend," in x]
    check("P3 switch off (07.12. code): the defend line is sent but missing from line_pass (dropped by the commander)",
          len(dl0) == 1 and not defend_ticks(ab0, lp0), (dl0, defend_ticks(ab0, lp0)))
    check("P4 switch off: hand-over 95 m from the beach point (Z13z11b's 30 m arrival, as in the game test)",
          len(handed(lg0)) == 1 and "is 95 m off the coast" in handed(lg0)[0], handed(lg0))

    print("--- hand-over at 70 m off the coast")
    seen = {}

    def watch_stage(t, k, u, j):
        seen[k] = j.get("stage")
        if k == 9:
            u["x"], u["z"] = seaward(j, 3.0)
    t, lg, ab, lp = run(12, at_tick(6, 25.0, watch_stage))
    check("N1 25 m seaward of the water point (95 m off): stage near, no hand-over yet",
          seen.get(7) == "near" and seen.get(8) == "near", seen)
    check("N2 near: Z13z11b gives no own beach run and no hand-over",
          not [x for x in lg if "TWAI sails it itself" in x] and not [k for k in (7, 8) for x in ab[k] if "defend" in x])
    h = handed(lg)
    check("N3 at the water point: hand-over within 75 m of the beach point",
          len(h) == 1 and "is 73 m off the coast" in h[0], h)
    check("N4 the beach is checked once at the hand-over (LND1b final)",
          len([x for x in lg if "A1.20 hand-over check" in x and "is safe" in x]) == 1)
    t, lg, ab, lp = run(30, at_tick(6, 25.0))
    h = handed(lg)
    check("N5 the ship stops 95 m off: hand-over after LND1_NEAR_MAX_S (20 s), not before",
          len(h) == 1 and t.ship_hand["A1.20"]["t"] >= 6 + LND.LND1_NEAR_MAX_S, (h, t.ship_hand["A1.20"].get("t")))
    check("N6 that late hand-over line passes as well", len(defend_ticks(ab, lp)) == 1)

    def land_now(t, k, u, j):
        if k == 8:
            u["kind"] = "inf"
    t, lg, ab, lp = run(10, at_tick(6, 25.0, land_now))
    check("N7 troops landed during near: Z13z11b sees the land unit and runs it to the army",
          [x for x in lg if "troops of A1.20 are unloaded" in x] and t.ship_hand["A1.20"]["stage"] == "done",
          t.ship_hand["A1.20"])

    print("--- the planner is checked every 20 s")
    t, lg, ab, lp = run(55, at_tick(6, 3.0))
    rs = [x for x in lg if "A1.20" in x and "sent again" in x]
    rl = [x for x in lg if "A1.20" in x and "released to the plain game AI" in x and x.startswith("LND1:")]
    check("Q1 the planner does not move the ship for 20 s: the defend line is sent again, logged", len(rs) == 1, rs)
    check("Q2 that resend passes the commander", len(defend_ticks(ab, lp)) == 2, defend_ticks(ab, lp))
    check("Q3 still no move 20 s later: released to the plain game AI (LND1 line, release passes)",
          len(rl) == 1 and [k for k in ab for x in ab[k] if x == "o=A1.20,release" and x in lp[k]], rl)
    check("Q4 Z13z11b's own 60 s check does not fire twice (no Siege release line)",
          not [x for x in lg if x.startswith("Siege: ship A1.20 did not move")])
    check("Q5 the release comes 40 s after the hand-over, not 60 s",
          [k for k in ab for x in ab[k] if x == "o=A1.20,release"] and
          min(k for k in ab for x in ab[k] if x == "o=A1.20,release") <= 7 + 2 * LND.LND1_PLAN_CHECK_S + 1)

    def drift(t, k, u, j):
        if 7 < k <= 10:    # the A1.21 case: 18 m toward the beach in the first 3 s, then it stands
            n = d((u["x"], u["z"]), j["q"]) or 1.0
            u["x"], u["z"] = u["x"] + (j["q"][0] - u["x"]) / n * 6.0, u["z"] + (j["q"][1] - u["z"]) / n * 6.0
    t, lg, ab, lp = run(50, at_tick(6, 3.0, drift))
    check("Q6 drift 18 m, then still (A1.21 in the game test): resend after the next 20 s window",
          len([x for x in lg if "A1.20" in x and "sent again" in x]) == 1)

    def sails(t, k, u, j):
        if k > 7:
            u["x"], u["z"] = u["x"] - 1.0, u["z"]
    t, lg, ab, lp = run(55, at_tick(6, 3.0, sails))
    check("Q7 the planner moves it 1 m/s: no resend, no release",
          not [x for x in lg if "A1.20" in x and ("sent again" in x or "released" in x)])
    t, lg, ab, lp = run(70, at_tick(6, 3.0), on=False)
    check("Q8 switch off: no LND1 planner check, Z13z11b's 60 s release as before",
          not [x for x in lg if "sent again" in x]
          and [x for x in lg if x.startswith("Siege: ship A1.20 did not move")])
    src = open(LND.__file__, encoding="utf-8").read()
    check("S1 switch LND1_PASS_ON default on", LND.LND1_PASS_ON is True and "LND1_PASS_ON = True" in src)
    print("--- fix 09.12.: no planner for ships (the Lua planner takes the whole army)")
    LND.LND1_PLANNER_ON = False
    t, lg, ab, lp = run(15, at_tick(6, 3.0))
    rl = [k for k in ab for x in ab[k] if x == "o=A1.20,release"]
    check("R1 switch off: the hand-over sends o=A1.20,release, no defend line at all",
          len(rl) >= 1 and not [x for k in ab for x in ab[k] if ",defend," in x], (rl, ab))
    check("R2 the release line passes the commander", all("o=A1.20,release" in lp[k] for k in rl), rl)
    check("R3 the job says release (no planner)", t.ship_hand["A1.20"]["how"] == "release", t.ship_hand["A1.20"])
    check("R4 the tactician asks the executor to resend all land orders next tick",
          t.resend_at is not None and t.resend_at > 6, t.resend_at)
    t, lg, ab, lp = run(60, at_tick(6, 3.0))
    rt = [x for x in lg if x.startswith("LND1:") and "after the release" in x]
    rr = sorted(k for k in ab for x in ab[k] if x == "o=A1.20,release")
    check("R5 a released ship that stands 20 s is sailed to its water point once more and released again, at most once",
          len(rt) == 1 and len(rr) == 2, (rt, rr))
    check("R6 no defend resend in the log with the switch off", not [x for x in lg if "sent again" in x])
    LND.LND1_PLANNER_ON = True
    check("R7 switch on: the old defend line again", len(defend_ticks(*run(10, at_tick(6, 3.0))[2:])) >= 1)
    check("R8 switch LND1_PLANNER_ON default off", "\nLND1_PLANNER_ON = False" in src)
except Exception as ex:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    fails.append("exception %s" % ex)

print("RESULT %d checks failed: %s" % (len(fails), ", ".join(fails) if fails else "OK"))
sys.exit(len(fails))
