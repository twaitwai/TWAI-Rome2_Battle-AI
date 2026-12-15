"""test_twai_lnd1.py - LND1: own ships in a village defence land on a safe beach near the own army (twai_landing.py).
Owner game test 07.12. battle D (roman_minor_port_b): the game AI landed A1.20 and A1.21 on the north beach right
behind his army, 400 m from our square, and both died at once. Scene: the real port map, our army round the square,
his army north between the north beach and the square, the two ships at their t=12 spots of that battle.
Start: python twai_dev\\tests\\test_twai_lnd1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_landing as LND  # noqa: E402
import twai_beachside as _BSD  # noqa: E402
_BSD.LND1_SIDE_ON = False   # pinned off (LND1 fix 14.12.): the scenes expect the old beach pick, which sails over the land side of a village beach line; test_twai_portdef_1412.py covers the new rule
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
LND.LND1_TURN_ON = False   # fix 09.12. (15): these checks pin the old 70/80 m water point; the turn point: test_twai_lnd1n.py
import twai_tactics as T  # noqa: E402
T.LND.LND1_OWN_ON = False   # pin LND1 fix 08.12. (3): this test measures the game AI hand-over (release / planner); the own landing is test_twai_lnd1f.py
import twai_landing as _L9  # noqa: E402
_L9.LND1_TIME_ON = _L9.LND1_SEA_SAFE_ON = False   # pin 09.12.: the old beach score (shortest walk, land reach only)
_L9.LND1_OFF_CITY_ON = False   # pin 09.12.: these checks measure the 70 m water point of 07.12. (owner 09.12.: now 80 m, see test_twai_lnd1e.py)
import twai_village as V  # noqa: E402
import twai_mapgate as _MG  # noqa: E402
_MG.VIL1_MAP_SHIPS_ON = False  # synthetic ship spots lie inside houses of the real map (inland of the real beach), not a real scene; the ship check is tested in test_twai_mapgate_1415.py

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_port_b") and x[1] == "minor_b"][0]
VM = V.load(PF.KARTEN, *MAP)
PZ = tuple(VM.plaza)
SHIP0 = {"A1.20": (486.0, 251.0), "A1.21": (476.0, 277.0)}   # battle D, t=12


def own_units():
    us = [PF.un("A1.%d" % (2 + i), "Rom_Hastati", PZ[0] - 40 + 20 * i, PZ[1] + 20, kind="inf") for i in range(5)]
    us.append(PF.un("A1.7", "3c_Aux_Archers", PZ[0], PZ[1] - 20, kind="ranged"))
    for u in us:
        u["general"] = False
    return us


def his_units(spots=None):
    spots = spots or [(20.0 + 25 * i, 120.0 + 15 * (i % 2)) for i in range(6)]   # north, between beach and square
    hs = [PF.un("E1.%d" % (i + 2), "Rom_Hastati", x, z, kind="inf") for i, (x, z) in enumerate(spots)]
    for e in hs:
        e["general"] = False
    return hs


def ship(uid, p):
    u = PF.un(uid, "3c_Aux_Archers", p[0], p[1], kind="ship")
    u["general"] = False
    return u


def tactician(battle=None):
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = PZ, (PZ[0], PZ[1] + 300.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "defend"}
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = battle or {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    V.state(t)["model"] = VM
    return t, lg


def roles(t, us):
    t.roles = {u["id"]: ("missile" if u["kind"] == "ranged" else "line1") for u in us if u["kind"] != "ship"}


def run(ticks, ships=None, his=None, on=True, battle=None, hook=None):
    """Steps the tactician; ships move by hook(t, k, units). Returns (t, logs, {tick: abil}, {tick: groups})."""
    LND.LND1_ON = on
    # pin (fix 08.12.): these checks measure the 07.12. hand-over 25 m off the water point; the 08.12. fix is
    # tested in test_twai_lnd1d.py
    LND.LND1_PASS_ON = False
    own = own_units()
    sh = [ship(k, p) for k, p in (ships or SHIP0).items()]
    hs = his if his is not None else his_units()
    units = own + sh + hs
    t, lg = tactician(battle)
    roles(t, own)
    ab, gs = {}, {}
    for k in range(1, ticks + 1):
        if hook:
            hook(t, k, units)
        st = PF.mkst(units, k)
        _plan, abil = t.step(st, {})
        ab[k] = list(abil or [])
        gs[k] = [dict(g) for g in t.last_groups or []]
    LND.LND1_ON = True
    LND.LND1_PASS_ON = True
    return t, lg, ab, gs


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


try:
    print("--- beach lines and the pick")
    s = {}
    b19, b36 = LND.beach_lines(VM, s)
    check("L1 the port map has its 5 beach lines (type 19) and 5 approaches (type 36)", len(b19) == 5 and len(b36) == 5,
          (len(b19), len(b36)))
    t0, _l = tactician()
    his = his_units()
    R = LND.reach(t0, his[0])
    check("L2 fix 07.12.: foot reach = 60 s at its run speed from the unit data (Rom_Hastati 3.2 m/s: 192 m)",
          abs(R - 60.0 * float(PF.DB.get("Rom_Hastati")["speed_run"])) < 0.1, R)
    gen = PF.un("E1.9", "Rom_General", 0, 0, kind="cav")
    check("L3 fix 07.12.: cavalry reach = 30 s at its own run speed (Rom_General 6.5 m/s: 195 m)",
          abs(LND.reach(t0, gen) - 30.0 * float(PF.DB.get("Rom_General")["speed_run"])) < 0.1, LND.reach(t0, gen))
    slow = PF.un("E1.8", "no_such_type", 0, 0, kind="inf")
    check("L3b fix 07.12.: no run speed in the unit data: walk x 2; never under 150 m",
          LND.reach(t0, slow) == max(150.0, 60.0 * 2.0 * LND.LND1_WALK_FALLBACK) and LND.reach(t0, slow) >= 150.0,
          LND.reach(t0, slow))
    st0 = PF.mkst(own_units() + [ship("A1.20", SHIP0["A1.20"])] + his, 12)
    r = LND.pick(t0, st0, VM, SHIP0["A1.20"], his, s)
    check("L4 battle D scene: the pick is safe and not the north beach behind his army (z > 200)",
          r is not None and r["safe"] and r["q"][1] < 200.0, r)
    north = LND.walk(VM, (62.0, 251.0), PZ)
    check("L5 the picked beach is a shorter walk to the square than the north beach where the game landed them",
          r is not None and north is not None and r["walk"] < north, (r and r["walk"], north))
    check("L6 the beach lies within the ship's reach (SIEGE_LAND_MAX_M)", r is not None and d(r["q"], SHIP0["A1.20"])
          <= T.SIEGE_LAND_MAX_M)
    his2 = his + [PF.un("E1.20", "Rom_Hastati", r["q"][0] + 20, r["q"][1], kind="inf")]
    r2 = LND.pick(t0, st0, VM, SHIP0["A1.20"], his2, s)
    check("L7 one of his units next to that beach: another safe beach, beyond the reach of every unit of his",
          r2 is not None and r2["safe"] and d(r2["q"], r["q"]) > 30.0 and r2["margin"] >= 0.0, r2)
    allh = his + [PF.un("E1.%d" % (40 + i), "Rom_Hastati", x, z, kind="inf")
                  for i, (x, z) in enumerate([(400, -180), (420, -60), (300, 110), (-60, -400), (60, -360)])]
    r3 = LND.pick(t0, st0, VM, SHIP0["A1.20"], allh, s)
    check("L7b fix 07.12.: no safe beach: the point with the largest margin is taken (not safe, logged as such)",
          r3 is not None and not r3["safe"] and r3["margin"] < 0.0, r3)
    check("L8 a point 300 m from every street node is not reachable on foot (walk None)",
          LND.walk(VM, (900.0, 900.0), PZ) is None)

    print("--- full Tactician.step, battle D scene")

    def sail(t, k, units):
        """Ships stand still for 3 ticks, then appear at their water point, then land (kind flip) at tick 30."""
        for u in units:
            j = t.ship_hand.get(u["id"]) if u["id"] in SHIP0 else None
            if j is None:
                continue
            if k == 6:
                u["x"], u["z"] = j["off"]
            if k == 30 and u["id"] == "A1.20":
                u["x"], u["z"] = j["land"]
                u["kind"] = "ranged"
    t, lg, ab, gs = run(40, hook=sail)
    picks = [x for x in lg if x.startswith("LND1: ship ")]
    check("S1 one 'LND1:' pick line per ship", len([x for x in picks if " lands at the beach " in x]) == 2, picks)
    j = t.ship_hand.get("A1.20") or {}
    check("S2 the pick is a Z13z11b job (beach, water and land point)", all(k in j for k in ("q", "off", "land")), j)
    mv = [(k, l) for k in sorted(ab) for l in ab[k] if l.startswith("o=A1.20,move,")]
    check("S3 the water point move goes out once while the ship sails (not every tick)",
          len([x for x in mv if x[0] < 6]) == 1, mv[:4])
    check("S4 the move goes to the water point off the picked beach", bool(mv) and "%.1f,%.1f" % j["off"] in mv[0][1],
          (mv[:1], j.get("off")))
    # LND1-OLD 09.12.: old planner fallback removed (owner)
    join = [(k, g) for k in sorted(gs) for g in gs[k] if "A1.20" in (g.get("units") or [])]
    first = next((g for k, g in join if k >= 30), None)
    check("S6 after the kind flip the landed troops run to the army (Z13z11d join group)",
          first is not None and first["name"] == "Join A1.20" and first.get("run"), first)
    check("S7 the join group is the unit's only group (REAR1 and VIL1 do not take it)",
          all(len([g for g in gs[k] if "A1.20" in (g.get("units") or [])]) <= 1 for k in gs))
    check("S8 no ship line for a ship after its troops landed except the join (no move line to the beach after t30)",
          not [x for x in mv if x[0] > 30])
    check("S9 no 'LND1 error' line", not [x for x in lg if x.startswith("LND1 error")])

    def late(t, k, units):
        sail(t, k, units)
        if k == 34:
            u = PF.un("A1.40", "Rom_Hastati", 60.0, 230.0, kind="inf")   # a reinforcement behind his army
            u["general"] = False
            units.append(u)
    t, lg, ab, gs = run(40, hook=late)
    late_g = [g["name"] for k in gs for g in gs[k] if "A1.40" in (g.get("units") or [])]
    check("S10 a late own land unit after a ship hand-over gets no ship join run (LATE1 / REAR1 keep it)",
          "Join A1.40" not in late_g and not [x for x in lg if "A1.40" in x and x.startswith("Siege:")], late_g[:3])

    print("--- re-pick while sailing")

    def walk_in(t, k, units):
        j = t.ship_hand.get("A1.20")
        if k == 3 and j:
            q = j["q"]
            units.append(PF.un("E1.30", "Rom_Hastati", q[0] + 15, q[1] + 5, kind="inf"))
            units[-1]["general"] = False
    t, lg, ab, gs = run(3 + LND.LND1_RECHECK_S + 3, hook=walk_in)
    turn = [x for x in lg if x.startswith("LND1: ship A1.20 turns to the beach")]
    check("R1 his foot walks onto the chosen beach: the sailing ship turns to another safe beach", len(turn) == 1, turn)
    mv = [k for k in sorted(ab) for l in ab[k] if l.startswith("o=A1.20,move,")]
    check("R2 the turn sends one new water point move", len(mv) == 2, mv)

    print("--- fix 07.12. (2): beach check at the hand-over (ship stops 25 m from its water point, as in the game)")

    def arrive(t, k, units, extra=None, seen=None):
        """A1.20 appears 25 m seaward of its water point at tick 6 (inside Z13z11b's 30 m, outside LND1's 15 m)."""
        j = t.ship_hand.get("A1.20")
        if seen is not None:
            seen[k] = (j or {}).get("stage")
        if extra:
            extra(t, k, units, j)
        for u in units:
            if u["id"] == "A1.20" and j and k == 6:
                ox, oz = j["off"]
                n = d(j["off"], j["q"]) or 1.0
                u["x"], u["z"] = ox + (ox - j["q"][0]) / n * 25.0, oz + (oz - j["q"][1]) / n * 25.0
    t, lg, ab, gs = run(8, hook=arrive)
    a20 = [x for x in lg if "A1.20" in x]
    check("H1 no enemy near: LND1 checks the beach and hands the ship to the game AI at the water point (release, LND1-OLD 09.12.)",
          len([x for x in a20 if "hand-over check" in x and "is safe" in x]) == 1
          and len([x for x in a20 if "handed to the game AI" in x]) == 1, a20[-3:])
    check("H2 no own beach run (Z13z11b's 30 m self landing does not take the LND1 ship first)",
          not [x for x in a20 if "TWAI sails it itself" in x], a20[-3:])

    def walk_late(t, k, units, j):
        if k == 5 and j:   # his foot next to the beach after the last 10 s re-check, repick limit used up
            units.append(PF.un("E1.31", "Rom_Hastati", j["q"][0] + 15, j["q"][1] + 5, kind="inf"))
            units[-1]["general"] = False
            LND.state(t)["pick"]["A1.20"]["n"] = LND.LND1_REPICK_MAX
    seen = {}
    t, lg, ab, gs = run(7, hook=lambda t, k, u: arrive(t, k, u, walk_late, seen))
    a20 = [x for x in lg if "A1.20" in x]
    turn = [x for x in a20 if "hand-over check" in x and "turns to the safe beach" in x]
    check("H3 his foot next to the beach at the hand-over: the ship turns to another safe beach (repick limit used up)",
          len(turn) == 1, a20[-3:])
    check("H4 no hand-over to the game AI at the unsafe beach", not [x for x in a20 if "handed to the game AI" in x]
          and (t.ship_hand.get("A1.20") or {}).get("stage") == "sail", a20[-2:])
    mv = [k for k in sorted(ab) for l in ab[k] if l.startswith("o=A1.20,move,")]
    check("H5 the turn sends a new water point move in the same tick", 6 in mv, mv)

    def nowhere(t, k, units, j):
        if k == 5:
            LND.LND1_MIN_M = 5000.0   # no beach is safe any more
    seen = {}
    try:
        t, lg, ab, gs = run(6 + LND.LND1_FINAL_MAX_S + 2, hook=lambda t, k, u: arrive(t, k, u, nowhere, seen))
    finally:
        LND.LND1_MIN_M = 150.0
    a20 = [x for x in lg if "A1.20" in x]
    check("H6 no safe beach at the hand-over: the ship waits at its water point (logged)",
          len([x for x in a20 if "no other safe beach: waits at its water point" in x]) == 1 and seen.get(7) == "wait",
          a20[-3:])
    check("H7 while it waits Z13z11b gives it no order and no hand-over",
          all(seen.get(k) == "wait" for k in range(7, 6 + LND.LND1_FINAL_MAX_S))
          and not [k for k in ab if 6 < k < 6 + LND.LND1_FINAL_MAX_S for l in ab[k] if l.startswith("o=A1.20")],
          [(k, seen.get(k)) for k in (7, 30, 65)])
    waits = [x for x in a20 if "waits at its water point (" in x]
    check("H8 it re-checks every 5 s while it waits", len(waits) == LND.LND1_FINAL_MAX_S // LND.LND1_FINAL_WAIT_S - 1,
          len(waits))
    check("H9 after 60 s it hands over at the largest margin (logged)",
          len([x for x in a20 if "hands over at the largest margin" in x]) == 1
          and seen.get(6 + LND.LND1_FINAL_MAX_S + 1) == "game", [x for x in a20 if "largest" in x][:1])

    def clears(t, k, units, j):
        if k == 5:
            LND.LND1_MIN_M = 5000.0
        if k == 18:
            LND.LND1_MIN_M = 150.0   # his reach shrinks again: the beach is safe at the next 5 s check
    seen = {}
    try:
        t, lg, ab, gs = run(24, hook=lambda t, k, u: arrive(t, k, u, clears, seen))
    finally:
        LND.LND1_MIN_M = 150.0
    a20 = [x for x in lg if "A1.20" in x]
    check("H10 the beach is safe again while it waits: hand-over at the next 5 s check",
          seen.get(21) == "wait" and seen.get(22) == "game"
          and len([x for x in a20 if "is safe after 15 s waiting" in x]) == 1, [(k, seen.get(k)) for k in (20, 21, 22)])

    print("--- LND1c: the game AI takes a handed-over ship away from the beach")

    def drive(step, back_to_off=True, land_at=None):
        def h(t, k, units, j):
            if not j:
                return
            for u in units:
                if u["id"] != "A1.20" or u["kind"] != "ship":
                    continue
                if k > 6 and j.get("stage") == "game":
                    n = d((u["x"], u["z"]), j["q"]) or 1.0
                    u["x"] += (u["x"] - j["q"][0]) / n * step   # step > 0: away from the beach, < 0: towards it
                    u["z"] += (u["z"] - j["q"][1]) / n * step
                elif k > 6 and j.get("stage") == "sail" and back_to_off:
                    u["x"], u["z"] = j["off"]
                if land_at and k == land_at:
                    u["x"], u["z"] = j["land"]
                    u["kind"] = "ranged"
        return h
    seen = {}
    t, lg, ab, gs = run(60, hook=lambda t, k, u: arrive(t, k, u, drive(30.0), seen))
    a20 = [x for x in lg if "A1.20" in x]
    backs = [x for x in a20 if "TWAI takes it back" in x]
    check("C1 the game AI drives the ship away (over LND1_AWAY_M from the beach): TWAI takes it back, at most twice",
          len(backs) == LND.LND1_BACK_MAX and "(1 of 2)" in backs[0] and "(2 of 2)" in backs[1], backs)
    check("C2 each take-back: back to the water point, beach checked again, handed over again (3 hand-overs)",
          len([x for x in a20 if "handed to the game AI" in x]) == 1 + LND.LND1_BACK_MAX
          and len([x for x in a20 if "hand-over check" in x and "is safe" in x]) == 1 + LND.LND1_BACK_MAX, a20[-4:])
    mv = [k for k in sorted(ab) for l in ab[k] if l.startswith("o=A1.20,move,")]
    check("C3 a take-back sends a new water point move", len(mv) >= 1 + LND.LND1_BACK_MAX, mv)
    check("C4 after the second take-back TWAI leaves it to the game AI (logged once, no third take-back)",
          len([x for x in a20 if "leaves it to the game AI" in x]) == 1 and seen.get(60) == "game", a20[-2:])

    def drive_unsafe(t, k, units, j):
        drive(30.0)(t, k, units, j)
        if k == 9:
            LND.LND1_MIN_M = 5000.0   # no beach is safe at the take-back
    seen = {}
    try:
        t, lg, ab, gs = run(16, hook=lambda t, k, u: arrive(t, k, u, drive_unsafe, seen))
    finally:
        LND.LND1_MIN_M = 150.0
    a20 = [x for x in lg if "A1.20" in x]
    check("C5 the beach is no longer safe at the take-back: final() lets the ship wait at its water point",
          len([x for x in a20 if "TWAI takes it back" in x]) == 1 and "wait" in seen.values()
          and len([x for x in a20 if "handed to the game AI" in x]) == 1, a20[-3:])

    seen = {}
    t, lg, ab, gs = run(26, hook=lambda t, k, u: arrive(t, k, u, drive(2.0, back_to_off=False), seen))
    a20 = [x for x in lg if "A1.20" in x]
    check("C6 slow drift away (no approach for LND1_AWAY_S, LND1_AWAY_GROW_M farther): taken back as well",
          len([x for x in a20 if "TWAI takes it back" in x and "no approach" in x]) == 1, a20[-2:])

    seen = {}
    t, lg, ab, gs = run(26, hook=lambda t, k, u: arrive(t, k, u, drive(-4.0, land_at=20), seen))
    a20 = [x for x in lg if "A1.20" in x]
    mv = [k for k in sorted(ab) for l in ab[k] if l.startswith("o=A1.20,move,") and 6 < k < 20]
    check("C7 a ship the game AI brings to its beach and lands is never touched (no take-back, no TWAI move)",
          not [x for x in a20 if "takes it back" in x or "leaves it" in x] and not mv
          and [x for x in a20 if "troops of A1.20 are unloaded" in x], a20[-2:])

    print("--- switch off, other battles")
    t, lg, ab, gs = run(8, on=False)
    check("O1 switch off: no 'LND1:' line, no ship job, no ship line (today's behaviour)",
          not [x for x in lg if x.startswith("LND1")] and not t.ship_hand
          and not [l for k in ab for l in ab[k] if l.startswith("o=A1.2")], [x for x in lg if "LND1" in x][:2])
    t, lg, ab, gs = run(5, battle={"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"})
    check("O2 village attack (owner rule city.2, not built): LND1 does nothing", not t.ship_hand
          and not [x for x in lg if x.startswith("LND1")])
    t, lg, ab, gs = run(5, battle={"kind": "field", "ai": "defender", "battle_type": "land_normal"})
    check("O3 field battle: LND1 does nothing", not t.ship_hand and not [x for x in lg if x.startswith("LND1")])
    src = open(T.__file__, encoding="utf-8").read()
    check("O4 the hook sits in the field path after both siege returns (walled sieges keep Z13z11b alone)",
          src.index("return self.siege_finish(") < src.index("LND.groups(self, st, foes, used)")
          < src.index("RA.groups(self, st, foes, used)"))
except Exception as ex:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    fails.append("exception %s" % ex)

# owner 07.12.: the water point lies 70 m off the coast, there the game AI takes over (no own 15 s beach run)
_q, _off, _land = LND.target((0.0, 200.0), (0.0, 0.0), ((-50.0, 0.0), (50.0, 0.0)), [])
check("water point 70 m off the coast on the ship's side", abs(math.hypot(_off[0], _off[1]) - LND.LND1_OFF_M) < 0.1
      and _off[1] > 0 and LND.LND1_OFF_M == 70.0, _off)

print("RESULT %d checks failed: %s" % (len(fails), ", ".join(fails) if fails else "OK"))
sys.exit(len(fails))
