"""test_twai_cty1b.py - CTY1b: active defence in a walled city when it is sensible (twai_citycounter.py, owner 06.12.).
The city board (CTY1) lends siege reserves to one counter-attack; the existing owners execute it (the siege_step
reserve reaction, the Z13z9 fall back override leaves the lent unit its attack, SN3a tries the target first).
Real city model of Brundisium (settlement_greek_ports/greek_port_a, small): West gate (-104, 108), knot n20 inside it
(-71, 84), knot n19 (43, 12), the square knot n35 (126, 47), plaza (136, 37); street n20 - n19 - n35.
A: hooks and switch. B: the rule on single ticks (chance, lenders, SB1 pressure, general, keep and end, errors).
C: the proxy city fight (houses and walls ignored: straight moves at json speeds, melee within 12 m, losses by melee
attack against defence, rout under 35 % of the men; own orders from td.last_groups, enemies scripted) on five scenes
with CTY1b on and off: own and enemy men lost, routed units, blockade holders standing, square held. The default of
CTY1B_ON must match the table (owner: "only better"): the bait scenes S7 and S8 lose more own men with CTY1b on, so
the default is off (the 06.12. sweep of S6 with the comers shifted 5 to 10 m: 17 of 27 cells cost more own men). Start: python twai_dev\\tests\\test_twai_cty1b.py [-v]"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12. (owner: all ratios from stats): C4 ties the CTY1B_ON default to the table; on stats no scene is worse, the default flip is an owner item
import inspect
import json
import math
import os
import sys

import twai_citycmd as CTY
import twai_citycounter as CB
import twai_paths as P
import twai_stadt as S
import twai_streetcav as SC
import twai_tactics as T

GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = P.data_path(GAME, "twai_units.json")
if not os.path.exists(UNITS) or not os.path.isdir(KARTEN):
    print("SKIP  (no twai_units.json or no twai_karten)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
HOP, MIL, HAS, PRI, CAV, SWO = ("GAR_Gre_Garrisoned_Hoplites", "GAR_Gre_Citizen_Militia", "Rom_Hastati",
                                "Rom_Principes_Early_Allied", "Gre_Royal_Cav", "MERC_Ita_Mercenary_Swordsmen")
VERBOSE = "-v" in sys.argv
DEFAULT_ON = CB.CTY1B_ON
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, men=None, kind=None):
    d = DB.get(typ)
    if kind is None:
        r = DB.role_of({"type": typ})
        kind = "cav" if T.is_cav(r) or r == "general" else "inf"
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z),
            "men": int(men if men is not None else (d.get("men") or 150)), "routing": False, "moving": False,
            "ctl": True, "hidden": False, "visible": True, "under_fire": False, "ammo": None, "range": 0, "width": 20.0,
            "idle": False, "alt": 2.3, "bearing": 0.0, "general": uid.endswith(".1")}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def tactician(on):
    import twai_citywall2 as CW   # the scenes were built with the precaution gate blocks (SG1 fix 08.12. (2) off)
    CW.SG1_GATE_ON = False
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    td._cty1b_test_on = on
    return td, log


def cb(log):
    return [x for x in log if x.startswith("CTY1b")]


def walls_lost(td, t):
    td.fb = {"line": None, "since": t, "rear": None, "rear_t": None, "n": 0, "why": "test"}


def roles(td, rr):
    for k, v in rr.items():
        td.siege_roles[k] = v


def of(td, uid):
    return next((g for g in td.last_groups or [] if uid in g["units"]), None)


def pinned(on, fn):
    old, oldc = CB.CTY1B_ON, CB.CTY1C_ON
    CB.CTY1B_ON, CB.CTY1C_ON = on, False   # CTY1c pinned off: this table measures CTY1b alone (test_twai_cty1c: both)
    try:
        return fn()
    finally:
        CB.CTY1B_ON, CB.CTY1C_ON = old, oldc


def cur_on(td, st):
    """The board's counter-attack with the switch pinned on (the default is off, see C4)."""
    return pinned(True, lambda: CB.current(td, st))


