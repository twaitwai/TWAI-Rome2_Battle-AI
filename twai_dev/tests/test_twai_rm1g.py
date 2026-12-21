"""test_twai_rm1g.py - RM1 fix 21.12.: the unit that mounts a ram gets its job, the game AI's gate becomes the ram's gate
(twai_ramkeep.adopt_holder / late / follow_gate, switches twai_siege.RAMHOLD_ON, RAMGATE_ON; twai_tactics.OCCUPY_NOFORM_ON).
Guard of session 20261221_011021 (Attila, eastern_port_b small, gates Northeast 10 (577, -4), South 11, Northwest 12
(377, -44)). Ram 1 at (577, 4): A1.5 was sent to take it over at 01:28:04, stood 14 m from it still wide (24 m) when
its 90 s ran out at 01:28:57, mounted it at 01:28:59 (width 9), got no job and marched to the staging line with the
ram; A1.4's take-over stopped ("A1.5 holds it"). The phalanx went on for A1.5 on its occupy walk. Ram 2 (crew A1.3,
game AI, job Northeast gate) went 131 -> 198 m from the Northeast gate and 164 -> 23 m to the Northwest gate; the 120 s
rule took it and aimed it at the Northeast gate. Part A: the log positions with a stub city (both games). Part B:
full SiegeAttack.step on greek_port_a (needs twai_karten, else SKIP). Start: python twai_dev\\tests\\test_twai_rm1g.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_paths as P
import twai_ramkeep as RK
import twai_siege as SG
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


GATES = [{"k": 10, "name": "Northeast gate", "pos": (577.0, -4.0)}, {"k": 11, "name": "South gate", "pos": (557.0, -463.0)},
         {"k": 12, "name": "Northwest gate", "pos": (377.0, -44.0)}]


class City:
    gates = GATES

    def is_inside(self, x, z):
        return False


class Tac:
    def __init__(self):
        self.lines, self.city, self.hands_off, self.init_men = [], City(), set(), {}

    def log(self, text):
        self.lines.append(text)

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A"]


def un(uid, x, z, width=24.0, men=160):
    return {"id": uid, "side": uid[0], "kind": "inf", "type": "x", "x": float(x), "z": float(z), "men": men,
            "width": width, "routing": False, "alt": 15.1}


def st_of(t, units, veh):
    return {"tick": t, "units": units, "by_id": {u["id"]: u for u in units}, "vehicles": veh, "buildings": {}}


def holder(on):
    """Ram 1 at (577, 4), old crew A1.2 gone; A1.5 times out wide at 593, mounts at 598 while A1.4 walks to it."""
    SG.RAMHOLD_ON = on
    tac = Tac()
    sa = SG.SiegeAttack(tac)
    sa.phase = "approach"    # no new take-over in this part (only the timeout and the holder)
    sa.veh_kind, sa.veh_crew = {1: "ram"}, {1: "A1.2"}
    sa.veh_job = {1: {"what": "gate", "k": 10, "pos": (577.0, -4.0), "since": 250, "start_d": 222.0, "hands": 250}}
    sa.reocc = {"A1.5": {"i": 1, "since": 497}}
    veh = {1: {"x": 577.0, "z": 4.0}}
    sa.update_vehicles(st_of(593, [un("A1.5", 577, 18), un("A1.4", 800, 280)], veh), [])
    sa.reocc["A1.4"] = {"i": 1, "since": 593}
    sa.update_vehicles(st_of(598, [un("A1.5", 574, 17, 9.0), un("A1.4", 760, 260)], veh), [])
    sa.update_vehicles(st_of(599, [un("A1.5", 574, 17, 9.0), un("A1.4", 755, 255)], veh), [])
    return sa, tac


# ---- Part A1: the late holder gets the ram's job
sa, tac = holder(True)
j = sa.jobs.get("A1.5")
check("A1 on: the 90 s timeout is logged as before", any("A1.5 did not take over vehicle 1 in" in x for x in tac.lines))
check("A1 on: A1.5 mounted ram 1 after its timeout: it gets the gate job (Northeast gate, building 10)",
      bool(j) and j["what"] == "gate" and j["k"] == 10, sa.jobs)
check("A1 on: A1.5 counts as a ram carrier (kinds) and is no longer in no_reocc",
      sa.kinds.get("A1.5") == "ram" and "A1.5" not in sa.no_reocc, (sa.kinds, sa.no_reocc))
check("A1 on: the job starts fresh (no hands / game key of the old crew)", bool(j) and "hands" not in j and "game" not in j, j)
check("A1 on: A1.4's take-over stops (A1.5 holds it) as in the log", "A1.4" not in sa.reocc
      and any("A1.4 stops taking over vehicle 1: A1.5 holds it" in x for x in tac.lines))
check("A1 on: the adoption is logged once (RM1 ... fix 21.12.)",
      sum("A1.5 holds vehicle 1 (ram) after its take-over timed out" in x for x in tac.lines) == 1, tac.lines)
check("A1 on: the next tick copies A1.5's job as vehicle 1's job", sa.veh_job.get(1, {}).get("k") == 10
      and "hands" not in sa.veh_job.get(1, {}), sa.veh_job)
sa, tac = holder(False)
check("A1 off: the bug of 21.12. (A1.5 holds the ram without a job)", "A1.5" not in sa.jobs and sa.veh_crew.get(1) == "A1.5",
      (sa.jobs, sa.veh_crew))

# a narrow unit that was never sent to the ram is not adopted
SG.RAMHOLD_ON = True
tac2 = Tac()
sb = SG.SiegeAttack(tac2)
sb.phase = "approach"
sb.veh_kind, sb.veh_crew = {1: "ram"}, {1: "A1.2"}
sb.veh_job = {1: {"what": "gate", "k": 10, "pos": (577.0, -4.0), "since": 250, "start_d": 222.0}}
sb.update_vehicles(st_of(600, [un("A1.9", 575, 10, 9.0)], {1: {"x": 577.0, "z": 4.0}}), [])
check("A1: a narrow unit that never had the take-over of this ram gets no job", "A1.9" not in sb.jobs, sb.jobs)


# ---- Part A2: the game AI drives the ram of A1.3 to the Northwest gate
POS = [(343, 479, 84), (373, 459, 61), (403, 438, 36), (420, 416, 10), (453, 379, -21), (480, 379, -21)]


def follow(on):
    SG.RAMGATE_ON = on
    tac = Tac()
    sa = SG.SiegeAttack(tac)
    sa.phase = "assault"
    sa.kinds, sa.veh_kind, sa.veh_crew = {"A1.3": "ram"}, {2: "ram"}, {2: "A1.3"}
    sa.jobs = {"A1.3": {"what": "gate", "k": 10, "pos": (577.0, -4.0), "since": 343, "start_d": 131.7, "hands": 343}}
    tac.hands_off.add("A1.3")
    ks = []
    for t, x, z in POS:
        u = un("A1.3", x, z, 9.0)
        st = st_of(t, [u], {2: {"x": float(x), "z": float(z) - 8.0}})
        if "A1.3" in sa.jobs:
            sa._update_job({"A1.3": u}, "A1.3", sa.jobs["A1.3"], tac, t, st)
        ks.append((sa.jobs.get("A1.3") or {}).get("k"))
    return sa, tac, ks


sa, tac, ks = follow(True)
j = sa.jobs.get("A1.3") or {}
check("A2 on: at (459, 61) (Northwest 31 m closer, Northeast 3 m farther) the Northwest gate is the ram's gate",
      ks[1] == 12, ks)
check("A2 on: the job aims at the Northwest gate position", tuple(j.get("pos") or ()) == (377.0, -44.0), j)
check("A2 on: the crew stays with the game AI (hands kept, no TWAI take)", j.get("hands") is not None
      and "A1.3" in tac.hands_off and not any("did not move the ram of A1.3" in x for x in tac.lines), tac.lines)
check("A2 on: the gate switch is logged once (RM1 ... fix 21.12.)",
      sum("the game AI drives the ram of A1.3 to Northwest gate" in x for x in tac.lines) == 1, tac.lines)
check("A2 on: at 23 m from the Northwest gate it counts as moved (no 120 s take)", j.get("hands_moved") is True, j)
sa, tac, ks = follow(False)
check("A2 off: the bug of 21.12. (TWAI takes the ram for the Northeast gate)", ks[-1] == 10
      and any("did not move the ram of A1.3 10 m towards Northeast gate" in x for x in tac.lines), (ks, tac.lines))
SG.RAMGATE_ON = True

# a crew that came closer to its own gate keeps it
tac3 = Tac()
sc = SG.SiegeAttack(tac3)
sc.kinds, sc.veh_crew = {"A1.3": "ram"}, {2: "A1.3"}
jc = {"what": "gate", "k": 10, "pos": (577.0, -4.0), "since": 0, "start_d": 131.7, "hands": 0}
RK.follow_gate(sc, st_of(0, [], {}), jc, un("A1.3", 479, 84, 9.0), 131.7)
dd = RK.follow_gate(sc, st_of(5, [], {}), jc, un("A1.3", 470, 60, 9.0), 119.8)
check("A2: closer to its own gate (and to the Northwest gate): it keeps the Northeast gate", jc["k"] == 10 and dd == 119.8, jc)
dw = RK.follow_gate(sc, st_of(9, [], {}), jc, un("A1.3", 400, 60, 30.0), 190.0)
check("A2: a wide crew (off its ram) never switches the gate", jc["k"] == 10 and dw == 190.0, jc)

# ---- Part A3: no formation toggle on the occupy walk (old ability path, as in Attila)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))


def ability(on):
    T.OCCUPY_NOFORM_ON, ph = on, T.PHALANX2_ON
    T.PHALANX2_ON = False     # the old path decided (the log line "Ability on:")
    try:
        t = T.Tactician(DB, log=lambda s: None)
        t.formation_want = lambda *a: "dylans_test_2"
        t.phal_march = lambda *a: False
        u = un("A1.5", 582, 33)
        u["type"] = "Gre_Hoplites"
        e = un("E1.17", 590, 60)
        st = {"tick": 554, "phase": "battle", "units": [u, e], "by_id": {"A1.5": u, "E1.17": e}}
        g = {"name": "Crew A1.5", "units": ["A1.5"], "task": "occupy", "vehicle": 1}
        return [x for x in t.abilities(st, [g], [e]) if x.startswith("o=A1.5,ability")]
    finally:
        T.PHALANX2_ON = ph
        T.OCCUPY_NOFORM_ON = True


check("A3 on: a unit on its occupy walk to a ram gets no phalanx toggle", ability(True) == [], ability(True))
check("A3 off: the bug of 21.12. (phalanx on during the occupy walk)", ability(False) == ["o=A1.5,ability,dylans_test_2"],
      ability(False))


# ---- Part B: full step on greek_port_a (Rome II maps)
GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten") if GAME else None
city = None
if KARTEN and os.path.isdir(KARTEN):
    import twai_stadt as S
    try:
        city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
    except (TypeError, OSError, ValueError):
        city = None    # Attila: no Rome II city maps
if city is None:
    print("SKIP  part B: no greek_port_a in twai_karten (full step needs the Rome II battle maps)")
else:
    SPEAR, GROUND = "Rom_Hastati", 2.4

    def unb(uid, x, z, men=144, width=30.0, kind="inf", typ=SPEAR):
        return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
                "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
                "ammo": None, "range": 0, "width": width, "idle": False, "alt": GROUND, "bearing": 0.0,
                "general": uid == "A1.1"}

    def mk(units, tick, veh):
        st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "vehicles": veh,
              "buildings": {65: {"health": 0.9, "owner": 1.0}, 7: {"health": 1.0, "owner": 1.0}},
              "caps": {"zone", "skirmish", "planner", "teleport"}}
        st["by_id"] = {u["id"]: u for u in st["units"]}
        return st

    def base(a15, w15):
        return [unb("A1.1", -423, 338, 48, 21.0, "cav", "Rom_General"), unb("A1.5", a15[0], a15[1], 144, w15),
                unb("A1.8", -340, 180), unb("E1.1", 136, 37, 60, 21.0, "cav", "Rom_General")]

    def fresh(units, veh):
        ta = T.Tactician(DB, log=lambda s: None)
        lines = []
        ta.log = lines.append
        ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
        ta.city, ta.city_ok, ta.place_fn = city, True, city.place_of
        ta.step(mk(units, 1, veh))
        sa = ta.siege_attack
        sa.step(mk(units, 2, veh), [], set())
        sa.phase, sa.phase_t = "breach", 2
        return ta, sa, lines

    def run(sa, units, t, veh, uid):
        st = mk(units, t, veh)
        gr = sa.step(st, [u for u in st["units"] if u["side"] == "E"], set())
        return next((g for g in gr if uid in g["units"]), None)

    # B1: ram 4 at the West gate (-110, 112), old crew gone; A1.5 times out wide 14 m from it, then mounts it
    for on in (True, False):
        SG.RAMHOLD_ON = on
        VEH = {4: {"x": -110.0, "z": 112.0}}
        ta, sa, lines = fresh(base((-323.0, 125.0), 30.0), VEH)
        sa.jobs, sa.kinds, sa.no_equip = {}, {}, {"A1.5", "A1.8"}   # the probe wave is over: no carriers
        sa.veh_kind, sa.veh_crew = {4: "ram"}, {4: "A1.2"}
        sa.veh_job = {4: {"what": "gate", "k": 65, "pos": (-104.0, 108.0), "since": 2, "start_d": 219.0}}
        sa.reocc = {"A1.5": {"i": 4, "since": 3}}
        run(sa, base((-112.0, 126.0), 30.0), 3 + SG.ATT_REOCC_MAX_S, VEH, "A1.5")
        run(sa, base((-111.0, 122.0), 9.0), 5 + SG.ATT_REOCC_MAX_S, VEH, "A1.5")
        g = run(sa, base((-111.0, 122.0), 9.0), 6 + SG.ATT_REOCC_MAX_S, VEH, "A1.5")
        if on:
            check("B1 on (full step): A1.5 mounted the ram after its timeout: ram order on the West gate (building 65)",
                  g is not None and g.get("task") in ("assault", "occupy", "keep") and (sa.jobs.get("A1.5") or {}).get("k") == 65,
                  g)
            check("B1 on (full step): no march to the staging line with the ram", g is not None and g.get("task") != "move", g)
            # 01:28:37-40: Sally took A1.5 off its take-over walk (E1.17 came out), the 90 s ran on
            sa.jobs.pop("A1.5", None)
            sa.kinds.pop("A1.5", None)
            sa.veh_crew[4] = "A1.2"
            sa.reocc = {"A1.5": {"i": 4, "since": 200}}
            us = base((-323.0, 125.0), 30.0) + [unb("E1.17", -318.0, 140.0, 120)]
            g = run(sa, us, 201, VEH, "A1.5")
            check("B1 on (full step): a take-over walker is no Sally unit (it walks on to the ram)",
                  g is not None and g.get("task") == "occupy" and not g["name"].startswith("Sally"), g)
        else:
            check("B1 off (full step): the bug of 21.12. (A1.5 holds the ram, no ram job)", "A1.5" not in sa.jobs, sa.jobs)
    SG.RAMHOLD_ON = True

    # B2: the game AI drives A1.5's ram (job West gate) towards the North gate (106, 248)
    for on in (True, False):
        SG.RAMGATE_ON = on
        VEH = {4: {"x": -50.0, "z": 192.0}}
        ta, sa, lines = fresh(base((-50.0, 200.0), 9.0), VEH)
        sa.kinds, sa.veh_kind, sa.veh_crew = {"A1.5": "ram"}, {4: "ram"}, {4: "A1.5"}
        sa.jobs = {"A1.5": {"what": "gate", "k": 65, "pos": (-104.0, 108.0), "since": 3, "start_d": 106.6, "hands": 3}}
        sa.hands_off("A1.5", True)
        sa.hands_tried.add("A1.5")
        run(sa, base((-50.0, 200.0), 9.0), 4, VEH, "A1.5")
        VEH2 = {4: {"x": -10.0, "z": 222.0}}
        run(sa, base((-10.0, 230.0), 9.0), 30, VEH2, "A1.5")
        run(sa, base((-10.0, 230.0), 9.0), 4 + SG.ATT_RAM_HANDS_OFF_S, VEH2, "A1.5")
        k = (sa.jobs.get("A1.5") or {}).get("k")
        took = any("did not move the ram of A1.5" in x for x in lines)
        if on:
            check("B2 on (full step): the North gate (building 7) is the ram's gate, the game AI keeps it",
                  k == 7 and not took and "A1.5" in ta.hands_off, (k, took))
        else:
            check("B2 off (full step): the bug of 21.12. (TWAI takes it for the West gate after 120 s)", k == 65 and took,
                  (k, took))
    SG.RAMGATE_ON = True

if fails:
    print("RESULT rm1g: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT rm1g: OK (0 errors)")
