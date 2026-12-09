"""test_twai_lnd1f.py - LND1 fix 08.12. (3) and (4) (twai_landing.LND1_OWN_ON): TWAI lands its ships itself, never a
release. Owner game test 20261208_154932: each o=ID,release of a ship pulled the general and every scripted land unit to
one west point. Now the ship stays under TWAI's controller: at the water point the bridge's landing probe
o=ID,land,<beach point on the landing hint line>,<land point> (fix (4); the ability dismount was refused by the game in
20261208_164130), no landing in LND1_PROBE_S from that order: back to the water point, the ship stays at sea under TWAI.
Scenes: village roman_minor_port_b (as test_twai_lnd1d) and city greek_port_a (as test_twai_z13z11e).
Start: python twai_dev\\tests\\test_twai_lnd1f.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_landing as LND  # noqa: E402
import twai_tactics as T  # noqa: E402
LND.LND1_ROUTE_ON = False   # pin LND1 fix 08.12. (12): the ship scenes are straight-line ones; the sea routes are test_twai_lnd1l.py
import twai_village as V  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_port_b") and x[1] == "minor_b"][0]
VM = V.load(PF.KARTEN, *MAP)
PZ = tuple(VM.plaza)
SHIP0 = (486.0, 251.0)   # A1.20 at t=12 of battle D (owner game test 07.12.)


def vun(uid, typ, x, z, kind):
    u = PF.un(uid, typ, x, z, kind=kind)
    u["general"] = False
    return u


def vrun(ticks, hook, on=True):
    """Village defence, full Tactician.step. hook(t, k, ship, job) moves the ship. Returns (t, logs, {tick: lines of
    A1.20}, {tick: groups with A1.20})."""
    LND.LND1_OWN_ON = on
    LND.LND1_OWN_PLANNER_ON = False   # fix 08.12. (5) pinned off: V5 to V9 measure the stay at sea (test_twai_lnd1g)
    LND.LND1_PROBE_PLANNER_ON = False   # fix 08.12. (9) pinned off: way C is test_twai_lnd1j's
    own = [vun("A1.%d" % (2 + i), "Rom_Hastati", PZ[0] - 40 + 20 * i, PZ[1] + 20, "inf") for i in range(5)]
    sh = vun("A1.20", "3c_Aux_Archers", SHIP0[0], SHIP0[1], "ship")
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
    ab, gr = {}, {}
    try:
        for k in range(1, ticks + 1):
            hook(t, k, sh, t.ship_hand.get("A1.20"))
            plan, abil = t.step(PF.mkst(own + [sh] + his, k), {})
            ab[k] = [x for x in (abil or []) if x.startswith("o=A1.20,")]
            gr[k] = [g["name"] for g in (plan or {}).get("groups") or [] if "A1.20" in (g.get("units") or [])]
    finally:
        LND.LND1_OWN_ON = True
        LND.LND1_OWN_PLANNER_ON = False
        LND.LND1_PROBE_PLANNER_ON = True
    return t, lg, ab, gr


def at_off(k0, then=None):
    """The ship stands at its water point from tick k0; then(t, k, u, j) for later ticks."""
    def h(t, k, u, j):
        if j and k == k0:
            u["x"], u["z"] = j["off"]
        if then and j and k > k0:
            then(t, k, u, j)
    return h


def every(ab, word):
    return [(k, x) for k in sorted(ab) for x in ab[k] if word in x]


def on_line(p, pl):
    """Distance of point p to the polyline pl."""
    best = 1e9
    for a, b in zip(pl, pl[1:]):
        L2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
        s = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L2))
        best = min(best, d(p, (a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s)))
    return best


try:
    print("--- village defence, switch on: no release, the landing probe")
    t, lg, ab, gr = vrun(200, at_off(3))
    j = t.ship_hand["A1.20"]
    ln = every(ab, ",land,")
    k0 = ln[0][0] if ln else None
    check("V1 no o=A1.20,release in 200 ticks", not every(ab, ",release"), every(ab, ",release"))
    f0 = ln[0][1].split(",") if ln else []
    check("V2 the land probe line is sent once at the water point (beach point, land point), no ability line",
          len(ln) == 1 and len(f0) == 6 and d((float(f0[2]), float(f0[3])), j["q"]) < 0.1
          and d((float(f0[4]), float(f0[5])), j["land"]) < 0.1 and not every(ab, ",ability,"), (ln, every(ab, ",ability,")))
    check("V3 the ship is never hands_off, stage self", "A1.20" not in t.hands_off and j["stage"] == "self",
          (j["stage"], t.hands_off))
    q19 = LND.beach_lines(VM)[0]
    check("V4 the probe's beach point lies on a landing hint line (type 19) of the map",
          q19 and min(on_line(j["q"], pl) for pl in q19) < 0.5, (j["q"], len(q19)))
    mv = [(k, x) for k, x in every(ab, ",move,") if k0 is not None and k > k0]
    f2 = mv[0][1].split(",") if mv else []
    check("V5 no landing in LND1_PROBE_S from the land order (own clock): one move back to the water point, step sea",
          len(f2) == 7 and d((float(f2[2]), float(f2[3])), j["off"]) < 1.0 and j["own"]["step"] == "sea"
          and mv[0][0] - k0 == LND.LND1_PROBE_S, (mv, k0, j.get("own")))
    check("V6 no loop: exactly one own move after the land line, nothing else for the ship", len(mv) == 1
          and not [x for k in ab for x in ab[k] if k0 is not None and k > k0 and ",move," not in x], mv)
    check("V7 log LND1s: landing probe, stays at sea", any("LND1s:" in x and "landing probe at" in x for x in lg)
          and any("LND1s:" in x and "stays at sea" in x for x in lg), [x for x in lg if "LND1s" in x])
    check("V8 the ship is in no executor group", not [k for k in gr if gr[k]], {k: v for k, v in gr.items() if v})
    check("V9 no hand-over or take-back log", not [x for x in lg if "handed to the game AI" in x or "takes it back" in x])

    def land_now(t, k, u, j):
        if j.get("own") and k == j["own"]["t0"] + 5:
            u["kind"] = "inf"
    t, lg, ab, gr = vrun(30, at_off(3, land_now))
    check("V10 the kind flips during the probe: troops unloaded, stage done, they run to the army",
          t.ship_hand["A1.20"]["stage"] == "done" and any("troops of A1.20 are unloaded" in x for x in lg)
          and any(n == "Join A1.20" for k in gr for n in gr[k]), (t.ship_hand["A1.20"], [g for g in gr.values() if g][:2]))

    def sail_on(t, k, u, j):
        if j.get("own") and k > j["own"]["t0"]:
            u["x"] += 1.0   # the probe moves it in
            if k == j["own"]["t0"] + 2:
                j["own"]["t0"] -= 1000   # an old start must not shorten the probe's wait (fix 08.12. (4))
    t, lg, ab, gr = vrun(3 + 1 + LND.LND1_PROBE_S - 2, at_off(3, sail_on))
    k1 = every(ab, ",land,")[0][0] if every(ab, ",land,") else 0
    check("V11 during the probe TWAI sends the ship nothing, even with an old start time, stage self",
          not [x for k in ab for x in ab[k] if k > k1] and t.ship_hand["A1.20"]["own"]["step"] == "probe",
          ([x for k in ab for x in ab[k] if k > k1][:3], t.ship_hand["A1.20"].get("own")))
    lua = open(os.path.join(os.path.dirname(LND.__file__), "twai_battle4f.lua"), encoding="utf-8").read()
    mw = re.search(r"local lnd2 = \{on = \{\}, a_s = (\d+), wp_n = (\d+), wp_r = \d+, wp_s = (\d+), inland = \d+, "
                   r"idle_s = (\d+), after_s = (\d+), b2_s = (\d+),\s*max_s = (\d+),", lua)
    gv = [int(x) for x in mw.groups()] if mw else []
    check("V12 Python waits longer than the Lua probe: lnd2.max_s = LND1_PROBE_MAX_S = wp_n x wp_s + idle_s "
          "+ after_s plus at most 10 s slack (fix (12) 09.12.: way B2 off, it crashed the game)",
          len(gv) == 7 and gv[6] == LND.LND1_PROBE_MAX_S
          and 0 <= gv[6] - (gv[1] * gv[2] + gv[3] + gv[4]) <= 10
          and LND.LND1_PROBE_S > LND.LND1_PROBE_MAX_S, gv)
    check("L1 bridge: land order, cap kind shipland, hold-back, LND2probe log, version note",
          'elseif cmd == "land" then' in lua and '"drop", "shipland"}' in lua and "return lnd2.hold(id, cmd)" in lua
          and "pcall(lnd2.tick)" in lua and "LND2probe: %s ship -> %s" in lua and "planner + LND2probe" in lua
          and 'change_behaviour_active("dismount", true)' in lua and "p.uc:goto_location(zvec(tx, tz), true)" in lua)
    lc = os.path.join(os.path.dirname(_twaipath.TESTS), "tools", "twai_luacheck.py")
    r = subprocess.run([sys.executable, lc, os.path.join(os.path.dirname(LND.__file__), "twai_battle4f.lua")],
                       capture_output=True, text=True)
    check("L2 twai_luacheck: the bridge parses as Lua 5.1", r.returncode == 0, (r.stdout + r.stderr)[-300:])

    print("--- village defence, switch off: the old release")
    t, lg, ab, gr = vrun(12, at_off(3), on=False)
    check("V13 switch off: o=A1.20,release at the water point, hands_off, no land probe line",
          every(ab, ",release") and "A1.20" in t.hands_off and not every(ab, ",land,"), (every(ab, "o="), t.hands_off))
    check("V14 switch LND1_OWN_ON default on", "\nLND1_OWN_ON = True" in open(LND.__file__, encoding="utf-8").read())

    print("--- city defence (greek_port_a, as test_twai_z13z11e)")
    import twai_stadt as S  # noqa: E402
    city = S.CityModel(PF.KARTEN, "settlement_greek_ports/greek_port_a", "small")
    CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}

    def cun(uid, typ, x, z, men=150, width=20.0, alt=2.4, kind="inf"):
        return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
                "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
                "ammo": None, "range": 0, "width": width, "idle": False, "alt": alt, "bearing": 0.0,
                "general": uid == "A1.1", "spear": False}

    def cst(units, tick):
        st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
              "caps": set(CAPS)}
        st["by_id"] = {u["id"]: u for u in st["units"]}
        return st

    def crun(on, ticks, flip_at=None):
        LND.LND1_OWN_ON = on
        LND.LND1_OWN_PLANNER_ON = False   # fix 08.12. (5) pinned off: C1 to C3 measure the stay at sea (test_twai_lnd1g)
        LND.LND1_PROBE_PLANNER_ON = False   # fix 08.12. (9) pinned off: way C is test_twai_lnd1j's
        lg = []
        t = T.Tactician(PF.DB, log=lg.append)
        t.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
        t.city, t.city_ok, t.place_fn = city, True, city.place_of
        t.caps = set(CAPS)
        s15 = cun("A1.15", "Gre_Trireme", 134, 655, 60, width=6.0, kind="ship", alt=0.0)
        s16 = cun("A1.16", "Gre_Trireme", 158, 680, 60, width=6.0, kind="ship", alt=0.0)
        ground = [cun("A1.1", "GAR_Gre_Garrisoned_Hoplites", 118, 39), cun("A1.4", "GAR_Gre_Armed_Citizens", 44, 33)]
        far = [cun("E1.5", "Rom_Hastati", -420, 160), cun("E1.6", "Rom_Hastati", -440, 140)]
        out = []
        try:
            t.step(cst(ground + [s15, s16] + far, 80), {})
            a15 = dict(s15, x=t.ship_hand["A1.15"]["off"][0], z=t.ship_hand["A1.15"]["off"][1])
            a16 = dict(s16, x=t.ship_hand["A1.16"]["off"][0], z=t.ship_hand["A1.16"]["off"][1])
            for k in range(120, 120 + ticks):
                if flip_at is not None and k == flip_at:
                    a15 = dict(a15, kind="inf", alt=1.6)
                t.step(cst(ground + [a15, a16] + far, k), {})
                out += [(k, x) for x in (t.extra_lines or []) if x.startswith("o=A1.15,") or x.startswith("o=A1.16,")]
        finally:
            LND.LND1_OWN_ON = True
            LND.LND1_OWN_PLANNER_ON = False
            LND.LND1_PROBE_PLANNER_ON = True
        return t, lg, out

    t, lg, out = crun(True, 200)
    ln = [x for _k, x in out if ",land," in x]
    check("C1 city, switch on: both ships get the land probe line once at the water point, no ability line, no beach run",
          sorted(x.split(",")[0] for x in ln) == ["o=A1.15", "o=A1.16"] and not [x for _k, x in out if ",ability," in x]
          and not any("TWAI sails it itself" in x for x in lg), (ln, out[:4]))
    check("C2 city: no release and no defend line in 200 ticks, no ship hands_off",
          not [x for _k, x in out if ",release" in x or ",defend," in x] and not ({"A1.15", "A1.16"} & t.hands_off),
          ([x for _k, x in out if ",release" in x or ",defend," in x], t.hands_off))
    check("C3 city: after the probe both ships stay at sea (step sea), one move each, no further lines",
          all(t.ship_hand[u]["own"]["step"] == "sea" for u in ("A1.15", "A1.16"))
          and len([x for _k, x in out if ",move," in x]) == 2, out)
    t, lg, out = crun(True, 12, flip_at=125)
    check("C4 city: the kind flips during the probe: troops unloaded, they run to the army",
          t.ship_hand["A1.15"]["stage"] == "done" and any("troops of A1.15 are unloaded" in x for x in lg)
          and "A1.15" in t.ship_join, (t.ship_hand["A1.15"], t.ship_join))
    T.SHIP_SELF_LAND = True
    t, lg, out = crun(False, 3)
    first = [x for _k, x in out if x.startswith("o=A1.15,")]
    second = [x for _k, x in out if x.startswith("o=A1.16,")]
    check("C5 city, switch off: the old Z13z11e beach run for the first ship, the game AI for the second",
          first and ",move," in first[0] and second and (",release" in second[0] or ",defend," in second[0])
          and "A1.16" in t.hands_off, (first, second))
except Exception as ex:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    fails.append("exception %s" % ex)

print("RESULT %d checks failed: %s" % (len(fails), ", ".join(fails) if fails else "OK"))
sys.exit(len(fails))