# ---------------------------------------------------------------- A. hooks and switch
print("--- A. hooks and switch")
ss, fo, tg = (inspect.getsource(T.Tactician.siege_step), inspect.getsource(T.Tactician.fallback_override),
              inspect.getsource(SC.targets))
i_sb, i_cb, i_if = ss.find("SB.holds(self, st, u, e, foes, \"its square reaction\")"), ss.find("CB.react("), \
    ss.find("if cand:", ss.find("CB.react("))
check("A1 react hook in the siege_step reserve reaction: after the SB1 square filter, before the attack group is built",
      0 < i_sb < i_cb < i_if, (i_sb, i_cb, i_if))
j_rear, j_cb, j_role = fo.find("if uid == rear:"), fo.find("CB.keeps("), fo.find("r = self.eff_role(u)")
check("A2 keeps hook in the fall back override loop (a lent unit gets no fall back order)", 0 < j_rear < j_cb < j_role,
      (j_rear, j_cb, j_role))
check("A3 SN3a hook: twai_streetcav.targets asks CTY1b's prefer (lazy, no import cycle); CTY1 extension view",
      "prefer(" in tg and "twai_citycounter" in CTY.EXTENSIONS and "import twai_tactics" not in inspect.getsource(CB))
hk = [ln for ln in (ss + fo + tg).splitlines() if "CB." in ln or "twai_citycounter" in ln]
check("A4 hooks are small: at most 10 lines over the three places", 0 < len(hk) <= 10, hk)

# ---------------------------------------------------------------- B. the rule on single ticks
print("--- B. the rule on single ticks")
# a garrison as siege_assign keeps it: three gate blocks, two militia that take the passages (SIEGE_CHOKE_MAX 2), a
# swordsman that takes the square, the general, and two swordsmen that stay in the reserve (A1.7, A1.8)
GARRISON = [un("A1.2", HOP, 100, 215), un("A1.3", HOP, 55, -200), un("A1.4", HOP, -71, 84), un("A1.5", MIL, 60, 60),
            un("A1.9", MIL, 90, 100), un("A1.6", SWO, 132, 40), un("A1.1", HOP, 150, 45)]
GR = {"A1.2": ("block", "North gate"), "A1.3": ("block", "South gate"), "A1.4": ("block", "West gate")}
BASE = GARRISON + [un("A1.7", SWO, 100, 55), un("A1.8", SWO, 120, 60)]


def one(units, on=True, lost=True, ticks=(50, 51, 52), rr=GR, pre=None):
    def go():
        td, log = tactician(on)
        for k, t in enumerate(ticks):
            td.step(mkst(units, t), {})
            if k == 0:
                roles(td, rr)
                if lost:
                    walls_lost(td, t)
                if pre:
                    pre(td)
        return td, log
    return pinned(on, go)


E7 = un("E1.7", HAS, 30, 20, men=110)       # worn (110 of 200) and cut off at n19
td, log = one(BASE + [E7])
cur = cur_on(td, mkst(BASE + [E7], 52))
check("B1 a worn, cut off intruder at n19: counter-attack on E1.7, a reserve lent by street time, ratio >= 1.5",
      cur and cur["target"] == "E1.7" and cur["why"] == "cut off" and cur["lent"] and set(cur["lent"]) <= {"A1.7", "A1.8"}
      and cur["r"] >= CB.CTY1B_CUT_R, (cur, cb(log), td.siege_roles))
L1 = (cur or {"lent": ["A1.7"]})["lent"][0]
g7 = of(td, L1)
check("B2 the lent reserve keeps the reserve reaction's attack on E1.7 through the fall back override (walls lost)",
      g7 and g7["task"] == "attack" and g7.get("target") == "E1.7" and g7["name"] == "Reserve %s" % L1, g7)
tdo, logo = one(BASE + [E7], on=False)
g7o = of(tdo, L1)
check("B3 ... switch off: the same reserve falls back (Z13z9 fall back order), no CTY1b line",
      g7o and g7o["name"].startswith("Fall back") and not cb(logo), (g7o, cb(logo)))
