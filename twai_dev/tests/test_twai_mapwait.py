"""test_twai_mapwait.py - MPW1: no field orders in a siege while the city map is open, rams with a commanded crew
(twai_mapwait, switches MPW1_ON, MPW1_RAM_ON; twai_cityfp.preload, NEAR_COUNT).
Guard of session 20261221_070320 (Attila, eastern_port_b small): battle start at tick 26, city map at tick 34. The default
field plan took all 17 units in between, both ram crews pushed their rams to field slots 313 m from the gate, and the siege
plan then left them "with the game AI (never commanded)" for 120 s. Full step through the real Commander: the log positions
on eastern_port_b, or the rm1g scene on greek_port_a (Rome II maps), else SKIP for the full step parts.
Start: python twai_dev\\tests\\test_twai_mapwait.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import tempfile
import time

import twai_battlefield as BF
import twai_cityfp as C
import twai_general2 as G2
import twai_mapfp as F
import twai_mapwait as MW
import twai_paths as P
import twai_siege as SG
import twai_stadt as S
import twai_tactics as T
import twai_village as VL

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


check("switches on by default", MW.MPW1_ON and MW.MPW1_RAM_ON and C.PRELOAD_ON)
GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten") if GAME else None
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))


def model():
    if not (KARTEN and os.path.isdir(KARTEN)):
        return None, None
    for tile, size, xf in (("settlement_eastern_ports/eastern_port_b", "small", (-90.0, 0.0, 0.0)),
                           ("settlement_greek_ports/greek_port_a", "small", None)):
        try:
            m = C.build(C.Cand(KARTEN, tile, size).turned(xf))
            if m.walled and m.inside is not None and m.gates:
                return m, tile.split("/")[-1]
        except (TypeError, OSError, ValueError, AttributeError):
            continue
    return None, None


CITY, NAME = model()
PRE = "pb.battle_type=settlement_standard\npb.seige_battle=true\npb.has_attacker=true\npb.has_defender=true\n"
# unit types: any foot, missile and rider type of the loaded data (only the role counts here)
FOOT = "mk_ayy_t1_ahdath" if NAME == "eastern_port_b" else "Rom_Hastati"
GEN = "mk_ayy_t1_general_bodyguard" if NAME == "eastern_port_b" else "Rom_General"


def un(uid, x, z, men=160, width=24.0, kind="inf", typ=None):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ or FOOT, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": False, "hidden": False, "visible": True, "under_fire": False,
            "ammo": 0, "range": 0, "width": width, "idle": False, "alt": 15.1, "bearing": 180.0, "general": uid[1:] == "1.1",
            "hp": 1.0, "fatigue": None}


if NAME == "eastern_port_b":   # the trace of tick 26
    RAMS, GATE_K = {1: ("A1.2", 640.0, 258.0), 2: ("A1.3", 619.0, 259.0)}, 10
    REST = [("A1.4", 876, 288), ("A1.5", 847, 291), ("A1.6", 715, 284)]
    FOES = [("E1.2", 375, -308), ("E1.3", 375, -280), ("E1.4", 386, -336)]
    GENP, EGEN = (916, 285), (379, -336)
else:                          # the rm1g scene at the West gate (building 65)
    RAMS, GATE_K = {1: ("A1.2", -430.0, 270.0), 2: ("A1.3", -400.0, 290.0)}, 65
    REST = [("A1.4", -560, 370), ("A1.5", -540, 400), ("A1.6", -520, 430)]
    FOES = [("E1.2", 120, 50), ("E1.3", 130, 20), ("E1.4", 150, 40)]
    GENP, EGEN = (-573, 458), (136, 37)


class World:
    """The bridge: a commanded crew pushes its ram with a move order only (all recorded tests), 3 m a tick."""

    def __init__(self, tick=26):
        self.tick, self.sent = tick, []
        self.u = {"A1.1": un("A1.1", *GENP, men=80, width=48.0, kind="cav", typ=GEN),
                  "E1.1": un("E1.1", *EGEN, men=80, width=26.0, kind="cav", typ=GEN)}
        self.u.update({i: un(i, x, z) for i, x, z in REST + FOES})
        self.u.update({i: un(i, x, z, width=9.0) for i, x, z in RAMS.values()})
        self.dest = {}

    def state(self):
        us = [dict(u) for u in self.u.values()]
        veh = {i: {"x": self.u[c]["x"] - 5.0, "z": self.u[c]["z"] - 11.0} for i, (c, _x, _z) in RAMS.items()}
        return {"tick": self.tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "vehicles": veh,
                "buildings": {g["k"]: {"health": 1.0, "owner": 1.0} for g in (CITY.gates if CITY else ())}, "last_seq": "1", "end": None,
                "caps": {"zone", "skirmish", "planner", "melee", "withdraw", "rout"}}

    def step(self, cmd):
        lines = cmd.tick(self.state()) or []
        self.sent.append((self.tick, lines))
        for ln in lines:
            f = ln[2:].split(",")
            if f[1] in ("move", "attack_building", "occupy", "halt", "release"):
                self.dest[f[0]] = (float(f[2]), float(f[3])) if f[1] == "move" else None
        for uid, p in self.dest.items():
            u = self.u[uid]
            d = math.hypot(p[0] - u["x"], p[1] - u["z"]) if p else 0.0
            if d > 0.5:
                s = min(3.0, d) / d
                u["x"], u["z"] = u["x"] + (p[0] - u["x"]) * s, u["z"] + (p[1] - u["z"]) * s
        self.tick += 1
        return lines


def commander(ai="attacker", kind="siege", job=True, bt="settlement_standard", pre=PRE):
    d, logs = tempfile.mkdtemp(), []
    with open(os.path.join(d, "twai_prebattle.txt"), "w") as f:
        f.write(pre)
    with open(os.path.join(d, F.MAPFP_FILE), "w") as f:
        f.write("pending\n")
    c = G2.Commander(G2.NoBackend(), DB, d, logs.append, G2.NullDiag())
    c.level = "easy"
    c.tac.battle = {"kind": kind, "ai": ai, "battle_type": bt, "text": "BATTLE TYPE SIEGE: test"}
    c.setup = lambda st: None
    if job:
        c.tac._cfp1 = type("J", (), {"result": None, "t0": time.time(), "count": None, "applied": False})()
    return c, logs


def ids(lines, uid=None):
    return [ln for ln in lines if ln.startswith("o=") and (uid is None or ln[2:].split(",")[0] == uid)]


def start(wait_on, ram_on, ticks=8, after=6):
    """The battle of 07:06: start at tick 26, the map comes `ticks` steps later."""
    MW.MPW1_ON, MW.MPW1_RAM_ON = wait_on, ram_on
    try:
        c, logs = commander()
        w = World()
        for _ in range(ticks):
            w.step(c)
        before = [ln for _t, ls in w.sent for ln in ids(ls)]
        n = len(logs)
        c.tac._cfp1.result = (CITY, "eastern_port_b small (test)")
        for _ in range(after):
            w.step(c)
        return c, w, logs, before, n
    finally:
        MW.MPW1_ON = MW.MPW1_RAM_ON = True


if CITY is None:
    print("SKIP  full step parts: neither eastern_port_b nor greek_port_a in twai_karten")
else:
    # ---- A. the wait
    c, w, logs, before, n = start(True, True)
    after = [ln for _t, ls in w.sent[8:] for ln in ids(ls)]
    check("A1 the map is open for 8 ticks: not one unit order (full step)", before == [], before[:4])
    check("A2 no field plan was made in that time", not any("Default plan" in x for x in logs[:n]), logs[:n])
    check("A3 the wait is told once with its reason", sum("MPW1: the battle runs but the city map search" in x for x in logs) == 1, logs)
    check("A4 the map is there: siege plan in the same step, units get orders", ids(w.sent[8][1]) != []
          and c.tac.siege_attack is not None and c.tac.siege_attack.phase == "approach", (w.sent[8], logs[n:n + 12]))
    check("A5 the ram crews got no order at all, before and after (the game AI keeps them, Z13z7)",
          not ids(after, "A1.2") and not ids(after, "A1.3") and {"A1.2", "A1.3"} <= c.tac.hands_off
          and not MW.commanded(c.tac, "A1.3"), after[:6])
    check("A6 the other foot counts as commanded (a fact from the lines); the overlay feed works during the wait",
          MW.commanded(c.tac, "A1.4") and isinstance(commander()[0].feed(World().state()), dict),
          c.tac.__dict__.get("_mpw1_cmd"))

    c0, w0, logs0, before0, n0 = start(False, False)
    late = [ln for _t, ls in w0.sent[8:] for ln in ids(ls)]
    check("A7 switches off: the bug of 07:07:05 (the field plan moves both ram crews before the map is there)",
          any(",move," in x for x in ids(before0, "A1.3")) and any(",move," in x for x in ids(before0, "A1.2")), before0[:6])
    check("A8 switches off: then no order for the moving crew, it is thought to be with the game AI",
          not ids(late, "A1.3") and "A1.3" in c0.tac.hands_off, late[:6])

    c, logs = commander()
    w = World()
    w.step(c)
    c._mpw1["t0"] -= MW.MPW1_MAX_S + 1
    got = [ln for _ in range(3) for ln in ids(w.step(c))]
    check("A9 after %.0f s without a map: orders go out as before, told in the log, one wait per battle" % MW.MPW1_MAX_S, got != []
          and any("no decision on the map after" in x for x in logs) and MW.hold(c, w.state()) is False, logs[-4:])

    c, logs = commander()
    c.tac._cfp1.result = (CITY, "eastern_port_b small (test)")
    check("A10 map found in the deployment (sessions 20261221_011021, _025707): no wait at all, orders in step 1",
          ids(World().step(c)) != [] and not any("MPW1" in x for x in logs), logs)

    c, logs = commander(ai="defender")
    w = World()
    held = [ln for _ in range(4) for ln in ids(w.step(c))]
    check("A11 the AI defends: no field plan for the open city either", held == [] and any("MPW1" in x for x in logs), held[:4])
    c.tac._cfp1.result = (None, "no match")
    c._pb1_fit = type("Fit", (), {"done": True, "t0": 0, "tried": None})()
    check("A12 the search ended without a map: the no-map behaviour starts at once", MW.hold(c, w.state()) is False
          and any("no city map for this battle after" in x for x in logs), logs[-3:])

    # ---- B. a commanded ram crew
    c, w, logs, before, n = start(False, True, after=1)
    first = ids(w.sent[8][1], "A1.3") + ids(w.sent[8][1], "A1.2")
    check("B1 a commanded crew is not left to the game AI (no hands_off), its field march ends in the first siege step",
          not ({"A1.2", "A1.3"} & c.tac.hands_off) and len(first) == 2, (first, sorted(c.tac.hands_off)))
    for _ in range(4):
        w.step(c)
    sa = c.tac.siege_attack
    job = next(((i, j) for i, j in sa.jobs.items() if j["k"] == GATE_K), (None, {}))
    other = next((j for i, j in sa.jobs.items() if j["k"] != GATE_K), {})
    crew = job[0]
    check("B2 both commanded crews ram at once (phase approach): the nearest the main gate, the other one another closed gate",
          crew in ("A1.2", "A1.3") and other.get("own") is True and sa.phase == "approach" and len(sa.jobs) == 2,
          (sa.jobs, sa.phase))
    seq = [ln for _t, ls in w.sent[8:] for ln in ids(ls, crew)]
    check("B3 it is on its ram: attack_building on the gate, no occupy order",
          any(",attack_building,%d," % GATE_K in x for x in seq) and not any(",occupy," in x for x in seq), seq)
    t1 = w.tick
    for _ in range(MW.RAM_PUSH_S + 6):
        w.step(c)
    mv = [(t, ln) for t, ls in w.sent for ln in ids(ls, crew) if ",move," in ln and t >= t1]
    check("B4 attack_building does not move the ram in %d s: a move order to the gate" % MW.RAM_PUSH_S, bool(mv)
          and any("pushes it to gate %d by a move order" % GATE_K in x for x in logs), [x for x in logs if "MPW1" in x])
    for _ in range(160):
        w.step(c)
        if any("%s is at the gate %d" % (crew, GATE_K) in x for x in logs):
            break
    w.step(c)
    last = [ln for _t, ls in w.sent for ln in ids(ls, crew)][-1]
    ram = next(i for i, r in RAMS.items() if r[0] == crew)
    v = w.state()["vehicles"][ram]
    check("B5 the push goes on until the ram stands at the gate, there attack_building on the gate again",
          ",attack_building,%d," % GATE_K in last and math.hypot(w.u[crew]["x"] - job[1]["pos"][0],
          w.u[crew]["z"] - job[1]["pos"][1]) <= 12, (last, w.u[crew]["x"], w.u[crew]["z"], v, logs[-5:]))

    c, w, logs, before, n = start(False, True, after=4)
    sa = c.tac.siege_attack
    crew = next(i for i, j in sa.jobs.items() if j["k"] == GATE_K)
    keep = w.state()["vehicles"]   # the crew leaves its ram: 45 m off, in a wide formation again
    real = w.state
    w.state = lambda: dict(real(), vehicles=keep)
    w.u[crew].update(x=w.u[crew]["x"] + 32.0, z=w.u[crew]["z"] + 32.0, width=24.0)
    t1 = w.tick
    for _ in range(45):
        w.step(c)
    seq = [ln.split(",")[1] for t, ls in w.sent for ln in ids(ls, crew) if t >= t1]
    check("B6 a commanded crew off its ram occupies it first", "occupy" in seq and "move" not in seq, (seq, sa.jobs))

# ---- C. which battles wait, no maps needed
w_units = {"tick": 5, "units": [], "by_id": {}, "vehicles": {}, "buildings": {}}


def reason(**kw):
    c, _l = commander(**kw)
    return MW.open_reason(c, w_units, time.time())


c, _l = commander()
BF._decide(c.tac, "field")
check("C1 a field battle and a sally on open ground (SO1 decided field) never wait", reason(kind="field", bt="land_normal")
      is None and MW.open_reason(c, w_units, time.time()) is None)
c, _l = commander(job=False)
os.remove(os.path.join(c.dir, F.MAPFP_FILE))
check("C2 no building file of the bridge (old pack): no wait for a search that cannot run",
      MW.open_reason(c, w_units, time.time()) is None)
c, logs = commander(kind="settlement", bt="settlement_unfortified", job=False)
os.remove(os.path.join(c.dir, F.MAPFP_FILE))
w = World(tick=1)
VL.state(c.tac)["load"] = "running"
v1 = [ln for _ in range(3) for ln in ids(w.step(c))]
g1 = c.tac.last_groups
VL.state(c.tac)["load"] = {"model": None, "text": "test", "n": 0}
v2 = [ln for _ in range(3) for ln in ids(w.step(c))]
check("C3 a village start (full step): no order while the map pick runs, orders right after it", v1 == [] and g1 == []
      and v2 != [] and any("MPW1: the battle runs but the village map pick" in x for x in logs), (v1[:3], v2[:3], logs[-5:]))
tac = type("Tac", (), {})()
MW.note(tac, ["o=A1.1,release", "o=A1.2,halt", "x=1", "o=A1.3,attack_building,10,walk,melee"])
check("C4 release is no command, every other line is", not MW.commanded(tac, "A1.1") and MW.commanded(tac, "A1.2")
      and MW.commanded(tac, "A1.3"))

# ---- D. the faster search
d, calls, real_cand = tempfile.mkdtemp(), [], C._candidates
k = tempfile.mkdtemp()
C._candidates = lambda karten: calls.append(karten) or []
C._PRE.clear()
t_none = C.preload(d, None, k)
with open(os.path.join(d, "twai_prebattle.txt"), "w") as f:
    f.write("pb.battle_type=settlement_unfortified\npb.seige_battle=true\n")
t_field = C.preload(d, None, k)
with open(os.path.join(d, "twai_prebattle.txt"), "w") as f:
    f.write(PRE)
os.utime(os.path.join(d, "twai_prebattle.txt"), (time.time() - 60, time.time() - 60))
t_siege = C.preload(d, None, k)
t_again = C.preload(d, None, k)
if t_siege:
    t_siege.join(10)
C._candidates = real_cand
C._PRE.clear()
check("D1 a siege in twai_prebattle.txt loads the maps ahead, once; a village or no file does not",
      t_none is None and t_field is None and t_siege is not None and t_again is None and calls == [k], calls)


class M:
    def __init__(self, n):
        self.city = type("X", (), {"buildings": [0] * n})()


tried, real_f, real_r = [], C._find, F.read
near, far = M(100), M(300)
F.read = lambda gd, *a, **kw: {"count": 104, "items": []}
C._find = lambda cs, gd: tried.append(list(cs)) or ((near, "x") if near in cs and len(tried) == 1 else (None, "no"))
r = C.find([near, far], d)
ok1 = r[0] is near and tried == [[near]]
tried[:] = [0]
r = C.find([near, far], d)
C._find, F.read = real_f, real_r
check("D2 maps with a near building count first, all maps when none of them fits", ok1 and tried[1:] == [[near], [near, far]], tried)

print("RESULT %d: %s" % (N[0], "OK" if not fails else "%d FAIL: %s" % (len(fails), "; ".join(fails))))
raise SystemExit(len(fails))
