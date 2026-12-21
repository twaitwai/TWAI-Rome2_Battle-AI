"""test_twai_gq1c_entry.py - owner rules 21.12.2026 for the entry into the city: SCV1 fix 21.12. b (twai_siegecav.foot_weak,
cav_in, rh_pack, switch SCV1_FW_ON): a foot too weak for the city takes the riders along with its wave; GQ1c fix f
(twai_gatequeue.supporters, switch GQS_ON): the second gate a game-AI ram breaks gets its supporters in time.
D, E synthetic, G the full step on the battle's city (needs the Attila battle maps, else SKIP).
Start: python twai_dev\\tests\\test_twai_gq1c_entry.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import re

import twai_gatequeue as GQ
import twai_siege as SG
import twai_siegecav as SCV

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
        self.plaza = (0.0, 300.0)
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
        self.city, self.db, self.logs, self.hands_off, self.notes = City(), DB(), [], set(), {}

    def log(self, s):
        self.logs.append(s)

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A"]

    def contacts(self, u, units):
        return [x for x in units if math.hypot(x["x"] - u["x"], x["z"] - u["z"]) < 35.0]

    def elevated(self, u):
        return False

    def is_general(self, u):
        return bool(u.get("general"))

    def is_cav_unit(self, u):
        return u.get("kind") == "cav"

    def foe_role(self, e):
        return "melee_inf"

    def inner_spot(self, g, d):
        return (g["pos"][0], g["pos"][1] + d)

    def gate_route(self, g):
        return [tuple(g["pos"]), tuple(self.city.plaza)]


def U(uid, x, z, kind="inf", side="A", men=160):
    return {"id": uid, "side": side, "type": "x", "kind": kind, "x": float(x), "z": float(z), "men": men,
            "routing": False, "width": 24.0, "alt": 10.0, "visible": True}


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


def tick(st, t):
    st["tick"] = t
    return st


def foes_of(st):
    return [u for u in st["units"] if u["side"] == "E"]


print("--- D. SCV1 fix b: a foot too weak for the city takes the riders along")
weak_units = [U("A1.4", 0, -60), U("A1.5", 10, -60), U("A1.20", 50, -80, kind="cav"), U("A1.21", 70, -80, kind="cav")] + [
    U("E1.%d" % i, -60 + 30 * i, 120, side="E") for i in range(1, 6)]
tac, sa, st = setup(weak_units)
entry = tac.city.gates[0]
on = SCV.foot_weak(sa, st, foes_of(st), entry)
check("D1 2 foot units (320) against 5 defenders (800) near the gate: too weak (ratio 0.40 < %.2f), log" % SCV.SCV1_FW_R,
      on is True and any("own foot too weak for the city" in l for l in tac.logs), tac.logs)
FR = {"f1": {"key": "f1", "foes": [weak_units[4]], "edge": None, "node": 1}}
fe, SCV.STR.front_edges = SCV.STR.front_edges, lambda c, fr: {7}
shut = SCV.blockade(tac, st, FR)
SCV.STR.front_edges = fe
check("D2 phase breach, no wave gathering: the riders may go in with the foot (cav_in), an unpinned front is a target",
      SCV.cav_in(sa, st, foes_of(st), entry) is True and SCV.fw_on(tac, st) and SCV.rh_pinned(sa, st, FR, []) == [FR["f1"]])
no = SCV.shun(tac, st, weak_units[2], None, ("E1.2",))
check("D9 no ride through enemies: the streets of an unpinned front stay closed, an enemy that is no target ends the ride",
      shut == {7} and no(weak_units[4]) is True and no(weak_units[5]) is False, shut)
el, Tac.elevated = Tac.elevated, lambda self, u: u["side"] == "E"
tw, sw, stw = setup([dict(u) for u in weak_units])
wall = SCV.foot_weak(sw, stw, foes_of(stw), entry)
Tac.elevated = el
check("D10 defenders on the walls do not count", wall is False)
GQ._queue(sa).waves["N gate"] = {"gate": "N gate", "ids": {"A1.4", "A1.5"}, "t0": 95, "go": None, "done": None,
                                 "slot": {}, "in": {}, "second": False, "crew": set(), "until": 200}
check("D3 the wave still gathers at the hold point: the riders wait with it", SCV.cav_in(sa, tick(st, 101), foes_of(st), entry) is False)
GQ._queue(sa).waves["N gate"]["go"] = 101
check("D4 the wave goes in: the riders go too", SCV.cav_in(sa, tick(st, 102), foes_of(st), entry) is True)
strong = [U("A1.%d" % i, 10 * i, -60) for i in range(4, 10)] + [U("A1.20", 50, -80, kind="cav")] + [
    U("E1.%d" % i, -60 + 30 * i, 120, side="E") for i in range(1, 6)]
tac2, sa2, st2 = setup(strong)
check("D5 a strong foot (6 units against 5): the old order, no riders in phase breach",
      SCV.foot_weak(sa2, st2, foes_of(st2), entry) is False and SCV.cav_in(sa2, st2, foes_of(st2), entry) is False)
st["units"] = [u for u in st["units"] if u["id"] != "E1.5"]
st["units"][0]["men"] = 224     # 384 against 640: ratio 0.60, between the two bars
latched = SCV.foot_weak(sa, tick(st, 1025), foes_of(st), entry)
st["units"][0]["men"] = 160
st["units"].append(U("A1.6", 0, -70))
check("D6 latched: ratio 0.75 > %.2f lets it go, a ratio between %.2f and %.2f keeps it"
      % (SCV.SCV1_FW_OUT, SCV.SCV1_FW_R, SCV.SCV1_FW_OUT),
      latched is True and SCV.foot_weak(sa, tick(st, 1030), foes_of(st), entry) is False, tac.logs[-2:])
tac3, sa3, st3 = setup([dict(u) for u in weak_units])
SCV.SCV1_FW_ON = False
off = SCV.foot_weak(sa3, st3, foes_of(st3), entry) or SCV.cav_in(sa3, st3, foes_of(st3), entry)
SCV.SCV1_FW_ON = True
check("D7 control, switch SCV1_FW_ON off: the riders wait for the foot as before", off is False)
tacn, san, stn = setup([dict(u) for u in weak_units if u["kind"] == "cav" or u["side"] == "E"])
check("D11 no foot at all: no foot wave to go with, not this rule (the rider army rule rh decides)",
      SCV.foot_weak(san, stn, foes_of(stn), entry) is False)
tac4, sa4, st4 = setup([dict(u) for u in weak_units if u["side"] == "A"])
check("D8 no defender seen: not weak (no guess on empty streets)", SCV.foot_weak(sa4, st4, [], entry) is False)

print("--- E. GQ1c fix f: the supporters of the second gate arrive when it breaks")
units = [U("A1.6", -170, -150), U("A1.7", -230, -150), U("A1.8", 20, -60), U("A1.9", -10, -60)]
tac, sa, st = setup(units, {10: 0.0, 12: 1.0})
sa.jobs["A1.3"] = {"what": "gate", "k": 12, "pos": (-200.0, 0.0), "since": 90, "start_d": 200, "hands": 90, "own": True}
opened = [tac.city.gates[0]]
outs = {}
for t, h in [(100 + 5 * i, round(1.0 - 0.03 * i, 3)) for i in range(30)]:
    st["buildings"][12]["health"] = h
    o = []
    GQ.supporters(sa, tick(st, t), [], tac.own(st), opened, STAGE, lambda g, w: o.append(g))
    outs[t] = o
first = min((t for t, o in outs.items() if o), default=None)
line = next((l for l in tac.logs if "second entry, the ram of A1.3" in l), "")
mt = re.search(r"breaks in about (\d+) s .* (\d+) s on foot", line)
check("E1 nothing while the break is far (about 156 s at t=110); they leave when walk time + %d s reaches it (t=%s)"
      % (GQ.GQW_EARLY_S, first), first is not None and first > 130 and not outs[110] and mt is not None, (first, tac.logs))
o = outs[first] if first else []
check("E2 the supporters are the foot nearer to W gate (A1.6, A1.7), sent to its hold point; A1.8 and A1.9 stay",
      o and set(o[0]["units"]) == {"A1.6", "A1.7"} and o[0]["name"] == "GQ support W gate"
      and o[0]["to"][0] < -150, o)
check("E3 they arrive %d s or more before the gate breaks (log: %s)" % (GQ.GQW_EARLY_S - 5, mt.groups() if mt else None),
      mt is not None and int(mt.group(1)) - int(mt.group(2)) >= GQ.GQW_EARLY_S - 5, line)
st["units"].append(U("A1.8b", -200, -100, kind="cav"))
GQ.GQS_ON = False
tac5, sa5, st5 = setup([dict(u) for u in units], {10: 0.0, 12: 0.5})
sa5.jobs["A1.3"] = dict(sa.jobs["A1.3"])
o5 = []
for t, h in ((100, 0.6), (105, 0.5), (110, 0.4)):
    st5["buildings"][12]["health"] = h
    GQ.supporters(sa5, tick(st5, t), [], tac5.own(st5), opened, STAGE, lambda g, w: o5.append(g))
GQ.GQS_ON = True
check("E4 control, switch GQS_ON off: nobody goes", o5 == [], o5)
tac6, sa6, st6 = setup([dict(u) for u in units], {10: 0.0, 12: 1.0})
o6 = []
for t, h in ((100, 1.0), (105, 0.9), (110, 0.8)):
    st6["buildings"][12]["health"] = h
    GQ.supporters(sa6, tick(st6, t), [], tac6.own(st6), opened, STAGE, lambda g, w: o6.append(g))
check("E5 a falling gate without a second ram job (no own-gate crew): no supporters", o6 == [], o6)
tac7, sa7, st7 = setup([U("A1.8", 20, -60), U("A1.9", -10, -60), U("A1.10", 0, -80)], {10: 0.0, 12: 0.3})
sa7.jobs["A1.3"] = dict(sa.jobs["A1.3"])
o7 = []
for t, h in ((100, 0.35), (105, 0.3)):
    st7["buildings"][12]["health"] = h
    GQ.supporters(sa7, tick(st7, t), [], tac7.own(st7), opened, STAGE, lambda g, w: o7.append(g))
check("E6 nobody nearer to W gate: the one nearest to it goes, two stay for the main gate",
      o7 and len(o7[-1]["units"]) == 1, o7)
tac8, sa8, st8 = setup([U("A1.20", -150, -150, kind="cav"), U("A1.21", -170, -170, kind="cav"),
                        U("A1.22", 30, -150, kind="cav"), U("A1.23", 50, -150, kind="cav")], {10: 0.0, 12: 0.3})
sa8.jobs["A1.3"] = dict(sa.jobs["A1.3"])
o8 = []
for t, h in ((100, 0.35), (105, 0.3)):
    st8["buildings"][12]["health"] = h
    GQ.step(sa8, tick(st8, t), [], [], opened, STAGE, opened[0], lambda g, w: o8.append(g), cav=tac8.own(st8))
got8 = [g for g in o8 if g["name"] == "GQ support W gate"]
check("E8 no foot outside (21.12.: only riders were left): the two riders nearest to W gate support it, GQ1b skips them",
      got8 and set(got8[-1]["units"]) == {"A1.20", "A1.21"}, o8)
check("E7 switches default ON: GQP_ON, GQS_ON (twai_gatequeue), SCV1_FW_ON (twai_siegecav)",
      GQ.GQP_ON is True and GQ.GQS_ON is True and SCV.SCV1_FW_ON is True)

# ---------------------------------------------------------------- G. full step: the battle of 21.12. on eastern_port_b
print("--- G. full step: TWAI attacks eastern_port_b (session of 21.12., 03:33)")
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
    print("PASS  SKIP part G: no Attila eastern_port_b in twai_karten or no testdata")
else:
    import twai_exec as X
    import twai_ramkeep as RK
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
    city.is_inside = lambda x, z: True if (_ins(x, z) is False and 392 < x < 570 and -450 < z < -30) else _ins(x, z)

    def lerp(p, q_, k):
        k = max(0.0, min(1.0, k))
        return p[0] + (q_[0] - p[0]) * k, p[1] + (q_[1] - p[1]) * k

    CLOCK, TIMES = [0], []

    def battle(on, end=900):
        """As test_twai_gq1c part I (the units move by their orders, the game AI drives both rams); on: GQS_ON."""
        GQ.GQS_ON = on
        logs = []
        tac = T.Tactician(DBR, log=lambda s: (logs.append(s), TIMES.append((CLOCK[0], s))))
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
        h10, h12, a3ai, opened, nw_open, near_nw = 1.0, 1.0, True, None, None, {}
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
            if nw_open is None and (h12 <= 0 or any("Northwest gate is open" in l for l in logs[-30:])):
                nw_open = now
                near_nw = {k: math.hypot(u["x"] - GATE_NW[0], u["z"] - GATE_NW[1]) for k, u in own.items()
                           if u["side"] == "A"}
            us = [dict(u) for u in own.values()]
            veh = {1: {"x": a2["x"], "z": a2["z"] - 10.0}, 2: {"x": a3["x"], "z": a3["z"] - 10.0}}
            st = {"tick": now, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "vehicles": veh,
                  "caps": st0.get("caps"), "buildings": {10: {"health": h10, "owner": 1.0}, 11: {"health": 1.0, "owner": 1.0},
                                                         12: {"health": h12, "owner": 1.0}}}
            CLOCK[0] = now
            plan, _ab = tac.step(st, ex.status)
            if plan:
                ex.set_plan(plan, st)
            orders = ex.step(st)
            ex.order_lines(st, orders)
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
                gp, gh = (GATE_NE, h10) if u["x"] > 470 else (GATE_NW, h12)
                if city.is_inside(*tg) is True and city.is_inside(u["x"], u["z"]) is not True:
                    if gh > 0:
                        continue
                    tg = gp if u["z"] > gp[1] + 6 or abs(u["x"] - gp[0]) > 12 else (gp[0], gp[1] - 24)
                d = math.hypot(tg[0] - u["x"], tg[1] - u["z"])
                if d >= 1:
                    k = min(1.0, (3.6 if run else 1.5) * (2.2 if u["kind"] == "cav" else 1.0) / d)
                    u["x"] += (tg[0] - u["x"]) * k
                    u["z"] += (tg[1] - u["z"]) * k
        GQ.GQS_ON = True
        return logs, opened, nw_open, near_nw

    logs, opened, nw_open, near_nw = battle(True, end=1000)
    sup = [l for l in logs if "second entry, the ram of A1.3" in l]
    check("G1 while the Northeast gate is open, the Northwest gate's falling health sends supporters before it breaks "
          "(NW open t=%s)" % nw_open, bool(sup) and nw_open is not None, [l for l in logs if "Northwest" in l][:6])
    sup_ids = re.findall(r"\): (.*) go to its hold point", sup[0])[0].split(", ") if sup else []
    check("G2 the supporters stand at the Northwest gate when it breaks (within 80 m: %s)"
          % {k: int(near_nw.get(k, 9999)) for k in sup_ids},
          sup_ids and all(near_nw.get(k, 9999) <= 80.0 for k in sup_ids), (sup_ids, near_nw))
    check("G3 the crew A1.3 does not wait alone: its wave goes in with the supporters there (21.12.: alone, after the "
          "main group was inside)", any(re.search(r"wave goes in through Northwest gate \((the riders .* are there|all there)",
                                                  l) for l in logs), [l for l in logs if "Northwest gate" in l][-6:])
    logs0, _o0, nw0, near0 = battle(False, end=1000)
    check("G4 control, switch GQS_ON off: no supporter line", not any("second entry, the ram of A1.3" in l for l in logs0))

    def ride():
        return next((t for t, s in TIMES if "the pack rides in" in s or "rides by the streets" in s), None)
    SCV.SCV1_FW_ON, res = True, []
    for fw in (True, False):
        SCV.SCV1_FW_ON = fw
        TIMES.clear()
        battle(True, end=1000)
        res.append(ride())
    SCV.SCV1_FW_ON = True
    check("G5 the foot is too weak: the riders ride in right behind its wave (t=%s, switch off t=%s, gate open t=%s)"
          % (res[0], res[1], opened), res[0] is not None and res[0] <= opened + 75 and (res[1] is None or res[1] >= res[0] + 30), res)

print("RESULT gq1c_entry: %s" % ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
raise SystemExit(len(fails))