check("B4 one log line at the start of the counter-attack (sector, target, lenders with street time, ratio)",
      len([x for x in cb(log) if "counter-attack at n19 on E1.7" in x]) == 1 and "lent A1." in cb(log)[0], cb(log))
bd = CTY.board(td)
check("B5 the city board shows the goal counter-attack (CTY1 extension)",
      bd and bd["goal"]["goal"] == "counter-attack" and bd["counter"]["target"] == "E1.7", bd and bd["goal"])
TWO = [un("E1.7", HAS, 30, 20), un("E1.8", HAS, 40, 35)]
td2, log2 = one(BASE + TWO)
check("B6 two fresh enemies together (not cut off, not worn, ratio under 1.8): no counter-attack",
      cur_on(td2, mkst(BASE + TWO, 52)) is None and not cb(log2), cb(log2))
NORES = [u for u in GARRISON if u["id"] != "A1.1"] + [un("A1.1", HOP, 60, 30)]
td3, log3 = one(NORES + [un("A1.7", SWO, 500, 500), E7])
check("B7 the general is never lent, nor a reserve outside the city: no counter-attack",
      cur_on(td3, mkst(NORES + [E7], 52)) is None, (cb(log3), td3.siege_roles))
LINE = GARRISON + [un("A1.7", SWO, 60, 25), un("A1.8", SWO, 70, 35)]


def line_pre(td):
    td.fb = {"line": {"pt": (65, 30), "face": (0, 20), "width": 30.0}, "since": 50, "rear": None, "rear_t": None, "n": 1,
             "why": "test", "broke0": 0}


PRESS = [E7, un("E1.11", HAS, 100, 90), un("E1.12", PRI, 95, 80)]
td4, log4 = one(LINE + PRESS, lost=False, pre=line_pre)
td4b, log4b = one(LINE + [E7], lost=False, pre=line_pre)
check("B8 RG1 blockade A1.5+A1.7+A1.8 at the fall back line: E1.11 and E1.12 near it put it under SB1 pressure "
      "without A1.8: A1.8 is not lent, no counter-attack; without them A1.8 is lent",
      cur_on(td4, mkst(LINE + PRESS, 52)) is None
      and (cur_on(td4b, mkst(LINE + [E7], 52)) or {}).get("lent") == ["A1.8"], (cb(log4), cb(log4b)))
tdk, logk = one(BASE + [E7], ticks=range(50, 60))
lentk = list((cur_on(tdk, mkst(BASE + [E7], 59)) or {}).get("lent", []))
dead = dict(E7, men=30, routing=True)
pinned(True, lambda: tdk.step(mkst(BASE + [dead], 60), {}))
check("B9 the target routs: the counter-attack ends (logged), the lent units go back to their owners and rest 30 s",
      lentk and cur_on(tdk, mkst(BASE + [dead], 60)) is None and any("ends (target routs" in x for x in cb(logk))
      and all(tdk._cty1b["rest"].get(u, 0) == 90 for u in lentk), (lentk, cb(logk)))
tdl, logl = one(BASE + [E7], ticks=range(50, 55))
lent0 = list((cur_on(tdl, mkst(BASE + [E7], 54)) or {}).get("lent", []))
hurt = [dict(u, men=100) if u["id"] in lent0 else u for u in BASE] + [E7]
pinned(True, lambda: tdl.step(mkst(hurt, 55), {}))
check("B10 a lent unit that lost 30 % since the loan leaves the counter-attack (logged)",
      lent0 and any("leaves the counter-attack" in x or "ends (no lent unit left" in x for x in cb(logl)), (lent0, cb(logl)))
old = SC._src


def boom(*a, **k):
    raise ValueError("test")


SC._src = boom
try:
    tde, loge = one(BASE + [E7])
finally:
    SC._src = old
check("B11 an error: one 'CTY1b: error' line, old orders (the reserve falls back)",
      len([x for x in loge if x.startswith("CTY1b: error")]) == 1 and of(tde, "A1.7")["name"].startswith("Fall back"),
      cb(loge))
