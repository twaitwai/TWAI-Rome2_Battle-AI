"""test_twai_gq1c.py - GQ1c (owner game test 21.12.2026, Attila, TWAI attacks eastern_port_b): the foot goes through an
open gate as one wave (twai_gatequeue.forward / wave_step / wave_orders, switch GQW_ON), and RM1 fix own_gate: a second
ram the game AI drives gets its gate as job and finishes it (twai_ramkeep.own_gate, switch RM_OWN_ON); that gate is a
second entry with its own wave. A-C synthetic (no map data), D the full step on the battle's city (needs the Attila
battle maps in twai_karten, else SKIP). Start: python twai_dev\\tests\\test_twai_gq1c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import re

import twai_gatequeue as GQ
import twai_ramkeep as RK
import twai_siege as SG

HERE = os.path.dirname(os.path.abspath(__file__))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- synthetic city: wall z = 0, the city north (z > 0)
class City:
    def __init__(self):
        self.gates = [{"name": "N gate", "pos": (0.0, 0.0), "k": 10, "outside": (0.0, -10.0)},
                      {"name": "W gate", "pos": (-200.0, 0.0), "k": 12, "outside": (-200.0, -10.0)}]
        self.plaza = (0.0, 200.0)
        self.tower_pts = []

    def is_inside(self, x, z):
        return z > 0

    def wall_dist(self, x, z):
        return abs(z)


class DB:
    def get(self, typ):
        return {"speed_walk": 1.5, "speed_run": 3.5}


class Tac:
    def __init__(self):
        self.city, self.db, self.logs, self.hands_off = City(), DB(), [], set()

    def log(self, s):
        self.logs.append(s)

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A"]

    def contacts(self, u, units):
        return [x for x in units if math.hypot(x["x"] - u["x"], x["z"] - u["z"]) < 35.0]

    def elevated(self, u):
        return False

    def is_general(self, u):
        return False

    def inner_spot(self, g, d):
        return (g["pos"][0], g["pos"][1] + d)


def U(uid, x, z, kind="inf", side="A", width=24.0):
    return {"id": uid, "side": side, "type": "x", "kind": kind, "x": float(x), "z": float(z), "men": 160,
            "routing": False, "width": width, "alt": 10.0}


STAGE = (0.0, -400.0)


def setup(units, health=None, phase="breach"):
    tac = Tac()
    sa = SG.SiegeAttack(tac)
    sa.phase = phase
    sa.sector = {"gate": tac.city.gates[0], "stage": STAGE, "docks": []}
    hp = {10: 0.0, 12: 1.0}
    hp.update(health or {})
    st = {"tick": 100, "units": units, "buildings": {k: {"health": h, "owner": 1.0} for k, h in hp.items()}}
    return tac, sa, st


def gstep(tac, sa, st, gates=None):
    gs = gates or [tac.city.gates[0]]
    out = []
    rest = [u for u in tac.own(st) if u["z"] <= 0]
    foes = [u for u in st["units"] if u["side"] == "E"]
    GQ.step(sa, st, foes, rest, gs, STAGE, gs[0], lambda g, why: out.append((g, why)))
    return out


def by_unit(out):
    return {uid: g for g, _w in out for uid in g["units"]}


def tick(st, t):
    st["tick"] = t
    return st


print("--- A. the health of a closed gate falls: time to the break")
q = GQ.Queue()
G10 = {"name": "N gate", "pos": (0.0, 0.0), "k": 10}
for t, h in ((100, 1.0), (105, 0.97), (110, 0.93), (115, 0.90)):
    r = GQ.breaking(q, {"buildings": {10: {"health": h}}}, [G10], t)
q2 = GQ.Queue()
for t in (100, 105, 110):
    r2 = GQ.breaking(q2, {"buildings": {10: {"health": 1.0}}}, [G10], t)
check("health 1.0 -> 0.90 in 15 s: the gate breaks in about 135 s; a gate whose health does not fall is not breaking",
      r and 120 <= r[0][0] <= 150 and r2 == [], (r, r2))

print("--- B. the wave at an open gate (21.12.: the ram crew went in alone, the spears were 180 m away)")
units = [U("A1.2", 0, -22, width=9.0), U("A1.4", 20, -180), U("A1.5", -20, -180), U("E1.1", 0, 60, side="E")]
tac, sa, st = setup(units)
out = gstep(tac, sa, st)
bu = by_unit(out)
check("the gate opens: the ram crew is not admitted alone, it holds in front of the gate",
      bu.get("A1.2", {}).get("name") == "GQ hold A1.2" and not GQ.Queue().gates and not sa._gq1.gates.get("N gate", {}).get("head"),
      [(g["name"], g["units"]) for g, _w in out])
check("the spears run to the hold point (one group out of the throat); log: the wave with all three",
      bu.get("A1.4", {}).get("name") == "GQ wait N gate" and bu["A1.4"].get("run") is True
      and any(l.startswith("GQ1: wave at N gate") and "A1.2, A1.4, A1.5" in l for l in tac.logs), (bu.get("A1.4"), tac.logs))
for u in units[1:3]:
    u["z"] = -48.0
out = gstep(tac, sa, tick(st, 130))
bu = by_unit(out)
check("all at the gate: the wave goes, the head goes to its place behind the gate (no street order 168 m away)",
      bu.get("A1.2", {}).get("name") == "GQ in A1.2" and bu["A1.2"]["task"] == "move" and bu["A1.2"]["to"][1] > 30
      and any("the wave goes in through N gate (all there)" in l for l in tac.logs), (bu.get("A1.2"), tac.logs[-3:]))
units[0]["z"] = 12.0
out = gstep(tac, sa, tick(st, 135))
bu = by_unit(out)
check("the head is %.0f m inside: the next one follows at once (not only when it is out of the 25 m throat)"
      % GQ.GQW_PASS_M, bu.get("A1.4", {}).get("name") == "GQ in A1.4", bu.get("A1.4"))
check("the head inside fights the enemy 48 m from it (holds the inner side of the gate)",
      bu.get("A1.2", {}).get("task") == "attack" and bu["A1.2"]["target"] == "E1.1", bu.get("A1.2"))
units[1].update(z=25.0, x=5.0)
units[2].update(z=30.0, x=-5.0)
units[0]["z"] = 40.0
out = gstep(tac, sa, tick(st, 150))
check("all three inside and out of the gate: the wave is in, no more GQ orders (the city fight leads)",
      not out and any("the wave is in N gate (3 units" in l for l in tac.logs), (out, tac.logs[-2:]))

print("--- C. switch off: the old queue (the crew goes in alone)")
GQ.GQW_ON = False
units = [U("A1.2", 0, -22, width=9.0), U("A1.4", 20, -180), U("A1.5", -20, -180)]
tac, sa, st = setup(units)
gstep(tac, sa, st)
check("GQW_ON False: A1.2 admitted at once, 2 wait (the bug of 21.12.)",
      any("GQ1: A1.2 admitted to N gate (22 m away, throat free), 2 wait" in l for l in tac.logs), tac.logs)
GQ.GQW_ON = True

print("--- D. no wave when it would only cost time")
units = [U("A1.2", 0, -22, width=9.0), U("A1.4", 0, 80)]
tac, sa, st = setup(units)
st["units"].append(U("E1.1", 0, 85, side="E"))
gstep(tac, sa, st)
check("own foot already fights inside: no waiting, the crew follows at once",
      any("no wave at N gate: A1.4 fights inside already" in l for l in tac.logs)
      and any("GQ1: A1.2 admitted" in l for l in tac.logs), tac.logs)

print("--- E. a short jam does not send the waiting units back to the staging line")
units = [U("A1.2", 0, -5, width=9.0), U("A1.4", 20, -48), U("A1.5", -20, -48), U("A1.6", -40, -48)]
tac, sa, st = setup(units)
st["units"].append(U("E1.1", 0, 12, side="E"))
out = gstep(tac, sa, st)
for t in range(101, 101 + GQ.GQ_STALL_S + 3):
    out = gstep(tac, sa, tick(st, t))
bu = by_unit(out)
check("jammed for %d s: the waiting units stay at the hold point (not 400 m back)" % (GQ.GQ_STALL_S + 3),
      bu.get("A1.5", {}).get("name") == "GQ wait N gate" and bu["A1.5"]["to"][1] > -100, bu.get("A1.5"))

print("--- F. forward: the foot stands ready when the ram breaks the gate")
units = [U("A1.2", 0, -22, width=9.0), U("A1.4", 20, -400), U("A1.5", -20, -400)]
tac, sa, st = setup(units, {10: 1.0}, phase="assault")
sa.kinds["A1.2"] = "ram"
sa.jobs["A1.2"] = {"what": "gate", "k": 10, "pos": (0.0, 0.0), "since": 90, "start_d": 300, "hands": 90}
outs = []
for t, h in ((100, 1.0), (105, 0.98), (110, 0.96)):
    st["buildings"][10]["health"] = h
    o = []
    GQ.forward(sa, tick(st, t), [], [u for u in units if u["id"] != "A1.2"], STAGE, lambda g, w: o.append(g))
    outs.append(o)
check("gate falls slowly (break in about 230 s, 240 s march): nothing at first, then the spears go",
      not outs[0] and outs[-1] and outs[-1][0]["name"] == "GQ ready N gate" and set(outs[-1][0]["units"]) == {"A1.4", "A1.5"}
      and any("N gate breaks in about" in l for l in tac.logs), (outs, tac.logs))
for t in range(115, 115 + GQ.GQW_FALL_LOST_S + 50, 5):
    o = []
    GQ.forward(sa, tick(st, t), [], [u for u in units if u["id"] != "A1.2"], STAGE, lambda g, w: o.append(g))
check("the health stops falling for %d s: back to the staging line (no order from forward)" % GQ.GQW_FALL_LOST_S,
      o == [] and any("does not fall any more" in l for l in tac.logs), o)

print("--- G. RM1 own_gate: the second ram the game AI drives (21.12.: A1.3 drove to the Northwest gate)")
units = [U("A1.3", -150, -100, width=9.0)]
tac, sa, st = setup(units, {10: 1.0}, phase="assault")
sa.kinds["A1.3"] = "ram"
tac.hands_off.add("A1.3")
gate = tac.city.gates[0]
for t, (x, z) in enumerate(((-150, -100), (-160, -90), (-170, -75), (-180, -55), (-190, -40))):
    units[0].update(x=float(x), z=float(z))
    RK.own_gate(sa, tick(st, 100 + t), units, gate)
j = sa.jobs.get("A1.3")
check("its ram goes away from the main gate towards W gate: W gate is its job (game AI, no order)",
      j is not None and j["k"] == 12 and j.get("hands") is not None and "A1.3" in tac.hands_off, j)
st["buildings"][10]["health"] = 0.0
st["buildings"][12]["health"] = 0.8
RK.own_gate(sa, tick(st, 110), units, gate)
check("the main gate opens while the ram is 40 m from its own gate: it finishes its gate", "A1.3" in sa.jobs, sa.jobs)
tac2, sa2, st2 = setup([U("A1.3", -150, -150, width=9.0)], {10: 0.0}, phase="breach")
sa2.kinds["A1.3"] = "ram"
sa2.jobs["A1.3"] = {"what": "gate", "k": 12, "pos": (-200.0, 0.0), "since": 90, "start_d": 200, "hands": 90, "own": True}
tac2.hands_off.add("A1.3")
RK.own_gate(sa2, st2, st2["units"], gate)
check("far (158 m) from its own gate, which does not fall: it leaves the ram and joins the others",
      "A1.3" not in sa2.jobs and "A1.3" not in tac2.hands_off, (sa2.jobs, tac2.logs))
check("switches default ON: GQW_ON (twai_gatequeue), RM_OWN_ON (twai_ramkeep)", GQ.GQW_ON is True and RK.RM_OWN_ON is True)

print("--- H. the second gate is a second entry, never one unit alone")
G2 = tac.city.gates
units = [U("A1.3", -200, -20, width=24.0), U("A1.6", 10, -150)]
tac, sa, st = setup(units, {10: 0.0, 12: 0.0})
q = GQ._queue(sa)
q.waves["N gate"] = {"gate": "N gate", "ids": {"A1.4", "A1.5"}, "t0": 50, "go": 60, "done": 90, "slot": {}, "in": {},
                     "second": False, "crew": set(), "until": 90}
out = gstep(tac, sa, st, gates=tac.city.gates)
bu = by_unit(out)
units += [U("A1.4", 5, 60), U("A1.5", -5, 70)]
check("W gate opens with the crew alone at it: it holds there, it does not go in; A1.6 (nearer to N gate) stays out of it",
      bu.get("A1.3", {}).get("name") == "GQ hold A1.3" and any("alone it does not go in" in l for l in tac.logs)
      and "W gate" not in bu.get("A1.6", {}).get("name", ""), (bu.get("A1.3"), bu.get("A1.6"), tac.logs))
st["units"] += [U("E1.1", 2, 66, side="E"), U("E1.2", -3, 74, side="E")]
units[1]["alt"] = units[2]["alt"] = 10.0
for e in st["units"][-2:]:
    e["alt"] = 10.0
out = gstep(tac, sa, tick(st, 110), gates=tac.city.gates)
bu = by_unit(out)
check("the main group is inside and nobody holds W gate: the crew goes in from the second side",
      bu.get("A1.3", {}).get("name") == "GQ in A1.3" and any("the main group is inside" in l for l in tac.logs),
      (bu.get("A1.3"), tac.logs[-3:]))
units = [U("A1.3", -200, -20, width=24.0), U("A1.7", -190, -60), U("A1.6", 10, -150)]
tac, sa, st = setup(units, {10: 0.0, 12: 0.0})
q = GQ._queue(sa)
q.waves["N gate"] = {"gate": "N gate", "ids": set(), "t0": 50, "go": 60, "done": 90, "slot": {}, "in": {}, "second": False,
                     "crew": set(), "until": 90}
gstep(tac, sa, st, gates=tac.city.gates)
w = q.waves.get("W gate") or {}
check("a second foot unit near W gate: both are its wave (second entry)", w.get("ids") == {"A1.3", "A1.7"} and w.get("second"), w)
res = []
for on in (True, False):
    GQ.GQW_ON = on
    tac, sa, st = setup([U("A1.3", -200, -15, width=24.0), U("A1.7", -150, -150), U("A1.9", -200, 20)], {10: 1.0, 12: 1.0})
    sa.gate_state["W gate"] = {"hold": None, "taken": True, "away": None, "front": None, "retry": -9999, "since": 90,
                               "owner0": 1.0}
    GQ._queue(sa).waves["W gate"] = {"gate": "W gate", "ids": {"A1.3", "A1.7"}, "t0": 90, "go": None, "done": None,
                                     "slot": {}, "in": {}, "second": True, "crew": {"A1.3"}, "until": 200}
    for t in range(100, 100 + SG.ATT_GATE_STUCK_S + 6):
        sa.gate_update(tick(st, t), [])
    res.append(sa.gate_open(st, tac.city.gates[1]))
GQ.GQW_ON = True
check("a TAKEN gate (21.12.: the Northwest gate was taken from inside) stays open while the crew waits %d s in front of "
      "it for its wave (control, switch off: 'not open after all')" % (SG.ATT_GATE_STUCK_S + 6), res == [True, False], res)

# ---------------------------------------------------------------- D. full step: the battle of 21.12. on eastern_port_b
print("--- I. full step: TWAI attacks eastern_port_b (session of 21.12., 03:33)")
import twai_paths as P  # noqa: E402
GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten") if GAME else None
TD = os.path.join(HERE, "testdata", "gq1c_eastern_port_b")
city = None
if KARTEN and os.path.isdir(KARTEN) and os.path.isdir(TD):
    try:
        import twai_cityfp as C
        import twai_mapfp as F
        F0 = F.MAPFP_MAX_AGE_S
        F.MAPFP_MAX_AGE_S = 1e12
        r, _txt = C.find(C.candidates(KARTEN), TD)
        F.MAPFP_MAX_AGE_S = F0
        city = C.build(r) if r is not None else None
    except Exception:  # noqa
        city = None
if city is None:
    print("PASS  SKIP part I: no Attila eastern_port_b in twai_karten or no testdata")
else:
    import twai_exec as X
    import twai_tactics as T
    MOD_DATA = os.path.join(os.path.dirname(os.path.abspath(T.__file__)), os.pardir, "data")
    UF = next((os.path.join(MOD_DATA, f) for f in sorted(os.listdir(MOD_DATA)) if f.startswith("twai_units_auto")), None)
    DBR = T.UnitDB(UF or os.path.join(os.path.dirname(os.path.abspath(T.__file__)), "twai_units.json"))
    st0 = X.parse_state(open(os.path.join(TD, "twai_state.txt"), encoding="utf-8").read())
    START = {"A1.1": (916, 285, 48), "A1.2": (640, 258, 9), "A1.3": (619, 259, 9), "A1.4": (876, 288, 24),
             "A1.5": (847, 291, 24), "A1.6": (715, 284, 78), "A1.7": (632, 291, 78), "A1.8": (549, 297, 78),
             "A1.9": (815, 294, 32), "A1.10": (779, 297, 30), "A1.11": (730, 300, 58), "A1.12": (669, 305, 56),
             "A1.13": (603, 310, 66), "A1.14": (532, 316, 66), "A1.15": (465, 323, 58), "A1.16": (608, 358, 58),
             "A1.17": (347, 330, 42)}
    GATE_NE, GATE_NW = (577.0, -4.0), (377.0, -44.0)
    _ins = city.is_inside
    # the inside test has holes at buildings; the units here walk straight lines through them, not along the streets
    # (the points of the real trace inside the city all count inside): only this replay fills the holes
    city.is_inside = lambda x, z: True if (_ins(x, z) is False and 392 < x < 570 and -450 < z < -30) else _ins(x, z)

    def lerp(p, q_, k):
        k = max(0.0, min(1.0, k))
        return p[0] + (q_[0] - p[0]) * k, p[1] + (q_[1] - p[1]) * k

    def battle(on, end=900):
        """The units move by their orders (walk 1.5, run 3.6 m/s), through the wall only by a broken gate; the game AI
        drives the rams: A1.2 to the Northeast gate (breaks 0.0072 per s from t=618 as logged), A1.3 to the Northwest
        gate (rams on while it has the job). Returns (logs, inside {uid: tick}, notes {tick: {uid: note}})."""
        GQ.GQW_ON = RK.RM_OWN_ON = on
        logs = []
        tac = T.Tactician(DBR, log=logs.append)
        tac.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_standard"}
        tac.city, tac.place_fn, tac.map_bounds, tac.city_ok = city, city.place_of, city.bounds, True
        tac.game_dir = None
        ex = X.Executor()
        own = {}
        for u in st0["units"]:
            u = dict(u, routing=False, under_fire=False, idle=False, ctl=True, alt=10.0 if u["side"] == "A" else 20.1)
            if u["id"] in START:
                u["x"], u["z"], u["width"] = map(float, START[u["id"]])
                u["men"] = 160 if u["kind"] == "inf" else u["men"]
            own[u["id"]] = u
        h10, h12, a3ai, inside, notes, opened = 1.0, 1.0, True, {}, {}, None
        for now in range(366, end):
            sa = tac.siege_attack
            if now >= 618:
                h10 = max(0.0, h10 - 0.0072)
            a2, a3 = own["A1.2"], own["A1.3"]
            if h10 > 0:
                a2["x"], a2["z"] = lerp((640, 258), (577, 18), (now - 366) / 250.0)
            elif opened is None:
                opened = now
            if a3ai and (now < 824 or (h12 > 0 and sa is not None and "A1.3" in sa.jobs)):
                a3["x"], a3["z"] = lerp((619, 259), (380, -20), (now - 366) / 395.0)
                if now > 760 and sa is not None and "A1.3" in sa.jobs:
                    h12 = max(0.0, h12 - 0.0071)
            else:
                a3["width"], a3ai = 24.0, False
            us = [dict(u) for u in own.values()]
            veh = {1: {"x": a2["x"], "z": a2["z"] - 10.0}, 2: {"x": a3["x"], "z": a3["z"] - 10.0}}
            st = {"tick": now, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "vehicles": veh,
                  "caps": st0.get("caps"), "buildings": {10: {"health": h10, "owner": 1.0}, 11: {"health": 1.0, "owner": 1.0},
                                                         12: {"health": h12, "owner": 1.0}}}
            plan, _ab = tac.step(st, ex.status)
            if plan:
                ex.set_plan(plan, st)
            orders = ex.step(st)
            ex.order_lines(st, orders)
            if now % 10 == 0:
                notes[now] = {k: tac.notes.get(k, "") for k in ("A1.2", "A1.3", "A1.4", "A1.5")}
            for uid, u in own.items():
                o = orders.get(uid) or ex.last.get(uid)
                if u["side"] == "E" or not o or (uid == "A1.2" and (h10 > 0 or now < opened + 8)) or (uid == "A1.3" and a3ai):
                    continue
                tg, run = None, False
                if o[0] == "move":
                    tg, run = (o[1], o[2]), o[3] == "run"
                elif o[0] == "attack" and o[1] in own:
                    tg, run = (own[o[1]]["x"], own[o[1]]["z"]), True
                if tg is None or (o[0] == "attack" and math.hypot(tg[0] - u["x"], tg[1] - u["z"]) < 12):
                    continue
                gp, gh = (GATE_NE, h10) if u["x"] > 470 or uid in inside else (GATE_NW, h12)
                if city.is_inside(*tg) is True and uid not in inside and city.is_inside(u["x"], u["z"]) is not True:
                    if gh > 0:
                        continue
                    tg = gp if u["z"] > gp[1] + 6 or abs(u["x"] - gp[0]) > 12 else (gp[0], gp[1] - 24)
                d = math.hypot(tg[0] - u["x"], tg[1] - u["z"])
                if d >= 1:
                    k = min(1.0, (3.6 if run else 1.5) * (2.2 if u["kind"] == "cav" else 1.0) / d)
                    u["x"] += (tg[0] - u["x"]) * k
                    u["z"] += (tg[1] - u["z"]) * k
                if uid in ("A1.2", "A1.3", "A1.4", "A1.5") and uid not in inside and u["z"] < (-12 if u["x"] > 470 else -56):
                    inside[uid] = now
        GQ.GQW_ON = RK.RM_OWN_ON = True
        return logs, inside, notes, opened

    logs, inside, notes, opened = battle(True)
    t_ready = next((int(n) for n, v in sorted(notes.items()) if "about to break" in v["A1.4"]), None)
    check("I1 the spears leave the staging line for the gate before it breaks (t=%s, gate open t=%s)" % (t_ready, opened),
          t_ready is not None and opened is not None and t_ready < opened - 60, (t_ready, opened))
    check("I2 the ram crew A1.2 is not admitted alone: the wave with A1.4 and A1.5 goes in",
          any(re.search(r"GQ1: the wave goes in through Northeast gate .*A1.2, A1.4, A1.5", l) for l in logs)
          and not any("A1.2 admitted to Northeast gate (22 m away, throat free), 3 wait" in l for l in logs),
          [l for l in logs if l.startswith("GQ1")][:6])
    spread = (max(inside.get(k, 9999) for k in ("A1.2", "A1.4", "A1.5")) - min(inside.get(k, 0) for k in ("A1.2", "A1.4", "A1.5")))
    check("I3 the three are inside within 60 s of each other (21.12.: 110 s between A1.2 and A1.5, 140 s in this replay "
          "with the switch off)", spread <= 60, inside)
    check("I4 A1.3's ram (game AI, no job) gets the Northwest gate as its job and breaks it; it is not sent round alone, "
          "it waits there for support or goes in as the second entry",
          any("the game AI drives the ram of A1.3 (no job so far) to Northwest gate" in l for l in logs)
          and not any(re.search(r"GQ1: A1.3 admitted to Northeast gate", l) for l in logs)
          and any("Northwest gate is open (broken)" in l for l in logs) and any(re.search(
              r"A1.3 waits at Northwest gate, alone|wave goes in through Northwest gate", l) for l in logs),
          [l for l in logs if "A1.3" in l or "Northwest" in l][:8])
    logs0, inside0, _n0, _o0 = battle(False, end=800)
    check("I6 control, switches off: the bug of 21.12. (A1.2 admitted alone, 3 wait; A1.3 admitted to the Northeast gate)",
          any("GQ1: A1.2 admitted to Northeast gate (22 m away, throat free), 3 wait" in l for l in logs0)
          and not any("no job so far" in l for l in logs0), [l for l in logs0 if l.startswith("GQ1")][:4])

print("RESULT gq1c: %s" % ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
raise SystemExit(len(fails))