check("B12 constants are the existing ones: window FC 25 s, win 1.8 (SN5b), cut off 1.5 (CMD1 strong), keep 1.2 (FC go)",
      (CB.CTY1B_WINDOW_S, CB.CTY1B_WIN_R, CB.CTY1B_CUT_R, CB.CTY1B_KEEP_R) == (25.0, 1.8, 1.5, 1.2))


# ---------------------------------------------------------------- C. proxy city fight, CTY1b on and off
class CitySim:
    """Proxy city fight: houses and walls ignored (see the module text)."""
    MELEE_M, K, ROUT = 12.0, 0.01, 0.35

    def __init__(self, units, plan):
        self.u = {x["id"]: dict(x) for x in units}
        self.start = {k: v["men"] for k, v in self.u.items()}
        self.loss = {k: 0.0 for k in self.u}
        self.plan, self.order = plan, {}

    def own(self):
        return [u for u in self.u.values() if u["side"] == "A"]

    def apply(self, groups):
        for g in groups or []:
            for uid in g.get("units") or []:
                if uid not in self.u:
                    continue
                if g.get("task") == "attack" and g.get("target") in self.u:
                    self.order[uid] = ("attack", g["target"], g.get("engage_within_m"))
                elif g.get("task") == "move":
                    p = next((q for q in g.get("positions") or [] if q.get("unit") == uid), None)
                    to = (p["x"], p["z"]) if p else tuple(g.get("to") or (self.u[uid]["x"], self.u[uid]["z"]))
                    self.order[uid] = ("move", to, g.get("engage_within_m"))
                else:
                    self.order[uid] = ("halt", None, g.get("engage_within_m"))

    @staticmethod
    def d(a, b):
        return math.hypot(a["x"] - b["x"], a["z"] - b["z"])

    def fit(self, u):
        return u["men"] > 0 and not u["routing"]

    def near(self, u, r):
        es = [e for e in self.u.values() if e["side"] != u["side"] and self.fit(e) and self.d(u, e) <= r]
        return min(es, key=lambda e: (self.d(u, e), e["id"])) if es else None

    def go(self, u, p, run=True):
        dx, dz = p[0] - u["x"], p[1] - u["z"]
        L = math.hypot(dx, dz)
        d = DB.get(u["type"])
        v = (d.get("speed_run") or 3.0) if run else (d.get("speed_walk") or 1.5)
        if L > 0.5:
            k = min(1.0, v / L)
            u["x"], u["z"] = u["x"] + dx * k, u["z"] + dz * k
            u["bearing"] = math.degrees(math.atan2(dx, dz)) % 360.0
            u["moving"] = True

    def step(self, t):
        for u in self.u.values():
            u["moving"] = False
        for u in self.u.values():
            if not self.fit(u):
                if u["men"] > 0 and u["routing"]:
                    self.go(u, (136.0, 37.0) if u["side"] == "A" else (-260.0, 150.0))
                continue
            if self.near(u, self.MELEE_M):
                continue                                     # in melee: it stands and fights
            if u["side"] == "E":
                e = self.near(u, 30.0)
                kind, arg = self.plan.get(u["id"], ("hold", None))
                if e is not None:
                    self.go(u, (e["x"], e["z"]))
                elif kind == "push" or (kind == "wait" and t >= arg[1]):
                    self.go(u, arg if kind == "push" else arg[0], run=False)
                continue
            o = self.order.get(u["id"], ("halt", None, None))
            e = self.near(u, o[2]) if o[2] else None
            if o[0] == "attack" and self.fit(self.u[o[1]]):
                tg = self.u[o[1]]
                if self.d(u, tg) > self.MELEE_M - 2:
                    self.go(u, (tg["x"], tg["z"]))
            elif e is not None:
                self.go(u, (e["x"], e["z"]))
            elif o[0] == "move":
                self.go(u, o[1])
        hits = {}
        for u in self.u.values():
            if not self.fit(u):
                continue
            cs = [e for e in self.u.values() if e["side"] != u["side"] and self.fit(e) and self.d(u, e) <= self.MELEE_M]
            for e in cs:
                ne = len([x for x in self.u.values() if x["side"] == u["side"] and self.fit(x)
                          and self.d(x, e) <= self.MELEE_M])
                a, b = DB.get(u["type"]), DB.get(e["type"])
                hits[e["id"]] = hits.get(e["id"], 0.0) + self.K * u["men"] / len(cs) * \
                    ((a.get("melee_attack") or 8) + 10.0) / ((b.get("melee_defence") or 8) + 10.0) * (1 + 0.25 * (ne - 1))
        for k, h in hits.items():
            u = self.u[k]
            self.loss[k] += h
            u["men"] = max(0, int(round(self.start[k] - self.loss[k])))
            if u["men"] < self.ROUT * self.start[k]:
                u["routing"] = True


def scene_run(units, plan, rr, on, ticks=150, lost=False, pre=None):
    def go():
        sim = CitySim(units, plan)
        td, log = tactician(on)
        hold0, sigs = None, []
        for t in range(1, ticks + 1):
            td.step(mkst(list(sim.u.values()), t), {})
            sigs.append(json.dumps(td.last_groups, sort_keys=True, default=str))
            if t == 1:
                roles(td, rr)
                if lost:
                    walls_lost(td, t)
                if pre:
                    pre(td)
                hold0 = [k for k, v in td.siege_roles.items() if v[0] in ("block", "choke", "square") and k in sim.u]
            sim.apply(td.last_groups)
            sim.step(t)
        own = sim.own()
        foes = [u for u in sim.u.values() if u["side"] == "E"]
        sq = [e for e in foes if sim.fit(e) and math.hypot(e["x"] - 136.0, e["z"] - 37.0) <= 60.0]
        return {"own_lost": sum(sim.start[u["id"]] - u["men"] for u in own),
                "foe_lost": sum(sim.start[e["id"]] - e["men"] for e in foes),
                "own_routed": len([u for u in own if u["routing"]]), "foe_routed": len([e for e in foes if e["routing"]]),
                "held": "%d/%d" % (len([k for k in hold0 if sim.fit(sim.u[k])]), len(hold0)),
                "square": "yes" if not sq else "no", "lines": len([x for x in cb(log) if "counter-attack at" in x]),
                "sigs": sigs}
    return pinned(on, go)


SQ = (136.0, 37.0)
SCENES = [
    ("S1 SB1 gate: West gate block and passage against three enemies (walls hold)",
     [u for u in GARRISON if u["id"] not in ("A1.4", "A1.5")] + [un("A1.4", HOP, -84, 85), un("A1.5", MIL, -39, 80)]
     + [un("A1.7", SWO, 100, 55), un("A1.8", SWO, 120, 60),
        un("E1.5", PRI, -100, 88), un("E1.11", HAS, -95, 100), un("E1.9", HAS, -80, 110)],
     {"E1.5": ("push", SQ), "E1.11": ("push", SQ), "E1.9": ("push", SQ)}, GR, False, None),
    ("S2 worn intruder at n19 waits for help from the West gate (walls lost)",
     BASE + [un("E1.7", HAS, 30, 20, men=110), un("E1.5", PRI, -200, 150), un("E1.9", HAS, -210, 130)],
     {"E1.7": ("wait", (SQ, 70)), "E1.5": ("push", SQ), "E1.9": ("push", SQ)}, GR, True, None),
    ("S3 fall back line A1.7+A1.8 at (65, 30) under pressure from four enemies (walls lost)",
     LINE + [un("E1.7", HAS, 30, 20, men=110), un("E1.8", PRI, 45, 0), un("E1.10", HAS, 20, 0), un("E1.11", HAS, 100, 90)],
     {"E1.7": ("push", SQ), "E1.8": ("push", SQ), "E1.10": ("push", SQ), "E1.11": ("push", SQ)}, GR, False, line_pre),
    ("S4 two fresh enemies push from n19 to the square (walls lost)",
     BASE + TWO, {"E1.7": ("push", SQ), "E1.8": ("push", SQ)}, GR, True, None),
    ("S5 the passage militia pins a worn enemy at n19, a rider at the square (SN3a), walls hold",
     BASE + [un("A1.20", CAV, 136, 30), un("E1.4", HAS, 50, 50, men=120), un("E1.5", PRI, -200, 150)],
     {"E1.4": ("hold", None), "E1.5": ("push", SQ)}, GR, False, None),
    ("S6 bait: a worn intruder at n19, three fresh enemies come down the street from n20 (walls lost)",
     BASE + [un("E1.7", HAS, 30, 20, men=110), un("E1.5", PRI, -25, 70), un("E1.9", HAS, -35, 90),
             un("E1.12", PRI, -15, 88)],
     {"E1.7": ("hold", None), "E1.5": ("push", SQ), "E1.9": ("push", SQ), "E1.12": ("push", SQ)}, GR, True, None),
    ("S7 bait as S6, the three comers 5 m nearer n19 (just outside the 25 s window)",
     BASE + [un("E1.7", HAS, 30, 20, men=110), un("E1.5", PRI, -20, 65), un("E1.9", HAS, -30, 85),
             un("E1.12", PRI, -10, 83)],
     {"E1.7": ("hold", None), "E1.5": ("push", SQ), "E1.9": ("push", SQ), "E1.12": ("push", SQ)}, GR, True, None),
    ("S8 bait as S6, the three comers 5 m farther up the street",
     BASE + [un("E1.7", HAS, 30, 20, men=110), un("E1.5", PRI, -30, 75), un("E1.9", HAS, -40, 95),
             un("E1.12", PRI, -20, 93)],
     {"E1.7": ("hold", None), "E1.5": ("push", SQ), "E1.9": ("push", SQ), "E1.12": ("push", SQ)}, GR, True, None),
]

print("--- C. proxy city fight, CTY1b on and off (150 s each)")
rows, worse, better = [], [], []
for name, us, plan, rr, lost, pre in SCENES:
    a = scene_run(us, plan, rr, True, lost=lost, pre=pre)
    b = scene_run(us, plan, rr, False, lost=lost, pre=pre)
    sa, sb = a.pop("sigs"), b.pop("sigs")
    rows.append((name, a, b, sa == sb))
    # 5 men tolerance: the proxy rounds each unit's losses to whole men every tick, so equal fights can end a few men apart
    kept = (a["own_lost"] <= b["own_lost"] + 5 and a["foe_lost"] >= b["foe_lost"] - 5
            and a["held"].split("/")[0] >= b["held"].split("/")[0] and not (a["square"] == "no" and b["square"] == "yes"))
    if not kept:
        worse.append(name[:2])
    elif a != dict(b, lines=a["lines"]):
        better.append(name[:2])
    print("  %s\n     on : %s\n     off: %s" % (name, json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True)))
check("C1 CTY1b off: no counter-attack line in any scene", all(r[2]["lines"] == 0 for r in rows), rows)
check("C2 CTY1b on starts a counter-attack in the worn intruder scenes (S2) and none under pressure (S1, S3)",
      rows[1][1]["lines"] >= 1 and rows[0][1]["lines"] == 0 and rows[2][1]["lines"] == 0, [(r[0][:2], r[1]["lines"]) for r in rows])
check("C3 full step guard: where the board sees no chance (S1, S3) every tick's orders are identical with CTY1b on and off",
      rows[0][3] and rows[2][3], [(r[0][:2], r[3]) for r in rows])
check("C4 the default of CTY1B_ON follows the table (owner: only better): on only when no scene is worse "
      "(worse: %s, better: %s)" % (",".join(worse) or "none", ",".join(better) or "none"),
      DEFAULT_ON == (not worse), (DEFAULT_ON, worse))

print("RESULT cty1b: %d checks, %d FAIL%s" % (N[0], len(fails), (": " + "; ".join(fails)) if fails else ""))
sys.exit(len(fails))
